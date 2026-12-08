"""Regression tests for bugs found in the 7 Dec 2026 end-to-end stress test (no store is contacted)."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import tests_support  # noqa: F401  (test env: token, rate limit off)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "scrapers" / "brand_scrapers" / "amazon"))
sys.path.insert(0, str(HERE / "automation"))
sys.path.insert(0, str(HERE / "scrapers" / "brand_scrapers" / "samsung"))

import scraper_registry  # noqa: E402


class SanityGateTests(unittest.TestCase):
    PAYLOAD = {"query": "iphone 17", "pages": 1, "pincode": "110058", "min_price": None, "max_price": None}

    def run_gate(self, products, slug="apple"):
        store = lambda query: [dict(p) for p in products]  # official-store adapters are plain functions  # noqa: E731
        with patch.object(scraper_registry, "_load_class", return_value=store):
            return scraper_registry.run_scraper(slug, dict(self.PAYLOAD), lambda *a: None)

    def test_zero_price_and_fake_links_are_removed(self):
        out = self.run_gate([
            {"title": "Apple iPhone 17 (Black, 256 GB)", "price_num": 82900, "url": "https://www.apple.com/in/shop/buy-iphone/iphone-17"},
            {"title": "Apple iPhone 17 (White, 256 GB)", "price_num": 0, "url": "https://www.apple.com/in/x"},
            {"title": "Apple iPhone 17 (Blue, 256 GB)", "price_num": 82900, "url": "javascript:void(0)"},
        ])
        self.assertEqual([p["title"] for p in out], ["Apple iPhone 17 (Black, 256 GB)"])

    def test_amazon_link_rebuilt_from_asin(self):
        class FakeAmazon:
            def __init__(self, *a, **k): pass
            def scrape_search_results(self, **k):
                return [{"title": "Apple iPhone 17 (Black, 256 GB)", "price_num": 82900, "url": "javascript:void(0)", "asin": "B0TEST1234"}]
        with patch.object(scraper_registry, "_load_class", return_value=FakeAmazon):
            out = scraper_registry.run_scraper("amazon", dict(self.PAYLOAD), lambda *a: None)
        self.assertEqual(out[0]["url"], "https://www.amazon.in/dp/B0TEST1234")


class AmazonBlockDetectionTests(unittest.TestCase):
    def setUp(self):
        import amazon_scraper as a
        self.a = a
        self.cls = next(getattr(a, n) for n in dir(a) if n.lower().endswith("scraper") and isinstance(getattr(a, n), type))
        self.patches = [patch.object(a, "ensure_amazon_cookies", lambda: None), patch.object(a.time, "sleep", lambda s: None)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def pages(self, html):
        return patch.object(self.a.subprocess, "check_output", lambda *args, **kw: html.encode())

    def test_all_challenge_pages_report_blocked_not_empty(self):
        with self.pages("<html><body>Click the button below to continue shopping</body></html>"):
            with self.assertRaises(RuntimeError) as ctx:
                self.cls(driver=None, config={"domain": "https://www.amazon.in"}).scrape_search_results("vivo t4 lite", max_pages=1)
        self.assertIn("blocked", str(ctx.exception).lower())
        self.assertEqual(scraper_registry.classify_error(ctx.exception), "BLOCKED_BY_STORE")

    def test_genuine_no_results_page_is_empty(self):
        with self.pages("<html><body>No results for xqzvplk unicorn</body></html>"):
            out = self.cls(driver=None, config={"domain": "https://www.amazon.in"}).scrape_search_results("xqzvplk unicorn", max_pages=1)
        self.assertEqual(out, [])


class OperatorStopTests(unittest.TestCase):
    def test_stop_is_recorded_cleanly_without_selenium_text(self):
        from unified_automation import ENGINES
        eng = ENGINES["amazon"]
        recorded = {}
        with patch.object(eng, "record_order", lambda status, title, detail: recorded.update(status=status, detail=detail)), \
                patch.object(eng, "log", lambda *a, **k: None):
            eng.cancel_event.set()
            try:
                eng.handle_pipeline_error(ConnectionRefusedError("HTTPConnectionPool(host='localhost', port=54215): Max retries exceeded"))
            finally:
                eng.cancel_event.clear()
        self.assertEqual(recorded, {"status": "stopped", "detail": "Automation stopped."})
        self.assertEqual(eng.state["status"], "cancelled")


if __name__ == "__main__":
    unittest.main()


class OfferReaderTests(unittest.TestCase):
    """Real offer text captured from Croma / JioMart product pages on 7 Dec 2026."""

    def test_croma_offers_without_of_and_emi_linked(self):
        import price_breakdown as pb
        text = ("Instant discount Rs.4000 on AXIS Bank Credit Card. Discounted price inclusive of cashback\n"
                "Instant discount Rs.4000 on SBI Bank Credit Card. Discounted price\n"
                "Instant discount Rs.5000 upto 24 months Low-cost EMI on SBI, ICICI & AXIS Bank Credit Card.\n"
                "Instant discount Rs.5000 for 6 months No-cost EMI on SBI, ICICI & AXIS Bank Credit Card.\n"
                "Instant discount of Rs. 3,000 on HDFC Bank Debit Card")
        rows = [pb.parse_offer(o, 99900.0) for o in pb._croma_offers(text)]
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0]["price_after"], 95900.0)
        self.assertIn("AXIS Bank Credit Card", rows[0]["eligibility"])
        self.assertIn("No-cost EMI", rows[3]["eligibility"])

    def test_jiomart_plain_bank_offers_with_shorthand(self):
        import price_breakdown as pb
        text = ("Bank Offers\nNo Cost EMI Available from ₹15815.94 /- per month.\n"
                "Reliance SBI Card offer: 5% Cashback up to Rs. 250 On Reliance SBI Card.T&C Apply\n"
                "Reliance SBI Card offer: 5% Cashback up to Rs. 250 On Reliance SBI Card.T&C Apply\n"
                "10%*Upto Rs.10K*off on multi-bank CC|Min spend Rs.15K*")
        rows = [pb.parse_offer(o, 99900.0) for o in pb._jiomart_offers(text)]
        self.assertEqual(len(rows), 2)  # EMI-per-month line skipped, duplicate removed
        self.assertEqual((rows[0]["kind"], rows[0]["saving"]), ("cashback", 250.0))
        self.assertEqual((rows[1]["saving"], rows[1]["min_order"]), (9990.0, 15000.0))
        small = pb.parse_offer(pb._jiomart_offers(text)[1], 12000.0)
        self.assertFalse(small["applicable"])  # below the ₹15K minimum spend


class JioMartMixedLayoutTest(unittest.TestCase):
    def test_effective_price_and_plain_offers_on_one_page(self):
        import price_breakdown as pb
        text = ("Bank Offers\nReliance SBI Card offer: 5% Cashback up to Rs. 250 On Reliance SBI Card.T&C Apply\n"
                "Effective Price: ₹ 99,650\n10%*Upto Rs.10K*off on multi-bank CC|Min spend Rs.15K*")
        self.assertEqual(len(pb._jiomart_offers(text)), 2)


class GuardCartExemptionTests(unittest.TestCase):
    def test_only_real_cart_pages_are_exempt(self):
        import review_guard as rg
        exempt = ["https://www.flipkart.com/viewcart?exploreMode=true", "https://www.amazon.in/gp/cart/view.html?ref_=nav_cart",
                  "https://www.croma.com/cart", "https://www.jiomart.com/cart/bag", "https://www.reliancedigital.in/cart"]
        final = ["https://www.reliancedigital.in/cart/order-review?cart_id=1&buy_now=true",
                 "https://www.jiomart.com/checkout/cart/payment", "https://www.croma.com/checkout"]
        self.assertTrue(all(rg.CART_URL_RE.search(u) for u in exempt))
        self.assertFalse(any(rg.CART_URL_RE.search(u) for u in final))  # Reliance "Pay Now" must pause for approval


class AiPulseSearchTests(unittest.TestCase):
    """'ai pulse 2' used to match every Galaxy / 5G / Pro / Samsung / Apple product (old special case, removed)."""

    def test_only_the_ai_plus_pulse_2_matches(self):
        from product_query import matches_query
        q = "ai pulse 2"
        for title in ("Ai+ Pulse 2 (Blue, 128 GB)", "AI+ Pulse 2, 6.745 inch HD+ Display, 4GB RAM, 64GB Storage",
                      "AI+ Pulse 2 4G , 6.745 inch HD+ Display, 6GB RAM, 128GB Storage"):
            self.assertTrue(matches_query(q, title, "", ""), title)
        for title, brand in (("Samsung Galaxy A08 LTE (Dark Blue, 64 GB, 4 gb memory)", "Samsung"),
                             ("Apple iPhone 17 (Mist Blue, 256 GB)", "Apple"), ("OPPO A6x 5G Olive Green 6+128GB", "OPPO"),
                             ("Samsung S24 5G AI Smartphone (Marble Gray, 8GB RAM, 256GB Storage)", "Samsung")):
            self.assertFalse(matches_query(q, title, brand, ""), title)

    def test_samsung_scraper_does_not_dump_catalogue(self):
        import samsung_scraper as ss
        sc = ss.SamsungScraper() if hasattr(ss, "SamsungScraper") else None
        if sc is None or not hasattr(sc, "matches_exact_model"):
            self.skipTest("Samsung scraper layout changed")
        self.assertFalse(sc.matches_exact_model("ai pulse 2", "Samsung Galaxy S26 Ultra 5G (Black, 256 GB)", ""))


class CromaJuspayPaymentTests(unittest.TestCase):
    """Croma's payment methods live in a Juspay iframe behind an offers pop-up (observed 7 Dec 2026)."""

    def test_generate_qr_code_is_a_guarded_final_step(self):
        import review_guard
        self.assertTrue(review_guard._is_final("Generate QR Code"))
        self.assertTrue(review_guard._is_final("Place Order & Pay"))
        self.assertFalse(review_guard._is_final("UPI"))

    def test_croma_cod_is_refused_honestly(self):
        from payment_systems.croma_payment import CromaPaymentSystem
        import threading

        class E:
            lock = threading.Lock()
            state = {}
        with self.assertRaisesRegex(RuntimeError, "Cash on Delivery"):
            CromaPaymentSystem().process_payment(driver=None, engine=E(), product_name="x", payment_method="cod")

    def test_payable_amount_reader(self):
        from payment_systems.croma_payment import CromaPaymentSystem

        class D:
            def execute_script(self, _):
                return "Gift Card/Voucher\nPayable amount:\n₹95,079.00\nPay Now"
        self.assertEqual(CromaPaymentSystem()._payable_amount(D()), "₹95,079.00")


class NoInventedDataTests(unittest.TestCase):
    """Found in the 7 Dec 2026 log review: scrapers attached typed-in bank offers, random review counts and random
    ratings to products. Nothing a store did not show may be produced."""

    SCRAPERS = ["croma/croma_scraper.py", "jiomart/jiomart_scraper.py", "reliance/reliance_scraper.py",
                "flipkart/flipkart_scraper.py", "samsung/samsung_scraper.py"]

    def test_no_typed_in_offers_or_random_numbers(self):
        import re
        for rel in self.SCRAPERS:
            src = (HERE / "scrapers" / "brand_scrapers" / rel).read_text()
            self.assertNotIn('"bank_offers": [', src, rel)
            self.assertIsNone(re.search(r'"best_bank_offer":\s*"', src), rel)
            for line in src.splitlines():
                if re.search(r"random\.(randint|uniform)", line):
                    self.assertRegex(line, r"sleep|wait|delay", f"{rel}: {line.strip()}")

    def test_flipkart_query_keeps_ai_plus_intact(self):
        sys.path.insert(0, str(HERE / "scrapers" / "brand_scrapers" / "flipkart"))
        from flipkart_scraper import parse_natural_query
        self.assertEqual(parse_natural_query("ai+ pulse 2")["search_keyword"], "AI+ pulse 2")
        self.assertEqual(parse_natural_query("iphone 17")["search_keyword"], "iPhone 17")


class SponsoredTitleTests(unittest.TestCase):
    def test_ad_prefix_removed_before_grouping(self):
        self.assertEqual(scraper_registry.SPONSORED_PREFIX.sub("", "Sponsored Ad - Samsung Galaxy S25 5G"), "Samsung Galaxy S25 5G")
        self.assertEqual(scraper_registry.SPONSORED_PREFIX.sub("", "Adidas Runner"), "Adidas Runner")


class StopIsNeverSwallowedTests(unittest.TestCase):
    """8 Dec 2026: after Stop, a Flipkart step swallowed the stop and reported 'Pay was approved and clicked'."""

    def test_click_helper_lets_stop_through(self):
        from payment_systems.base_payment import BasePaymentSystem
        from unified_automation import AutomationCancelled

        class Driver:
            def execute_script(self, *a):
                raise AutomationCancelled("Stopped by the user at the final step")
        with self.assertRaises(AutomationCancelled):
            BasePaymentSystem("X").click_element_hard(Driver(), object())

    def test_stopped_run_is_never_reported_as_paid(self):
        from unified_automation import AutomationEngine, AutomationCancelled
        engine = AutomationEngine("Flipkart", "https://www.flipkart.com/", "flipkart_profiles")
        engine.cancel_event.set()
        engine.final_approved = False
        with self.assertRaises(AutomationCancelled):
            engine.finish_flow(True, "Awaiting UPI approval", "Pay was approved and clicked", "UPI", "x", status="awaiting_upi_qr")
