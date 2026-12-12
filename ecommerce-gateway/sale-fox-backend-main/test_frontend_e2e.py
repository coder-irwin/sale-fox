"""Automated dashboard (frontend <-> backend) tests: real built React app in headless Chrome, real Flask app
in-process on a test port, isolated temp database / data folders, and MOCKED store responses (no store is
contacted, nothing is ordered). Run: SALEFOX_E2E=1 python -m unittest test_frontend_e2e  (about 1-2 min).

Covers: dashboard load, search across stores, store chips incl. failure states, platform filter, live
comparison panel, approval pause UI, bulk controls, Orders filters / sort / pagination / masking / detail,
Price Alerts page, unauthenticated access.
"""
import os
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

E2E = os.environ.get("SALEFOX_E2E") == "1"
PORT = 5099
TMP = Path(tempfile.mkdtemp(prefix="salefox_e2e_"))
if E2E:
    os.environ.update({"SALEFOX_DB": str(TMP / "e2e.sqlite3"), "PRICE_WATCH_DIR": str(TMP / "watch"), "PORT": str(PORT),
                       "SALEFOX_API_TOKEN": "e2e-token", "SALEFOX_RATE_LIMIT": "0"})
    os.environ.pop("AUTOMATION_ORDERS_LOG", None)
    # a configured profile, so the dashboard does not open Account Setup on first run (no accounts.json on CI)
    (TMP / "accounts.json").write_text('{"flipkart": [{"account": 1, "email": "e2e@example.com"}]}', encoding="utf-8")
    os.environ["AUTOMATION_ACCOUNTS_FILE"] = str(TMP / "accounts.json")

BASE = f"http://127.0.0.1:{PORT}"


def product(store, title, price, url, match="exact"):
    return {"title": title, "price": f"₹{price:,}", "price_num": float(price), "url": url, "in_stock": True,
            "seller": store.title(), "brand": "vivo", "_match": match, "_source_brand": store}


FIXTURES = {
    "flipkart": [product("flipkart", "vivo T4 Lite 5G (Titanium Gold, 128 GB)", 14999, "https://www.flipkart.com/vivo-t4-lite/p/itm1?pid=MOB1")],
    "amazon": [product("amazon", "vivo T4 Lite 5G 4GB RAM, 64 GB Storage, Titanium Gold", 16849, "https://www.amazon.in/dp/B0E2E00001")],
    "croma": [product("croma", "vivo T4 Lite 5G (4GB RAM, 64GB, Prism Blue)", 10999, "https://www.croma.com/vivo-t4-lite/p/1")],
}


def fake_run_scraper(slug, payload, progress_callback=None):
    from scraper_registry import STATUS_TEXT  # noqa: F401
    if slug == "reliance":
        raise RuntimeError("Reliance Digital blocked automated access (HTTP 403 'Access Denied')")
    return [dict(p) for p in FIXTURES.get(slug, [])]


def fake_breakdown(store, url, listed=None, full_amazon_offers=True, refresh=False):
    return {"store": store, "url": url, "listed": listed, "fetched_at": "2026-12-07 09:00:00", "source": "mocked",
            "offers": [{"bank": "HDFC", "card": "Credit Card", "kind": "instant", "saving": 1000.0, "price_after": (listed or 0) - 1000,
                        "applicable": True, "note": None, "text": "₹1,000 off (mocked)", "eligibility": "only when paying with HDFC Credit Card"}],
            "best": {"price": (listed or 0) - 1000, "saving": 1000.0, "bank": "HDFC", "kind": "instant",
                     "eligibility": "only when paying with HDFC Credit Card", "explanation": "mocked"},
            "gst": {"available": None, "how": "mocked"}, "error": None, "note": None}


@unittest.skipUnless(E2E, "dashboard E2E (set SALEFOX_E2E=1)")
class DashboardE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from werkzeug.serving import make_server
        import app as appmod
        import order_log
        cls.appmod = appmod
        appmod.DATA_DIR = TMP / "data"
        cls.patches = [patch.object(appmod, "run_scraper", fake_run_scraper),
                       patch("price_breakdown.breakdown", fake_breakdown)]
        for p in cls.patches:
            p.start()
        for i in range(60):  # seed 60 orders for pagination / sorting / masking
            order_log.append_order({"store": "Flipkart" if i % 2 else "Amazon", "account": str(1 + i % 3),
                                    "login_email": "salefox.demo3@rediffmail.com" if i % 2 else "9000000045",
                                    "delivery_address": "FLAT 1, DEMO ROAD, SAMPLE NAGAR, New Delhi, 110001",
                                    "product_name": f"Seed product {i:02d}", "quantity": 1, "payment_method": "cod",
                                    "status": "Confirmed" if i % 5 == 0 else "Stopped",
                                    "order_id": f"OD1000000000000012{i:02d}" if i % 5 == 0 else "",
                                    "recorded_at": f"2026-12-0{1 + i % 6} 10:{i:02d}:00", "total_amount": 900 + i, "unit_price": 900 + i})
        import price_watch
        price_watch.add_watch("flipkart", "https://www.flipkart.com/vivo-t4-lite/p/itm1?pid=MOB1", "vivo T4 Lite 5G", 14999,
                              min_drop_amount=200)
        cls.server = make_server("127.0.0.1", PORT, appmod.app, threaded=True)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        from selenium import webdriver
        o = webdriver.ChromeOptions()
        o.add_argument("--headless=new")
        o.add_argument("--window-size=1500,1100")
        cls.d = webdriver.Chrome(options=o)
        cls.d.set_page_load_timeout(30)

    @classmethod
    def tearDownClass(cls):
        cls.d.quit()
        cls.server.shutdown()
        for p in cls.patches:
            p.stop()
        shutil.rmtree(TMP, ignore_errors=True)

    # helpers
    def js(self, script, *args):
        return self.d.execute_script(script, *args)

    def wait(self, cond, timeout=20):
        end = time.time() + timeout
        while time.time() < end:
            if self.js(cond):
                return True
            time.sleep(0.3)
        self.fail(f"timed out waiting for: {cond[:80]}")

    def home(self):
        self.d.get(BASE)
        self.wait("return document.querySelectorAll('input').length > 0")

    def nav(self, label):
        self.js("[...document.querySelectorAll('a,button,li,div,span')].find(x => x.childElementCount===0 && x.textContent.trim()===arguments[0]).click()", label)

    def search(self, q="vivo t4 lite"):
        self.home()
        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys
        box = [e for e in self.d.find_elements(By.CSS_SELECTOR, "input") if e.is_displayed()][0]
        box.clear()
        box.send_keys(q)
        box.send_keys(Keys.ENTER)
        self.wait("return [...document.querySelectorAll('.scraper-chip')].filter(c => /\\(/.test(c.innerText)).length >= 10", 40)

    def all_listings(self):
        """Results open as one card per product; switch to the per-store listing cards."""
        self.wait("return !!document.querySelector('.mg-toggle')")
        self.js("[...document.querySelectorAll('.mg-toggle button')].find(b => b.innerText.startsWith('All store listings')).click()")
        self.wait("return document.querySelectorAll('.product-card').length > 0")

    # tests
    def test_01_dashboard_loads_with_session_cookie(self):
        self.home()
        names = [c["name"] for c in self.d.get_cookies()]
        self.assertIn("salefox_session", names)
        self.assertIn("Scalefox", self.js("return document.body.innerText"))

    def test_02_search_all_stores_and_failure_states(self):
        self.search()
        self.all_listings()
        chips = self.js("return [...document.querySelectorAll('.scraper-chip')].map(c => c.innerText)")
        joined = " | ".join(chips)
        self.assertEqual(len(chips), 10)  # all 10 PRD stores
        self.assertIn("Flipkart (1)", joined)
        self.assertIn("Amazon (1)", joined)
        self.assertIn("Croma (1)", joined)
        self.assertRegex(joined, r"Reliance Digital \((Blocked by site|Error)\)")  # failure state explained
        self.assertIn("Vivo (0 · not sold)", joined)  # empty store explained
        cards = self.js("return document.querySelectorAll('.product-card').length")
        self.assertGreaterEqual(cards, 3)

    def test_03_platform_selection_filters(self):
        self.search()
        self.all_listings()
        self.js("[...document.querySelectorAll('.scraper-chip')].find(c => c.innerText.includes('Croma')).click()")
        time.sleep(1.5)
        titles = self.js("return [...document.querySelectorAll('.product-card')].map(c => c.innerText)")
        self.assertTrue(titles and all("Croma" in t or "croma" in t.lower() for t in titles), titles[:2])

    def test_04_live_comparison_panel(self):
        self.search()
        self.all_listings()
        self.js("const b=document.querySelector('.card-view-offers-btn'); b.scrollIntoView({block:'center'}); b.click()")
        self.wait("return document.querySelectorAll('.offers-tab-btn').length > 0")
        self.js("[...document.querySelectorAll('.offers-tab-btn')].find(e => e.textContent.includes('ompar')).click()")
        self.wait("return (document.querySelector('.lpc')||{}).innerText && !document.querySelector('.lpc').innerText.includes('Reading offers')", 30)
        text = self.js("return document.querySelector('.lpc').innerText")
        self.assertIn("only when paying with HDFC Credit Card", text)
        # 10 Dec 2026: every store row with a listing can be ordered (Croma included; was Amazon / Flipkart only)
        rows = self.js("return [...document.querySelectorAll('.lpc tbody tr')].filter(r => r.querySelector('.lpc-btn.order')).map(r => r.innerText.split('\\n')[0])")
        self.assertTrue(any("roma" in r for r in rows), rows)

    def test_05_approval_pause_ui(self):
        from unified_automation import ENGINES
        eng = ENGINES["flipkart"]
        self.search()
        self.all_listings()
        with eng.lock:  # the bot is already waiting at the final step when the person opens the window
            saved = dict(eng.state)
            eng.state.update(status="awaiting_confirmation",
                             final_pending={"label": "Place Order", "total": "₹14,999", "approval_id": "e2e1", "since": "09:00:00"})
        self.js("""const btn=[...document.querySelectorAll('button')].filter(b=>b.textContent.trim()==='Order with bot');
                   for (const b of btn){ let c=b; while(c && !(c.innerText||'').includes('₹')) c=c.parentElement;
                     if (c && /flipkart/i.test(c.innerText)) { b.click(); return; } }""")
        try:
            self.wait("return document.body.innerText.includes('Final step reached')", 20)
            self.assertIn("Approve and place order", self.js("return document.body.innerText"))
        finally:
            with eng.lock:
                eng.state.clear()
                eng.state.update(saved)

    def test_05b_upi_qr_panel(self):
        """UPI hand-off (8 Dec 2026): the store's QR large in our window, then paid / not paid, as the watcher reports."""
        import base64
        import time as _t
        from unified_automation import ENGINES
        eng = ENGINES["flipkart"]
        shots = os.environ.get("SALEFOX_E2E_SHOTS", "")
        qr = os.environ.get("SALEFOX_E2E_QR_PNG", "")
        qr_data = ("data:image/png;base64," + base64.b64encode(Path(qr).read_bytes()).decode()) if qr else \
            "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
        self.search()
        self.all_listings()
        with eng.lock:
            saved = dict(eng.state)
            eng.state.update(status="awaiting_upi_qr", final_pending=None,
                             upi={"state": "waiting", "since": _t.time(), "deadline": _t.time() + 600, "amount": "₹14,999",
                                  "qr": qr_data, "expiry": "04:52", "order_id": "", "detail": "Scan the QR with any UPI app and pay."})
        self.js("""const btn=[...document.querySelectorAll('button')].filter(b=>b.textContent.trim()==='Order with bot');
                   for (const b of btn){ let c=b; while(c && !(c.innerText||'').includes('₹')) c=c.parentElement;
                     if (c && /flipkart/i.test(c.innerText)) { b.click(); return; } }""")
        try:
            self.wait("return !!document.querySelector('.upi-pay-panel.is-waiting img')", 20)
            text = self.js("return document.querySelector('.upi-pay-panel').innerText")
            self.assertIn("Pay by UPI", text)
            self.assertIn("₹14,999", text)
            self.assertIn("Waiting for the payment", text)
            self.assertIn("Waiting for UPI payment", self.js("return document.body.innerText"))
            if shots:
                _t.sleep(1.5)  # let the window's open animation finish
                self.js("document.querySelector('.upi-pay-panel').scrollIntoView({block:'center'})")
                self.d.save_screenshot(f"{shots}/ui_upi_qr_waiting.png")
            with eng.lock:
                eng.state.update(status="completed", upi={"state": "paid", "order_id": "OD100000000000000010",
                                                          "detail": "Payment received. Order placed · Order ID OD100000000000000010."})
            self.wait("return !!document.querySelector('.upi-pay-panel.is-paid')", 10)
            self.assertIn("OD100000000000000010", self.js("return document.querySelector('.upi-pay-panel').innerText"))
            if shots:
                _t.sleep(0.5)
                self.d.save_screenshot(f"{shots}/ui_upi_paid.png")
            with eng.lock:
                eng.state.update(status="awaiting_upi_qr", upi={"state": "expired", "detail": (
                    "Payment not completed within 12 min (the store's QR has expired). Nothing was paid; no order was placed.")})
            self.wait("return !!document.querySelector('.upi-pay-panel.is-failed')", 10)
            self.assertIn("no order was placed", self.js("return document.querySelector('.upi-pay-panel').innerText"))
            if shots:
                self.d.save_screenshot(f"{shots}/ui_upi_not_paid.png")
        finally:
            with eng.lock:
                eng.state.clear()
                eng.state.update(saved)

    def test_06_bulk_controls_present(self):
        self.search()
        self.all_listings()
        self.js("""const btn=[...document.querySelectorAll('button')].filter(b=>b.textContent.trim()==='Order with bot');
                   for (const b of btn){ let c=b; while(c && !(c.innerText||'').includes('₹')) c=c.parentElement;
                     if (c && /flipkart/i.test(c.innerText)) { b.click(); return; } }""")
        self.wait("return document.body.innerText.includes('Start bulk purchase')")
        labels = self.js("return [...document.querySelectorAll('.bulk-btn')].map(b => [b.textContent.trim(), b.disabled])")
        names = [n for n, _ in labels]
        for name in ("Start bulk purchase", "Pause", "Resume", "Cancel bulk"):
            self.assertIn(name, names)
        self.assertTrue(all(dis for n, dis in labels if n in ("Pause", "Resume", "Cancel bulk")))  # nothing running

    def test_06c_bulk_rules_and_smart_plan_while_typing(self):
        """10 Dec 2026: the order window checks the plan with the backend's store rules while the person types."""
        def open_store(store):
            self.search()
            self.all_listings()
            self.js("""const btn=[...document.querySelectorAll('button')].filter(b=>b.textContent.trim()==='Order with bot');
                       for (const b of btn){ let c=b; while(c && !(c.innerText||'').includes('₹')) c=c.parentElement;
                         if (c && new RegExp(arguments[0],'i').test(c.innerText)) { b.click(); return; } }""", store)
            self.wait("return document.body.innerText.includes('Bulk purchase (many orders)')")

        def set_input(label, value):
            self.js("const i=document.querySelector(`[aria-label='${arguments[0]}']`); const s=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;"
                    " s.call(i, arguments[1]); i.dispatchEvent(new Event('input',{bubbles:true}));", label, str(value))

        open_store("flipkart")
        set_input("Total units", 25)
        self.wait("return !!document.querySelector('[data-testid=smart-plan]')", 10)
        plan = self.js("return document.querySelector('[data-testid=smart-plan]').innerText")
        self.assertIn("Smart plan", plan)
        # filled by the plan; no store answers in this test, so Flipkart's published ₹50,000 COD limit decides (11 Dec)
        self.assertEqual(self.js("return document.querySelector(\"[aria-label='Units per order']\").value"), "3")
        self.assertIn("published", plan)
        self.js("const r=document.querySelector(\"[aria-label='Rehearsal']\"); if (!r.checked) r.click();")
        self.assertIn("Rehearsal", self.js("return [...document.querySelectorAll('.section-badge')].map(b=>b.innerText).join(' ')"))
        self.js("document.querySelector('.samsung-bulk-close, [aria-label=Close]') && document.querySelector('.samsung-bulk-close, [aria-label=Close]').click()")
        self.home()
        open_store("croma")
        self.js("const b=[...document.querySelectorAll('button strong')].find(s=>/^UPI$/i.test(s.innerText)); if (b) b.closest('button').click();")
        set_input("Total units", 4)
        set_input("Units per order", 2)
        self.wait("return [...document.querySelectorAll('.bulk-msg-error')].some(e => e.innerText.includes('at most 1 unit per order'))", 10)
        self.js("const r=document.querySelector(\"[aria-label='Rehearsal']\"); if (!r.checked) r.click();")
        self.assertTrue(self.js("return [...document.querySelectorAll('button')].find(b=>b.innerText.trim()==='Start rehearsal').disabled"))
        self.assertFalse(self.js("return document.body.innerText.includes('Payment Card Rotation')"))  # cards only when paying by card
        self.js("[...document.querySelectorAll('.smart-apply')].forEach(b => b.click())")
        self.wait("return document.querySelector(\"[aria-label='Units per order']\").value === '1'", 10)
        self.wait("return ![...document.querySelectorAll('.bulk-msg-error')].length", 10)
        self.assertFalse(self.js("return [...document.querySelectorAll('button')].find(b=>b.innerText.trim()==='Start rehearsal').disabled"))

    def test_07_orders_filter_sort_paginate_mask_detail(self):
        self.home()
        self.nav("Orders")
        self.wait("return document.querySelectorAll('tbody tr').length >= 50")
        pager = self.js("return document.querySelector('.orders-pager').innerText")
        self.assertIn("Page 1 of 2", pager)
        emails = self.js("return [...document.querySelectorAll('tbody tr')].map(r => r.children[4].innerText)")
        self.assertTrue(all(e in ("sa***@rediffmail.com", "90******45") for e in emails), set(emails))
        self.js("[...document.querySelectorAll('select')].find(s => [...s.options].some(o => o.value==='Confirmed')).value='Confirmed'")
        self.js("const s=[...document.querySelectorAll('select')].find(s => [...s.options].some(o => o.value==='Confirmed')); s.dispatchEvent(new Event('change', {bubbles:true}))")
        time.sleep(1)
        statuses = set(self.js("return [...document.querySelectorAll('tbody tr')].map(r => r.innerText.includes('Confirmed'))"))
        self.assertEqual(statuses, {True})
        self.js("document.querySelector('.orders-link').click()")
        self.wait("return !!document.querySelector('.orders-detail')")
        self.assertIn("History", self.js("return document.querySelector('.orders-detail').innerText"))

    def test_08_price_alerts_page(self):
        self.home()
        self.nav("Price Alerts")
        self.wait("return document.body.innerText.includes('vivo T4 Lite 5G')")
        text = self.js("return document.body.innerText")
        self.assertIn("Alert when", text)
        self.assertIn("No price drops yet", text)

    def test_10_one_card_per_product_and_compare_everywhere(self):
        self.search()
        cards = self.js("return [...document.querySelectorAll('.mg-card')].map(c => c.querySelector('.mg-name').innerText)")
        self.assertEqual(cards.count("vivo T4 Lite"), 1)  # 3 stores' listings -> one product card
        meta = self.js("return document.querySelector('.mg-card').innerText")
        self.assertIn("3 stores", meta)
        self.js("document.querySelector('.mg-compare').click()")
        self.wait("return !!document.querySelector('.ce-table')", 60)
        text = self.js("return document.querySelector('.ce-modal').innerText")
        self.assertIn("vivo T4 Lite", text)
        rows = self.js("return [...document.querySelectorAll('.ce-table tbody tr')].map(r => r.innerText)")
        self.assertEqual(len(rows), 10)  # every store has a row, sellers first
        self.assertTrue(rows[0].startswith("Croma"), rows[0])  # cheapest first (₹10,999)
        self.assertIn("Lowest", rows[0])

    def test_09_api_refuses_without_session(self):
        import urllib.request
        import urllib.error
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(f"{BASE}/api/orders", timeout=10)
        self.assertEqual(ctx.exception.code, 401)


if __name__ == "__main__":
    unittest.main()
