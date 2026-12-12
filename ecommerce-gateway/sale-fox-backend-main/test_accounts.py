"""Tests for per-profile login IDs and GST (accounts.json). No browser, no orders."""

import tests_support  # noqa: F401  (API token for the Flask test client)
import json
import os
os.environ.setdefault("AUTOMATION_CHECKOUT_DISABLED", "")  # tests also cover Croma's checkout code
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
TEST_ACCOUNTS = HERE / "data" / "_test_accounts.json"
TEST_LOG = HERE / "data" / "orders" / "_test_orders_accounts.csv"
os.environ["AUTOMATION_ACCOUNTS_FILE"] = str(TEST_ACCOUNTS)
os.environ["AUTOMATION_ORDERS_LOG"] = str(TEST_LOG)

from app import app  # noqa: E402
import accounts  # noqa: E402
from unified_automation import ENGINES  # noqa: E402

VALID_GST = "07AAACR5055K1Z9"  # correct check character


def write_accounts(data):
    TEST_ACCOUNTS.parent.mkdir(parents=True, exist_ok=True)
    TEST_ACCOUNTS.write_text(json.dumps(data), encoding="utf-8")


class AccountsTests(unittest.TestCase):
    def setUp(self):
        os.environ["AUTOMATION_ACCOUNTS_FILE"] = str(TEST_ACCOUNTS)  # other test modules may change these
        os.environ["AUTOMATION_ORDERS_LOG"] = str(TEST_LOG)
        app.config.update(TESTING=True)
        self.client = tests_support.use_authed_client(app).test_client()
        write_accounts({
            "_comment": "ignored",
            "flipkart": [
                {"account": 1, "email": "one@rediffmail.com"},
                {"account": 2, "email": "two@rediffmail.com", "gst_number": VALID_GST.lower(), "gst_business_name": "Test Pvt Ltd"},
            ],
            "amazon": [],
        })
        for engine in ENGINES.values():
            with engine.lock:
                engine.state["status"] = "idle"

    def tearDown(self):
        TEST_ACCOUNTS.unlink(missing_ok=True)
        TEST_LOG.unlink(missing_ok=True)

    def start(self, store, **extra):
        payload = {"product_name": "Vivo T4 Lite", "payment_method": "upi" if store == "croma" else "cod", "quantity": 1, **extra}  # Croma has no COD
        with patch("unified_automation.threading.Thread") as thread:
            response = self.client.post(f"/api/automation/{store}/start", json=payload)
        with ENGINES[store].lock:
            ENGINES[store].state["status"] = "idle"
        return response, thread

    def test_load_normalises_and_skips_comments(self):
        data = accounts.load_accounts()
        self.assertNotIn("_comment", data)
        self.assertEqual(data["flipkart"][1]["gst_number"], VALID_GST)  # upper-cased

    def test_invalid_entries_are_rejected(self):
        for bad in (
            {"flipkart": [{"account": 11, "email": "a@b.com"}]},
            {"flipkart": [{"account": 1, "email": "not-an-email"}]},
            {"flipkart": [{"account": 1, "gst_number": "12345"}]},
            {"flipkart": {"account": 1}},
        ):
            with self.subTest(bad=bad):
                write_accounts(bad)
                with self.assertRaises(ValueError):
                    accounts.load_accounts()

    def test_gstin_validation(self):
        self.assertTrue(accounts.is_valid_gst(VALID_GST))
        self.assertTrue(accounts.is_valid_gst(" 07aaacr5055k1z9 "))
        self.assertFalse(accounts.is_valid_gst("07AAACR5055K1X5"))  # 14th char must be Z
        self.assertFalse(accounts.is_valid_gst("ABCDE"))
        self.assertFalse(accounts.is_valid_gst("07AAACR5055K1Z5"))  # right format, wrong check character
        for real_format in ["27AAPFU0939F1ZV", "29QQQQQ0004Q1ZR", "33QQQQQ0005Q1Z1"]:
            self.assertTrue(accounts.is_valid_gst(real_format), real_format)

    def test_config_lists_five_profiles_with_ids(self):
        profiles = self.client.get("/api/automation/flipkart/config").get_json()["accounts"]
        self.assertEqual([p["account"] for p in profiles], [1, 2, 3, 4, 5])
        self.assertEqual(profiles[0]["email"], "one@rediffmail.com")
        self.assertEqual(profiles[2]["email"], "")  # not configured

    def test_start_uses_profile_email_and_default_gst(self):
        response, _ = self.start("flipkart", account=2)
        self.assertEqual(response.status_code, 202)
        context = ENGINES["flipkart"].run_context
        self.assertEqual(context["login_email"], "two@rediffmail.com")
        self.assertEqual(context["gst_number"], VALID_GST)
        self.assertEqual(ENGINES["flipkart"].login_email(), "two@rediffmail.com")

    def test_typed_gst_overrides_profile_default(self):
        typed = "27AAPFU0939F1ZV"
        response, _ = self.start("flipkart", account=2, gst_number=typed, gst_business_name="Typed Pvt Ltd")
        self.assertEqual(response.status_code, 202)
        self.assertEqual(ENGINES["flipkart"].run_context["gst_number"], typed)

    def test_flipkart_gst_needs_business_name_and_jiomart_gst_is_accepted(self):
        response, thread = self.start("flipkart", account=1, gst_number="27AAPFU0939F1ZV")
        self.assertEqual(response.status_code, 400)
        self.assertIn("business name", response.get_json()["error"])
        # JioMart GST invoice is automated since 8 Dec 2026 (cart 'Add GSTIN', checked against the GST register)
        response, thread = self.start("jiomart", account=1, gst_number="27AAPFU0939F1ZV")
        self.assertEqual(response.status_code, 202)
        self.assertEqual(ENGINES["jiomart"].run_context["gst_number"], "27AAPFU0939F1ZV")

    def test_phone_number_login_id_is_accepted(self):
        write_accounts({"flipkart": [{"account": 1, "email": "9000000045"}]})
        self.assertEqual(accounts.account_for("flipkart", 1)["email"], "9000000045")

    def test_invalid_typed_gst_is_refused_before_any_browser_starts(self):
        response, thread = self.start("croma", account=1, gst_number="BADGST")
        self.assertEqual(response.status_code, 400)
        self.assertIn("not a valid", response.get_json()["error"])
        thread.assert_not_called()

    def test_croma_receives_resolved_gst(self):
        response, thread = self.start("croma", account=1, gst_number=VALID_GST)
        self.assertEqual(response.status_code, 202)
        self.assertIn(VALID_GST, thread.call_args.kwargs["args"])

    def test_broken_accounts_file_gives_clear_error(self):
        TEST_ACCOUNTS.write_text("{not json", encoding="utf-8")
        response, thread = self.start("flipkart", account=1)
        self.assertEqual(response.status_code, 400)
        self.assertIn("accounts.json", response.get_json()["error"])
        thread.assert_not_called()

    def test_profile_without_email_falls_back_to_global_setting(self):
        response, _ = self.start("amazon", account=1)
        self.assertEqual(response.status_code, 202)
        self.assertEqual(ENGINES["amazon"].run_context["login_email"], "")
        with patch.dict("unified_automation.CUSTOMER", {"email": "fallback@example.com"}):
            self.assertEqual(ENGINES["amazon"].login_email(), "fallback@example.com")


if __name__ == "__main__":
    unittest.main()
