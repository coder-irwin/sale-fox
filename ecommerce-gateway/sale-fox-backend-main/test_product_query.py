"""Relevance gate tests: the backend filter must decide exactly like the UI filter (parity fixture
generated from the real frontend code by tools/_js_filter_expected.mjs) and the registry must drop
unrelated products before saving. No network."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

import product_query
import scraper_registry

TOOLS = Path(__file__).resolve().parents[2] / "tools"


class ParityWithFrontendTests(unittest.TestCase):
    def test_same_decisions_as_ui_filter(self):
        fixture = json.loads((TOOLS / "filter_fixture.json").read_text(encoding="utf-8"))
        expected = json.loads((TOOLS / "filter_expected_js.json").read_text(encoding="utf-8"))
        for query in fixture["queries"]:
            with self.subTest(query=query):
                kept = [i["name"] for i in fixture["items"]
                        if product_query.matches_query(query, i["name"], i["brand"], i["seller"])]
                self.assertEqual(kept, expected[query])


class CategoryTests(unittest.TestCase):
    def test_non_phone_detection(self):
        for q, cat in [("Acer Nitro ED340CUR J0 34-inch Curved Gaming Monitor | 120Hz", "monitor"),
                       ("hp victus laptop", "laptop"), ("boat airdopes 141", "airdopes"), ("sony bravia 55 inch tv", "tv")]:
            self.assertEqual(product_query.non_phone_category(q), cat)
        for q in ["vivo t4 lite", "iphone 15 pro max", "samsung galaxy s24", "redmi note 13 pro", "phones under 20000"]:
            self.assertFalse(product_query.is_non_phone_query(q), q)


class RegistryGateTests(unittest.TestCase):
    def test_registry_drops_unrelated_products(self):
        class FakeJioMart:
            def __init__(self, **_):
                pass

            def scrape_catalog(self, **_):
                return [
                    {"title": "Acer Nitro ED340CUR J0 34 Inch UWQHD Curved Gaming Monitor", "brand": "Acer", "price_num": 20999},
                    {"title": "Acer Nitro ED340CUR X0 34 Inch UWQHD Curved Gaming Monitor", "brand": {"name": "Acer"}, "price_num": 25999},
                    {"title": "Acer ED270 Z 27 Inch Full HD Curved Monitor", "brand": "Acer", "price_num": 12498},
                ]

        payload = {"query": "Acer Nitro ED340CUR J0 34-inch UWQHD Curved Gaming Monitor | 3440x1440 | 120Hz",
                   "pages": 1, "pincode": "110058", "min_price": None, "max_price": None}
        messages = []
        with patch.object(scraper_registry, "_load_class", return_value=FakeJioMart):
            out = scraper_registry.run_scraper("jiomart", payload, lambda _p, m: messages.append(m))
        self.assertEqual([p["title"][:30] for p in out], ["Acer Nitro ED340CUR J0 34 Inch"])
        self.assertEqual(out[0]["_source_id"], "jiomart-0")
        self.assertIn("2 unrelated results dropped", messages[-1])

    def test_generic_query_keeps_everything(self):
        def fake_store(query):  # official-store adapters are plain functions since 6 Dec 2026
            return [{"title": "Xiaomi 14"}, {"title": "Redmi Note 13"}]

        payload = {"query": "All", "pages": 1, "pincode": "110058", "min_price": None, "max_price": None}
        with patch.object(scraper_registry, "_load_class", return_value=fake_store):
            self.assertEqual(len(scraper_registry.run_scraper("xiaomi", payload, lambda *_: None)), 2)


class AccessoryGuardTests(unittest.TestCase):
    def test_accessories_for_the_product_are_dropped(self):
        drop = [("boat airdopes 141", "Brain Freezer Front & Back Case for Boat 141 / 148 Silicon Airdopes"),
                ("iphone 15", "Tempered Glass for Apple iPhone 15 (Pack of 2)")]
        keep = [("vivo t4 lite", "vivo T4 Lite 5G Charger in The Box (Titanium Gold, 64 GB)"),
                ("boat airdopes 141", "boAt Airdopes 141 Gen 2, 4 Mics ENx Tech,48H Battery"),
                ("iphone 15 case", "Spigen Back Cover for iPhone 15"),
                ("acer nitro monitor", "Acer Nitro 86.36 cm (34 inch) Curved UWQHD Gaming Monitor")]
        for q, t in drop:
            self.assertTrue(product_query.is_accessory_for_other(q, t), t)
        for q, t in keep:
            self.assertFalse(product_query.is_accessory_for_other(q, t), t)


class FlexibleSearchTests(unittest.TestCase):
    def _run(self, query, titles):
        seen = {}

        class Fake:
            def __init__(self, **_):
                pass

            def scrape_catalog(self, query, **_):
                seen["query"] = query
                return [{"title": t, "price_num": 1000} for t in titles]

        payload = {"query": query, "pages": 1, "pincode": "110058", "min_price": None, "max_price": None}
        with patch.object(scraper_registry, "_load_class", return_value=Fake):
            return scraper_registry.run_scraper("jiomart", payload, lambda *_: None), seen["query"]

    def test_spaced_query_is_normalized_before_reaching_the_store(self):
        out, sent = self._run("i phone 17", ["Apple iPhone 17 (Black, 256 GB)", "Apple iPhone 17 Pro"])
        self.assertEqual(sent, "iphone 17")
        self.assertEqual([p["_match"] for p in out], ["exact", "exact"])

    def test_no_exact_match_gives_labelled_related_results(self):
        out, _ = self._run("iphone 99", ["Apple iPhone 17 (Black)", "Case for Apple iPhone 17", "Samsung TV"])
        self.assertEqual([p["title"] for p in out], ["Apple iPhone 17 (Black)"])  # no accessory, no unrelated TV
        self.assertEqual(out[0]["_match"], "related")

    def test_related_skips_add_ons_and_measurements(self):
        out, _ = self._run("iphone 99", ["Mobile Skin Sticker Compatible with Apple iPhone 14 Pro", "Apple iPhone Air (256GB)"])
        self.assertEqual([p["title"] for p in out], ["Apple iPhone Air (256GB)"])
        self.assertEqual(product_query.related_score("oneplus 13", "OnePlus Pad 4, 13.2 inch"), 0.5)
        self.assertEqual(product_query.related_score("oneplus 13", "OnePlus 13R (Astral Trail)"), 0.75)  # variant: half
        self.assertEqual(product_query.related_score("oneplus 13", "OnePlus 13 (Black)"), 1.0)

    def test_compatible_with_accessory_is_not_an_exact_match(self):
        self.assertTrue(product_query.is_accessory_for_other(
            "boat airdopes 141", "CERLINK Earphone Case Cover Compatible with Boat Airdopes 141/148"))
        self.assertFalse(product_query.is_accessory_for_other(
            "boat airdopes 141", "boAt Airdopes 141 Gen 2, 4 Mics ENx Tech, 48H Battery"))

    def test_nothing_related_means_empty(self):
        out, _ = self._run("dyson vacuum v15", ["Apple iPhone 17", "Samsung Galaxy S24"])
        self.assertEqual(out, [])

    def test_zero_phone_results_retry_once_without_phone_filters(self):
        calls = []

        class Fake:
            def __init__(self, **_):
                pass

            def scrape_catalog(self, query, **_):
                wide = product_query.is_non_phone_query(query)
                calls.append(wide)
                # like a real scraper: the phone filter rejects everything, the wider mode keeps the cards
                return [{"title": "OnePlus 13 (Black Eclipse, 512 GB)", "price_num": 1}] if wide else []

        payload = {"query": "one plus 13", "pages": 1, "pincode": "110058", "min_price": None, "max_price": None}
        with patch.object(scraper_registry, "_load_class", return_value=Fake):
            out = scraper_registry.run_scraper("jiomart", payload, lambda *_: None)
        self.assertEqual(calls, [False, True])  # one normal run, one wider retry
        self.assertEqual([(p["title"], p["_match"]) for p in out], [("OnePlus 13 (Black Eclipse, 512 GB)", "related")])
        self.assertFalse(product_query.is_non_phone_query("oneplus 13"))  # switch is off again afterwards

    def test_no_retry_when_exact_results_exist_or_store_not_listed(self):
        calls = []

        class Fake:
            def __init__(self, **_):
                pass

            def scrape_catalog(self, query, **_):
                calls.append(query)
                return [{"title": "Apple iPhone 17 (Black)", "price_num": 1}]

        payload = {"query": "iphone 17", "pages": 1, "pincode": "110058", "min_price": None, "max_price": None}
        with patch.object(scraper_registry, "_load_class", return_value=Fake):
            scraper_registry.run_scraper("jiomart", payload, lambda *_: None)
        self.assertEqual(len(calls), 1)

    def test_normalize_is_idempotent_and_keeps_model_codes(self):
        for q in ["i phone 17", "iphone17", "one plus 12r", "galaxy a07", "Acer Nitro ED340CUR J0", "XV272U"]:
            once = product_query.normalize_query(q)
            self.assertEqual(product_query.normalize_query(once), once)
        self.assertEqual(product_query.normalize_query("XV272U"), "XV272U")


if __name__ == "__main__":
    unittest.main()
