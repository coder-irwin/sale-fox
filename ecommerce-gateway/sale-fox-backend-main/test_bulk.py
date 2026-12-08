"""Tests for bulk purchasing. Fake order functions only: the real store pipelines are patched to
FAIL the test if they are ever called, so no browser is opened and no order can be placed."""

import tests_support  # noqa: F401  (API token for the Flask test client)
import os
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
TEST_LOG = HERE / "data" / "orders" / "_test_orders_bulk.csv"
TEST_ACCOUNTS = HERE / "data" / "_test_accounts_bulk.json"
os.environ["AUTOMATION_ORDERS_LOG"] = str(TEST_LOG)

from app import app  # noqa: E402
import bulk_runner  # noqa: E402
import order_log  # noqa: E402
import unified_automation as ua  # noqa: E402

NEVER = AssertionError("A REAL checkout pipeline was called in a test!")
REAL_PIPELINES = ("run_flipkart_pipeline", "run_croma_pipeline", "run_generic_store_pipeline", "run_apple_pipeline")


def fake_orders(outcomes):
    """run_order replacement: returns outcomes in sequence and records calls."""
    calls = []

    def run_order(engine, brand_key, req, tag):
        calls.append((req["account"], req["quantity"], tag))
        status = outcomes[len(calls) - 1] if len(calls) <= len(outcomes) else "completed"
        if callable(status):
            status = status()
        engine.state["status"] = status
        engine.state["notification"] = {"reason": f"fake order {len(calls)} -> {status}"}
        return status

    run_order.calls = calls
    return run_order


def make_batch(engine, total, per_order, accounts, pause=0):
    plan = bulk_runner.plan_orders(total, per_order, accounts)
    batch = bulk_runner.new_batch(engine.brand, "Vivo T4 Lite", total, per_order, accounts, "cod", pause, len(plan))
    reqs = [{"account": o["account"], "quantity": o["quantity"], "product_name": "Vivo T4 Lite", "_index": o["index"]}
            for o in plan]
    return batch, reqs


class BulkTests(unittest.TestCase):
    def setUp(self):
        os.environ["AUTOMATION_ORDERS_LOG"] = str(TEST_LOG)
        os.environ["AUTOMATION_ACCOUNTS_FILE"] = str(TEST_ACCOUNTS)
        TEST_ACCOUNTS.parent.mkdir(parents=True, exist_ok=True)
        TEST_ACCOUNTS.write_text('{"flipkart": [{"account": 1, "email": "a@rediffmail.com"}, '
                                 '{"account": 2, "email": "b@rediffmail.com"}]}', encoding="utf-8")
        tests_support.reset_order_store(TEST_LOG)
        self.guards = [patch.object(ua, name, side_effect=NEVER) for name in REAL_PIPELINES]
        for guard in self.guards:
            guard.start()
        app.config.update(TESTING=True)
        self.client = tests_support.use_authed_client(app).test_client()
        self.engine = ua.ENGINES["flipkart"]
        with self.engine.lock:
            self.engine.state["status"] = "idle"
        self.engine.bulk = None

    def tearDown(self):
        for guard in self.guards:
            guard.stop()
        self.engine.bulk = None
        with self.engine.lock:
            self.engine.state["status"] = "idle"
        tests_support.reset_order_store(TEST_LOG)
        TEST_ACCOUNTS.unlink(missing_ok=True)
        for old in TEST_LOG.parent.glob("_test_orders_bulk_old_*.csv"):
            old.unlink()

    # ------------------------------------------------------------ planning
    def test_plan_splits_units_and_rotates_profiles(self):
        plan = bulk_runner.plan_orders(100, 10, [1])
        self.assertEqual((len(plan), sum(o["quantity"] for o in plan)), (10, 100))
        self.assertEqual([o["quantity"] for o in bulk_runner.plan_orders(25, 10, [1])], [10, 10, 5])
        self.assertEqual([o["account"] for o in bulk_runner.plan_orders(7, 1, [1, 2, 3])], [1, 2, 3, 1, 2, 3, 1])
        self.assertEqual([o["index"] for o in bulk_runner.plan_orders(3, 1, [1])], [1, 2, 3])

    # ------------------------------------------------------------ running
    def test_all_orders_confirmed(self):
        batch, reqs = make_batch(self.engine, 25, 10, [1, 2], pause=1)
        sleeps = []
        run = fake_orders(["completed"] * 3)
        bulk_runner.run_batch(self.engine, "flipkart", batch, reqs, run_order=run, sleep=sleeps.append)
        self.assertEqual(batch["status"], "completed")
        self.assertEqual((batch["orders_done"], batch["units_done"]), (3, 25))
        self.assertEqual([(a, q) for a, q, _ in run.calls], [(1, 10), (2, 10), (1, 5)])
        self.assertTrue(run.calls[2][2].endswith(" 3/3"))  # batch tag for the order log
        self.assertEqual(len(sleeps), 4)  # 1s pause = 2 x 0.5s, between orders only (2 gaps)
        self.assertIsNotNone(batch["finished_at"])

    def test_stops_when_an_order_is_not_confirmed(self):
        # "awaiting_upi_qr" is not here: since 8 Dec 2026 a UPI order pauses the bulk for payment
        # (test_bulk_state.test_upi_order_pauses_bulk_until_resumed)
        for bad in ("awaiting_confirmation", "error", "cancelled"):
            with self.subTest(status=bad):
                batch, reqs = make_batch(self.engine, 50, 10, [1])
                run = fake_orders(["completed", "completed", bad])
                bulk_runner.run_batch(self.engine, "flipkart", batch, reqs, run_order=run, sleep=lambda _s: None)
                self.assertEqual(len(run.calls), 3)  # orders 4 and 5 never attempted
                # clicked-but-unconfirmed needs a person (never retried); others are plain failures
                self.assertEqual(batch["status"], "requires_review" if bad == "awaiting_confirmation" else "failed")
                self.assertEqual((batch["orders_done"], batch["units_done"]), (2, 20))
                self.assertIn("No further orders were placed", batch["message"])

    def test_stop_before_start_and_during_an_order(self):
        batch, reqs = make_batch(self.engine, 3, 1, [1])
        batch["_stop"].set()
        run = fake_orders([])
        bulk_runner.run_batch(self.engine, "flipkart", batch, reqs, run_order=run, sleep=lambda _s: None)
        self.assertEqual((batch["status"], len(run.calls)), ("stopped", 0))

        batch, reqs = make_batch(self.engine, 3, 1, [1])

        def stop_then_cancelled():
            batch["_stop"].set()
            return "cancelled"

        run = fake_orders(["completed", stop_then_cancelled])
        bulk_runner.run_batch(self.engine, "flipkart", batch, reqs, run_order=run, sleep=lambda _s: None)
        self.assertEqual((batch["status"], len(run.calls), batch["orders_done"]), ("stopped", 2, 1))

    def test_unexpected_exception_ends_batch(self):
        batch, reqs = make_batch(self.engine, 2, 1, [1])

        def boom(*_a):
            raise RuntimeError("driver crashed")

        bulk_runner.run_batch(self.engine, "flipkart", batch, reqs, run_order=boom, sleep=lambda _s: None)
        self.assertEqual(batch["status"], "failed")
        self.assertIn("driver crashed", batch["message"])

    def test_run_one_order_reserves_engine_and_tags_batch(self):
        def fake_pipeline(engine, *_args):
            engine.state["status"] = "completed"

        req = ua.validate_checkout_request(self.engine, "flipkart", {
            "product_name": "Vivo T4 Lite", "payment_method": "cod", "account": 2, "quantity": 1,
        })
        with patch.object(ua, "pipeline_call", return_value=(fake_pipeline, (self.engine,))):
            self.assertEqual(bulk_runner.run_one_order(self.engine, "flipkart", req, "B-test 1/1"), "completed")
        self.assertEqual(self.engine.run_context["batch"], "B-test 1/1")
        self.assertEqual(self.engine.run_context["login_email"], "b@rediffmail.com")
        with self.engine.lock:
            self.engine.state["status"] = "running"
        self.assertEqual(bulk_runner.run_one_order(self.engine, "flipkart", req, "x"), "busy")

    # ------------------------------------------------------------ API
    def body(self, **over):
        data = {"product_name": "Vivo T4 Lite", "payment_method": "cod", "total_units": 25, "units_per_order": 10,
                "accounts": [1, 2], "confirm_bulk": True, "confirm_total_units": "25", "pause_seconds": 0}
        data.update(over)
        return data

    def test_api_refuses_bad_or_unconfirmed_requests(self):
        cases = {
            "no tick": self.body(confirm_bulk=False),
            "wrong typed total": self.body(confirm_total_units="2"),
            "too many per order": self.body(units_per_order=11),
            "zero units": self.body(total_units=0, confirm_total_units="0"),
            "too many units": self.body(total_units=501, confirm_total_units="501"),
            "bad profile": self.body(accounts=[6]),
            "duplicate profile": self.body(accounts=[1, 1]),
            "bad GST": self.body(gst_number="BADGST"),
            "UPI id malformed": self.body(payment_method="upi", upi_id="not a vpa"),
            "Net Banking without bank": self.body(payment_method="netbanking"),
            "bad pause": self.body(pause_seconds=999),
        }
        with patch.object(ua.threading, "Thread") as thread:
            for name, data in cases.items():
                with self.subTest(case=name):
                    response = self.client.post("/api/automation/flipkart/bulk/start", json=data)
                    self.assertEqual(response.status_code, 400, response.get_json())
            thread.assert_not_called()
        self.assertIn("Order 1 (profile 1)", self.client.post(
            "/api/automation/flipkart/bulk/start", json=self.body(gst_number="BADGST")).get_json()["error"])

    def test_api_runs_batch_and_reports_status(self):
        run = fake_orders(["completed"] * 3)

        class SyncThread:
            def __init__(self, target, args, daemon=True):
                self.target, self.args = target, args

            def start(self):
                self.target(*self.args, run_order=run, sleep=lambda _s: None)

        with patch.object(ua.threading, "Thread", SyncThread):
            response = self.client.post("/api/automation/flipkart/bulk/start", json=self.body())
        self.assertEqual(response.status_code, 202, response.get_json())
        self.assertEqual([o["quantity"] for o in response.get_json()["plan"]], [10, 10, 5])
        status = self.client.get("/api/automation/flipkart/bulk/status").get_json()
        self.assertEqual((status["status"], status["units_done"], status["orders_done"]), ("completed", 25, 3))
        self.assertNotIn("_stop", status)
        self.assertEqual([a for a, _q, _t in run.calls], [1, 2, 1])

    def test_api_busy_rules(self):
        with self.engine.lock:
            self.engine.state["status"] = "running"
        self.assertEqual(self.client.post("/api/automation/flipkart/bulk/start", json=self.body()).status_code, 409)
        with self.engine.lock:
            self.engine.state["status"] = "idle"
        self.engine.bulk = {"status": "running", "_stop": __import__("threading").Event()}
        single = self.client.post("/api/automation/flipkart/start",
                                  json={"product_name": "x", "payment_method": "cod"})
        self.assertEqual(single.status_code, 409)
        self.assertIn("bulk purchase is running", single.get_json()["error"])

    def test_api_stop(self):
        self.assertEqual(self.client.post("/api/automation/flipkart/bulk/stop").status_code, 409)
        batch, _ = make_batch(self.engine, 3, 1, [1])
        self.engine.bulk = batch
        with patch.object(self.engine, "stop") as engine_stop:
            with self.engine.lock:
                self.engine.state["status"] = "running"
            response = self.client.post("/api/automation/flipkart/bulk/stop")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(batch["_stop"].is_set())
        engine_stop.assert_called_once()

    # ------------------------------------------------------------ order log
    def test_order_log_batch_column_and_old_header_kept(self):
        TEST_LOG.parent.mkdir(parents=True, exist_ok=True)
        TEST_LOG.write_text("recorded_at,store\n2026-12-01 10:00:00,Amazon\n", encoding="utf-8")  # old format
        # Since 7 Dec 2026 orders live in SQLite: a legacy CSV (even with an old header) is imported once,
        # never overwritten or deleted; the batch tag is stored with the new row.
        order_log.append_order({"store": "Flipkart", "batch": "B-abc123 2/10"})
        rows = order_log.read_orders()
        self.assertEqual([(r["store"], r["batch"]) for r in rows], [("Flipkart", "B-abc123 2/10"), ("Amazon", "")])
        self.assertTrue(TEST_LOG.exists())  # legacy file kept


if __name__ == "__main__":
    unittest.main()
