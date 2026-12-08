"""UPI QR hand-off (8 Dec 2026): the QR is shown in our window, the store page is watched for paid / failed / expired,
the order log follows the real outcome, and bulk goes on by itself after a paid order."""
import os
import sys
import threading
import time
import unittest
from pathlib import Path

import tests_support

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "automation"))
import upi_watch  # noqa: E402
import bulk_runner  # noqa: E402
import order_log  # noqa: E402
from unified_automation import ENGINES  # noqa: E402

TEST_LOG = Path(__file__).resolve().parent / "data" / "test_upi_orders.csv"


class ClassifyTests(unittest.TestCase):
    def test_store_success_pages_are_paid(self):
        self.assertEqual(upi_watch.classify("https://www.flipkart.com/orderresponse?reference_id=x", "", False)[0], "paid")
        # success address with no QR left on screen (a QR there means the payment is still due: 9 Dec 2026)
        self.assertEqual(upi_watch.classify("https://www.amazon.in/gp/buy/thankyou/handlers/display.html", "", False)[0], "paid")
        self.assertEqual(upi_watch.classify("https://www.croma.com/x", "Thank you for your order\nOrder ID SOA122367184807", False),
                         ("paid", "SOA122367184807"))

    def test_qr_page_is_waiting_even_with_order_words(self):
        qr_page = "Pay by any UPI app\nScan the QR using any UPI app\nBy placing the order you have read & agreed"
        self.assertEqual(upi_watch.classify("https://www.croma.com/payment", qr_page, True), ("waiting", ""))
        # success wording while the QR is still on screen is not trusted (could be a banner); the URL or a gone QR is
        self.assertEqual(upi_watch.classify("https://payments.jio.com/pay", "Order placed!", True)[0], "waiting")

    def test_checkout_small_print_is_not_paid(self):
        # 8 Dec 2026 incident: Amazon's checkout page (still on it, nothing clicked) says "...once your order is placed".
        url = "https://www.amazon.in/checkout/p/p-404-0000000-0000001/spc?pipelineType=Chewbacca&isBuyNow=1"
        text = "Pay with Net Banking\nWe'll send a confirmation once your order is placed.\nOrder Total: ₹11,333.00"
        self.assertEqual(upi_watch.classify(url, text, False, start_url=url), ("waiting", ""))
        self.assertEqual(upi_watch.classify(url + "&x=1", text, False, start_url=url), ("waiting", ""))  # same page
        # once the store moved on to its order page, the same wording counts
        self.assertEqual(upi_watch.classify("https://www.amazon.in/gp/your-account/order-details?orderID=404-0000000-0000001",
                                            "Your order is placed. Order # 404-0000000-0000001", False, start_url=url),
                         ("paid", "404-0000000-0000001"))

    def test_amazon_qr_on_thankyou_page_is_not_paid(self):
        # 9 Dec 2026: Amazon placed the order first and showed the QR on its thank-you page; nothing was paid
        url = "https://www.amazon.in/gp/buy/thankyou/handlers/display.html?purchaseId=404-1"
        self.assertEqual(upi_watch.classify(url, "Order placed, thank you! Scan the QR code to complete your payment", True,
                                            start_url="https://www.amazon.in/checkout/p/p-404-1/spc")[0], "waiting")
        self.assertEqual(upi_watch.classify(url, "Order placed, thank you! Complete your payment", False)[0], "waiting")
        self.assertEqual(upi_watch.classify(url, "Payment Failed. Revise your payment to complete the order", False)[0], "failed")

    def test_failure_wording_wins(self):
        state, why = upi_watch.classify("https://www.jiomart.com/order-success", "Payment failed. Retry payment", False)
        self.assertEqual((state, why.lower()), ("failed", "payment failed"))
        self.assertEqual(upi_watch.classify("https://x", "This QR code has expired", True)[0], "failed")


class FakeDriver:
    def __init__(self, pages):
        self.pages, self.i = pages, 0
        self.window_handles = ["w1"]
        self.current_window_handle = "w1"

    @property
    def current_url(self):
        return self.pages[min(max(self.i - 1, 0), len(self.pages) - 1)][0]  # same page as the last QR/text read


class WatcherTests(unittest.TestCase):
    def setUp(self):
        os.environ["AUTOMATION_ORDERS_LOG"] = str(TEST_LOG)
        tests_support.reset_order_store(TEST_LOG)
        self.engine = ENGINES["jiomart"]
        self.engine.cancel_event.clear()
        row = order_log.append_order({"store": self.engine.brand, "status": "Awaiting UPI payment", "product_name": "S25"})
        self.engine.run_context = {"recorded_at": row["recorded_at"]}
        self._orig = (upi_watch.capture_qr, upi_watch.page_text, upi_watch.POLL_SECONDS)
        upi_watch.POLL_SECONDS = 0.01

    def tearDown(self):
        upi_watch.capture_qr, upi_watch.page_text, upi_watch.POLL_SECONDS = self._orig
        upi_watch.stop_watch(self.engine)
        self.engine.driver = None
        tests_support.reset_order_store(TEST_LOG)

    def run_pages(self, pages, seconds=5):
        driver = FakeDriver(pages)

        def qr(d):
            d.i += 1
            return pages[min(d.i - 1, len(pages) - 1)][2]

        upi_watch.capture_qr = qr
        upi_watch.page_text = lambda d: pages[min(d.i - 1, len(pages) - 1)][1]
        self.engine.driver = driver
        thread = upi_watch.start_watch(self.engine, amount="₹74,999", seconds=seconds)
        thread.join(5)
        return self.engine.state["upi"]

    def test_paid_confirms_the_order_with_its_id(self):
        upi = self.run_pages([("https://payments.jio.com/qr", "Scan QR to pay", b"QR1"),
                              ("https://payments.jio.com/qr", "Scan QR to pay", b"QR1"),
                              ("https://www.jiomart.com/checkout/order-success", "Order placed! 17679709101494874A", None)])
        self.assertEqual((upi["state"], upi["order_id"]), ("paid", "17679709101494874A"))
        self.assertEqual(self.engine.state["status"], "completed")
        row = order_log.read_orders()[-1]
        self.assertEqual((row["status"], row["order_id"]), ("Confirmed", "17679709101494874A"))

    def test_qr_image_is_published_for_the_window(self):
        seen = {}
        orig_set = upi_watch._set

        def spy(engine, **changes):
            if changes.get("qr"):
                seen["qr"] = changes["qr"]
            orig_set(engine, **changes)

        upi_watch._set = spy
        try:
            self.run_pages([("https://payments.jio.com/qr", "Scan QR · expires in 04:59", b"PNGDATA"),
                            ("https://www.jiomart.com/checkout/order-success", "Order placed!", None)])
        finally:
            upi_watch._set = orig_set
        self.assertTrue(seen["qr"].startswith("data:image/png;base64,"))

    def test_expired_qr_is_not_placed(self):
        upi = self.run_pages([("https://payments.jio.com/qr", "Scan QR to pay", b"QR1")], seconds=0.2)
        self.assertEqual(upi["state"], "expired")
        self.assertEqual(self.engine.state["status"], "error")
        self.assertEqual(order_log.read_orders()[-1]["status"], "Not placed")

    def test_store_failure_is_reported_in_its_words(self):
        upi = self.run_pages([("https://payments.jio.com/qr", "Scan QR", b"QR1"),
                              ("https://payments.jio.com/status", "Transaction failed. Please try again", None)])
        self.assertEqual(upi["state"], "failed")
        self.assertIn("Transaction failed", upi["detail"])


class BulkUpiTests(unittest.TestCase):
    def setUp(self):
        os.environ["AUTOMATION_ORDERS_LOG"] = str(TEST_LOG)
        tests_support.reset_order_store(TEST_LOG)
        self.engine = ENGINES["flipkart"]

    def tearDown(self):
        self.engine.state["upi"] = None
        tests_support.reset_order_store(TEST_LOG)

    def runner(self, results):
        """Each order ends at the QR; a moment later the 'watcher' reports the given result."""
        calls = []

        def run(engine, brand_key, req, tag):
            calls.append(tag)
            result = results.pop(0)
            engine.final_approved = True
            engine.state["status"] = "awaiting_upi_qr"
            engine.state["notification"] = {"reason": "UPI QR is on screen"}
            engine.state["upi"] = {"state": "waiting"}

            def later():
                time.sleep(0.05)
                engine.state["upi"] = {"state": result, "order_id": "OD100000000000000007" if result == "paid" else "",
                                       "detail": "Payment received." if result == "paid" else "QR expired."}
                engine.state["status"] = "completed" if result == "paid" else "error"

            threading.Thread(target=later, daemon=True).start()
            return "awaiting_upi_qr"

        run.calls = calls
        return run

    def start(self, results, total):
        plan = bulk_runner.plan_orders(total, 1, [1])
        batch = bulk_runner.new_batch("Flipkart", "Phone", total, 1, [1], "upi", 0, len(plan))
        reqs = [{"account": o["account"], "quantity": o["quantity"], "product_name": "Phone", "_index": o["index"]}
                for o in plan]
        run = self.runner(results)
        t = threading.Thread(target=bulk_runner.run_batch, args=(self.engine, "flipkart", batch, reqs),
                             kwargs={"run_order": run, "sleep": lambda s: time.sleep(0.005)})
        t.start()
        return batch, run, t

    def test_paid_orders_continue_without_resume(self):
        batch, run, t = self.start(["paid", "paid"], total=2)
        t.join(10)
        self.assertEqual(batch["status"], "completed")
        self.assertEqual([u["status"] for u in bulk_runner.items(batch["id"])], ["CONFIRMED", "CONFIRMED"])
        self.assertEqual(bulk_runner.items(batch["id"])[0]["order_id"], "OD100000000000000007")

    def test_unpaid_order_pauses_with_the_reason(self):
        batch, run, t = self.start(["expired", "paid"], total=2)
        for _ in range(400):
            if batch["status"] == "paused":
                break
            time.sleep(0.01)
        self.assertEqual(batch["status"], "paused")
        self.assertIn("not paid", batch["message"])
        self.assertEqual(len(run.calls), 1)
        batch["_stop"].set()
        t.join(5)
        self.assertEqual(bulk_runner.items(batch["id"])[0]["status"], "FAILED")


if __name__ == "__main__":
    unittest.main()
