"""Tests for the bug fixes in CHANGES.md (Fix A-D). No browser, no orders."""

import tests_support  # noqa: F401  (API token for the Flask test client)
import os
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from lxml import html as lxml_html

HERE = Path(__file__).resolve().parent
os.environ["AUTOMATION_ORDERS_LOG"] = str(HERE / "data" / "orders" / "_test_orders_bugfixes.csv")
sys.path.insert(0, str(HERE / "automation"))

from payment_systems.reliance_payment import ReliancePaymentSystem  # noqa: E402


def reliance_cod_xpath() -> str:
    """Pull the COD XPath straight out of the source so the test checks the real expression."""
    source = (HERE / "automation" / "payment_systems" / "reliance_payment.py").read_text(encoding="utf-8")
    block = re.search(r"cod_xpath = \((.*?)\n\s*\)", source, re.S).group(1)
    return "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', block))


CHECKOUT_PAGE = """
<html><body>
  <label>Apply coupon CODE</label>
  <input type="radio" name="pay" id="upi-option" value="UPI"/>
  <input type="radio" name="pay" id="card-option" value="CARD"/>
  <input type="radio" name="pay" id="cod-option" value="COD"/>
  <label for="cod-option">Cash on Delivery</label>
  <button>CONFIRM ORDER</button>
</body></html>
"""
NO_COD_PAGE = """
<html><body>
  <label>Apply coupon CODE</label>
  <input type="radio" name="pay" id="upi-option" value="UPI"/>
  <input type="radio" name="pay" id="card-option" value="CARD"/>
  <button>CONFIRM ORDER</button>
</body></html>
"""


class FakeElement:
    def __init__(self, name):
        self.name = name

    def is_displayed(self):
        return True


class FakeDriver:
    """Returns COD controls / confirm buttons depending on which XPath is asked for."""

    def __init__(self, has_cod):
        self.has_cod = has_cod
        self.clicked = []

    def find_elements(self, _by, xpath):
        if "CONFIRM ORDER" in xpath:
            return [FakeElement("confirm-order")]
        if "Cash on Delivery" in xpath:
            return [FakeElement("cod-radio")] if self.has_cod else []
        return []


class FakeEngine:
    def __init__(self):
        import threading
        self.lock = threading.Lock()
        self.state = {}
        self.finished = None

    def log(self, *_args, **_kwargs):
        pass

    def finish_flow(self, **kwargs):
        self.finished = kwargs


class RelianceCodTests(unittest.TestCase):
    def test_xpath_matches_only_the_cod_controls(self):
        tree = lxml_html.fromstring(CHECKOUT_PAGE)
        matched = tree.xpath(reliance_cod_xpath())
        described = sorted(f"{e.tag}:{e.get('id') or e.text_content().strip()}" for e in matched)
        self.assertEqual(described, ["input:cod-option", "label:Cash on Delivery"])

    def test_xpath_finds_nothing_when_store_has_no_cod(self):
        # The old XPath matched the UPI radio ("any radio") and the coupon label ("CODE").
        self.assertEqual(lxml_html.fromstring(NO_COD_PAGE).xpath(reliance_cod_xpath()), [])

    def _run(self, has_cod):
        system = ReliancePaymentSystem()
        driver, engine = FakeDriver(has_cod), FakeEngine()
        clicks = []
        with patch.object(system, "click_element_hard", side_effect=lambda _d, el: clicks.append(el.name) or True), \
             patch.object(system, "watch_order_confirmation", return_value=(False, None)), \
             patch("payment_systems.reliance_payment.time.sleep"):
            result = system.process_payment(driver, engine, "Vivo T4 Lite", payment_method="cod")
        return result, clicks, engine

    def test_no_cod_option_stops_before_confirm_order(self):
        with self.assertRaises(RuntimeError) as ctx:
            self._run(has_cod=False)
        self.assertIn("Nothing was submitted", str(ctx.exception))

    def test_no_cod_option_never_clicks_confirm(self):
        system = ReliancePaymentSystem()
        clicks = []
        with patch.object(system, "click_element_hard", side_effect=lambda _d, el: clicks.append(el.name) or True), \
             patch("payment_systems.reliance_payment.time.sleep"):
            with self.assertRaises(RuntimeError):
                system.process_payment(FakeDriver(False), FakeEngine(), "Phone", payment_method="cod")
        self.assertNotIn("confirm-order", clicks)

    def test_cod_awaiting_confirmation_is_not_reported_as_failure(self):
        result, clicks, engine = self._run(has_cod=True)
        self.assertTrue(result)  # was False -> caller raised "did not complete"
        self.assertEqual(clicks, ["cod-radio", "confirm-order"])
        self.assertEqual(engine.finished["status"], "awaiting_confirmation")


class CardImportTests(unittest.TestCase):
    """Fix B: the UI now shows exactly the imported list, so the server must hold exactly that list."""

    def setUp(self):
        from app import app
        from unified_automation import ENGINES
        app.config.update(TESTING=True)
        self.client = tests_support.use_authed_client(app).test_client()
        self.engine = ENGINES["amazon"]
        self.engine.imported_cards = []

    def tearDown(self):
        self.engine.imported_cards = []

    def _import(self, numbers):
        cards = [{"number": n, "expiry": "12/30", "cvv": "123", "label": f"Card {n[-4:]}"} for n in numbers]
        response = self.client.post("/api/automation/amazon/import-cards", json={"cards": cards})
        self.assertEqual(response.status_code, 200)
        return [c["last4"] for c in self.client.get("/api/automation/amazon/config").get_json()["cards"]]

    def test_second_import_replaces_first_in_same_order(self):
        # Test-only dummy numbers (not real cards).
        self.assertEqual(self._import(["4000000000001111", "4000000000002222"]), ["1111", "2222"])
        self.assertEqual(self._import(["4000000000003333"]), ["3333"])  # old cards are gone

    def test_selected_index_points_at_the_card_the_ui_shows(self):
        from payment_systems import get_configured_card
        self._import(["4000000000005555", "4000000000006666"])
        self.assertEqual(get_configured_card(self.engine, 1)["last4"], "6666")


class CromaCsvTests(unittest.TestCase):
    """Fix C: Croma CSV must contain all rows even though products carry extra keys."""

    def test_csv_written_with_extra_fields(self):
        import csv
        import shutil
        sys.path.insert(0, str(HERE / "scrapers" / "brand_scrapers" / "croma"))
        from croma_scraper import CromaScraper

        out = HERE / "data" / "_test_croma"
        shutil.rmtree(out, ignore_errors=True)
        try:
            scraper = CromaScraper(data_dir=str(out))
            products = [{
                "sku": "300001", "title": "vivo T4 Lite 5G", "price": "₹10,999", "price_num": 10999.0,
                "specs": ["4GB RAM", "64GB"], "bank_offers": [{"bank": "HDFC"}], "best_bank_offer": "x",
            }]
            with self.assertNoLogs("CromaScraper", level="ERROR"):
                scraper._save_results(products)
            with open(out / "croma_products.csv", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["specs"], "4GB RAM | 64GB")
            self.assertEqual(rows[0]["price_num"], "10999.0")
        finally:
            shutil.rmtree(out, ignore_errors=True)


class NoInventedRatingTests(unittest.TestCase):
    """Task 2: a product without a store rating must not get a made-up one."""

    ITEM = {"name": "Vivo T4 Lite 5G", "brand": {"name": "Vivo"}, "slug": "vivo-t4-lite-x",
            "item_code": "1", "price": {"effective": {"min": 19499}, "marked": {"min": 21999}}}

    def test_jiomart_missing_rating_is_none(self):
        sys.path.insert(0, str(HERE / "scrapers" / "brand_scrapers" / "jiomart"))
        from jiomart_scraper import JioMartScraper
        scraper = JioMartScraper()
        self.assertIsNone(scraper.normalize_product(dict(self.ITEM), "vivo")["rating"])
        self.assertIsNone(scraper.normalize_product({**self.ITEM, "rating": 0.0}, "vivo")["rating"])  # live API sends 0.0
        self.assertEqual(scraper.normalize_product({**self.ITEM, "rating": 4.1}, "vivo")["rating"], 4.1)

    def test_reliance_missing_rating_is_none(self):
        sys.path.insert(0, str(HERE / "scrapers" / "brand_scrapers" / "reliance"))
        from reliance_scraper import RelianceScraper
        scraper = RelianceScraper()
        item = {**self.ITEM, "attributes": {}}
        self.assertIsNone(scraper.normalize_product(dict(item), "vivo")["rating"])
        self.assertEqual(scraper.normalize_product({**item, "rating": 3.9}, "vivo")["rating"], 3.9)


class ModelMatchTests(unittest.TestCase):
    """Final check: 'iphone 15' on Amazon returned only iPhone 17/17e/16e ("15.40 cm" screen size)."""

    CASES = [
        ("Apple iPhone 17e 256 GB: 15.40 cm (6.1″) Super Retina XDR Display, A19 Chip", "15", False),
        ("Apple iPhone 17 256 GB: 15.93 cm (6.3″) Display with Promotion, A19 Chip", "15", False),
        ("Apple iPhone 16e 128 GB: Built for Apple Intelligence, A18 Chip", "15", False),
        ("Phone with 15W fast charging", "15", False),
        ("Some phone 15 cm display", "15", False),
        ("Apple iPhone 15 (128 GB) - Black", "15", True),
        ("Apple iPhone 15 (Blue, 128 GB)", "15", True),
        ("Apple iPhone 15 Pro (128 GB) - Natural Titanium", "15", False),
        ("Apple iPhone 15 Pro Max (256 GB)", "15 pro max", True),
        ("vivo T4 Lite 5G 4GB RAM, 64 GB Storage, Titanium Gold | 6.74'' HD+ 90Hz LCD", "t4 lite", True),
        ("Vivo T4 5G (Emerald Blaze, 128 GB)", "t4 lite", False),
        ("Samsung Galaxy S24 5G AI Smartphone (Onyx Black, 8GB, 256GB)", "s24", True),
        ("Samsung Galaxy S24 Ultra 5G", "s24", False),
        ("Redmi Note 13 Pro 5G (Coral Purple, 8GB, 256GB)", "note 13 pro", True),
    ]

    def _check(self, folder, module):
        sys.path.insert(0, str(HERE / "scrapers" / "brand_scrapers" / folder))
        matcher = __import__(module).matches_exact_model
        for title, target, expected in self.CASES:
            with self.subTest(store=folder, title=title, target=target):
                self.assertEqual(matcher(title, target), expected)

    def test_amazon_matcher(self):
        self._check("amazon", "amazon_scraper")

    def test_flipkart_matcher(self):
        self._check("flipkart", "flipkart_scraper")


if __name__ == "__main__":
    unittest.main()


class CromaSwitchedOffTests(unittest.TestCase):
    def test_croma_checkout_refused_by_default(self):
        import os
        from unittest.mock import patch
        import unified_automation as ua
        with patch.dict(os.environ, {"AUTOMATION_CHECKOUT_DISABLED": "croma"}):
            with self.assertRaises(ua.CheckoutRequestError) as ctx:
                ua.validate_checkout_request(ua.ENGINES["croma"], "croma", {"product_name": "x", "payment_method": "cod"})
        self.assertEqual(ctx.exception.status, 409)
        self.assertIn("search and price comparison", str(ctx.exception))
