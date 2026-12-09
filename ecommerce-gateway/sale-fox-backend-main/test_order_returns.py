"""order_returns: Return button for delivered orders (9 Dec 2026). The store window is mocked; nothing is opened."""
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "automation"))

import order_returns  # noqa: E402

ROW = {"store": "Amazon", "order_id": "402-1234567-1234567", "account": "2", "recorded_at": "2026-12-09 10:00:00",
       "status": "Confirmed", "status_title": "", "details": ""}


class ReturnTests(unittest.TestCase):
    def engine(self, status="idle"):
        e = MagicMock()
        e.state = {"status": status}
        e.lock = MagicMock()
        e.driver = None
        return e

    def run_open(self, row, engine, stage=""):
        with patch("order_tracking.load", return_value={row["order_id"]: {"stage": stage}}), \
                patch("unified_automation.get_engine", return_value=engine), \
                patch.object(order_returns, "update_order") as upd:
            return order_returns.open_return_page(row), upd

    def test_not_delivered_is_refused(self):
        for stage in ("", "Shipped", "Not delivered", "Undelivered"):
            with self.assertRaises(ValueError):
                self.run_open(ROW, self.engine(), stage=stage)

    def test_delivered_opens_the_order_in_the_profile_window(self):
        engine = self.engine()
        result, upd = self.run_open(ROW, engine, stage="Delivered on 12 Dec")
        self.assertEqual(result["status"], "opened")
        engine.launch_browser.assert_called_once_with(
            2, initial_url="https://www.amazon.in/gp/your-account/order-details?orderID=402-1234567-1234567")
        self.assertTrue(engine.show_browser)
        upd.assert_called_once()

    def test_busy_store_and_unknown_store(self):
        with self.assertRaises(RuntimeError):
            self.run_open(ROW, self.engine(status="running"), stage="Delivered")
        with self.assertRaises(ValueError):
            self.run_open({**ROW, "store": "Myntra"}, self.engine(), stage="Delivered")

    def test_api_route(self):
        import tests_support
        from app import app
        app.config.update(TESTING=True)
        client = tests_support.use_authed_client(app).test_client()
        with patch("app.read_orders", return_value=[ROW]), \
                patch.object(order_returns, "open_return_page", return_value={"status": "opened"}) as opener:
            r = client.post("/api/orders/return", json={"store": "Amazon", "recorded_at": ROW["recorded_at"]})
            self.assertEqual(r.status_code, 200)
            opener.assert_called_once()
            self.assertEqual(client.post("/api/orders/return", json={"store": "Amazon", "recorded_at": "x"}).status_code, 404)


if __name__ == "__main__":
    unittest.main()
