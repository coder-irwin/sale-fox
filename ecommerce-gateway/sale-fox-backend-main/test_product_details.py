"""Live product details: extractors tested on REAL pages saved on 6 Dec 2026 (tests_data/). No network.
Every expected value below was read by eye from the saved page."""

import tests_support  # noqa: F401  (API token for the Flask test client)
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import product_details as pd

DATA = Path(__file__).resolve().parent / "tests_data"


class AmazonTests(unittest.TestCase):
    def setUp(self):
        self.out = pd.extract_amazon((DATA / "amazon_pdp.html").read_text(encoding="utf-8"))

    def test_offers_are_the_pages_offer_cards(self):
        types = [o["type"] for o in self.out["bank_offers"]]
        self.assertEqual(types, ["Cashback", "No Cost EMI", "Bank Offer"])
        self.assertIn("₹505.00 cashback", self.out["bank_offers"][0]["text"])
        self.assertEqual(self.out["other_offers"][0]["type"], "Partner Offers")

    def test_delivery_colour_seller_specs(self):
        self.assertEqual(self.out["delivery"], {"standard": "Tuesday, 8 December", "fastest": "Today 6 am - 10 am"})
        self.assertEqual(self.out["colour"], "Titanium Gold")
        self.assertEqual(self.out["seller"], "Baltica!")
        self.assertIn("Brand: vivo", self.out["specs"])

    def test_no_quantity_dropdown_means_not_available(self):
        self.assertIsNone(self.out["max_quantity"])  # page only has a hidden quantity=1


class FlipkartTests(unittest.TestCase):
    def setUp(self):
        self.out = pd.extract_flipkart((DATA / "flipkart_pdp.html").read_text(encoding="utf-8"))

    def test_bank_offers_from_bank_offer_grid(self):
        first = self.out["bank_offers"][0]
        self.assertEqual((first["bank"], first["card"], first["discount"]),
                         ("Flipkart Axis", "Credit Card • Includes cashback", "₹2,375 off"))
        self.assertIn("₹875 cashback + ₹1,500 instant discount", first["text"])
        keys = [(o["bank"], o["card"], o["discount"]) for o in self.out["bank_offers"]]
        self.assertEqual(len(keys), len(set(keys)))  # duplicates removed

    def test_delivery_seller_colour_model(self):
        self.assertEqual(self.out["delivery"]["standard"], "Wednesday, 9 Dec")
        self.assertEqual(self.out["seller"], "MYTHANGLORYRetail")
        self.assertEqual(self.out["colour"], "Titanium Gold 2026")
        self.assertEqual(self.out["model"], "T4 Lite 5G V2509")
        self.assertIn("SIM Type: Dual Sim", self.out["specs"])
        self.assertIsNone(self.out["max_quantity"])


class JioMartTests(unittest.TestCase):
    def test_product_api_fields(self):
        out = pd.extract_jiomart(json.loads((DATA / "jiomart_product.json").read_text(encoding="utf-8")))
        self.assertEqual(out["colour"], "Blue")
        self.assertEqual(out["max_quantity"], 5)
        self.assertTrue(out["in_stock"])
        self.assertEqual(len(out["specs"]), len(set(out["specs"])))
        self.assertIsNone(out["delivery"])
        self.assertIsNone(out["bank_offers"])


class ApiTests(unittest.TestCase):
    def setUp(self):
        from app import app
        app.config.update(TESTING=True)
        self.client = tests_support.use_authed_client(app).test_client()
        pd._cache.clear()

    def test_rejects_link_from_another_site(self):
        r = self.client.get("/api/product-details", query_string={"store": "amazon", "url": "https://evil.example/dp/X"})
        self.assertEqual(r.status_code, 400)

    def test_returns_real_fields_and_missing_list(self):
        html = (DATA / "flipkart_pdp.html").read_text(encoding="utf-8")
        with patch.object(pd, "_fetch_flipkart", return_value=html):
            r = self.client.get("/api/product-details", query_string={
                "store": "flipkart", "url": "https://www.flipkart.com/vivo-t4-lite/p/itm49fb53d099f3c?pid=MOBHNCRKN8ZBGAJR"})
        body = r.get_json()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(body["fields"]["seller"], "MYTHANGLORYRetail")
        self.assertIn("max_quantity", body["missing"])
        self.assertEqual(body["source"], "live product page")

    def test_fetch_failure_is_reported_not_hidden(self):
        with patch.object(pd, "_fetch_amazon", side_effect=RuntimeError("timeout")):
            body = self.client.get("/api/product-details", query_string={
                "store": "amazon", "url": "https://www.amazon.in/dp/B0H93TYZPH"}).get_json()
        self.assertIn("timeout", body["error"])
        self.assertTrue(all(v is None for v in body["fields"].values()))

    def test_croma_says_not_available(self):
        body = self.client.get("/api/product-details", query_string={
            "store": "croma", "url": "https://www.croma.com/x/p/323896"}).get_json()
        self.assertIn("JavaScript", body["note"])


if __name__ == "__main__":
    unittest.main()
