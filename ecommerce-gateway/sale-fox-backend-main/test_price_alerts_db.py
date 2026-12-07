"""Price alerts on SQLite (Phase 7): thresholds, duplicate prevention, history, notification history.
Uses a fake scraper (no store contacted); prices below are simulated observations in a test database."""
import os
import shutil
import unittest
from pathlib import Path

import tests_support  # noqa: F401

HERE = Path(__file__).resolve().parent
TEST_DIR = HERE / "data" / "_test_price_alerts_db"
os.environ["PRICE_WATCH_DIR"] = str(TEST_DIR)
import price_watch  # noqa: E402

URL = "https://www.flipkart.com/vivo-t4-lite/p/itm1?pid=MOBH1"


def scraper(price):
    def run(store, payload, progress):
        return [{"url": URL, "price_num": price, "in_stock": True, "_source_url": "https://www.flipkart.com/search?q=x"}]
    return run


class AlertDbTests(unittest.TestCase):
    def setUp(self):
        os.environ["PRICE_WATCH_DIR"] = str(TEST_DIR)
        shutil.rmtree(TEST_DIR, ignore_errors=True)

    def tearDown(self):
        shutil.rmtree(TEST_DIR, ignore_errors=True)

    def test_history_is_stored_with_every_check(self):
        price_watch.add_watch("flipkart", URL, "Vivo T4 Lite 5G", 19999)
        for p in (19999, 19499, 19499):
            price_watch.check_all(scraper(p))
        w = price_watch.list_watches()[0]
        self.assertEqual([h["price"] for h in w["history"]], [19999, 19999, 19499, 19499])
        self.assertTrue(all(h["time"] for h in w["history"]))

    def test_min_drop_amount_threshold_accumulates(self):
        price_watch.add_watch("flipkart", URL, "Vivo T4 Lite 5G", 20000, min_drop_amount=1000)
        price_watch.check_all(scraper(19600))   # -400 from first price: below threshold
        self.assertEqual(price_watch.list_alerts(), [])
        price_watch.check_all(scraper(18900))   # -1100 from first price: alert
        alerts = price_watch.list_alerts()
        self.assertEqual((len(alerts), alerts[0]["new_price"], alerts[0]["old_price"]), (1, 18900, 19600))
        price_watch.check_all(scraper(18500))   # -400 from the last alerted price: no alert
        self.assertEqual(len(price_watch.list_alerts()), 1)

    def test_percent_threshold_and_target_override(self):
        price_watch.add_watch("flipkart", URL, "Vivo T4 Lite 5G", 20000, min_drop_percent=10, target_price=19700)
        price_watch.check_all(scraper(19800))   # -1%, above target: no alert
        self.assertEqual(price_watch.list_alerts(), [])
        price_watch.check_all(scraper(19650))   # target reached: alert despite small %
        self.assertTrue(price_watch.list_alerts()[0]["target_reached"])

    def test_no_duplicate_notification_for_same_drop_same_day(self):
        w = price_watch.add_watch("flipkart", URL, "Vivo T4 Lite 5G", 20000)
        price_watch.check_all(scraper(19000))
        # price bounces back and drops to the same value again the same day: one notification only
        price_watch.check_all(scraper(20000))
        price_watch.check_all(scraper(19000))
        self.assertEqual(len(price_watch.list_alerts()), 1)
        self.assertEqual(price_watch.list_watches()[0]["id"], w["id"])

    def test_notification_history_read_flags_and_source(self):
        price_watch.add_watch("flipkart", URL, "Vivo T4 Lite 5G", 20000)
        price_watch.check_all(scraper(19000))
        a = price_watch.list_alerts()[0]
        self.assertFalse(a["read"])
        self.assertIn("flipkart.com", a["source"])
        self.assertEqual(price_watch.mark_alerts_read(), 1)
        self.assertTrue(price_watch.list_alerts()[0]["read"])

    def test_update_conditions_via_api(self):
        from app import app
        c = tests_support.use_authed_client(app).test_client()
        w = price_watch.add_watch("flipkart", URL, "Vivo T4 Lite 5G", 20000)
        r = c.patch(f"/api/price-watch/{w['id']}", json={"min_drop_amount": 500, "target_price": ""})
        self.assertEqual((r.status_code, r.get_json()["min_drop_amount"], r.get_json()["target_price"]), (200, 500, None))
        self.assertEqual(c.patch(f"/api/price-watch/{w['id']}", json={"min_drop_percent": -1}).status_code, 400)
        self.assertEqual(c.patch("/api/price-watch/nope", json={}).status_code, 404)

    def test_isolated_from_main_database(self):
        import db
        price_watch.add_watch("flipkart", URL, "Vivo T4 Lite 5G", 20000)
        self.assertTrue((TEST_DIR / "price_watch.sqlite3").exists())
        self.assertNotEqual(str(db.db_path()), str(TEST_DIR / "price_watch.sqlite3"))


if __name__ == "__main__":
    unittest.main()
