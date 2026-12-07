"""Order tracking parser + refresh logic with fake My Orders cards (real card texts from Flipkart, 6 Dec 2026)."""
import os, shutil, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
TMP = HERE / "data" / "_test_tracking"
os.environ["ORDER_TRACKING_FILE"] = str(TMP / "tracking.json")
import order_tracking as ot  # noqa: E402

CARDS = {
    "OD100000000000000004": "boAt Airdopes 141 Elite ANC Bluetooth\nColor: Green\n₹1,653\nCancelled Today, Dec 06\nYour order was cancelled as per your request.",
    "OD1": "LG 68.58 cm (27 inch)\n₹17,355\nDelivered on Aug 17\nYour item has been delivered",
    "OD2": "SONY BRAVIA\n₹58,394\nRefund completed\nRefund Completed (Refund ID: CR2608)",
    "OD3": "boAt Airdopes\n₹1,653\nDelivery expected by Thu Dec 10\nYour Order has been placed.",
}


class TrackingTests(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(TMP, ignore_errors=True)

    def tearDown(self):
        shutil.rmtree(TMP, ignore_errors=True)

    def test_parse_real_card_texts(self):
        self.assertEqual(ot.parse_card(CARDS["OD100000000000000004"])["stage"], "Cancelled")
        self.assertEqual(ot.parse_card(CARDS["OD1"]), {"stage": "Delivered", "detail": "Delivered on Aug 17"})
        self.assertEqual(ot.parse_card(CARDS["OD2"])["stage"], "Refunded")
        self.assertEqual(ot.parse_card(CARDS["OD3"]), {"stage": "Placed", "detail": "Delivery expected by Thu Dec 10"})

    def test_refresh_updates_and_skips_final(self):
        calls = []
        def fake(store, account):
            calls.append((store, account)); return CARDS
        orders = [{"order_id": "OD100000000000000004", "store": "Flipkart", "account": "1"},
                  {"order_id": "OD3", "store": "Flipkart", "account": "1"},
                  {"order_id": "", "store": "Flipkart", "account": "1"},
                  {"order_id": "CR12345678", "store": "Croma", "account": "1"}]
        out = ot.refresh(fake, orders)
        self.assertEqual((out["checked"], out["updated"]), (2, 2))
        data = ot.load()
        self.assertEqual(data["OD100000000000000004"]["stage"], "Cancelled")
        self.assertEqual(data["OD3"]["stage"], "Placed")
        self.assertEqual(data["CR12345678"]["stage"], "Not supported yet")
        self.assertEqual(calls, [("Flipkart", 1)])  # one My Orders read per profile
        ot.refresh(fake, orders)
        self.assertEqual(len(ot.load()["OD3"]["history"]), 1)  # unchanged stage: no new history entry
        CARDS["OD3"] = "boAt\nDelivered on Dec 10\nYour item has been delivered"
        ot.refresh(fake, orders)
        self.assertEqual(ot.load()["OD3"]["stage"], "Delivered")
        self.assertEqual(len(calls), 3)  # cancelled order is final: not re-read on its own

    def test_amazon_card_texts(self):
        self.assertEqual(ot.parse_card("View order details | Arriving tomorrow | boAt Airdopes 141"), {"stage": "Placed", "detail": "Arriving tomorrow"})
        self.assertEqual(ot.parse_card("Delivered 3 December\nPackage was handed to resident")["stage"], "Delivered")

    def test_scheduler_off(self):
        self.assertIsNone(ot.start_scheduler(0))


if __name__ == "__main__":
    unittest.main()
