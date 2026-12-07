"""Offer maths on real offer texts read live on 6 Dec 2026 (Flipkart F07 / Amazon M17)."""
import unittest
from price_breakdown import parse_offer


class OfferMathTests(unittest.TestCase):
    def test_flipkart_cashback_card(self):
        o = parse_offer({"bank": "Flipkart Axis", "card": "Credit Card • Cashback", "discount": "₹600 off",
                         "text": "Cashback offer; Cashback will be credited to your card"}, 11999)
        self.assertEqual((o["saving"], o["price_after"], o["kind"]), (600, 11399, "cashback"))

    def test_amazon_instant_and_minimum_order(self):
        self.assertEqual(parse_offer({"bank": "SBI Credit Card", "discount": "Save ₹50", "text": "Save ₹50"}, 22999)["price_after"], 22949)
        o = parse_offer({"discount": "Save ₹500 extra on orders above ₹24,990", "text": "3 offers"}, 22999)
        self.assertFalse(o["applicable"])
        self.assertIn("needs order", o["note"])

    def test_emi_is_not_a_price_cut(self):
        o = parse_offer({"type": "No Cost EMI", "text": "Upto ₹1,098.60 EMI interest savings on select Credit Cards"}, 22999)
        self.assertIsNone(o["price_after"])

    def test_percent_with_cap(self):
        o = parse_offer({"bank": "HDFC", "discount": "10% off", "text": "10% off up to ₹1,500 on HDFC Credit Cards"}, 30000)
        self.assertEqual(o["saving"], 1500)


class StoreTextTests(unittest.TestCase):
    def test_croma_instant_discount(self):
        from price_breakdown import _croma_offers
        offers = _croma_offers('Instant discount of Rs.14000 on AXIS Bank Credit Card. Discounted price inclusive of cashback will be applied on Bank payment/OTP page. T&C Apply.')
        o = parse_offer(offers[0], 80999)
        self.assertEqual((o["kind"], o["price_after"]), ("instant", 66999))

    def test_jiomart_effective_price_lines(self):
        from price_breakdown import _jiomart_offers
        offers = _jiomart_offers("HDFC BANK 12% Instant Discount up to Rs.9000 on Full Swipe - Credit Card\nEffective Price: ₹65,999")
        self.assertEqual((offers[0]["bank"], offers[0]["effective"]), ("HDFC", 65999))


if __name__ == "__main__":
    unittest.main()
