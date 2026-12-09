"""tools/apply_setup.py: the client's details go in one file and land where the app reads them (9 Dec 2026)."""
import importlib.util
import json
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("apply_setup", ROOT / "tools" / "apply_setup.py")
apply_setup = importlib.util.module_from_spec(spec)
sys.modules["apply_setup"] = apply_setup
spec.loader.exec_module(apply_setup)

sys.path.insert(0, str(Path(__file__).resolve().parent / "automation"))
from accounts import gst_check_char  # noqa: E402

GSTIN = "07ABCDE1234F1Z"
GSTIN += gst_check_char(GSTIN)


def setup(**over):
    data = {
        "accounts": {"amazon": [{"account": 1, "login": "a@example.com", "gstin": GSTIN, "business_name": "Client Co",
                                 "amazon_business": True}],
                     "flipkart": [{"account": 1, "login": "9876543210"}, {"account": 2, "login": "b@example.com",
                                                                          "gstin": GSTIN, "business_name": "Client Co"}],
                     "jiomart": []},
        "cards": [{"label": "HDFC", "last4": "4321", "bank": "HDFC Bank", "network": "Visa",
                   "saved_on": {"amazon": [1], "flipkart": [1, 2]}}],
        "netbanking": {"bank": "HDFC Bank"},
        "email": {"notify_to": "ops@example.com", "smtp_host": "smtp.gmail.com", "smtp_port": 587,
                  "smtp_user": "ops@example.com", "smtp_app_password": "abcd efgh ijkl mnop"},
    }
    data.update(over)
    return data


class ValidateTests(unittest.TestCase):
    def test_example_template_is_valid(self):
        example = json.loads((ROOT / "tools" / "client_setup.example.json").read_text())
        _, errors, _ = apply_setup.validate(example)
        self.assertEqual(errors, [])

    def test_good_setup(self):
        clean, errors, _ = apply_setup.validate(setup())
        self.assertEqual(errors, [])
        self.assertEqual([r["account"] for r in clean["accounts"]["flipkart"]], [1, 2])
        self.assertNotIn("jiomart", clean["accounts"])  # empty list = leave the store as it is
        self.assertEqual(clean["cards"][0]["saved_on"], {"amazon": [1], "flipkart": [1, 2]})

    def test_secrets_are_refused(self):
        for bad in ({"cards": [{"last4": "4321", "number": "4111111111111111"}]},
                    {"cards": [{"last4": "4321", "cvv": "123"}]},
                    {"accounts": {"amazon": [{"account": 1, "login": "a@example.com", "password": "x"}]}}):
            _, errors, _ = apply_setup.validate(setup(**bad))
            self.assertTrue(any("secret" in e for e in errors), bad)

    def test_bad_values(self):
        cases = {
            "GSTIN": {"accounts": {"croma": [{"account": 1, "login": "c@example.com", "gstin": "07QQQQQ0003Q1ZA"}]}},
            "login": {"accounts": {"croma": [{"account": 1, "login": "not a login"}]}},
            "twice": {"accounts": {"croma": [{"account": 1}, {"account": 1}]}},
            "last 4": {"cards": [{"last4": "12"}]},
            "UPI": {"upi": {"upi_id": "nope"}},
            "store": {"accounts": {"myntra": [{"account": 1}]}},
        }
        for name, bad in cases.items():
            _, errors, _ = apply_setup.validate(setup(**bad))
            self.assertTrue(errors, name)

    def test_warnings(self):
        _, _, warnings = apply_setup.validate(setup(accounts={"amazon": [{"account": 1, "login": "a@example.com",
                                                                          "gstin": GSTIN, "business_name": "X"}]}))
        self.assertTrue(any("Amazon Business" in w for w in warnings))

    def test_readiness_grid(self):
        clean, _, _ = apply_setup.validate(setup())
        grid = "\n".join(apply_setup.readiness(clean, {}))
        self.assertIn("ready (Business)", grid)
        self.assertIn("••4321 (p1,2)", grid)
        self.assertIn("Email alerts: ready", grid)


class ApplyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "accounts.json").write_text(json.dumps({
            "_comment": "x", "jiomart": [{"account": 1, "email": "keep@example.com", "gst_number": "", "label": "J1"}],
            "flipkart": [{"account": 9, "email": "old@example.com"}]}))
        (self.tmp / "dummy_cards.json").write_text(json.dumps([{"label": "Dummy", "number": "4111 1111 1111 1111",
                                                                 "expiry": "12/30", "cvv": "123", "test": True}]))
        self.patches = [patch.object(apply_setup, "ACCOUNTS", self.tmp / "accounts.json"),
                        patch.object(apply_setup, "CARDS", self.tmp / "cards.local.json"),
                        patch.object(apply_setup, "TEST_CARDS", self.tmp / "dummy_cards.json"),
                        patch.object(apply_setup, "MAIL", self.tmp / "mail.env")]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def test_apply_writes_everything_and_keeps_other_stores(self):
        clean, errors, _ = apply_setup.validate(setup())
        self.assertEqual(errors, [])
        apply_setup.apply(clean)
        acc = json.loads((self.tmp / "accounts.json").read_text())
        self.assertEqual(acc["jiomart"][0]["email"], "keep@example.com")  # untouched
        self.assertEqual([r["account"] for r in acc["flipkart"]], [1, 2])
        self.assertEqual(acc["_gst_registry"][GSTIN], "Client Co")
        self.assertEqual(acc["_defaults"]["netbanking_bank"], "HDFC Bank")
        self.assertTrue(list(self.tmp.glob("accounts.json.bak-*")))  # backed up first
        cards = json.loads((self.tmp / "cards.local.json").read_text())
        self.assertTrue(any(c.get("test") for c in cards))  # test cards kept for card checks
        client = [c for c in cards if c.get("last4") == "4321"][0]
        self.assertNotIn("number", client)
        self.assertEqual(stat.S_IMODE((self.tmp / "cards.local.json").stat().st_mode), 0o600)
        mail = (self.tmp / "mail.env").read_text()
        self.assertIn("SMTP_HOST=smtp.gmail.com", mail)
        self.assertEqual(stat.S_IMODE((self.tmp / "mail.env").stat().st_mode), 0o600)

    def test_written_files_load_in_the_app(self):
        import os
        clean, _, _ = apply_setup.validate(setup())
        apply_setup.apply(clean)
        from payment_systems import base_payment
        import accounts
        with patch.dict(os.environ, {"AUTOMATION_CARDS_FILE": str(self.tmp / "cards.local.json"),
                                     "AUTOMATION_ACCOUNTS_FILE": str(self.tmp / "accounts.json")}):
            cards = base_payment.load_cards()
            self.assertTrue(any(c["last4"] == "4321" and c["store_saved_only"] for c in cards))
            self.assertEqual(accounts.account_for("flipkart", 2)["gst_business_name"], "Client Co")

    def test_owner_full_card_keeps_priority(self):
        (self.tmp / "cards.local.json").write_text(json.dumps([{"label": "Owner typed", "number": "5555 5555 5555 4321",
                                                                 "expiry": "11/29"}]))
        clean, _, _ = apply_setup.validate(setup())
        apply_setup.apply(clean)
        cards = json.loads((self.tmp / "cards.local.json").read_text())
        self.assertEqual([c["label"] for c in cards if str(c.get("number", "")).endswith("4321") or c.get("last4") == "4321"],
                         ["Owner typed"])

    def test_cli_check_writes_nothing(self):
        f = self.tmp / "client_setup.json"
        f.write_text(json.dumps(setup()))
        before = (self.tmp / "accounts.json").read_text()
        self.assertEqual(apply_setup.main(["--file", str(f), "--check"]), 0)
        self.assertEqual((self.tmp / "accounts.json").read_text(), before)
        f.write_text(json.dumps(setup(cards=[{"last4": "4321", "cvv": "999"}])))
        self.assertEqual(apply_setup.main(["--file", str(f)]), 1)
        self.assertEqual((self.tmp / "accounts.json").read_text(), before)



class SetupApiTests(ApplyTests):
    """GET /api/setup/status and POST /api/notifications/test on the files apply_setup writes."""

    def client(self):
        import os
        import tests_support
        from app import app
        app.config.update(TESTING=True)
        env = {"AUTOMATION_CARDS_FILE": str(self.tmp / "cards.local.json"),
               "AUTOMATION_ACCOUNTS_FILE": str(self.tmp / "accounts.json")}
        return tests_support.use_authed_client(app).test_client(), env

    def test_status_shows_counts_and_last4_only(self):
        import os
        clean, _, _ = apply_setup.validate(setup())
        apply_setup.apply(clean)
        client, env = self.client()
        with patch.dict(os.environ, {**env, "AUTOMATION_NOTIFICATION_EMAIL": "ops@example.com", "SMTP_HOST": "h",
                                     "SMTP_USER": "u", "SMTP_PASS": "p"}):
            r = client.get("/api/setup/status")
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assertEqual(data["stores"]["flipkart"]["profiles"], 2)
        self.assertEqual(data["stores"]["flipkart"]["gst_profiles"], [2])
        self.assertEqual(data["stores"]["flipkart"]["cards"][0]["profiles"], [1, 2])
        self.assertEqual(data["stores"]["croma"]["cards"], [])
        self.assertEqual(data["defaults"]["netbanking_bank"], "HDFC Bank")
        self.assertTrue(data["email"]["configured"])
        self.assertEqual(data["email"]["to"], "op***@example.com")
        text = r.get_data(as_text=True)
        for secret in ("9876543210", "b@example.com", "4111"):
            self.assertNotIn(secret, text)

    def test_test_email(self):
        import os
        client, env = self.client()
        with patch.dict(os.environ, {"AUTOMATION_NOTIFICATION_EMAIL": "", "SMTP_HOST": "", "SMTP_USER": "", "SMTP_PASS": ""}):
            r = client.post("/api/notifications/test")
        self.assertEqual(r.status_code, 409)
        self.assertIn("not configured", r.get_json()["message"])
        with patch.dict(os.environ, {"AUTOMATION_NOTIFICATION_EMAIL": "ops@example.com", "SMTP_HOST": "smtp.example.com",
                                     "SMTP_USER": "u", "SMTP_PASS": "p"}), \
                patch("unified_automation.smtplib.SMTP") as smtp:
            r = client.post("/api/notifications/test")
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertTrue(r.get_json()["sent"])
        smtp.return_value.__enter__.return_value.send_message.assert_called_once()


if __name__ == "__main__":
    unittest.main()
