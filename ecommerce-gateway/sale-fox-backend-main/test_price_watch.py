"""Tests for price-drop alerts. Uses a fake scraper: no network, no browser."""

import tests_support  # noqa: F401  (API token for the Flask test client)
import os
import shutil
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
TEST_DIR = HERE / "data" / "_test_price_watch"
os.environ["PRICE_WATCH_DIR"] = str(TEST_DIR)

from app import app  # noqa: E402
import price_watch  # noqa: E402

FK_URL = "https://www.flipkart.com/vivo-t4-lite-5g-prism-blue-4gb-128gb/p/itm123?pid=MOBH1&lid=LST9&marketplace=FLIPKART"
AMZ_URL = "https://www.amazon.in/vivo-Lite-Charger/dp/B0GDVBNSW9/ref=sr_1_3?keywords=vivo"


def fake_scraper(listings):
    calls = []

    def scrape(store, payload, _progress):
        calls.append((store, payload["query"]))
        if isinstance(listings, Exception):
            raise listings
        return listings

    scrape.calls = calls
    return scrape


class PriceWatchTests(unittest.TestCase):
    def setUp(self):
        os.environ["PRICE_WATCH_DIR"] = str(TEST_DIR)
        shutil.rmtree(TEST_DIR, ignore_errors=True)
        app.config.update(TESTING=True)
        self.client = tests_support.use_authed_client(app).test_client()

    def tearDown(self):
        shutil.rmtree(TEST_DIR, ignore_errors=True)

    def watch(self, url=FK_URL, store="flipkart", price=18999, **kw):
        return price_watch.add_watch(store, url, "Vivo T4 Lite 5G (Prism Blue, 128 GB)", price, **kw)

    # --- identity -------------------------------------------------------
    def test_product_key_ignores_tracking_but_keeps_variant(self):
        self.assertEqual(price_watch.product_key("amazon", AMZ_URL), "amazon:B0GDVBNSW9")
        self.assertEqual(
            price_watch.product_key("flipkart", FK_URL),
            price_watch.product_key("flipkart", FK_URL.replace("lid=LST9", "lid=OTHER")),
        )
        self.assertNotEqual(  # different pid = different variant
            price_watch.product_key("flipkart", FK_URL),
            price_watch.product_key("flipkart", FK_URL.replace("pid=MOBH1", "pid=MOBH2")),
        )

    def test_query_is_short_model_name(self):
        self.assertEqual(price_watch.search_query_for("vivo T4 Lite 5G (4GB RAM, 64GB) | 6.74 inch"), "vivo T4 Lite 5G")

    # --- adding -----------------------------------------------------------
    def test_add_validates_and_dedupes(self):
        first = self.watch()
        again = self.watch(url=FK_URL.replace("lid=LST9", "lid=X"))
        self.assertEqual(first["id"], again["id"])
        self.assertEqual(len(price_watch.list_watches()), 1)
        for bad in (
            dict(store="xiaomi"), dict(url="not-a-link"), dict(price=""), dict(price="₹0"),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.watch(**bad)

    def test_search_page_links_are_refused(self):
        for url, store in (
            ("https://www.jiomart.com/search?q=vivo%20t4", "jiomart"),
            ("https://www.croma.com/searchB?q=vivo", "croma"),
            ("https://www.amazon.in/s?k=vivo", "amazon"),
            ("https://www.jiomart.com/search/vivo", "jiomart"),
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                price_watch.add_watch(store, url, "Vivo T4", 18999)
        # a real product page is fine
        self.assertTrue(price_watch.add_watch("jiomart", "https://www.jiomart.com/product/vivo-t4-lite-x", "Vivo", 1))

    def test_price_strings_with_rupee_are_parsed(self):
        self.assertEqual(self.watch(price="₹18,999")["last_price"], 18999.0)

    # --- checking ---------------------------------------------------------
    def test_drop_creates_alert_and_updates_prices(self):
        w = self.watch()
        scrape = fake_scraper([{"url": FK_URL.replace("lid=LST9", "lid=NEW"), "title": "x", "price_num": 17499}])
        self.assertEqual(price_watch.check_all(scrape), {"status": "done", "checked": 1, "alerts": 1})
        alert = price_watch.list_alerts()[0]
        self.assertEqual((alert["old_price"], alert["new_price"], alert["drop_amount"]), (18999, 17499, 1500))
        self.assertEqual(alert["drop_percent"], 7.9)
        self.assertFalse(alert["read"])
        stored = price_watch.list_watches()[0]
        self.assertEqual((stored["last_price"], stored["lowest_price"]), (17499, 17499))
        self.assertEqual(len(stored["history"]), 2)
        self.assertEqual(scrape.calls, [("flipkart", w["query"])])

    def test_same_or_higher_price_gives_no_alert(self):
        self.watch()
        price_watch.check_all(fake_scraper([{"url": FK_URL, "price_num": 18999}]))
        price_watch.check_all(fake_scraper([{"url": FK_URL, "price_num": 19999}]))
        self.assertEqual(price_watch.list_alerts(), [])
        stored = price_watch.list_watches()[0]
        self.assertEqual((stored["last_price"], stored["lowest_price"]), (19999, 18999))

    def test_drop_is_measured_from_last_check(self):
        self.watch()
        price_watch.check_all(fake_scraper([{"url": FK_URL, "price_num": 19999}]))
        price_watch.check_all(fake_scraper([{"url": FK_URL, "price_num": 19499}]))
        self.assertEqual(price_watch.list_alerts()[0]["old_price"], 19999)

    def test_other_listings_are_never_used(self):
        self.watch()
        other = FK_URL.replace("pid=MOBH1", "pid=MOBH2")  # other variant, cheaper
        price_watch.check_all(fake_scraper([{"url": other, "title": "Vivo T4 Lite 5G (Gold, 64 GB)", "price_num": 9999}]))
        stored = price_watch.list_watches()[0]
        self.assertEqual(stored["last_price"], 18999)
        self.assertIn("not found", stored["last_error"])
        self.assertEqual(price_watch.list_alerts(), [])

    def test_exact_title_is_fallback_when_link_changes(self):
        self.watch()
        price_watch.check_all(fake_scraper([{"url": "https://www.flipkart.com/new/p/itm999?pid=Z",
                                             "title": "vivo t4 lite 5g (prism blue, 128 gb)", "price_num": 18499}]))
        self.assertEqual(price_watch.list_alerts()[0]["new_price"], 18499)

    def test_blocked_store_records_error_not_price(self):
        price_watch.add_watch("reliance", "https://www.reliancedigital.in/product/vivo-t4", "Vivo T4 Lite", 18999)
        price_watch.check_all(fake_scraper(RuntimeError("Reliance Digital blocked automated access (HTTP 403)")))
        stored = price_watch.list_watches()[0]
        self.assertIn("403", stored["last_error"])
        self.assertEqual(stored["last_price"], 18999)
        self.assertEqual(len(stored["history"]), 1)

    def test_target_price_flag(self):
        self.watch(target_price=17000)
        price_watch.check_all(fake_scraper([{"url": FK_URL, "price_num": 17500}]))
        price_watch.check_all(fake_scraper([{"url": FK_URL, "price_num": 16999}]))
        flags = [a["target_reached"] for a in reversed(price_watch.list_alerts())]
        self.assertEqual(flags, [False, True])

    def test_only_one_check_runs_at_a_time(self):
        self.watch()
        with price_watch._check_lock:
            self.assertEqual(price_watch.check_all(fake_scraper([])), {"status": "busy"})

    def test_email_sent_only_when_configured(self):
        self.watch()
        with patch.dict(os.environ, {"AUTOMATION_NOTIFICATION_EMAIL": "", "SMTP_HOST": ""}):
            price_watch.check_all(fake_scraper([{"url": FK_URL, "price_num": 100}]))
        self.assertEqual(price_watch.list_alerts()[0]["notified"], "email not configured")

    # --- API ----------------------------------------------------------------
    def test_api_round_trip(self):
        created = self.client.post("/api/price-watch", json={
            "store": "amazon", "product_url": AMZ_URL, "title": "vivo T4 Lite 5G", "price": "₹16,849",
        })
        self.assertEqual(created.status_code, 201)
        watch_id = created.get_json()["id"]
        self.assertEqual(self.client.post("/api/price-watch", json={"store": "amazon"}).status_code, 400)
        listed = self.client.get("/api/price-watch").get_json()
        self.assertEqual([w["id"] for w in listed["watches"]], [watch_id])

        price_watch.check_all(fake_scraper([{"url": AMZ_URL, "price_num": 15999}]))
        alerts = self.client.get("/api/price-alerts").get_json()
        self.assertEqual(alerts["unread"], 1)
        self.assertEqual(self.client.post("/api/price-alerts/read").get_json()["marked_read"], 1)
        self.assertEqual(self.client.get("/api/price-alerts").get_json()["unread"], 0)

        with patch("app.threading.Thread") as thread:
            self.assertEqual(self.client.post("/api/price-watch/check", json={}).status_code, 202)
            thread.return_value.start.assert_called_once()

        self.assertEqual(self.client.delete(f"/api/price-watch/{watch_id}").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/price-watch/{watch_id}").status_code, 404)

    def test_scheduler_disabled_with_zero(self):
        self.assertIsNone(price_watch.start_scheduler(0))


if __name__ == "__main__":
    unittest.main()
