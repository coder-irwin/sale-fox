"""Admin dashboard + client user in headless Chrome (11 Dec 2026). Temporary database / accounts; test users only.
Run: SALEFOX_E2E=1 FRONTEND_DIR=../sale-fox-frontend-main python -m unittest test_admin_e2e
"""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "automation"))

E2E = os.environ.get("SALEFOX_E2E") == "1"
PORT = 5096
BASE = f"http://127.0.0.1:{PORT}"
TMP = Path(tempfile.mkdtemp(prefix="salefox_admin_e2e_"))


@unittest.skipUnless(E2E, "dashboard E2E (set SALEFOX_E2E=1)")
class AdminE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (TMP / "accounts.json").write_text(json.dumps({
            "flipkart": [{"account": 1, "email": "9876543210", "label": "Admin FK"},
                         {"account": 2, "email": "9876543211", "label": "Client FK", "owner": "clientone"}]}))
        cls.env = patch.dict(os.environ, {
            "SALEFOX_DB": str(TMP / "e2e.sqlite3"), "PORT": str(PORT), "SALEFOX_API_TOKEN": "admin-e2e-token",
            "SALEFOX_RATE_LIMIT": "0", "SALEFOX_REQUIRE_LOGIN": "1", "AUTOMATION_ACCOUNTS_FILE": str(TMP / "accounts.json"),
            "SALEFOX_MAIL_ENV": str(TMP / "mail.env")})
        cls.env.start()
        import db
        with db.connection() as conn:
            db.migrate(conn)
        import users
        users.create("clientone", "client-one-pass")
        from order_log import append_order
        append_order({"store": "Flipkart", "account": "1", "product_name": "Admin cable", "status": "Confirmed", "order_id": "OD11"})
        append_order({"store": "Flipkart", "account": "2", "product_name": "Client cable", "status": "Confirmed",
                      "order_id": "OD12", "owner": "clientone"})
        import app as appmod
        from werkzeug.serving import make_server
        cls.server = make_server("127.0.0.1", PORT, appmod.app, threaded=True)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        from selenium import webdriver
        o = webdriver.ChromeOptions()
        o.add_argument("--headless=new")
        o.add_argument("--window-size=1500,1200")
        cls.d = webdriver.Chrome(options=o)
        cls.d.set_page_load_timeout(30)

    @classmethod
    def tearDownClass(cls):
        cls.d.quit()
        cls.server.shutdown()
        cls.env.stop()

    def js(self, s, *a):
        return self.d.execute_script(s, *a)

    def wait(self, cond, timeout=20):
        end = time.time() + timeout
        while time.time() < end:
            if self.js(cond):
                return True
            time.sleep(0.3)
        self.fail(f"timed out: {cond[:90]}")

    def sign_in(self, **fields):
        from selenium.webdriver.common.by import By
        self.d.delete_all_cookies()
        self.d.get(BASE + "/login")
        if "token" in fields:
            self.js("document.querySelector('details').open = true")
        for name, value in fields.items():
            self.d.find_element(By.NAME, name).send_keys(value)
        self.d.find_element(By.TAG_NAME, "button").click()
        self.wait("return document.querySelectorAll('.sidebar').length > 0")
        self.js("localStorage.setItem('salefox_setup_prompted','1')")

    def nav(self, label):
        self.js("[...document.querySelectorAll('a,button,li,div,span')].find(x => x.childElementCount===0 && x.textContent.trim()===arguments[0]).click()", label)

    def test_1_admin_dashboard_and_create_user(self):
        self.sign_in(token="admin-e2e-token")
        self.wait("return document.body.innerText.includes('Signed in as admin')")
        self.nav("Admin dashboard")
        self.wait("return !!document.querySelector('[data-testid=admin-page]')")
        self.wait("return document.body.innerText.includes('Orders per user')")
        self.js("[...document.querySelectorAll('.setup-step')].find(b => b.innerText === 'Users').click()")
        from selenium.webdriver.common.by import By
        inputs = self.d.find_elements(By.CSS_SELECTOR, ".setup-field input")
        inputs[0].send_keys("clienttwo")
        inputs[1].send_keys("client-two-pass")
        self.js("[...document.querySelectorAll('button')].find(b => b.innerText === 'Create client user').click()")
        self.wait("return document.body.innerText.includes('User clienttwo created.')")
        self.js("[...document.querySelectorAll('.setup-step')].find(b => b.innerText === 'Orders').click()")
        self.wait("return document.body.innerText.includes('Client cable') && document.body.innerText.includes('Admin cable')")
        self.assertTrue(self.js("return [...document.querySelectorAll('button')].some(b => b.innerText === 'Cancel order')"))

    def test_2_client_sees_only_own_things(self):
        self.sign_in(username="clientone", password="client-one-pass")
        self.wait("return document.body.innerText.includes('Signed in as clientone')")
        self.assertFalse(self.js("return document.body.innerText.includes('Admin dashboard')"))
        self.nav("Account Setup")
        self.wait("return !!document.querySelector('[data-testid=setup-page]')")
        self.wait("return document.querySelectorAll('.store-tab').length === 5")
        self.js("[...document.querySelectorAll('.store-tab')].find(b => b.innerText.includes('Flipkart')).click()")
        self.wait("return document.querySelectorAll(\"[aria-label='Login ID']\").length === 1")
        self.assertEqual(self.js("return document.querySelector(\"[aria-label='Login ID']\").value"), "9876543211")
        steps = self.js("return [...document.querySelectorAll('.setup-step')].map(s => s.innerText.split('\\n').pop())")
        self.assertEqual(steps, ["Store accounts", "Review"])
        self.nav("Orders")
        self.wait("return document.body.innerText.includes('Client cable')")
        self.assertFalse(self.js("return document.body.innerText.includes('Admin cable')"))


if __name__ == "__main__":
    unittest.main()
