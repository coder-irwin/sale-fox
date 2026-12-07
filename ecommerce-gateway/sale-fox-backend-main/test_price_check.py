"""Checkout-vs-search price check (seen live 6 Dec 2026: Flipkart listed ₹899, checkout total ₹1,198)."""
import sys, os, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "automation"))
from review_guard import price_jump


class PriceCheckTests(unittest.TestCase):
    def test_live_case_is_flagged(self):
        self.assertIn("₹299 above", price_jump(899, 1, 1198))

    def test_cod_and_platform_fees_are_fine(self):
        self.assertIsNone(price_jump(799, 1, 813))      # Amazon ₹799 -> ₹813
        self.assertIsNone(price_jump(1614, 1, 1653))    # Flipkart + ₹29 COD + ₹10 fee

    def test_quantity_and_unknowns(self):
        self.assertIsNone(price_jump(500, 3, 1600))
        self.assertIsNone(price_jump(None, 1, 5000))
        self.assertIsNone(price_jump(500, 1, None))


if __name__ == "__main__":
    unittest.main()
