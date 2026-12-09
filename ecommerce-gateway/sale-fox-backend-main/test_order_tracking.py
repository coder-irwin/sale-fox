"""Order tracking parser + refresh logic with fake My Orders cards (real card texts from Flipkart, 6 Dec 2026)."""
import os, shutil, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
TMP = HERE / "data" / "_test_tracking"
os.environ["ORDER_TRACKING_FILE"] = str(TMP / "tracking.json")
import order_tracking as ot  # noqa: E402

CARDS = {
    "OD100000000000000008": "boAt Airdopes 141 Elite ANC Bluetooth\nColor: Green\n₹1,653\nCancelled Today, Dec 06\nYour order was cancelled as per your request.",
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
        self.assertEqual(ot.parse_card(CARDS["OD100000000000000008"])["stage"], "Cancelled")
        self.assertEqual(ot.parse_card(CARDS["OD1"]), {"stage": "Delivered", "detail": "Delivered on Aug 17"})
        self.assertEqual(ot.parse_card(CARDS["OD2"])["stage"], "Refunded")
        self.assertEqual(ot.parse_card(CARDS["OD3"]), {"stage": "Placed", "detail": "Delivery expected by Thu Dec 10"})

    def test_refresh_updates_and_skips_final(self):
        calls = []
        def fake(store, account):
            calls.append((store, account)); return CARDS
        orders = [{"order_id": "OD100000000000000008", "store": "Flipkart", "account": "1"},
                  {"order_id": "OD3", "store": "Flipkart", "account": "1"},
                  {"order_id": "", "store": "Flipkart", "account": "1"},
                  {"order_id": "SM1234567890", "store": "Samsung", "account": "1"}]
        out = ot.refresh(fake, orders)
        self.assertEqual((out["checked"], out["updated"]), (2, 2))
        data = ot.load()
        self.assertEqual(data["OD100000000000000008"]["stage"], "Cancelled")
        self.assertEqual(data["OD3"]["stage"], "Placed")
        self.assertEqual(data["SM1234567890"]["stage"], "Not supported yet")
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


class StoreReaderTests(unittest.TestCase):
    """My Orders readers on the real page contents seen live on 8 Dec 2026 (account 1's past orders)."""

    class Page:
        def __init__(self, links=None, text=""):
            self.links, self.text = links or [], text

        def execute_script(self, script):
            return self.links if "querySelectorAll" in script else self.text

    def setUp(self):
        self._sleep = ot.time.sleep
        ot.time.sleep = lambda s: None

    def tearDown(self):
        ot.time.sleep = self._sleep

    def test_jiomart_cards_come_from_shipment_links(self):
        page = self.Page(links=[["https://www.jiomart.com/profile/orders/shipment/17679709101494874A-01", "Delivered\n\nDelivered, Jan 09"],
                                ["https://www.jiomart.com/profile/orders/shipment/17679709101494874A-01", "+8"]])
        cards = ot.read_cards("JioMart", page)
        self.assertEqual(list(cards), ["17679709101494874A"])
        self.assertEqual(ot.parse_card(cards["17679709101494874A"]), {"stage": "Delivered", "detail": "Delivered, Jan 09"})

    def test_croma_cards_come_from_order_id_labels(self):
        page = self.Page(text="MY ORDERS\nOrder ID:\nSOA122367184807\nOrder Date:\n6 January 2025\nJBL BT SPKR GO 4 BLK\n"
                              "Order Delivered\nView Details\nPick-Up Location")
        cards = ot.read_cards("Croma", page)
        self.assertEqual(list(cards), ["SOA122367184807"])
        self.assertEqual(ot.parse_card(cards["SOA122367184807"])["stage"], "Delivered")

    def test_reliance_empty_page_has_no_cards(self):
        page = self.Page(text="My Orders\nOnline Orders\nThere are no current orders\nYou have no orders to show")
        self.assertEqual(ot.read_cards("Reliance Digital", page), {})

    def test_real_order_id_shapes(self):
        import sys
        sys.path.insert(0, str(HERE / "automation"))
        import order_log
        self.assertEqual(order_log.extract_order_id("Order ID 17679709101494874A Shipment ID 17679709101494874A-01"), "17679709101494874A")
        self.assertEqual(order_log.extract_order_id("Order ID: SOA122367184807"), "SOA122367184807")
        self.assertEqual(order_log.extract_order_id("Your order no. FY6B12C0A1234 is placed"), "FY6B12C0A1234")  # label fallback
        self.assertEqual(order_log.extract_order_id("Order ID: PENDING"), "")
