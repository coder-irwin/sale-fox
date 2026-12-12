"""Admin + client users (11 Dec 2026). Temporary database and accounts file; no store is contacted."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "automation"))

import tests_support  # noqa: F401,E402  (API token for the test client)

TMP = Path(tempfile.mkdtemp(prefix="salefox_roles_"))
BASE = "http://127.0.0.1:5077"


class RolesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = patch.dict(os.environ, {"SALEFOX_DB": str(TMP / "roles.sqlite3"),
                                          "AUTOMATION_ACCOUNTS_FILE": str(TMP / "accounts.json"),
                                          "SALEFOX_RATE_LIMIT": "0"})
        cls.env.start()
        (TMP / "accounts.json").write_text(json.dumps({
            "flipkart": [{"account": 1, "email": "9876543210", "label": "Admin FK"},
                         {"account": 2, "email": "9876543211", "label": "Client FK", "owner": "clientone"}],
            "amazon": [{"account": 1, "email": "a@example.com"}]}))
        import db
        with db.connection() as conn:
            db.migrate(conn)
        import users
        users.create("clientone", "client-pass-1")
        users.create("other", "other-pass-1")
        users.create("third", "third-pass-1")
        from app import app
        app.config.update(TESTING=True)
        cls.app = app
        from order_log import append_order
        append_order({"store": "Flipkart", "account": "1", "product_name": "admin order", "status": "Confirmed", "order_id": "OD1"})
        append_order({"store": "Flipkart", "account": "2", "product_name": "client order", "status": "Confirmed",
                      "order_id": "OD2", "owner": "clientone"})

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()

    def login(self, username, password):
        from flask.testing import FlaskClient
        self.app.test_client_class = FlaskClient  # plain client: no API token header (the helper adds one globally)
        c = self.app.test_client()
        r = c.post("/login", base_url=BASE, data={"username": username, "password": password})
        return c, r

    def test_login_and_me(self):
        c, r = self.login("clientone", "client-pass-1")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(c.get("/api/me", base_url=BASE).get_json(), {"username": "clientone", "role": "client"})
        _, bad = self.login("clientone", "wrong-password")
        self.assertEqual(bad.status_code, 401)
        from flask.testing import FlaskClient
        self.app.test_client_class = FlaskClient
        admin = self.app.test_client()
        r = admin.post("/login", base_url=BASE, data={"token": os.environ["SALEFOX_API_TOKEN"]})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(admin.get("/api/me", base_url=BASE).get_json()["role"], "admin")

    def test_admin_only_areas(self):
        c, _ = self.login("clientone", "client-pass-1")
        for method, path in (("get", "/api/admin/overview"), ("post", "/api/admin/users"), ("put", "/api/setup/cards"),
                             ("put", "/api/setup/email"), ("get", "/api/orders/export.csv")):
            self.assertEqual(getattr(c, method)(path, base_url=BASE, json={}).status_code, 403, path)
        admin = tests_support.use_authed_client(self.app).test_client()
        o = admin.get("/api/admin/overview", base_url=BASE).get_json()
        self.assertIn("clientone", [u["username"] for u in o["users"]])
        self.assertEqual({r["account"]: r["owner"] for r in o["stores"]["flipkart"]}, {1: "admin", 2: "clientone"})

    def test_client_sees_and_edits_only_own_accounts(self):
        c, _ = self.login("clientone", "client-pass-1")
        mine = c.get("/api/setup/overview", base_url=BASE).get_json()["stores"]
        self.assertEqual([p["account"] for p in mine["flipkart"]["profiles"]], [2])
        self.assertEqual(mine["amazon"]["profiles"], [])
        clash = c.put("/api/setup/profiles/flipkart", base_url=BASE, json={"profiles": [{"account": 1, "login": "9999999999"}]})
        self.assertEqual(clash.status_code, 400)  # profile 1 belongs to the admin
        ok = c.put("/api/setup/profiles/flipkart", base_url=BASE,
                   json={"profiles": [{"account": 2, "login": "9876543211"}, {"account": 3, "login": "9876543212"}]})
        self.assertEqual(ok.status_code, 200, ok.get_json())
        saved = json.loads((TMP / "accounts.json").read_text())["flipkart"]
        self.assertEqual({e["account"]: e.get("owner") for e in saved}, {1: "admin", 2: "clientone", 3: "clientone"})
        self.assertEqual(c.post("/api/setup/signin", base_url=BASE, json={"store": "flipkart", "account": 1}).status_code, 403)

    def test_client_cannot_order_with_someone_elses_account(self):
        c, _ = self.login("clientone", "client-pass-1")
        r = c.post("/api/automation/flipkart/start", base_url=BASE,
                   json={"product_name": "x", "payment_method": "cod", "account": 1, "quantity": 1})
        self.assertEqual(r.status_code, 403)
        self.assertIn("belongs to another user", r.get_json()["error"])

    def test_orders_and_cancel_are_per_owner(self):
        c, _ = self.login("clientone", "client-pass-1")
        rows = c.get("/api/orders", base_url=BASE).get_json()["orders"]
        self.assertEqual([r["product_name"] for r in rows], ["client order"])
        admin_row = [r for r in tests_support.use_authed_client(self.app).test_client().get("/api/orders", base_url=BASE)
                     .get_json()["orders"] if r["product_name"] == "admin order"][0]
        r = c.post("/api/orders/cancel", base_url=BASE, json={"store": "Flipkart", "recorded_at": admin_row["recorded_at"], "confirm": True})
        self.assertEqual(r.status_code, 404)

    def test_client_cannot_control_another_users_run(self):
        import unified_automation as ua
        engine = ua.ENGINES["flipkart"]
        engine.run_context = {"owner": ""}  # an admin run
        c, _ = self.login("third", "third-pass-1")
        for path in ("/api/automation/flipkart/approve-final", "/api/automation/flipkart/stop"):
            self.assertEqual(c.post(path, base_url=BASE, json={}).status_code, 403, path)
        with engine.lock:
            engine.state["status"] = "running"
        st = c.get("/api/automation/flipkart/status", base_url=BASE).get_json()
        self.assertTrue(st.get("other_user"))
        self.assertEqual(st["logs"], [])
        with engine.lock:
            engine.state["status"] = "idle"
        engine.run_context = {}

    def test_admin_assigns_accounts_and_disables_users(self):
        admin = tests_support.use_authed_client(self.app).test_client()
        r = admin.post("/api/admin/accounts/owner", base_url=BASE, json={"store": "amazon", "account": 1, "owner": "other"})
        self.assertEqual(r.status_code, 200)
        c, _ = self.login("other", "other-pass-1")
        self.assertEqual([p["account"] for p in c.get("/api/setup/overview", base_url=BASE).get_json()["stores"]["amazon"]["profiles"]], [1])
        self.assertEqual(admin.post("/api/admin/users/other", base_url=BASE, json={"disabled": True}).status_code, 200)
        self.assertEqual(c.get("/api/me", base_url=BASE).status_code, 401)  # existing session refused
        _, r = self.login("other", "other-pass-1")
        self.assertEqual(r.status_code, 401)
        self.assertEqual(admin.post("/api/admin/users", base_url=BASE, json={"username": "x", "password": "short"}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
