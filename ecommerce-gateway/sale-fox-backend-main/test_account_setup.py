"""Phase 0 account setup (account_setup.py + /api/setup/*), 9 Dec 2026. Files are temporary; no store is opened."""
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "automation"))

import account_setup as a  # noqa: E402
from accounts import gst_check_char  # noqa: E402

GSTIN = "07ABCDE1234F1Z"
GSTIN += gst_check_char(GSTIN)


class TempFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "accounts.json").write_text(json.dumps({"_comment": "x", "croma": [{"account": 1, "email": "9876543210"}]}))
        (self.tmp / "dummy.json").write_text(json.dumps([{"label": "Dummy", "number": "4111111111111111", "expiry": "12/30",
                                                          "cvv": "123", "test": True}]))
        self.env = patch.dict(os.environ, {"AUTOMATION_ACCOUNTS_FILE": str(self.tmp / "accounts.json"),
                                           "AUTOMATION_CARDS_FILE": str(self.tmp / "dummy.json"),
                                           "SALEFOX_MAIL_ENV": str(self.tmp / "mail.env"),
                                           "AUTOMATION_NOTIFICATION_EMAIL": "", "SMTP_HOST": "", "SMTP_USER": "", "SMTP_PASS": ""})
        self.env.start()
        self.p = [patch.object(a, "CARDS_LOCAL", self.tmp / "cards.local.json"), patch.object(a, "TEST_CARDS", self.tmp / "dummy.json"),
                  patch.object(a, "SIGNIN_FILE", self.tmp / "signin.json")]
        for p in self.p:
            p.start()

    def tearDown(self):
        for p in self.p:
            p.stop()
        self.env.stop()

    def accounts(self):
        return json.loads((self.tmp / "accounts.json").read_text())


class ValidationTests(unittest.TestCase):
    def test_profiles(self):
        rows, errors, warnings = a.validate_profiles("amazon", [
            {"account": 2, "login": "a@example.com", "gstin": GSTIN, "business_name": "Co", "amazon_business": True},
            {"account": 1, "login": "98765 43210"}])
        self.assertEqual(errors, [])
        self.assertEqual([r["account"] for r in rows], [1, 2])
        self.assertTrue(rows[1]["amazon_business"])
        for bad in ([{"account": 1, "login": "nope"}], [{"account": 11}], [{"account": 1}, {"account": 1}],
                    [{"account": 1, "gstin": GSTIN[:-1] + ("A" if GSTIN[-1] != "A" else "B")}]):
            self.assertTrue(a.validate_profiles("flipkart", bad)[1], bad)
        _, _, warnings = a.validate_profiles("amazon", [{"account": 1, "gstin": GSTIN}])
        self.assertTrue(any("Amazon Business" in w for w in warnings) and any("business name" in w for w in warnings))
        self.assertTrue(a.validate_profiles("myntra", [])[1])

    def test_cards_never_keep_secrets(self):
        for bad in ({"last4": "1234", "number": "4111111111111111"}, {"last4": "1234", "cvv": "123"}, {"last4": "12"},
                    {"last4": "1234", "pin": "0000"}):
            self.assertTrue(a.validate_cards([bad])[1], bad)
        self.assertTrue(a.validate_cards([{"last4": "1234"}, {"last4": "1234"}])[1])
        clean, errors = a.validate_cards([{"label": "HDFC", "last4": "12 34", "saved_on": {"Amazon": [1, 12], "flipkart": []}}])
        self.assertEqual(errors, [])
        self.assertEqual(clean[0]["saved_on"], {"amazon": [1]})

    def test_signed_in_rules_from_the_live_pages(self):
        # 9 Dec 2026 live: signed in
        self.assertTrue(a.page_signed_in("amazon", "https://www.amazon.in/gp/css/order-history", "Your Orders", False))
        self.assertTrue(a.page_signed_in("flipkart", "https://www.flipkart.com/account/orders", "My Account\nORDER STATUS", False))
        self.assertTrue(a.page_signed_in("croma", "https://www.croma.com/my-account/orders", "My AccountMy Orders\nNo order", False))
        self.assertTrue(a.page_signed_in("reliance", "https://www.reliancedigital.in/c/order/tracking", "User\nMy Account", False, False))
        # signed out
        self.assertFalse(a.page_signed_in("amazon", "https://www.amazon.in/ap/signin?x", "Sign in", True))
        self.assertFalse(a.page_signed_in("flipkart", "https://www.flipkart.com/login?ret=%2Faccount%2Forders", "your orders", False))
        self.assertFalse(a.page_signed_in("jiomart", "https://www.jiomart.com/auth/login?redirectUrl=/profile/orders", "", True))
        self.assertFalse(a.page_signed_in("croma", "https://www.croma.com/my-account/orders", "My Account", True))
        self.assertFalse(a.page_signed_in("reliance", "https://www.reliancedigital.in/c/order/tracking", "Login\nMy Account", False, True))


class SaveTests(TempFiles):
    def test_profiles_keep_other_stores_and_registry(self):
        res = a.save_profiles("flipkart", [{"account": 1, "login": "9876543210", "gstin": GSTIN, "business_name": "Client Co"}])
        self.assertEqual(res["saved"], 1)
        acc = self.accounts()
        self.assertEqual(acc["croma"][0]["email"], "9876543210")
        self.assertEqual(acc["flipkart"][0]["gst_business_name"], "Client Co")
        self.assertEqual(acc["_gst_registry"][GSTIN], "Client Co")
        self.assertTrue(list(self.tmp.glob("accounts.json.bak-*")))
        with self.assertRaises(a.SetupError):
            a.save_profiles("flipkart", [{"account": 1, "login": "bad login"}])

    def test_cards_written_last4_only_and_live(self):
        a.save_cards([{"label": "HDFC", "last4": "4321", "saved_on": {"flipkart": [1, 2]}}])
        cards = json.loads((self.tmp / "cards.local.json").read_text())
        self.assertTrue(any(c.get("test") for c in cards))
        client = [c for c in cards if c.get("last4") == "4321"][0]
        self.assertNotIn("number", client)
        self.assertEqual(stat.S_IMODE((self.tmp / "cards.local.json").stat().st_mode), 0o600)
        self.assertEqual(os.environ["AUTOMATION_CARDS_FILE"], str(self.tmp / "cards.local.json"))
        self.assertEqual(a.list_cards()[0]["saved_on"], {"flipkart": [1, 2]})
        from payment_systems.base_payment import load_cards
        self.assertTrue(any(c["last4"] == "4321" and c["store_saved_only"] for c in load_cards()))

    def test_owner_full_card_is_kept(self):
        (self.tmp / "cards.local.json").write_text(json.dumps([{"label": "Owner", "number": "5555555555554321", "expiry": "11/29"}]))
        os.environ["AUTOMATION_CARDS_FILE"] = str(self.tmp / "cards.local.json")
        a.save_cards([{"label": "Renamed", "last4": "4321", "saved_on": {"amazon": [1]}}])
        cards = json.loads((self.tmp / "cards.local.json").read_text())
        self.assertEqual(len(cards), 1)
        self.assertEqual((cards[0]["number"], cards[0]["label"]), ("5555555555554321", "Renamed"))

    def test_defaults_and_email(self):
        self.assertEqual(a.save_defaults("HDFC  Bank", "")["netbanking_bank"], "HDFC Bank")
        self.assertEqual(self.accounts()["_defaults"]["netbanking_bank"], "HDFC Bank")
        with self.assertRaises(a.SetupError):
            a.save_defaults("", "bad-upi")
        with self.assertRaises(a.SetupError):
            a.save_email("ops@example.com", "smtp.gmail.com", 587, "u@gmail.com", "")  # no password yet
        a.save_email("ops@example.com", "smtp.gmail.com", "587", "u@gmail.com", "abcd efgh")
        env = (self.tmp / "mail.env").read_text()
        self.assertIn("SMTP_PASS=abcd efgh", env)
        self.assertEqual(stat.S_IMODE((self.tmp / "mail.env").stat().st_mode), 0o600)
        self.assertEqual(os.environ["SMTP_HOST"], "smtp.gmail.com")
        a.save_email("ops2@example.com", "smtp.gmail.com", "587", "u@gmail.com", "")  # empty keeps the saved password
        self.assertIn("SMTP_PASS=abcd efgh", (self.tmp / "mail.env").read_text())

    def test_overview(self):
        a.save_profiles("croma", [{"account": 1, "login": "9876543210"}, {"account": 2, "login": "9876543211"}])
        a._set_signin("croma", 1, signed_in=True, checked_at="now")
        o = a.overview()
        self.assertEqual(o["progress"]["profiles"], 2)
        self.assertEqual(o["progress"]["signed_in"], 1)
        self.assertEqual(o["stores"]["croma"]["profiles"][0]["signin"]["signed_in"], True)
        self.assertIn("OTP", o["stores"]["croma"]["guide"]["login"])


class SigninTests(TempFiles):
    def engine(self, status="idle"):
        e = MagicMock()
        e.state = {"status": status}
        e.driver = None
        e.bulk = None
        return e

    def test_check_records_the_result(self):
        engine = self.engine()
        driver = engine.launch_browser.return_value
        driver.current_url = "https://www.flipkart.com/account/orders"
        driver.execute_script.side_effect = lambda js, *x: "My Account ORDER STATUS" if "innerText" in js else False
        with patch("unified_automation.get_engine", return_value=engine), patch.object(a.time, "sleep"):
            self.assertTrue(a.check_signin("flipkart", 2)["signed_in"])
        self.assertTrue(a.signin_state("flipkart", 2)["signed_in"])
        driver.current_url = "https://www.flipkart.com/login?ret=x"
        with patch("unified_automation.get_engine", return_value=engine), patch.object(a.time, "sleep"):
            self.assertFalse(a.check_signin("flipkart", 2)["signed_in"])

    def test_busy_store_refused(self):
        with patch("unified_automation.get_engine", return_value=self.engine("running")):
            with self.assertRaises(RuntimeError):
                a.check_signin("amazon", 1)
            with self.assertRaises(RuntimeError):
                a.open_signin("amazon", 1)

    def test_open_signin_watches_until_signed_in(self):
        engine = self.engine()
        driver = engine.launch_browser.return_value
        pages = iter([("https://www.amazon.in/ap/signin", "", True, False), ("https://www.amazon.in/gp/css/order-history", "Your Orders", False, False)])
        with patch("unified_automation.get_engine", return_value=engine), patch.object(a.time, "sleep"), \
                patch.object(a, "_read_page", side_effect=lambda d: next(pages)):
            res = a.open_signin("amazon", 1)
            a._watchers.get("amazon:1") and a._watchers["amazon:1"].join(5)
        self.assertEqual(res["status"], "opened")
        self.assertTrue(engine.show_browser)
        engine.launch_browser.assert_called_once_with(1, initial_url=a.ACCOUNT_PAGES["amazon"])
        state = a.signin_state("amazon", 1)
        self.assertTrue(state["signed_in"])
        self.assertFalse(state["watching"])


class ApiTests(TempFiles):
    def client(self):
        import tests_support
        from app import app
        app.config.update(TESTING=True)
        return tests_support.use_authed_client(app).test_client()

    def test_routes(self):
        c = self.client()
        self.assertEqual(c.get("/api/setup/overview").status_code, 200)
        r = c.put("/api/setup/profiles/flipkart", json={"profiles": [{"account": 1, "login": "9876543210"}]})
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertEqual(c.put("/api/setup/profiles/flipkart", json={"profiles": [{"account": 1, "login": "x"}]}).status_code, 400)
        self.assertEqual(c.put("/api/setup/cards", json={"cards": [{"last4": "1234", "cvv": "1"}]}).status_code, 400)
        self.assertEqual(c.put("/api/setup/cards", json={"cards": [{"last4": "1234"}]}).status_code, 200)
        self.assertEqual(c.put("/api/setup/defaults", json={"netbanking_bank": "ICICI Bank"}).status_code, 200)
        self.assertEqual(c.put("/api/setup/email", json={"notify_to": "x"}).status_code, 400)
        with patch.object(a, "open_signin", return_value={"status": "opened"}) as op:
            self.assertEqual(c.post("/api/setup/signin", json={"store": "amazon", "account": 1, "page": "cards"}).status_code, 200)
            op.assert_called_once_with("amazon", 1, a.GUIDES["amazon"]["cards_url"])
        with patch.object(a, "check_signin", side_effect=RuntimeError("busy")):
            self.assertEqual(c.post("/api/setup/signin/check", json={"store": "amazon", "account": 1}).status_code, 409)
        o = c.get("/api/setup/overview").get_json()
        self.assertEqual(o["stores"]["flipkart"]["profiles"][0]["email"], "9876543210")
        self.assertEqual(o["defaults"]["netbanking_bank"], "ICICI Bank")


if __name__ == "__main__":
    unittest.main()


class TenProfilesTests(TempFiles):
    """11 Dec 2026: up to 10 profiles per store (the client brings more numbers; Flipkart had all 5 in use)."""

    def test_profiles_6_to_10_are_saved_and_listed_11_refused(self):
        rows = [{"account": n, "login": f"98765432{n:02d}"} for n in range(1, 11)]
        a.save_profiles("flipkart", rows)
        self.assertEqual([e["account"] for e in self.accounts()["flipkart"]], list(range(1, 11)))
        from accounts import profiles_for
        self.assertEqual(len([p for p in profiles_for("flipkart") if p.get("email") or p.get("login")]), 10)
        with self.assertRaises(a.SetupError):
            a.save_profiles("flipkart", rows + [{"account": 11, "login": "9876543211"}])

    def test_orders_accept_profile_10_and_refuse_11(self):
        import unified_automation as ua
        a.save_profiles("flipkart", [{"account": 10, "login": "9876543210"}])
        engine = ua.ENGINES["flipkart"]
        req = ua.validate_checkout_request(engine, "flipkart", {"product_name": "x", "payment_method": "upi", "account": 10, "quantity": 1})
        self.assertEqual(req["account"], 10)
        with self.assertRaises(ua.CheckoutRequestError):
            ua.validate_checkout_request(engine, "flipkart", {"product_name": "x", "payment_method": "upi", "account": 11, "quantity": 1})
