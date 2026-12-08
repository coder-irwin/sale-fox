"""Store health monitor tests with fake stores (no network)."""

import tests_support  # noqa: F401  (API token for the Flask test client)
import os
import shutil
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
TEST_DIR = HERE / "data" / "_test_store_health"

import store_health as sh  # noqa: E402

GOOD = [{"title": "vivo T4 Lite 5G", "price_num": 16999.0, "url": "https://www.x.com/p/1"}]


def fake_search(results_by_store):
    def search(store, _query):
        value = results_by_store.get(store, GOOD)
        if isinstance(value, Exception):
            raise value
        return value
    return search


def fake_details(fields_by_store):
    def details(store, _url):
        return {"fields": fields_by_store.get(store, {}), "error": None}
    return details


FULL = {"amazon": {"delivery": {"standard": "Tue"}, "bank_offers": [1], "seller": "S"},
        "flipkart": {"delivery": {"standard": "Wed"}, "bank_offers": [1], "seller": "S"},
        "jiomart": {"max_quantity": 5, "colour": "Blue"}}


class StoreHealthTests(unittest.TestCase):
    def setUp(self):
        os.environ["STORE_HEALTH_DIR"] = str(TEST_DIR)
        shutil.rmtree(TEST_DIR, ignore_errors=True)

    def tearDown(self):
        shutil.rmtree(TEST_DIR, ignore_errors=True)

    def test_all_good(self):
        out = sh.run_checks(fake_search({}), fake_details(FULL))
        self.assertEqual({s: r["status"] for s, r in out["stores"].items()},
                         {s: "ok" for s in sh.STORES})

    def test_layout_change_zero_results_is_failing(self):
        out = sh.run_checks(fake_search({"flipkart": []}), fake_details(FULL))
        self.assertEqual(out["stores"]["flipkart"]["status"], "failing")
        self.assertIn("0 products", out["stores"]["flipkart"]["reasons"][0])

    def test_blocked_store_is_failing(self):
        out = sh.run_checks(fake_search({"reliance": RuntimeError("HTTP 403")}), fake_details(FULL))
        self.assertEqual(out["stores"]["reliance"]["status"], "failing")

    def test_missing_prices_or_detail_fields_is_degraded(self):
        bad = [{"title": "x", "price_num": 0, "url": "https://x"}] + GOOD
        out = sh.run_checks(fake_search({"amazon": bad}),
                            fake_details({**FULL, "flipkart": {"delivery": None, "bank_offers": None, "seller": "S"}}))
        self.assertEqual(out["stores"]["amazon"]["status"], "degraded")
        self.assertEqual(out["stores"]["flipkart"]["status"], "degraded")
        # Flipkart delivery is no longer expected (needs a chosen location); missing bank offers still degrade
        self.assertEqual(out["stores"]["flipkart"]["detail_fields_missing"], ["bank_offers"])

    def test_alert_only_when_status_gets_worse(self):
        sh.run_checks(fake_search({}), fake_details(FULL))
        with patch.dict(os.environ, {"AUTOMATION_NOTIFICATION_EMAIL": ""}):
            out = sh.run_checks(fake_search({"croma": []}), fake_details(FULL))
        self.assertEqual([(a["store"], a["from"], a["to"]) for a in out["alerts"]], [("croma", "ok", "failing")])
        self.assertEqual(out["alerts"][0]["notified"], "email not configured")
        again = sh.run_checks(fake_search({"croma": []}), fake_details(FULL))
        self.assertEqual(again["alerts"], [])  # still failing: no repeat alert
        self.assertEqual(len(sh.latest()["alerts"]), 1)

    def test_api(self):
        from app import app
        app.config.update(TESTING=True)
        client = tests_support.use_authed_client(app).test_client()
        sh.run_checks(fake_search({}), fake_details(FULL))
        body = client.get("/api/store-health").get_json()
        self.assertEqual(body["stores"]["amazon"]["status"], "ok")
        with patch("app.threading.Thread") as thread:
            self.assertEqual(client.post("/api/store-health/check").status_code, 202)
            thread.return_value.start.assert_called_once()

    def test_scheduler_off_with_zero(self):
        self.assertIsNone(sh.start_scheduler(0))


if __name__ == "__main__":
    unittest.main()
