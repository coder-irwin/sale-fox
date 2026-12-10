"""Module 4 (8 Dec 2026): card / net-banking hand-off. No browser, no orders.

- a click that pays without 'pay' wording (Croma's bank tile) still pauses for approval (review_guard.confirm_final)
- card check (stop at the card form, nothing typed) on Flipkart, Amazon, JioMart and Croma; refused on Reliance
  (its card form comes only after 'Pay Now', where Reliance records the order)
- net banking on JioMart and Reliance (JioOnePay); bank names mapped to the stores' short names
- bank / card payments get a real window (person logs in / types the OTP); card checks and rehearsals do not
- the payment watcher also covers bank pages (no QR; 'bank page has timed out')
"""
import os
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import tests_support

HERE = Path(__file__).resolve().parent
os.environ.setdefault("AUTOMATION_CHECKOUT_DISABLED", "")
sys.path.insert(0, str(HERE / "automation"))

from app import app  # noqa: E402
import review_guard  # noqa: E402
import upi_watch  # noqa: E402
from payment_systems import PAYMENT_METHODS_BY_PLATFORM  # noqa: E402
from payment_systems.base_payment import bank_names  # noqa: E402
from unified_automation import ENGINES, begin_run  # noqa: E402

DUMMY_CARDS = HERE / "dummy_cards.json"


class ConfirmFinalTests(unittest.TestCase):
    class Driver:
        def execute(self, command, params=None):
            return {"value": "" if command != "getCurrentUrl" else "https://www.croma.com/payment"}

    def test_bank_tile_click_waits_for_approval(self):
        engine = ENGINES["croma"]
        engine.cancel_event.clear()
        engine.approval_event.clear()
        engine.run_context = {"checkout_total_text": "₹95,079.00"}
        done = {}

        def run():
            with review_guard.guarded(engine):
                review_guard.confirm_final(self.Driver(), "Pay with Net Banking · HDFC Bank")
                done["approved"] = engine.final_approved

        t = threading.Thread(target=run)
        t.start()
        for _ in range(100):
            if engine.state.get("final_pending"):
                break
            time.sleep(0.02)
        pending = engine.state.get("final_pending") or {}
        self.assertEqual(pending.get("label"), "Pay with Net Banking · HDFC Bank")
        self.assertEqual(pending.get("total"), "₹95,079.00")
        self.assertNotIn("approved", done)  # still waiting: nothing clicked yet
        engine.approval_event.set()
        t.join(5)
        self.assertTrue(done["approved"])
        engine.state["status"] = "idle"

    def test_no_pause_once_approved(self):
        engine = ENGINES["croma"]
        with review_guard.guarded(engine):
            engine.final_approved = True
            review_guard.confirm_final(self.Driver(), "Pay with Net Banking · SBI")  # returns at once
        self.assertIsNone(engine.state.get("final_pending"))


class BankNamesTests(unittest.TestCase):
    def test_common_spellings_map_to_store_names(self):
        self.assertEqual(bank_names("HDFC Bank"), ["HDFC Bank", "HDFC"])
        self.assertEqual(bank_names("State Bank of India"), ["State Bank of India", "SBI"])
        self.assertIn("PNB", bank_names("Punjab National Bank"))
        self.assertIn("Kotak", bank_names("Kotak Mahindra Bank"))
        self.assertEqual(bank_names(""), [])


class StartRulesTests(unittest.TestCase):
    def setUp(self):
        os.environ["AUTOMATION_CARDS_FILE"] = str(DUMMY_CARDS)
        app.config.update(TESTING=True)
        self.client = tests_support.use_authed_client(app).test_client()
        for engine in ENGINES.values():
            with engine.lock:
                engine.state["status"] = "idle"

    def start(self, store, **extra):
        payload = {"product_name": "Phone", "product_url": "", "quantity": 1, **extra}
        with patch("unified_automation.threading.Thread") as thread:
            response = self.client.post(f"/api/automation/{store}/start", json=payload)
        with ENGINES[store].lock:
            ENGINES[store].state["status"] = "idle"
        return response, thread

    def test_card_check_allowed_on_four_stores(self):
        for store in ("jiomart", "croma", "flipkart", "amazon"):
            response, _ = self.start(store, payment_method="cards", card_form_check=True)
            self.assertEqual(response.status_code, 202, (store, response.get_json()))

    def test_card_check_refused_on_reliance_with_reason(self):
        response, thread = self.start("reliance", payment_method="cards", card_form_check=True)
        self.assertEqual(response.status_code, 400)
        self.assertIn("Pay Now", response.get_json()["error"])
        thread.return_value.start.assert_not_called()

    def test_dummy_card_without_card_check_is_refused(self):
        response, _ = self.start("croma", payment_method="cards")
        self.assertEqual(response.status_code, 400)

    def test_netbanking_on_jiomart_and_reliance(self):
        self.assertIn("netbanking", PAYMENT_METHODS_BY_PLATFORM["jiomart"])
        self.assertIn("netbanking", PAYMENT_METHODS_BY_PLATFORM["reliance"])
        response, _ = self.start("jiomart", payment_method="netbanking")
        self.assertEqual(response.status_code, 400)  # the bank must be chosen
        response, _ = self.start("jiomart", payment_method="netbanking", bank_name="HDFC Bank")
        self.assertEqual(response.status_code, 202, response.get_json())


class PersonWindowTests(unittest.TestCase):
    def req(self, **kw):
        return {"account": 1, "product_name": "Phone", "product_url": "", "quantity": 1, "gst_number": "",
                "profile": {"email": ""}, "payment_method": "cod", **kw}

    def window_for(self, **kw):
        engine = ENGINES["jiomart"]
        with engine.lock:
            engine.state["status"] = "idle"
        self.assertTrue(begin_run(engine, self.req(**kw)))
        shown = engine.show_browser
        with engine.lock:
            engine.state["status"] = "idle"
        return shown

    def test_window_only_when_a_person_must_act(self):
        self.assertTrue(self.window_for(payment_method="netbanking", bank_name="HDFC"))
        self.assertTrue(self.window_for(payment_method="cards"))
        self.assertFalse(self.window_for(payment_method="cards", card_form_check=True))
        self.assertFalse(self.window_for(payment_method="netbanking", rehearsal=True))
        self.assertFalse(self.window_for(payment_method="upi"))
        self.assertFalse(self.window_for(payment_method="cod"))


class BankWatchTests(unittest.TestCase):
    def test_bank_watch_has_no_qr_and_times_out_as_bank(self):
        engine = ENGINES["croma"]
        engine.cancel_event.clear()
        engine.run_context = {}

        class Driver:
            window_handles = ["w"]
            current_window_handle = "w"
            current_url = "https://netbanking.example-bank.in/login"

        calls = {"qr": 0}
        orig = (upi_watch.capture_qr, upi_watch.page_text, upi_watch.POLL_SECONDS)
        upi_watch.capture_qr = lambda d: calls.__setitem__("qr", calls["qr"] + 1)
        upi_watch.page_text = lambda d: "Customer ID / User ID\nPassword\nLogin"
        upi_watch.POLL_SECONDS = 0.01
        engine.driver = Driver()
        try:
            upi_watch.start_watch(engine, kind="bank", seconds=0.2).join(5)
        finally:
            upi_watch.capture_qr, upi_watch.page_text, upi_watch.POLL_SECONDS = orig
            engine.driver = None
        upi = engine.state["upi"]
        self.assertEqual((upi["kind"], upi["state"]), ("bank", "expired"))
        self.assertIn("bank page has timed out", upi["detail"])
        self.assertEqual(calls["qr"], 0)
        self.assertEqual(engine.state["notification"]["status"], "Bank payment not completed")
        engine.state.update(status="idle", upi=None)


class HardClickTests(unittest.TestCase):
    """8 Dec 2026: a coordinate click whose point was not on the button hit nothing and was reported as clicked."""

    class Driver:
        def __init__(self, on_target):
            self.on_target, self.cdp, self.js_clicks = on_target, [], 0

        def execute_script(self, script, *args):
            if "getBoundingClientRect" in script and "elementFromPoint" not in script:
                return {"left": 100, "top": 2000, "width": 200, "height": 40}
            if "elementFromPoint" in script:
                return self.on_target
            if "click()" in script:
                self.js_clicks += 1
            return None

        def execute_cdp_cmd(self, cmd, params):
            self.cdp.append(params["type"])

    def test_point_off_target_falls_back_to_element_click(self):
        from payment_systems.base_payment import BasePaymentSystem
        d = self.Driver(on_target=False)
        self.assertTrue(BasePaymentSystem("X")._click_element_hard(d, object()))
        self.assertEqual((d.cdp, d.js_clicks), ([], 1))  # no blind mouse event; element click (guard-inspected)

    def test_point_on_target_uses_mouse_click(self):
        from payment_systems.base_payment import BasePaymentSystem
        d = self.Driver(on_target=True)
        BasePaymentSystem("X")._click_element_hard(d, object())
        self.assertEqual(d.cdp, ["mouseMoved", "mousePressed", "mouseReleased"])


class OrderIdReadingTests(unittest.TestCase):
    """9 Dec 2026: JioMart's real number was in the URL (order_id=JM6B18543401ECF970C8); the raw HTML gave '659000396728516z'."""

    class Driver:
        def __init__(self, url, text):
            self.current_url, self._text = url, text

        def find_element(self, _by, _sel):
            return type("Body", (), {"text": self._text})()

    def test_jiomart_order_id_from_success_url(self):
        from payment_systems.base_payment import BasePaymentSystem
        d = self.Driver("https://www.jiomart.com/cart/order-status?success=true&status=complete&order_id=JM6B18543401ECF970C8",
                        "Thank you! Your order is confirmed")
        with patch("payment_systems.base_payment.time.sleep"):
            self.assertEqual(BasePaymentSystem("JioMart").watch_order_confirmation(d, timeout=2), (True, "JM6B18543401ECF970C8"))

    def test_jm_shape_and_no_lowercase_garbage(self):
        import order_log
        self.assertEqual(order_log.extract_order_id("Order ID JM6B18543401ECF970C8"), "JM6B18543401ECF970C8")
        self.assertEqual(order_log.ORDER_ID_RE.search("data-x=659000396728516z"), None)



class CancelRetryTests(unittest.TestCase):
    """9 Dec 2026: 2 of 4 Flipkart cancels (and one dropped browser session) failed once and worked on retry."""

    def test_cancel_retries_once_then_succeeds(self):
        import order_cancel as oc
        calls = []

        def flaky(driver, order_id):
            calls.append(order_id)
            if len(calls) == 1:
                raise RuntimeError("Flipkart's cancellation reason form did not open.")
            return "Cancelled"

        class Eng:
            lock = threading.Lock()
            state = {"status": "idle"}

            def launch_browser(self, account):
                return object()

        with patch.dict(oc.CANCELLERS, {"Flipkart": flaky}), patch("unified_automation.get_engine", return_value=Eng()), \
                patch("order_log.update_order") as upd, patch("order_tracking.refresh"), patch("order_cancel.time.sleep"):
            oc.cancel({"store": "Flipkart", "order_id": "OD100000000000000011", "recorded_at": "x", "account": "2"})
        self.assertEqual(len(calls), 2)
        self.assertEqual(upd.call_args[0][2]["status"], "Cancelled")
        self.assertEqual(oc.jobs()["OD100000000000000011"]["state"], "done")

    def test_jiomart_and_croma_are_cancellable(self):
        import order_cancel as oc
        self.assertTrue({"JioMart", "Croma", "Flipkart", "Amazon"} <= oc.SUPPORTED)
        self.assertEqual(set(oc.CANCELLERS), {"JioMart", "Croma", "Flipkart", "Amazon"})



class DemoFixesTests(unittest.TestCase):
    """Issues seen in the 9 Dec 2026 live demo."""

    def test_guard_treats_card_pay_buttons_as_final(self):
        for label in ("Pay with credit card **0009", "Pay with debit card", "Pay with card"):
            self.assertTrue(review_guard.FINAL_RE.search(label), label)
        self.assertIsNone(review_guard.FINAL_RE.search("Add a credit or debit card"))

    def test_amazon_cod_switched_to_card_is_reported_and_never_clicked(self):
        from payment_systems.amazon_payment import AmazonPaymentSystem
        system = AmazonPaymentSystem()
        clicked = []

        class Driver:
            def execute_script(self, script, *args):
                return "Pay with credit card **0009" if "pay with" in script else ""

        class Engine:
            def log(self, *a):
                pass

        with patch.object(system, "_click_label", side_effect=lambda d, label: label in (
                "cash on delivery/pay on delivery", "use this payment method") or clicked.append(label) and False), \
                patch("payment_systems.amazon_payment.time.sleep"):
            with self.assertRaises(RuntimeError) as ctx:
                system._pay_cod(Driver(), Engine(), "cable")
        self.assertIn("switched this order from Cash on Delivery to the saved card", str(ctx.exception))
        self.assertNotIn("pay with credit card **0009", [c.lower() for c in clicked])

    def test_amazon_repeat_cod_bulk_is_refused_but_rehearsal_and_sets_allowed(self):
        os.environ["AUTOMATION_CARDS_FILE"] = str(DUMMY_CARDS)
        app.config.update(TESTING=True)
        client = tests_support.use_authed_client(app).test_client()
        engine = ENGINES["amazon"]
        base = {"product_name": "Cable", "product_url": "", "payment_method": "cod", "accounts": [1, 2],
                "confirm_bulk": True, "pause_seconds": 0}
        with engine.lock:
            engine.state["status"] = "idle"
        engine.bulk = None
        with patch("unified_automation.threading.Thread"):
            r = client.post("/api/automation/amazon/bulk/start", json={**base, "total_units": 10, "units_per_order": 1,
                                                                        "confirm_total_units": "10"})
            self.assertEqual(r.status_code, 400)
            self.assertIn("one Cash on Delivery order of the same item per profile", r.get_json()["error"])
            ok = client.post("/api/automation/amazon/bulk/start", json={**base, "total_units": 10, "units_per_order": 5,
                                                                         "confirm_total_units": "10"})
            self.assertEqual(ok.status_code, 202, ok.get_json())  # 2 orders of 5, one per profile
        engine.bulk = None
        with engine.lock:
            engine.state["status"] = "idle"

    def test_official_store_fetch_retries_once(self):
        import requests
        from scrapers import official_stores as osx
        calls = []

        class S:
            def get(self, url, timeout=None, **kw):
                calls.append(url)
                if len(calls) == 1:
                    raise requests.Timeout("slow")
                return type("R", (), {"status_code": 200, "text": "ok", "url": url})()

        with patch.object(osx, "_check"), patch.object(osx.time, "sleep"):
            osx._get(S(), "https://www.apple.com/in/x")
        self.assertEqual(len(calls), 2)


class CartQuantityTests(unittest.TestCase):
    """9 Dec 2026: JioMart's stepper updates late; Croma's cart has no quantity control."""

    class Button:
        def __init__(self, page, step):
            self.page, self.step = page, step
        def get_attribute(self, name):
            return None
        def click(self):
            self.page.pending = self.step

    class JioPage:
        def __init__(self, value, cap=10):
            self.value, self.cap, self.pending, self.reads = value, cap, 0, 0
        def execute_script(self, script, *args):
            if "cart-item__quantityControls" not in script:
                return None
            self.reads += 1
            if self.pending and self.reads % 3 == 0:  # the number changes a few reads after the click (spinner first)
                self.value = max(1, min(self.cap, self.value + self.pending)); self.pending = 0
            return {"count": 1, "value": self.value if not self.pending else None,
                    "plus": CartQuantityTests.Button(self, 1), "minus": CartQuantityTests.Button(self, -1)}

    def test_jiomart_stepper_waits_for_slow_update(self):
        import bulk_quantity as bq
        page = self.JioPage(1)
        with patch.object(bq.time, "sleep"):
            self.assertEqual(bq.set_checkout_quantity(page, "JioMart", 3, "cable"), 3)
            self.assertEqual(page.value, 3)
            self.assertEqual(bq.set_checkout_quantity(page, "JioMart", 1, "cable"), 1)

    def test_jiomart_cap_is_reported(self):
        import bulk_quantity as bq
        page = self.JioPage(1, cap=3)
        with patch.object(bq.time, "sleep"), self.assertRaises(bq.BulkQuantityError) as ctx:
            bq.set_checkout_quantity(page, "JioMart", 4, "cable")
        self.assertIn("kept the quantity at 3", str(ctx.exception))

    def test_croma_without_quantity_control_says_one_per_order(self):
        import bulk_quantity as bq
        with patch.object(bq, "_find_visible_quantity_elements", return_value=[]), patch.object(bq.time, "sleep"), \
                self.assertRaises(bq.BulkQuantityError) as ctx:
            bq.set_checkout_quantity(object(), "Croma", 2, "cable")
        self.assertIn("1 unit per order", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
