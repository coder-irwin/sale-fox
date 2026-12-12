"""Store's own words + plans learned from real store answers (11 Dec 2026). Temporary files only; no store contacted."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "automation"))

import tests_support  # noqa: F401,E402

HTML = """<html><body><div id=list>
 <div class=opt><div>UPI</div><div>Pay by any UPI app</div></div>
 <div class=opt><div>Net Banking</div></div>
 <div class=opt><div>Cash on Delivery</div><span>Unavailable</span><span class=info>?</span></div>
</div><div>Total Amount ₹74,630</div>
<script>document.querySelector('.info').addEventListener('mouseenter', () => { const d = document.createElement('div');
 d.textContent = 'Cash on Delivery(CoD) is not available for this order.'; document.body.appendChild(d); });</script>
</body></html>"""


def seed(path, rows):
    now = time.time()
    out = []
    for i, row in enumerate(rows):
        store, acc, method, qty, total, ok, words = row[:7]
        product = row[7] if len(row) > 7 else "PHONE"
        out.append({"at": "2026-12-11 11:%02d:00" % i, "ts": now - 3600 + i, "store": store, "account": acc,
                    "method": method, "quantity": qty, "total": total, "ok": ok, "words": words, "product": product})
    Path(path).write_text(json.dumps(out))


AMAZON_11_DEC = [
    ("amazon", 1, "cod", 1, 11219.0, True, []), ("amazon", 1, "cod", 2, 22418.0, True, []),
    ("amazon", 1, "cod", 3, 33602.0, False, ["Unavailable for this payment"]),
    ("amazon", 2, "cod", 1, 11219.0, False, ["Unavailable for this payment"]),
    ("amazon", 2, "cod", 1, 663.0, False, ["Unavailable for this payment"], "PENDRIVE"),  # 2nd item: whole profile
]
FLIPKART_11_DEC = [
    ("flipkart", 2, "cod", 6, 63937.0, True, []), ("flipkart", 3, "cod", 5, 53309.0, True, []),
    ("flipkart", 2, "cod", 10, 106280.0, False, ["Cash on Delivery(CoD) is not available for this order."]),
    ("flipkart", 2, "upi", 10, 106280.0, False, ["UPI cannot be used for payments over ₹1,00,000."]),
]


class LearnedPlanTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / "answers.json"
        self.env = patch.dict(os.environ, {"SALEFOX_STORE_ANSWERS": str(self.path)})
        self.env.start()
        import store_rules
        self.rules = store_rules

    def tearDown(self):
        self.env.stop()

    def test_amazon_15_phones_cod_uses_what_amazon_answered(self):
        seed(self.path, AMAZON_11_DEC)
        r = self.rules.check_plan("amazon", "cod", 15, 8, [1, 2], [1, 2], 11219, rehearsal=True)
        smart = r["smart"]
        self.assertEqual([(o["account"], o["quantity"]) for o in smart["plan"]], [(1, 2)])  # not 8 + 7
        self.assertEqual(smart["shortfall"], 13)
        self.assertEqual(smart["skipped_profiles"], [2])
        text = " ".join(smart["why"] + r["warnings"])
        self.assertIn("Amazon said: “Unavailable for this payment.”", text)
        self.assertIn("₹33,602", text)

    def test_flipkart_learned_limit_beats_the_published_one(self):
        seed(self.path, FLIPKART_11_DEC)
        smart = self.rules.smart_plan("flipkart", "cod", 15, [2, 3, 4, 5], 10499)
        self.assertEqual(sum(o["quantity"] for o in smart["plan"]), 15)
        self.assertLessEqual(max(o["quantity"] for o in smart["plan"]), 9)  # under the ₹1,06,280 Flipkart refused
        self.assertEqual(smart["shortfall"], 0)
        err = self.rules.check_plan("flipkart", "upi", 10, 10, [2], [2], 10499)["errors"]
        self.assertIn("Flipkart said: “UPI cannot be used for payments over ₹1,00,000.”", " ".join(err))

    def test_published_limit_only_when_nothing_was_learned(self):
        smart = self.rules.smart_plan("amazon", "cod", 4, [1, 2], 11219)
        self.assertTrue(all(o["quantity"] <= 2 for o in smart["plan"]))
        self.assertIn("published", " ".join(smart["why"]))

    def test_one_refused_item_does_not_block_other_items(self):
        # 11 Dec 2026: Amazon profile 1 refused COD for a pen drive, then accepted a phone
        seed(self.path, [("amazon", 1, "cod", 1, 663.0, False, ["Unavailable for this payment"], "PENDRIVE"),
                         ("amazon", 1, "cod", 1, 11219.0, True, [], "PHONE"),
                         ("amazon", 1, "cod", 1, 663.0, False, ["Unavailable for this payment"], "PENDRIVE")])
        self.assertEqual(self.rules.refused_profiles("amazon", "cod", "PHONE"), {})
        self.assertEqual(self.rules.refused_profiles("amazon", "cod"), {})
        off = self.rules.refused_profiles("amazon", "cod", "PENDRIVE")
        self.assertIn("for this item", off[1])

    def test_profile_accepted_again_is_used_again(self):
        seed(self.path, AMAZON_11_DEC + [("amazon", 2, "cod", 1, 663.0, True, [])])
        self.assertEqual(self.rules.refused_profiles("amazon", "cod"), {})

    def test_all_profiles_refused_plans_nothing(self):
        seed(self.path, [("amazon", 2, "cod", 1, 663.0, False, ["Unavailable for this payment"])])
        smart = self.rules.smart_plan("amazon", "cod", 3, [2], 11219, "PHONE")
        self.assertEqual((smart["orders"], smart["shortfall"], smart["units_per_order"]), (0, 3, 0))

    def test_record_only_real_runs_and_reads_back(self):
        import store_answers
        store_answers.record("amazon", "", "cod", 1, 100.0, False, ["x"])  # no profile: ignored
        self.assertFalse(self.path.exists())
        self.assertEqual(store_answers.product_key("https://www.amazon.in/dp/B004I2N5AS?x=1"), "B004I2N5AS")
        self.assertEqual(store_answers.product_key("https://www.flipkart.com/a/p/itm9?pid=MOBHZPMCTFX3H4NM&lid=x"), "MOBHZPMCTFX3H4NM")
        store_answers.record("amazon", 1, "cod", 2, 22418.0, True)
        store_answers.record("amazon", 1, "cod", 3, 33602.0, False, ["Unavailable for this payment"])
        f = store_answers.facts("amazon", "cod")
        self.assertEqual((f["ok_max"], f["refused_min"]), (22418.0, 33602.0))


class StoreWordsTests(unittest.TestCase):
    def test_message_quotes_the_store_and_states_facts(self):
        import store_says
        engine = MagicMock()
        engine.run_context = {"account": 2, "quantity": 7}
        msg = store_says.unavailable_message(engine, "Flipkart", "Cash on Delivery",
                                             ["Unavailable", "Cash on Delivery(CoD) is not available for this order."], 74630.0)
        self.assertEqual(msg, "Cash on Delivery not available (profile 2, 7 units, order total ₹74,630). Flipkart says: "
                              "“Cash on Delivery(CoD) is not available for this order.” Nothing was ordered; "
                              "try fewer units per order, another profile, or another payment method.")
        self.assertEqual(engine.run_context["store_says"]["words"][-1], "Cash on Delivery(CoD) is not available for this order.")

    def test_engine_records_the_refusal(self):
        import threading
        from unified_automation import AutomationEngine
        path = Path(tempfile.mkdtemp()) / "answers.json"
        engine = AutomationEngine.__new__(AutomationEngine)
        engine.brand, engine.lock, engine.state = "Flipkart", threading.Lock(), {"logs": []}
        engine.cancel_event, engine.driver = threading.Event(), None
        engine.run_context = {"account": 2, "quantity": 7, "store_says": {"method": "Cash on Delivery", "total": 74630.0,
                                                                          "words": ["Cash on Delivery(CoD) is not available for this order."]}}
        with patch.dict(os.environ, {"SALEFOX_STORE_ANSWERS": str(path)}), \
                patch.object(AutomationEngine, "log"), patch.object(AutomationEngine, "record_order"):
            engine.handle_pipeline_error(RuntimeError("Cash on Delivery not available (profile 2, 7 units). Flipkart says: “x.”"))
            rows = json.loads(path.read_text())
        self.assertEqual((rows[0]["store"], rows[0]["account"], rows[0]["ok"], rows[0]["total"]), ("flipkart", 2, False, 74630.0))
        self.assertIn("Flipkart says:", engine.state["error"])  # not rewritten into our own wording

    def test_cod_advance_is_quoted_and_never_paid(self):
        import store_says
        driver = MagicMock()
        driver.execute_script.return_value = ("Cash on Delivery\nPay ₹250 as advance and balance amount as Cash on delivery\n"
                                              "Pay ₹250 online as advance now, and the rest ₹10,378 on delivery.\nPay ₹250 advance")
        self.assertEqual(store_says.advance_words(driver), ["Pay ₹250 online as advance now, and the rest ₹10,378 on delivery."])
        from payment_systems.flipkart_payment import FlipkartPaymentSystem
        s = FlipkartPaymentSystem.__new__(FlipkartPaymentSystem)
        engine = MagicMock()
        engine.run_context = {"account": 1, "quantity": 1}
        with patch.object(FlipkartPaymentSystem, "ensure_checkout_payment_page"), \
                patch.object(FlipkartPaymentSystem, "_select_cash_on_delivery", return_value=False), \
                patch.object(FlipkartPaymentSystem, "_click_cod_confirm") as place, \
                patch("store_says.option_unavailable", return_value=None), self.assertRaises(RuntimeError) as ctx:
            s.process_payment(driver, engine, "phone", "cod")
        place.assert_not_called()  # the advance (a real online payment) is never paid by the bot
        self.assertIn("needs an online advance", str(ctx.exception))
        self.assertIn("Flipkart says: \u201cPay ₹250 online as advance now", str(ctx.exception))

    @unittest.skipUnless(os.environ.get("SALEFOX_E2E") == "1", "headless Chrome (set SALEFOX_E2E=1)")
    def test_reads_unavailable_option_and_its_help_bubble_only(self):
        import store_says
        from selenium import webdriver
        page = Path(tempfile.mkdtemp()) / "pay.html"
        page.write_text(HTML, encoding="utf-8")
        o = webdriver.ChromeOptions()
        o.add_argument("--headless=new")
        d = webdriver.Chrome(options=o)
        try:
            d.get(page.as_uri())
            self.assertIsNone(store_says.option_unavailable(d, "UPI"))  # COD's "Unavailable" next to it is not UPI's
            self.assertIsNone(store_says.option_unavailable(d, "Net ?Banking"))
            self.assertEqual(store_says.option_unavailable(d, "cash on delivery"),
                             ["Unavailable", "Cash on Delivery(CoD) is not available for this order."])
            self.assertEqual(store_says.page_total(d), 74630.0)
        finally:
            d.quit()


if __name__ == "__main__":
    unittest.main()
