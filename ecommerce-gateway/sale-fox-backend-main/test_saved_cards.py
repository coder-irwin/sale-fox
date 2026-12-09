"""Saved cards, "both, saved first" (9 Dec 2026).

Unit tests always run. Browser tests (local pages shaped like the stores' saved-card lists, nothing contacted) need
SALEFOX_E2E=1:  SALEFOX_E2E=1 python -m unittest test_saved_cards
"""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "automation"))

from payment_systems import base_payment  # noqa: E402

E2E = os.environ.get("SALEFOX_E2E") == "1"


class LoadCardsTests(unittest.TestCase):
    def load(self, cards):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump(cards, fh)
        try:
            with patch.dict(os.environ, {"AUTOMATION_CARDS_FILE": fh.name}):
                return base_payment.load_cards()
        finally:
            os.unlink(fh.name)

    def test_last4_only_card_is_store_saved(self):
        card = self.load([{"label": "Client HDFC", "last4": "4321"}])[0]
        self.assertEqual(card["last4"], "4321")
        self.assertTrue(card["store_saved_only"])
        self.assertFalse(base_payment.card_has_full_details(card))

    def test_full_card_without_cvv_is_allowed(self):
        card = self.load([{"label": "x", "number": "4111 1111 1111 1111", "expiry": "12/30"}])[0]
        self.assertEqual(card["last4"], "1111")
        self.assertFalse(card["store_saved_only"])
        self.assertFalse(base_payment.card_has_full_details(card))  # no CVV: the person types it

    def test_number_without_expiry_or_no_digits_refused(self):
        with self.assertRaises(ValueError):
            self.load([{"number": "4111111111111111"}])
        with self.assertRaises(ValueError):
            self.load([{"label": "nothing"}])


class NotSavedTests(unittest.TestCase):
    """A card that is neither saved on the store nor fully in the local file stops with a clear message."""

    class Engine:
        run_context = {"account": 2}

        def log(self, *a):
            pass

        def raise_if_cancelled(self):
            pass

    def test_amazon(self):
        from payment_systems.amazon_payment import AmazonPaymentSystem
        system = AmazonPaymentSystem()
        with patch.object(system, "_select_saved_card", return_value=False):
            with self.assertRaises(RuntimeError) as ctx:
                system._pay_card(object(), self.Engine(), "cable", 0, {"label": "c", "last4": "4321"})
        self.assertIn("not saved on this Amazon account (profile 2)", str(ctx.exception))

    def test_jiomart_and_reliance(self):
        from payment_systems.jiomart_payment import JioMartPaymentSystem
        system = JioMartPaymentSystem()
        with patch("payment_systems.jiomart_payment.select_saved_card_generic", return_value=False):
            for store in ("JioMart", "Reliance Digital"):
                with self.assertRaises(RuntimeError) as ctx:
                    system._pay_card(object(), self.Engine(), "cable", 0, {"label": "c", "last4": "4321"}, store=store)
                self.assertIn(f"not saved on this {store} account", str(ctx.exception))

    def test_flipkart_never_types_a_card_pin(self):
        from payment_systems.flipkart_payment import FlipkartPaymentSystem
        system = FlipkartPaymentSystem()
        with patch.object(system, "_type_into") as typed, patch.object(system, "_first_input", return_value=object()):
            system._fill_card_pin_if_present(object(), {"pin": "1234", "password": "secret"})
        typed.assert_not_called()


class PersonCvvTests(unittest.TestCase):
    class Engine:
        def __init__(self):
            self.logs = []

        def log(self, msg, level="INFO"):
            self.logs.append((level, msg))

        def raise_if_cancelled(self):
            pass

    def test_waits_until_the_person_typed_3_digits(self):
        lengths = iter([0, 0, 1, 2, 3])
        engine = self.Engine()
        with patch.object(base_payment.time, "sleep"):
            base_payment.wait_for_person_cvv(object(), engine, "4321", "Amazon", length_fn=lambda d: next(lengths))
        self.assertEqual(engine.logs[0][0], "HANDOFF")
        self.assertIn("never types it", engine.logs[0][1])

    def test_times_out_with_nothing_ordered(self):
        engine = self.Engine()
        with patch.object(base_payment.time, "sleep"), self.assertRaises(RuntimeError) as ctx:
            base_payment.wait_for_person_cvv(object(), engine, "4321", "Croma", length_fn=lambda d: 0, seconds=0)
        self.assertIn("Nothing was ordered", str(ctx.exception))


SAVED_LIST = """<!doctype html><meta charset="utf-8"><body>
<h3>Saved cards</h3>
<label id="c1"><input type="radio" name="card" value="a"> HDFC Bank Credit Card •••• 9876</label>
<div id="c2" role="radio"><input type="radio" name="card" value="b"><span>ICICI Debit card ending in 4321</span></div>
<label id="c3"><input type="radio" name="card" value="c"> SBI XXXX XXXX XXXX 1111</label>
<input id="cvv" name="cvv" placeholder="CVV" maxlength="4">
</body>"""

IFRAME_PAGE = """<!doctype html><meta charset="utf-8"><body><p>Pay</p><iframe id="pay" src="/saved.html" width="600" height="300"></iframe></body>"""


@unittest.skipUnless(E2E, "browser test (set SALEFOX_E2E=1)")
class SavedCardBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
        from selenium import webdriver
        cls.dir = tempfile.mkdtemp()
        Path(cls.dir, "saved.html").write_text(SAVED_LIST, encoding="utf-8")
        Path(cls.dir, "frame.html").write_text(IFRAME_PAGE, encoding="utf-8")
        handler = lambda *a, **k: SimpleHTTPRequestHandler(*a, directory=cls.dir, **k)  # noqa: E731
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        o = webdriver.ChromeOptions()
        o.add_argument("--headless=new")
        cls.d = webdriver.Chrome(options=o)

    @classmethod
    def tearDownClass(cls):
        cls.d.quit()
        cls.server.shutdown()

    def checked(self):
        return self.d.execute_script("const r = document.querySelector('input[name=card]:checked'); return r ? r.value : null")

    def test_picks_the_card_by_last4_in_each_mask_style(self):
        for last4, value in (("9876", "a"), ("4321", "b"), ("1111", "c")):
            self.d.get(self.base + "/saved.html")
            self.assertTrue(base_payment.select_saved_card_generic(self.d, last4), last4)
            self.assertEqual(self.checked(), value, last4)

    def test_unknown_card_is_not_clicked(self):
        self.d.get(self.base + "/saved.html")
        self.assertFalse(base_payment.select_saved_card_generic(self.d, "5555"))
        self.assertIsNone(self.checked())

    def test_works_inside_a_payment_iframe_and_cvv_handover(self):
        self.d.get(self.base + "/frame.html")
        time.sleep(0.5)
        self.assertTrue(base_payment.select_saved_card_generic(self.d, "4321"))
        self.d.switch_to.frame("pay")
        self.assertEqual(self.checked(), "b")
        self.d.switch_to.default_content()
        self.assertEqual(base_payment.cvv_length_anywhere(self.d), 0)  # box found, empty
        # the person types the CVV a moment later (simulated); the app only ever reads its length
        def person():
            time.sleep(1.5)
            self.d.execute_script("document.getElementById('pay').contentDocument.getElementById('cvv').value = '123'")
        threading.Thread(target=person).start()
        engine = PersonCvvTests.Engine()
        base_payment.wait_for_person_cvv(self.d, engine, "4321", "Test", seconds=20)
        self.assertIn("CVV entered", engine.logs[-1][1])

    def test_fill_cvv_from_local_file(self):
        self.d.get(self.base + "/frame.html")
        time.sleep(0.5)
        self.assertTrue(base_payment.fill_cvv_anywhere(self.d, "456"))
        self.assertEqual(base_payment.cvv_length_anywhere(self.d), 3)


if __name__ == "__main__":
    unittest.main()
