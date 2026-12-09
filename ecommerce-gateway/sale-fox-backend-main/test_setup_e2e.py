"""Account Setup page end to end in headless Chrome (9 Dec 2026): a new install with no accounts.

The real built dashboard and API on a temporary set of files; the store window is simulated (no store is opened).
Run: SALEFOX_E2E=1 FRONTEND_DIR=../sale-fox-frontend-main python -m unittest test_setup_e2e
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
PORT = 5098
BASE = f"http://127.0.0.1:{PORT}"
TMP = Path(tempfile.mkdtemp(prefix="salefox_setup_e2e_"))
SHOTS = os.environ.get("SALEFOX_E2E_SHOTS", "")


@unittest.skipUnless(E2E, "dashboard E2E (set SALEFOX_E2E=1)")
class SetupPageE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (TMP / "accounts.json").write_text("{}", encoding="utf-8")
        (TMP / "dummy.json").write_text(json.dumps([{"label": "Dummy", "number": "4111111111111111", "expiry": "12/30",
                                                     "cvv": "123", "test": True}]), encoding="utf-8")
        cls.env = patch.dict(os.environ, {
            "SALEFOX_DB": str(TMP / "e2e.sqlite3"), "PRICE_WATCH_DIR": str(TMP / "watch"), "PORT": str(PORT),
            "SALEFOX_API_TOKEN": "e2e-token", "SALEFOX_RATE_LIMIT": "0",
            "AUTOMATION_ACCOUNTS_FILE": str(TMP / "accounts.json"), "AUTOMATION_CARDS_FILE": str(TMP / "dummy.json"),
            "SALEFOX_MAIL_ENV": str(TMP / "mail.env")})
        cls.env.start()
        import account_setup
        import app as appmod
        from werkzeug.serving import make_server

        def fake_open(store, account, url=""):  # the person signs in a moment later
            account_setup._set_signin(store, int(account), watching=True, signed_in=False)

            def later():
                time.sleep(2)
                account_setup._set_signin(store, int(account), watching=False, signed_in=True, checked_at="now")
            threading.Thread(target=later, daemon=True).start()
            return {"status": "opened", "store": store, "account": int(account), "url": url}

        cls.patches = [patch.object(account_setup, "CARDS_LOCAL", TMP / "cards.local.json"),
                       patch.object(account_setup, "SIGNIN_FILE", TMP / "signin.json"),
                       patch.object(account_setup, "open_signin", fake_open)]
        for p in cls.patches:
            p.start()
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
        for p in cls.patches:
            p.stop()
        cls.env.stop()

    def js(self, script, *args):
        return self.d.execute_script(script, *args)

    def wait(self, cond, timeout=20):
        end = time.time() + timeout
        while time.time() < end:
            if self.js(cond):
                return True
            time.sleep(0.3)
        msgs = self.js("return [...document.querySelectorAll('.setup-msg')].map(m => m.innerText).join(' / ') + ' || inputs: ' +"
                       " [...document.querySelectorAll('.profile-row input')].map(i => i.getAttribute('aria-label') + '=' + i.value + (i.classList.contains('bad') ? '(bad)' : '')).join(', ') +"
                       " ' || save disabled: ' + ([...document.querySelectorAll('button')].find(b => b.innerText.startsWith('Save ')) || {}).disabled")
        self.fail(f"timed out waiting for: {cond[:90]} | page says: {msgs}")

    def click_text(self, text, selector="button"):
        self.js("[...document.querySelectorAll(arguments[1])].find(b => b.innerText.trim().startsWith(arguments[0])).click()", text, selector)

    def click_step(self, label):
        self.js("[...document.querySelectorAll('.setup-step')].find(b => b.innerText.trim().endsWith(arguments[0])).click()", label)

    def type_into(self, label, value):
        from selenium.webdriver.common.by import By
        box = self.d.find_element(By.CSS_SELECTOR, f"[aria-label='{label}']")
        box.clear()
        box.send_keys(value)

    def shot(self, name):
        if SHOTS:
            Path(SHOTS).mkdir(parents=True, exist_ok=True)
            self.d.save_screenshot(str(Path(SHOTS) / name))

    def test_new_install_full_setup(self):
        from accounts import gst_check_char
        gstin = "07ABCDE1234F1Z"
        gstin += gst_check_char(gstin)
        # 1. a new install opens Account Setup by itself
        self.d.get(BASE)
        self.wait("return !!document.querySelector('[data-testid=setup-page]')")
        self.assertIn("0% complete", self.js("return document.querySelector('.setup-progress').innerText"))
        self.assertEqual(self.js("return document.querySelectorAll('.store-tab').length"), 5)
        self.shot("setup_01_start.png")
        # 2. Flipkart: add an account, a mistyped GSTIN is caught while typing, then save
        self.click_text("Flipkart", ".store-tab")
        self.wait("return document.body.innerText.includes('No Flipkart accounts yet')")
        self.click_text("+ Add account")
        self.type_into("Login ID", "9876543210")
        self.type_into("GSTIN", gstin[:-1] + ("A" if gstin[-1] != "A" else "B"))
        self.assertTrue(self.js("return document.querySelector(\"[aria-label='GSTIN']\").classList.contains('bad')"))
        self.assertTrue(self.js("return [...document.querySelectorAll('button')].find(b => b.innerText.startsWith('Save Flipkart')).disabled"))
        self.type_into("GSTIN", gstin)
        self.type_into("Business name", "Client Co")
        self.click_text("Save Flipkart")
        self.wait("return document.body.innerText.includes('Saved 1 profile(s) for Flipkart')")
        saved = json.loads((TMP / "accounts.json").read_text())
        self.assertEqual((saved["flipkart"][0]["email"], saved["flipkart"][0]["gst_number"]), ("9876543210", gstin))
        # 3. sign in: the badge goes from waiting to signed in by itself
        self.wait("return [...document.querySelectorAll('button')].some(b => b.innerText === 'Sign in')")
        self.click_text("Sign in")
        self.wait("return document.body.innerText.includes('Waiting for you to sign in')", 10)
        self.wait("return [...document.querySelectorAll('.badge.ok')].some(b => b.innerText === 'Signed in')", 15)
        self.assertIn("1/1 signed in", self.js("return document.querySelector('.store-tab.active').innerText"))
        self.shot("setup_02_signed_in.png")
        # 4. a card: last 4 only, saved on Flipkart profile 1
        self.click_step("Cards")
        self.click_text("+ Add card")
        self.js("const i = document.querySelectorAll('.card-item input')[1]; const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;"
                " set.call(i, '4321'); i.dispatchEvent(new Event('input', {bubbles: true}));")
        self.js("[...document.querySelectorAll('.saved-matrix label')].find(l => l.innerText.includes('profile 1')).querySelector('input').click()")
        self.click_text("Save cards")
        self.wait("return document.body.innerText.includes('Saved 1 card(s)')")
        cards = json.loads((TMP / "cards.local.json").read_text())
        self.assertEqual([c["saved_on"] for c in cards if c.get("last4") == "4321"], [{"flipkart": [1]}])
        self.assertFalse(any("number" in c for c in cards if not c.get("test")))
        # 5. payment default
        self.click_step("Payment defaults")
        self.js("const s = document.querySelector('.setup-field select'); const set = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set;"
                " set.call(s, 'ICICI Bank'); s.dispatchEvent(new Event('change', {bubbles: true}));")
        self.click_text("Save payment defaults")
        self.wait("return document.body.innerText.includes('New orders start with these choices')")
        # 6. review: accounts signed in, card and bank ticked; progress moved
        self.click_step("Review")
        self.wait("return document.querySelectorAll('.review-list li').length === 5")
        ticks = self.js("return [...document.querySelectorAll('.review-list li')].map(l => l.querySelector('.tick').classList.contains('ok'))")
        self.assertEqual(ticks, [False, True, True, True, False])  # 1 of 5 stores; email not set
        self.assertIn("75% complete", self.js("return document.querySelector('.setup-progress').innerText"))
        self.shot("setup_03_review.png")
        # 7. second visit: not sent to Setup again
        self.d.get(BASE)
        time.sleep(2)
        self.assertFalse(self.js("return !!document.querySelector('[data-testid=setup-page]')"))


if __name__ == "__main__":
    unittest.main()
