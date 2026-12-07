"""Official-store scrapers (vivo, OPPO, Mi, Apple) on RECORDED live responses (tests_data/official_stores, 6 Dec 2026).

These are parser tests with recorded data, not proof that the stores are reachable today. The live check
runs only with SALEFOX_LIVE_TESTS=1 (it hits the real stores).
"""
import gzip
import json
import os
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import tests_support  # noqa: F401

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "scrapers"))
import official_stores as os_  # noqa: E402

FIX = HERE / "tests_data" / "official_stores"


def fixture(name):
    with gzip.open(FIX / (name + ".gz"), "rt", encoding="utf-8") as f:
        return f.read()


class FakeResponse:
    def __init__(self, text, status=200):
        self.text, self.status_code = text, status

    def json(self):
        return json.loads(self.text)


def fake_get(self, url, **kw):
    if "shop.vivo.com" in url:
        return FakeResponse(fixture("vivo_phone.html"))
    if "oppo.com/in/smartphones" in url:
        return FakeResponse(fixture("oppo_smartphones.html"))
    if "buy.mi.com" in url:
        return FakeResponse(fixture("mi_search_redmi_note_14.json"))
    m = re.search(r"buy-iphone/(iphone-[a-z0-9-]+)", url)
    if m:
        return FakeResponse(fixture(f"apple_{m.group(1)}.html"))
    if url.rstrip("/").endswith("/in/shop/buy-iphone"):
        return FakeResponse(fixture("apple_buy_iphone.html"))
    raise AssertionError(f"unexpected URL {url}")


def fake_post(self, url, **kw):
    assert "list/price" in url
    return FakeResponse(fixture("oppo_price.json"))


@patch("requests.Session.get", fake_get)
@patch("requests.Session.post", fake_post)
class RecordedStoreTests(unittest.TestCase):
    def check_products(self, products, brand):
        self.assertTrue(products)
        for p in products:
            self.assertGreater(p["price_num"], 1000)
            self.assertEqual(p["source_type"], "live_store_data")
            self.assertTrue(p["url"].startswith("https://"))
            self.assertTrue(p["scraped_at"])
            self.assertNotIn("rating", p)  # no invented ratings
            self.assertEqual(p["brand"], brand)

    def test_vivo_sells_x500_not_t4_lite(self):
        self.check_products(os_.scrape_vivo("vivo x500"), "vivo")
        self.assertEqual(os_.scrape_vivo("vivo t4 lite"), [])  # not on vivo's own store: NO_MATCH, not a fake price

    def test_vivo_x500_pro_max_price(self):
        titles = {p["title"]: p["price_num"] for p in os_.scrape_vivo("vivo x500")}
        self.assertEqual(titles.get("vivo X500 Pro Max 12GB+256GB Eternal Black"), 164999.0)

    def test_oppo_skus_with_now_price(self):
        products = os_.scrape_oppo("oppo k14")
        self.check_products(products, "OPPO")
        icy = [p for p in products if p["title"] == "OPPO K14 5G Icy Blue 6+256 GB"]
        self.assertEqual(icy[0]["price_num"], 28999.0)  # nowPrice, not the ₹47,999 MRP
        self.assertEqual(icy[0]["mrp_num"], 47999.0)

    def test_mi_redmi_note_14(self):
        products = os_.scrape_mi("redmi note 14")
        self.check_products(products, "Xiaomi")
        self.assertIn(("Redmi Note 14 5G", 16499.0), [(p["title"], p["price_num"]) for p in products])

    def test_apple_live_prices_only(self):
        products = os_.scrape_apple("iphone 16")
        self.check_products(products, "Apple")
        self.assertTrue(all(p["price_num"] == 89900.0 for p in products if p["title"].startswith("Apple iPhone 16 (")))
        self.assertTrue(all(p["in_stock"] is None for p in products))  # stock unknown on this page: not assumed
        self.assertFalse(any("iPhone 17" in p["title"] for p in products))

    def test_apple_storage_in_titles(self):
        titles = [p["title"] for p in os_.scrape_apple("iphone 18 pro max")]
        self.assertIn("Apple iPhone 18 Pro Max (Silver, 256 GB)", titles)


class StatusModelTests(unittest.TestCase):
    def test_classification(self):
        from scraper_registry import classify_error, result_status
        self.assertEqual(classify_error(os_.StoreError("BLOCKED_BY_STORE", "x")), "BLOCKED_BY_STORE")
        self.assertEqual(classify_error(RuntimeError("Reliance Digital blocked automated access (HTTP 403 'Access Denied')")), "BLOCKED_BY_STORE")
        self.assertEqual(classify_error(RuntimeError("Read timed out")), "STORE_NOT_REACHABLE")
        self.assertEqual(classify_error(RuntimeError("HTTP 429")), "RATE_LIMITED")
        self.assertEqual(classify_error(ValueError("JSONDecodeError")), "PARSE_ERROR")
        self.assertEqual(result_status([]), "NO_MATCH")
        self.assertEqual(result_status([{"_match": "related"}]), "RELATED_ONLY")
        self.assertEqual(result_status([{"_match": "exact"}]), "SUCCESS")

    def test_http_errors_map_to_status(self):
        for code, status in ((403, "BLOCKED_BY_STORE"), (429, "RATE_LIMITED"), (503, "TEMPORARY_ERROR")):
            with self.assertRaises(os_.StoreError) as ctx:
                os_._check(FakeResponse("", code))
            self.assertEqual(ctx.exception.status, status)


@unittest.skipUnless(os.environ.get("SALEFOX_LIVE_TESTS") == "1", "live store test (set SALEFOX_LIVE_TESTS=1)")
class LiveStoreTests(unittest.TestCase):
    def test_live_each_store_returns_priced_products(self):
        for fn, q in ((os_.scrape_vivo, "vivo x500"), (os_.scrape_oppo, "oppo reno16"), (os_.scrape_mi, "redmi note 15"),
                      (os_.scrape_apple, "iphone 17")):
            with self.subTest(store=fn.__name__):
                self.assertTrue(fn(q))


if __name__ == "__main__":
    unittest.main()
