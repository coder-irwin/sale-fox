"""Security regression tests (Phase 2): auth, Host / Origin checks, CORS, approval nonce, rate limits, errors."""
import os
import unittest

import tests_support  # noqa: F401  (sets SALEFOX_API_TOKEN for this process)
from flask.testing import FlaskClient

import security
from app import app

TOKEN = os.environ["SALEFOX_API_TOKEN"]
BASE = "http://127.0.0.1:5077"


class RawClient(FlaskClient):
    """No automatic token: what a stranger (or another website) would send."""


def raw():
    app.test_client_class = RawClient
    return app.test_client()


class AuthTests(unittest.TestCase):
    def test_health_is_public(self):
        self.assertEqual(raw().get("/health", base_url=BASE).status_code, 200)

    def test_api_without_token_is_refused(self):
        c = raw()
        for method, path in [("get", "/api/orders"), ("get", "/api/price-watch"), ("post", "/api/automation/flipkart/start"),
                             ("post", "/api/automation/amazon/approve-final"), ("post", "/api/orders/cancel"),
                             ("post", "/api/automation/flipkart/import-cards"), ("get", "/api/automation/flipkart/status")]:
            r = getattr(c, method)(path, base_url=BASE, json={})
            self.assertEqual(r.status_code, 401, path)

    def test_wrong_token_is_refused(self):
        r = raw().get("/api/orders", base_url=BASE, headers={"X-SaleFox-Token": "nope"})
        self.assertEqual(r.status_code, 401)

    def test_right_token_is_accepted(self):
        r = raw().get("/api/orders", base_url=BASE, headers={"X-SaleFox-Token": TOKEN})
        self.assertEqual(r.status_code, 200)

    def test_dashboard_cookie_is_httponly_strict_and_works(self):
        c = raw()
        page = c.get("/", base_url=BASE)
        cookie = page.headers.get("Set-Cookie", "")
        if page.mimetype == "text/html":  # built frontend present
            self.assertIn("HttpOnly", cookie)
            self.assertIn("SameSite=Strict", cookie)
            self.assertNotIn(TOKEN, cookie)  # the token itself never leaves the server
            self.assertEqual(c.get("/api/orders", base_url=BASE).status_code, 200)
        c2 = raw()
        c2.set_cookie(security.COOKIE, security.session_value(), domain="127.0.0.1")
        self.assertEqual(c2.get("/api/orders", base_url=BASE).status_code, 200)

    def test_login_mode_requires_token(self):
        os.environ["SALEFOX_REQUIRE_LOGIN"] = "1"
        try:
            c = raw()
            page = c.get("/", base_url=BASE)
            self.assertNotIn(security.COOKIE, page.headers.get("Set-Cookie", ""))
            self.assertEqual((page.status_code, page.headers.get("Location")), (302, "/login"))  # page needs login too
            self.assertEqual(c.get("/login", base_url=BASE).status_code, 200)
            self.assertEqual(c.post("/login", base_url=BASE, data={"token": "wrong"}).status_code, 401)
            ok = c.post("/login", base_url=BASE, data={"token": TOKEN})
            self.assertEqual(ok.status_code, 302)
            self.assertIn(security.COOKIE, ok.headers.get("Set-Cookie", ""))
            self.assertNotEqual(c.get("/", base_url=BASE).status_code, 302)  # signed in -> dashboard served
        finally:
            os.environ.pop("SALEFOX_REQUIRE_LOGIN", None)


class CrossSiteTests(unittest.TestCase):
    def test_foreign_origin_refused_even_with_token(self):
        r = raw().post("/api/automation/flipkart/start", base_url=BASE, json={},
                       headers={"X-SaleFox-Token": TOKEN, "Origin": "https://evil.example"})
        self.assertEqual(r.status_code, 403)

    def test_own_origin_allowed(self):
        r = raw().get("/api/orders", base_url=BASE, headers={"X-SaleFox-Token": TOKEN, "Origin": "http://127.0.0.1:5077"})
        self.assertEqual(r.status_code, 200)

    def test_cors_preflight_does_not_allow_foreign_origin(self):
        r = raw().options("/api/orders", base_url=BASE, headers={"Origin": "https://evil.example",
                                                               "Access-Control-Request-Method": "POST"})
        self.assertNotEqual(r.headers.get("Access-Control-Allow-Origin"), "https://evil.example")
        self.assertNotEqual(r.headers.get("Access-Control-Allow-Origin"), "*")

    def test_login_form_with_origin_null_is_accepted_but_nothing_else(self):
        # browsers send "Origin: null" for the sign-in form because pages use Referrer-Policy: no-referrer
        r = raw().post("/login", base_url=BASE, data={"token": TOKEN}, headers={"Origin": "null"})
        self.assertEqual(r.status_code, 302)
        r = raw().post("/login", base_url=BASE, data={"token": "wrong"}, headers={"Origin": "null"})
        self.assertEqual(r.status_code, 401)
        r = raw().post("/api/automation/flipkart/start", base_url=BASE, json={},
                       headers={"X-SaleFox-Token": TOKEN, "Origin": "null"})
        self.assertEqual(r.status_code, 403)

    def test_dns_rebinding_host_refused(self):
        r = raw().get("/", base_url="http://attacker.example:5077")
        self.assertEqual(r.status_code, 421)
        r = raw().get("/api/orders", base_url="http://attacker.example:5077", headers={"X-SaleFox-Token": TOKEN})
        self.assertEqual(r.status_code, 421)


class ApprovalTests(unittest.TestCase):
    def setUp(self):
        from unified_automation import ENGINES
        self.engine = ENGINES["flipkart"]
        with self.engine.lock:
            self.saved = self.engine.state.get("final_pending")
            self.engine.state["final_pending"] = {"label": "Place Order", "total": "₹999", "approval_id": "abc123"}
        self.engine.approval_event.clear()
        self.c = tests_support.use_authed_client(app).test_client()

    def tearDown(self):
        with self.engine.lock:
            self.engine.state["final_pending"] = self.saved
        self.engine.approval_event.clear()

    def test_approval_without_id_refused(self):
        self.assertEqual(self.c.post("/api/automation/flipkart/approve-final", json={}).status_code, 409)
        self.assertFalse(self.engine.approval_event.is_set())

    def test_stale_or_replayed_id_refused(self):
        self.assertEqual(self.c.post("/api/automation/flipkart/approve-final", json={"approval_id": "old999"}).status_code, 409)
        self.assertFalse(self.engine.approval_event.is_set())

    def test_matching_id_approves(self):
        r = self.c.post("/api/automation/flipkart/approve-final", json={"approval_id": "abc123"})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(self.engine.approval_event.is_set())

    def test_retired_direct_click_route(self):
        self.assertEqual(self.c.post("/api/automation/flipkart/click-place-order", json={}).status_code, 410)


class CardSecretTests(unittest.TestCase):
    def test_real_card_secrets_are_never_kept(self):
        from unified_automation import ENGINES
        e = ENGINES["jiomart"]
        e.import_cards([{"number": "4532015112830366", "expiry": "01/29", "cvv": "999", "password": "pw", "label": "Biz"}])
        card = e.imported_cards[0]
        self.assertEqual(card["last4"], "0366")
        for secret in ("number", "cvv", "password", "expiry"):
            self.assertNotIn(secret, card)
        self.assertNotIn("4532015112830366", str(e.state) + str(card))


class RateLimitAndErrorTests(unittest.TestCase):
    def test_sensitive_route_rate_limited(self):
        os.environ["SALEFOX_RATE_LIMIT"] = "1"
        security._hits.clear()
        try:
            c = tests_support.use_authed_client(app).test_client()
            codes = [c.post("/api/orders/cancel", json={}).status_code for _ in range(12)]
            self.assertIn(429, codes)
            self.assertEqual(codes[0] != 429, True)
        finally:
            os.environ["SALEFOX_RATE_LIMIT"] = "0"
            security._hits.clear()

    def test_internal_error_hides_details(self):
        from unittest.mock import patch
        with patch("order_log.read_orders_full", side_effect=RuntimeError("secret detail /Users/x/creds.txt")):
            r = tests_support.use_authed_client(app).test_client().get("/api/orders")
        self.assertEqual(r.status_code, 500)
        self.assertNotIn("secret detail", r.get_data(as_text=True))
        self.assertIn("request_id", r.get_json())

    def test_token_file_permissions(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            old = security.TOKEN_FILE
            security.TOKEN_FILE = Path(d) / "api_token"
            try:
                security.rotate_token()
                self.assertEqual(oct(security.TOKEN_FILE.stat().st_mode & 0o777), "0o600")
            finally:
                security.TOKEN_FILE = old
                security._token_cache.clear()


if __name__ == "__main__":
    unittest.main()
