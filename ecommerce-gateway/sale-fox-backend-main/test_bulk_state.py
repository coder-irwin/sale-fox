"""Bulk state machine (Phase 6): retries, idempotency, reconciliation, pause/resume, restart recovery, review.
All tests use fake order runs (no store is contacted, nothing is ordered)."""
import os
import sys
import threading
import unittest
from pathlib import Path

import tests_support

HERE = Path(__file__).resolve().parent
TEST_LOG = HERE / "data" / "_test_bulk_state.csv"
os.environ["AUTOMATION_ORDERS_LOG"] = str(TEST_LOG)
sys.path.insert(0, str(HERE / "automation"))
import bulk_runner  # noqa: E402
import order_log  # noqa: E402
from unified_automation import ENGINES  # noqa: E402


def make(total=3, per=1, accounts=(1,)):
    plan = bulk_runner.plan_orders(total, per, list(accounts))
    batch = bulk_runner.new_batch("Flipkart", "Vivo T4 Lite", total, per, list(accounts), "cod", 0, len(plan))
    reqs = [{"account": o["account"], "quantity": o["quantity"], "product_name": "Vivo T4 Lite", "_index": o["index"]}
            for o in plan]
    return batch, reqs


class Runner:
    """Fake order run. outcomes: list of (status, approved, detail, log_confirmed)."""

    def __init__(self, engine, outcomes):
        self.engine, self.outcomes, self.calls = engine, list(outcomes), []

    def __call__(self, engine, brand_key, req, tag):
        self.calls.append(tag)
        status, approved, detail, log_confirmed = self.outcomes.pop(0) if self.outcomes else ("completed", True, "ok", True)
        engine.final_approved = approved
        engine.state["status"] = status
        engine.state["error"] = detail if status == "error" else None
        engine.state["notification"] = {"reason": detail}
        if log_confirmed:
            order_log.append_order({"store": "Flipkart", "status": "Confirmed", "batch": tag, "order_id": "OD100000000000000006"})
        return status


class StateMachineTests(unittest.TestCase):
    def setUp(self):
        os.environ["AUTOMATION_ORDERS_LOG"] = str(TEST_LOG)
        tests_support.reset_order_store(TEST_LOG)
        self.engine = ENGINES["flipkart"]

    def tearDown(self):
        tests_support.reset_order_store(TEST_LOG)

    def states(self, batch):
        return [i["status"] for i in bulk_runner.items(batch["id"])]

    def test_all_confirmed_states_and_keys(self):
        batch, reqs = make(3)
        bulk_runner.run_batch(self.engine, "flipkart", batch, reqs, run_order=Runner(self.engine, []), sleep=lambda s: None)
        self.assertEqual(self.states(batch), ["CONFIRMED"] * 3)
        keys = [i["idempotency_key"] for i in bulk_runner.items(batch["id"])]
        self.assertEqual(keys, [f"{batch['id']}:{n}" for n in (1, 2, 3)])
        self.assertTrue(all(i["order_id"] for i in bulk_runner.items(batch["id"])))

    def test_recoverable_failure_before_submission_is_retried(self):
        batch, reqs = make(2)
        run = Runner(self.engine, [("error", False, "The checkout Chrome window was closed or lost during the run.", False)])
        bulk_runner.run_batch(self.engine, "flipkart", batch, reqs, run_order=run, sleep=lambda s: None)
        self.assertEqual(len(run.calls), 3)  # order 1 twice (retry), order 2 once
        self.assertEqual(self.states(batch), ["CONFIRMED", "CONFIRMED"])
        self.assertEqual(bulk_runner.items(batch["id"])[0]["attempts"], 2)

    def test_non_recoverable_failure_is_not_retried(self):
        batch, reqs = make(2)
        run = Runner(self.engine, [("error", False, "COD not available: Flipkart offers no Cash on Delivery", False)])
        bulk_runner.run_batch(self.engine, "flipkart", batch, reqs, run_order=run, sleep=lambda s: None)
        self.assertEqual((len(run.calls), batch["status"]), (1, "failed"))
        self.assertEqual(self.states(batch), ["FAILED", "PENDING"])

    def test_unknown_outcome_after_approval_is_never_retried(self):
        batch, reqs = make(2)
        run = Runner(self.engine, [("error", True, "The checkout Chrome window was closed or lost during the run.", False)])
        bulk_runner.run_batch(self.engine, "flipkart", batch, reqs, run_order=run, sleep=lambda s: None)
        self.assertEqual((len(run.calls), batch["status"]), (1, "requires_review"))
        self.assertEqual(self.states(batch), ["REQUIRES_REVIEW", "PENDING"])

    def test_rerun_never_places_a_confirmed_unit_again(self):
        batch, reqs = make(3)
        first = Runner(self.engine, [("completed", True, "ok", True), ("error", False, "COD not available", False)])
        bulk_runner.run_batch(self.engine, "flipkart", batch, reqs, run_order=first, sleep=lambda s: None)
        batch["_stop"].clear()
        second = Runner(self.engine, [])
        bulk_runner.run_batch(self.engine, "flipkart", batch, reqs, run_order=second, sleep=lambda s: None)
        self.assertEqual(len(second.calls), 2)  # unit 1 skipped (idempotent), units 2 and 3 run
        self.assertNotIn(f"{batch['id']} 1/3", second.calls)

    def test_reconciles_unit_confirmed_in_order_log(self):
        batch, reqs = make(2)
        order_log.append_order({"store": "Flipkart", "status": "Confirmed", "batch": f"{batch['id']} 1/2"})
        run = Runner(self.engine, [])
        bulk_runner.run_batch(self.engine, "flipkart", batch, reqs, run_order=run, sleep=lambda s: None)
        self.assertEqual(run.calls, [f"{batch['id']} 2/2"])
        self.assertIn("found confirmed in the order log", bulk_runner.items(batch["id"])[0]["detail"])

    def test_pause_then_resume(self):
        batch, reqs = make(2)
        batch["_pause"].set()
        run = Runner(self.engine, [])
        t = threading.Thread(target=bulk_runner.run_batch, args=(self.engine, "flipkart", batch, reqs),
                             kwargs={"run_order": run, "sleep": lambda s: threading.Event().wait(0.01)})
        t.start()
        for _ in range(100):  # wait for the runner to reach the pause (machine load varies)
            if batch["status"] == "paused":
                break
            threading.Event().wait(0.05)
        self.assertEqual((batch["status"], run.calls), ("paused", []))
        batch["_pause"].clear()
        t.join(5)
        self.assertEqual((batch["status"], len(run.calls)), ("completed", 2))

    def test_upi_order_pauses_bulk_until_resumed(self):
        # 8 Dec 2026: a UPI order (QR on screen) ended the whole bulk as "failed". Now the bulk waits for Resume.
        batch, reqs = make(total=2)
        run = Runner(self.engine, [("awaiting_upi_qr", True, "UPI QR is on screen", False),
                                   ("awaiting_upi_qr", True, "UPI QR is on screen", False)])
        t = threading.Thread(target=bulk_runner.run_batch, args=(self.engine, "flipkart", batch, reqs),
                             kwargs={"run_order": run, "sleep": lambda s: __import__("time").sleep(0.01)})
        t.start()
        for _ in range(500):
            if batch["status"] == "paused":
                break
            __import__("time").sleep(0.01)
        self.assertEqual(batch["status"], "paused")
        self.assertIn("payment step", batch["message"])
        self.assertEqual(len(run.calls), 1)
        batch["_pause"].clear()  # the person paid and pressed Resume
        for _ in range(500):
            if len(run.calls) == 2 and batch["status"] == "paused":
                break
            __import__("time").sleep(0.01)
        self.assertEqual(len(run.calls), 2)
        batch["_stop"].set()
        t.join(5)
        self.assertEqual([u["status"] for u in bulk_runner.items(batch["id"])], ["SUBMITTED", "SUBMITTED"])

    def test_rehearsal_visits_every_profile_and_orders_nothing(self):
        # Module 1 (8 Dec 2026): each order runs to its final step, is stopped there, and the batch moves on.
        import time as _t
        batch, reqs = make(total=3, accounts=(1, 2, 3))
        batch["rehearsal"] = True
        visited = []

        def run(engine, brand_key, req, tag):
            visited.append(req["account"])
            engine.state["final_pending"] = {"label": "Place Order", "total": "₹100", "approval_id": "x"}
            for _ in range(100):  # the order waits at its approval step like the real guard
                if engine.cancel_event.is_set():
                    break
                _t.sleep(0.02)
            engine.state["final_pending"] = None
            engine.state["status"] = "cancelled"
            engine.cancel_event.clear()  # begin_run clears it for the next real order
            return "cancelled"
        bulk_runner.run_batch(self.engine, "flipkart", batch, reqs, run_order=run, sleep=lambda s: None)
        self.assertEqual(visited, [1, 2, 3])
        self.assertEqual(self.states(batch), ["REHEARSED"] * 3)
        self.assertEqual(batch["status"], "rehearsed")
        self.assertFalse(self.engine.final_approved)
        self.assertEqual(batch["orders_done"], 0)  # nothing counted as ordered

    def test_cancel_marks_remaining_units_cancelled(self):
        batch, reqs = make(3)
        batch["_stop"].set()
        bulk_runner.run_batch(self.engine, "flipkart", batch, reqs, run_order=Runner(self.engine, []), sleep=lambda s: None)
        self.assertEqual(self.states(batch), ["CANCELLED"] * 3)

    def test_restart_recovery_and_review(self):
        import db
        batch, reqs = make(3)
        batch["_stop"].set()  # create job + items without running
        bulk_runner.run_batch(self.engine, "flipkart", batch, reqs, run_order=Runner(self.engine, []), sleep=lambda s: None)
        with db.transaction() as conn:  # simulate a crash mid-batch
            conn.execute("UPDATE bulk_jobs SET status='running' WHERE id=?", (batch["id"],))
            conn.execute("UPDATE bulk_items SET status='AWAITING_APPROVAL' WHERE job_id=? AND idx=1", (batch["id"],))
            conn.execute("UPDATE bulk_items SET status='APPROVED' WHERE job_id=? AND idx=2", (batch["id"],))
        self.assertEqual(bulk_runner.recover_interrupted(), 1)
        self.assertEqual(bulk_runner.load_job(batch["id"])["status"], "paused")
        self.assertEqual(self.states(batch)[:2], ["PENDING", "REQUIRES_REVIEW"])
        bulk_runner.review_item(batch["id"], 2, "not_placed")
        self.assertEqual(self.states(batch)[1], "PENDING")
        with self.assertRaises(ValueError):
            bulk_runner.review_item(batch["id"], 1, "confirmed")  # only units needing review


class BulkApiTests(unittest.TestCase):
    def setUp(self):
        os.environ["AUTOMATION_ORDERS_LOG"] = str(TEST_LOG)
        tests_support.reset_order_store(TEST_LOG)
        from app import app
        self.client = tests_support.use_authed_client(app).test_client()
        ENGINES["flipkart"].bulk = None

    def tearDown(self):
        tests_support.reset_order_store(TEST_LOG)

    def test_pause_resume_without_job(self):
        self.assertEqual(self.client.post("/api/automation/flipkart/bulk/pause").status_code, 409)
        self.assertEqual(self.client.post("/api/automation/flipkart/bulk/resume", json={}).status_code, 409)

    def test_jobs_list_and_review_validation(self):
        batch, reqs = make(2)
        batch["_stop"].set()
        bulk_runner.run_batch(ENGINES["flipkart"], "flipkart", batch, reqs, run_order=Runner(ENGINES["flipkart"], []), sleep=lambda s: None)
        jobs = self.client.get("/api/automation/flipkart/bulk/jobs").get_json()["jobs"]
        self.assertEqual(jobs[0]["id"], batch["id"])
        bad = self.client.post("/api/automation/flipkart/bulk/review", json={"job_id": batch["id"], "index": 1, "resolution": "confirmed"})
        self.assertEqual(bad.status_code, 400)  # CANCELLED unit does not need review

    def test_bulk_routes_need_auth(self):
        from flask.testing import FlaskClient
        from app import app
        app.test_client_class = FlaskClient
        raw = app.test_client()
        for path in ("/api/automation/flipkart/bulk/pause", "/api/automation/flipkart/bulk/resume", "/api/automation/flipkart/bulk/review"):
            self.assertEqual(raw.post(path, json={}, base_url="http://127.0.0.1:5077").status_code, 401)


if __name__ == "__main__":
    unittest.main()
