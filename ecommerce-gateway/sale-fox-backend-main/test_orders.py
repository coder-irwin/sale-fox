"""Tests for the order-tracking log. No browser is opened and no order is placed."""

import tests_support  # noqa: F401  (API token for the Flask test client)
import os
os.environ.setdefault("AUTOMATION_CHECKOUT_DISABLED", "")  # tests also cover Croma's checkout code
import unittest
from pathlib import Path
from unittest.mock import patch

TEST_LOG = Path(__file__).resolve().parent / "data" / "orders" / "_test_orders.csv"
os.environ["AUTOMATION_ORDERS_LOG"] = str(TEST_LOG)

from app import app  # noqa: E402  (env var must be set first)
import order_log  # noqa: E402
from unified_automation import ENGINES, AutomationEngine  # noqa: E402


class OrderLogTests(unittest.TestCase):
    def setUp(self):
        os.environ["AUTOMATION_ORDERS_LOG"] = str(TEST_LOG)  # other test modules may change it
        tests_support.reset_order_store(TEST_LOG)
        app.config.update(TESTING=True)
        self.client = tests_support.use_authed_client(app).test_client()

    def tearDown(self):
        tests_support.reset_order_store(TEST_LOG)

    def _engine(self):
        engine = AutomationEngine("Flipkart", "https://www.flipkart.com/", "flipkart_profiles")
        engine.run_context = {
            "account": 2, "product_name": "Vivo T4 Lite", "product_url": "https://www.flipkart.com/x",
            "quantity": 3, "payment_method": "cod", "gst_number": "07ABCDE1234F1Z2", "recorded": False,
        }
        return engine

    def test_reused_order_id_is_not_a_new_confirmation(self):
        # 7 Dec 2026: Amazon created no new order, yet the bot reported the earlier order's ID as "confirmed" twice
        engine = self._engine()
        with patch("unified_automation.dispatch_order_email", return_value=(False, "email off")):
            engine.finish_flow(True, "Order Confirmed (Cash on Delivery)", "Amazon order confirmed! Order ID: 404-0000000-0000005.", "COD", "AI+ Pulse 2")
            self.assertEqual(engine.state["status"], "completed")
            engine.run_context["recorded"] = False
            engine.finish_flow(True, "Order Confirmed (Cash on Delivery)", "Amazon order confirmed! Order ID: 404-0000000-0000005.", "COD", "AI+ Pulse 2")
        self.assertEqual(engine.state["status"], "awaiting_confirmation")
        self.assertIn("earlier order", engine.state["notification"]["reason"])
        confirmed = [r for r in order_log.read_orders() if r["status"] == "Confirmed"]
        self.assertEqual(len(confirmed), 1)

    def test_append_and_read_newest_first_with_order_id(self):
        order_log.append_order({"store": "Amazon", "details": "Order ID: 402-1234567-1234567 placed"})
        order_log.append_order({"store": "Flipkart", "order_id": order_log.extract_order_id("OD123456789012345678")})
        rows = order_log.read_orders()
        self.assertEqual([r["store"] for r in rows], ["Flipkart", "Amazon"])
        self.assertEqual(rows[0]["order_id"], "OD123456789012345678")
        self.assertEqual(order_log.extract_order_id("Order ID: 402-1234567-1234567"), "402-1234567-1234567")
        self.assertEqual(set(rows[0]), set(order_log.ORDER_FIELDS))

    def test_export_neutralises_spreadsheet_formulas(self):
        order_log.append_order({"store": "Croma", "product_name": "=HYPERLINK(\"http://x\")"})
        text = order_log.export_csv_text()
        self.assertIn("'=HYPERLINK", text)

    def test_finish_flow_records_once_with_run_details(self):
        engine = self._engine()
        with patch("unified_automation.dispatch_order_email", return_value=(False, "not configured")):
            engine.finish_flow(True, "Order Confirmed (Cash on Delivery)",
                               "Order successfully placed on Flipkart! Order ID: OD123456789012345678.",
                               "COD", "Vivo T4 Lite")
        # A later error in the same run must not add a second row.
        engine.handle_pipeline_error(RuntimeError("late failure"))
        rows = order_log.read_orders()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["status"], "Confirmed")
        self.assertEqual(row["order_id"], "OD123456789012345678")
        self.assertEqual(row["account"], "2")
        self.assertEqual(row["gst_number"], "07ABCDE1234F1Z2")
        self.assertEqual(row["quantity"], "3")
        self.assertEqual(row["payment_method"], "cod")

    def test_awaiting_and_failed_and_stopped_runs_are_logged(self):
        engine = self._engine()
        with patch("unified_automation.dispatch_order_email", return_value=(False, "")):
            engine.finish_flow(True, "UPI Gateway Active", "UPI request active", "UPI", "Phone",
                               status="awaiting_upi_qr")
        failed = self._engine()
        failed.handle_pipeline_error(RuntimeError("Flipkart did not reach the payment page"))
        stopped = self._engine()
        stopped.cancel_event.set()
        stopped.handle_pipeline_error(RuntimeError("closed"))
        statuses = [r["status"] for r in order_log.read_orders()]
        self.assertEqual(statuses, ["Stopped", "Failed", "Awaiting UPI payment"])

    def test_orders_api_and_csv_export(self):
        order_log.append_order({"store": "JioMart", "status": "Confirmed", "product_name": "₹ test"})
        listed = self.client.get("/api/orders")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.get_json()["count"], 1)
        exported = self.client.get("/api/orders/export.csv")
        self.assertEqual(exported.status_code, 200)
        self.assertTrue(exported.data.startswith(b"\xef\xbb\xbf"))  # UTF-8 BOM for Excel
        self.assertIn("₹ test", exported.data.decode("utf-8-sig"))
        exported.close()

    def test_start_route_stores_run_context_without_launching(self):
        engine = ENGINES["croma"]  # GST invoices are automated on Flipkart, Amazon and Croma only
        with engine.lock:
            engine.state["status"] = "idle"
        with patch("unified_automation.threading.Thread") as thread:
            response = self.client.post("/api/automation/croma/start", json={
                "product_name": "Vivo T4 Lite", "payment_method": "upi", "quantity": 1,  # Croma has no COD
                "account": 4, "gst_number": " 07ABCDE1234F1Z2 ",
            })
        self.assertEqual(response.status_code, 202)
        thread.return_value.start.assert_called_once()   # thread object created, but mocked: nothing runs
        self.assertEqual(engine.run_context["account"], 4)
        self.assertEqual(engine.run_context["gst_number"], "07ABCDE1234F1Z2")
        with engine.lock:
            engine.state["status"] = "idle"


class OrdersPiiAndEventsTests(unittest.TestCase):
    def setUp(self):
        os.environ["AUTOMATION_ORDERS_LOG"] = str(TEST_LOG)
        tests_support.reset_order_store(TEST_LOG)
        self.client = tests_support.use_authed_client(app).test_client()

    def tearDown(self):
        tests_support.reset_order_store(TEST_LOG)

    def test_summary_masks_personal_data_and_reveal_shows_it(self):
        order_log.append_order({"store": "Flipkart", "login_email": "salefox.demo3@rediffmail.com", "status": "Confirmed",
                      "delivery_address": "FLAT 1, DEMO ROAD, SAMPLE NAGAR, New Delhi, 110001",
                      "total_amount": 931.0, "unit_price": 931.0, "quantity": 1})
        row = self.client.get("/api/orders").get_json()["orders"][0]
        self.assertEqual(row["login_email"], "sa***@rediffmail.com")
        self.assertNotIn("SAMPLE NAGAR", row["delivery_address"])
        self.assertEqual((row["total_amount"], row["unit_price"]), (931.0, 931.0))
        full = self.client.get("/api/orders?reveal=1").get_json()["orders"][0]
        self.assertEqual(full["login_email"], "salefox.demo3@rediffmail.com")

    def test_event_history_per_order(self):
        row = order_log.append_order({"store": "Amazon", "status": "Awaiting confirmation"})
        order_log.update_order(row["recorded_at"], "Amazon", {"status": "Confirmed", "order_id": "404-0000000-0000006"})
        row_id = self.client.get("/api/orders").get_json()["orders"][0]["row_id"]
        events = self.client.get(f"/api/orders/{row_id}/events").get_json()["events"]
        self.assertEqual([e["event"] for e in events], ["recorded:Awaiting confirmation", "updated"])


if __name__ == "__main__":
    unittest.main()


class OrderUpdateTests(unittest.TestCase):
    def test_update_sets_order_id_and_cancelled(self):
        import tempfile
        from order_log import append_order, read_orders, update_order
        with tempfile.TemporaryDirectory(dir=str(Path(__file__).resolve().parent / "data")) as tmp:
            with patch.dict(os.environ, {"AUTOMATION_ORDERS_LOG": os.path.join(tmp, "o.csv")}):
                row = order_log.append_order({"store": "Flipkart", "status": "Awaiting confirmation", "product_name": "x"})
                order_log.update_order(row["recorded_at"], "Flipkart", {"order_id": "OD100000000000000008", "status": "Confirmed"})
                self.assertEqual(read_orders()[0]["order_id"], "OD100000000000000008")
                order_log.update_order(row["recorded_at"], "Flipkart", {"status": "Cancelled"})
                self.assertEqual(read_orders()[0]["status"], "Cancelled")
                with self.assertRaises(ValueError):
                    order_log.update_order(row["recorded_at"], "Flipkart", {"product_name": "y"})
                with self.assertRaises(ValueError):
                    order_log.update_order(row["recorded_at"], "Flipkart", {"order_id": "not-an-id"})


class CancelApiTests(unittest.TestCase):
    def test_cancel_route_refuses_unsafe_requests(self):
        import tempfile
        from app import app
        from order_log import append_order
        client = tests_support.use_authed_client(app).test_client()
        with tempfile.TemporaryDirectory(dir=str(Path(__file__).resolve().parent / "data")) as tmp:
            with patch.dict(os.environ, {"AUTOMATION_ORDERS_LOG": os.path.join(tmp, "o.csv")}):
                ok = order_log.append_order({"store": "Flipkart", "order_id": "OD100000000000000008", "status": "Confirmed", "account": "1"})
                done = order_log.append_order({"store": "Flipkart", "order_id": "OD123456789012345678", "status": "Cancelled", "account": "1",
                                     "recorded_at": "2026-12-06 00:00:01"})
                croma = order_log.append_order({"store": "Reliance Digital", "order_id": "RD1234567890", "status": "Confirmed", "recorded_at": "2026-12-06 00:00:02"})  # Reliance: no dashboard cancel yet (JioMart / Croma added 9 Dec 2026)
                none = order_log.append_order({"store": "Amazon", "status": "Failed", "recorded_at": "2026-12-06 00:00:03"})
                body = lambda r, **x: {"recorded_at": r["recorded_at"], "store": r["store"], **x}
                self.assertEqual(client.post("/api/orders/cancel", json=body(ok)).status_code, 400)            # no confirm
                self.assertEqual(client.post("/api/orders/cancel", json=body(done, confirm=True)).status_code, 400)  # already cancelled
                self.assertEqual(client.post("/api/orders/cancel", json=body(croma, confirm=True)).status_code, 400)  # store not supported
                self.assertEqual(client.post("/api/orders/cancel", json=body(none, confirm=True)).status_code, 400)   # no order id
                with patch("order_cancel.threading.Thread") as thread:
                    r = client.post("/api/orders/cancel", json=body(ok, confirm=True))
                self.assertEqual(r.status_code, 202)
                thread.return_value.start.assert_called_once()
