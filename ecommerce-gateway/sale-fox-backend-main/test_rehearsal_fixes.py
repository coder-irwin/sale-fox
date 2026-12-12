"""Fixes from the 10 Dec 2026 rehearsal report (analysis/rehearsal_2026-12-10/REPORT.md), B1-B11.
Store texts below are the ones seen live that day. No store is contacted."""
import os
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "automation"))

import review_guard  # noqa: E402
import store_rules  # noqa: E402


class B1QuantityTotalTests(unittest.TestCase):
    def test_checkout_quantity_mismatch(self):
        reliance = "My Bag (1 Item) Kratos Tune Type-C Wired Earphones, White ₹339.00 Qty: 1 FREE Delivery Total ₹339"
        self.assertIn("shows quantity 1, but this order is for 2", review_guard.quantity_mismatch(reliance, 2))
        self.assertIsNone(review_guard.quantity_mismatch(reliance, 1))
        self.assertIsNone(review_guard.quantity_mismatch("Quantity is 2", 2))
        self.assertIsNone(review_guard.quantity_mismatch("Urbn cable 1 Unit Powered by Reliance digital", 2))  # pack size
        self.assertIsNone(review_guard.quantity_mismatch("Qty: 1 ... Qty: 2", 2))  # two items: not decidable

    def test_total_far_below_plan_is_flagged(self):
        self.assertIn("QUANTITY CHECK", review_guard.price_jump(339, 2, 339))
        self.assertIsNone(review_guard.price_jump(339, 2, 678))
        self.assertIsNone(review_guard.price_jump(339, 1, 339))
        self.assertIn("PRICE CHECK", review_guard.price_jump(339, 1, 900))

    def test_pause_stops_before_approval_on_mismatch(self):
        engine = MagicMock()
        engine.run_context = {"quantity": 2}
        engine.state = {}
        engine.lock = threading.Lock()
        original = MagicMock()

        def run(command, params):
            script = params.get("script", "")
            if "innerText.slice(0, 30000)" in script:
                return {"value": "Kratos Qty: 1 Total ₹339"}
            if "location" in script or "_TOTAL" in script:
                return {"value": ""}
            return {"value": "https://www.reliancedigital.in/checkout"}
        original.side_effect = run
        with self.assertRaises(RuntimeError) as ctx:
            review_guard._pause_for_approval(engine, MagicMock(), original, "Pay Now")
        self.assertIn("QUANTITY CHECK", str(ctx.exception))
        self.assertIsNone(engine.state.get("final_pending"))


class B11SingleRehearsalTests(unittest.TestCase):
    def test_single_rehearsal_stops_by_itself(self):
        from unified_automation import AutomationCancelled
        engine = MagicMock()
        engine.run_context = {"quantity": 1, "rehearsal": True, "batch": ""}
        engine.state = {}
        engine.lock = threading.Lock()
        engine.brand = "Flipkart"
        engine.cancel_event = threading.Event()
        original = MagicMock(side_effect=lambda c, p: {"value": "Place Order Total ₹159" if "innerText" in p.get("script", "") else ""})
        with patch.object(review_guard.time, "sleep"), self.assertRaises(AutomationCancelled):
            review_guard._pause_for_approval(engine, MagicMock(), original, "Place Order")
        self.assertEqual(engine.state["notification"]["status"], "Rehearsal passed")
        self.assertTrue(engine.cancel_event.is_set())


class B2CardCheckInBulkTests(unittest.TestCase):
    def test_card_check_counts_as_rehearsed_and_batch_goes_on(self):
        import tests_support
        import bulk_runner
        import unified_automation as ua
        log = Path(__file__).resolve().parent / "data" / "orders" / "_test_orders_cardcheck.csv"
        with patch.dict(os.environ, {"AUTOMATION_ORDERS_LOG": str(log)}):
            tests_support.reset_order_store(log)
            engine = ua.ENGINES["flipkart"]
            calls = []

            def run_order(eng, brand_key, req, tag):
                calls.append(req["account"])
                eng.state["status"] = "cancelled"
                eng.state["notification"] = {"status": "Card check passed", "reason": "CARD CHECK PASSED: form on screen"}
                return "cancelled"
            plan = bulk_runner.plan_orders(2, 1, [1, 2])
            batch = bulk_runner.new_batch("Flipkart", "cable", 2, 1, [1, 2], "cards", 0, len(plan))
            reqs = [{"account": o["account"], "quantity": 1, "product_name": "cable", "_index": o["index"]} for o in plan]
            try:
                bulk_runner.run_batch(engine, "flipkart", batch, reqs, run_order=run_order, sleep=lambda _s: None)
            finally:
                with engine.lock:
                    engine.state["status"] = "idle"
                tests_support.reset_order_store(log)
                log.unlink(missing_ok=True)
        self.assertEqual(calls, [1, 2])
        self.assertEqual([r["state"] for r in batch["results"]], ["REHEARSED", "REHEARSED"])


class B3JioMartCartReadyTests(unittest.TestCase):
    def test_waits_for_items_or_empty_message(self):
        from unified_automation import _jiomart_cart_ready
        card = MagicMock()
        card.is_displayed.return_value = True
        driver = MagicMock()
        reads = {"n": 0}

        def find(_by, _css):
            reads["n"] += 1
            return [card] if reads["n"] > 4 else []  # items appear after a few looks (2-4 s live)
        driver.find_elements.side_effect = find
        driver.execute_script.return_value = "Cart | Recommended for you"
        with patch("unified_automation.time.sleep"):
            self.assertEqual(_jiomart_cart_ready(driver), 1)
        empty = MagicMock()
        empty.find_elements.return_value = []
        empty.execute_script.return_value = "Cart | Your cart is empty! | It's a nice day to buy"
        with patch("unified_automation.time.sleep"):
            self.assertEqual(_jiomart_cart_ready(empty), 0)


class B4B5AmazonTests(unittest.TestCase):
    def system(self):
        from payment_systems.amazon_payment import AmazonPaymentSystem
        return AmazonPaymentSystem()

    def test_prime_upsell_only_no_thanks(self):
        s = self.system()
        no_thanks = MagicMock()
        no_thanks.text = "No Thanks"
        driver = MagicMock()
        driver.execute_script.side_effect = lambda js, *a: no_thanks if "noThanksCtaButtonId" in js else None
        engine = MagicMock()
        with patch("payment_systems.amazon_payment.time.sleep"):
            self.assertTrue(s._decline_prime_upsell(driver, engine))
        touched = [c.args[1] for c in driver.execute_script.call_args_list if len(c.args) > 1]
        self.assertEqual(touched[0], no_thanks)  # the decline control is the one scrolled to and clicked
        engine3 = MagicMock()
        engine3.run_context = {"prime_declines": 3}  # a 4th time: stop instead of looping
        with patch("payment_systems.amazon_payment.time.sleep"), self.assertRaises(RuntimeError):
            s._decline_prime_upsell(driver, engine3)
        join = MagicMock()
        join.text = "Join Prime Lite"
        driver2 = MagicMock()
        driver2.execute_script.side_effect = lambda js, *a: join if "noThanksCtaButtonId" in js else None
        with self.assertRaises(RuntimeError):
            s._decline_prime_upsell(driver2, engine)
        driver3 = MagicMock()
        driver3.execute_script.return_value = "UPSELL_WITHOUT_DECLINE"
        with self.assertRaises(RuntimeError):
            s._decline_prime_upsell(driver3, engine)
        driver4 = MagicMock()
        driver4.execute_script.return_value = None
        self.assertFalse(s._decline_prime_upsell(driver4, engine))

    def test_cod_unavailable_stops_at_once_with_the_reason(self):
        s = self.system()
        driver = MagicMock()
        driver.execute_script.side_effect = lambda js, *a: True if "unavailable" in js else None
        engine = MagicMock()
        engine.run_context = {"account": 2, "quantity": 1}
        with patch.object(s, "_click_label") as click, self.assertRaises(RuntimeError) as ctx:
            s._pay_cod(driver, engine, "cable")
        click.assert_not_called()
        # 11 Dec 2026: Amazon's own words + the order facts, no guessed cause
        self.assertIn("Cash on Delivery not available (profile 2, 1 unit)", str(ctx.exception))
        self.assertIn("Amazon says: \u201cUnavailable for this payment.\u201d", str(ctx.exception))
        self.assertNotIn("often because", str(ctx.exception))

    def test_cod_unavailable_message_kept_by_the_error_handler(self):
        from unified_automation import AutomationEngine
        engine = AutomationEngine.__new__(AutomationEngine)
        engine.brand = "Amazon"
        engine.lock = threading.Lock()
        engine.state = {"logs": []}
        engine.cancel_event = threading.Event()
        engine.run_context = {}
        engine.driver = None
        with patch.object(AutomationEngine, "log"), patch.object(AutomationEngine, "record_order"):
            engine.handle_pipeline_error(RuntimeError(
                "Cash on Delivery not available (profile 2, 1 unit). Amazon says: \u201cUnavailable for this payment.\u201d "
                "Nothing was ordered."))
        self.assertIn("Amazon says: \u201cUnavailable for this payment.\u201d", engine.state["error"])
        self.assertNotIn("offers no Cash on Delivery", engine.state["error"])


class B6B8MessageTests(unittest.TestCase):
    def test_croma_no_address_text(self):
        import re
        text = "Shipping Address | Add Address | Looks like there’s no billing address. | click here to add a new address"
        self.assertTrue(re.search(r"looks like there.{1,3}s no .{0,20}address", text, re.I))

    def test_raw_browser_errors_become_plain(self):
        from unified_automation import AutomationEngine
        for raw, expect in (("Message: timeout: Timed out receiving message from renderer: 44.986\n  (Session info)", "stopped responding"),
                            ("Message: unknown error: net::ERR_NAME_NOT_RESOLVED\n  (Session info)", "Network problem")):
            engine = AutomationEngine.__new__(AutomationEngine)
            engine.brand = "Croma"
            engine.lock = threading.Lock()
            engine.state = {"logs": []}
            engine.cancel_event = threading.Event()
            engine.run_context = {}
            engine.driver = None
            with patch.object(AutomationEngine, "log"), patch.object(AutomationEngine, "record_order"):
                engine.handle_pipeline_error(RuntimeError(raw))
            self.assertIn(expect, engine.state["error"])
            self.assertNotIn("Session info", engine.state["error"])
        import bulk_runner
        self.assertTrue(bulk_runner.RECOVERABLE.search("The Croma page stopped responding"))
        self.assertTrue(bulk_runner.RECOVERABLE.search("Network problem while opening JioMart"))


class B9StoreRulesTests(unittest.TestCase):
    def check(self, *a, **k):
        return store_rules.check_plan(*a, **k)

    def test_impossible_plans_are_errors(self):
        self.assertTrue(any("no Cash on Delivery" in e for e in self.check("croma", "cod", 2, 1, [1], [1, 2], 199)["errors"]))
        self.assertTrue(any("at most 1 unit per order" in e for e in self.check("croma", "upi", 4, 2, [1, 2], [1, 2], 199)["errors"]))
        self.assertTrue(any("at most 3 units" in e for e in self.check("jiomart", "cod", 8, 4, [1, 2], [1, 2], 199)["errors"]))
        self.assertTrue(any("not set up" in e for e in self.check("reliance", "upi", 4, 2, [1, 2], [1], 339)["errors"]))
        self.assertTrue(any("one Cash on Delivery order" in e for e in self.check("amazon", "cod", 10, 1, [1, 2], [1, 2], 127)["errors"]))
        # the same Amazon plan as a rehearsal is allowed (warning only)
        r = self.check("amazon", "cod", 10, 1, [1, 2], [1, 2], 127, rehearsal=True)
        self.assertEqual(r["errors"], [])
        self.assertTrue(r["warnings"])

    def test_warnings_with_the_store_reason(self):
        self.assertTrue(any("2+ units" in w for w in self.check("amazon", "cod", 4, 2, [1, 2], [1, 2], 127)["warnings"]))
        self.assertTrue(any("reliable only at 1" in w for w in self.check("jiomart", "cod", 4, 2, [1, 2], [1, 2], 199)["warnings"]))
        self.assertTrue(any("under ₹1,000" in w for w in self.check("reliance", "cod", 2, 1, [1], [1], 339)["warnings"]))
        self.assertTrue(any("net banking" in w for w in self.check("flipkart", "netbanking", 2, 1, [1, 2], [1, 2], 159)["warnings"]))
        self.assertEqual(self.check("flipkart", "cod", 25, 5, [1, 2, 3, 4, 5], [1, 2, 3, 4, 5], 159)["errors"], [])

    def test_smart_plans(self):
        s = store_rules.smart_plan("flipkart", "cod", 25, [1, 2, 3, 4, 5], 159)
        self.assertEqual([(o["account"], o["quantity"]) for o in s["plan"]], [(1, 5), (2, 5), (3, 5), (4, 5), (5, 5)])
        s = store_rules.smart_plan("flipkart", "upi", 7, [1, 2, 3], 159)
        self.assertEqual([o["quantity"] for o in s["plan"]], [3, 2, 2])
        s = store_rules.smart_plan("croma", "upi", 4, [1, 2], 199)
        self.assertEqual((s["units_per_order"], s["orders"]), (1, 4))
        s = store_rules.smart_plan("amazon", "cod", 10, [1, 2], 127)  # cheap item: 1 per order, one COD order per profile
        self.assertEqual((s["covered"], s["shortfall"]), (2, 8))
        self.assertTrue(any("need UPI" in w for w in s["why"]))
        s = store_rules.smart_plan("amazon", "cod", 6, [1, 2], 15000)  # phones: ₹30,000 per COD order (11 Dec 2026:
        self.assertEqual([(o["account"], o["quantity"]) for o in s["plan"]], [(1, 2), (2, 2)])  # ₹33,602 was refused)
        self.assertEqual(s["shortfall"], 2)
        s = store_rules.smart_plan("jiomart", "cod", 3, [1, 2], 199)
        self.assertEqual(s["units_per_order"], 1)


class B9ApiTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "accounts.json").write_text('{"croma": [{"account": 1, "email": "9876543210"}, {"account": 2, "email": "9876543211"}],'
                                                ' "reliance": [{"account": 1, "email": "9876543210"}]}')
        self.env = patch.dict(os.environ, {"AUTOMATION_ACCOUNTS_FILE": str(self.tmp / "accounts.json")})
        self.env.start()
        import tests_support
        from app import app
        app.config.update(TESTING=True)
        self.client = tests_support.use_authed_client(app).test_client()

    def tearDown(self):
        self.env.stop()

    def test_check_route_and_start_agree(self):
        body = {"payment_method": "upi", "total_units": 4, "units_per_order": 2, "accounts": [1, 2], "expected_price": 199}
        r = self.client.post("/api/automation/croma/bulk/check", json=body).get_json()
        self.assertTrue(r["errors"])
        self.assertEqual(r["smart"]["units_per_order"], 1)
        start = self.client.post("/api/automation/croma/bulk/start", json={**body, "product_name": "cable", "confirm_bulk": True,
                                                                           "confirm_total_units": "4", "rehearsal": True})
        self.assertEqual(start.status_code, 400)
        self.assertIn("at most 1 unit per order", start.get_json()["error"])
        r = self.client.post("/api/automation/reliance/bulk/check", json={**body, "accounts": [1, 2]}).get_json()
        self.assertTrue(any("not set up" in e for e in r["errors"]))
        self.assertEqual(self.client.get("/api/store-rules").get_json()["stores"]["croma"]["max_per_order"], 1)


if __name__ == "__main__":
    unittest.main()
