"""Capture evidence (screenshots + recordings) from the REAL running application.

LIVE part  (http://127.0.0.1:5077, real stores, real data; personal data masked by the app):
  01 dashboard, 02 search, 03 platform selection, 04 comparison, 05 bank offers, 06 product details,
  10 order tracking, 11 price alerts, 12 error handling / unavailable stores
SANDBOX part (same app code on :5098, temp database, demo accounts, mocked store responses, simulated engine
  states; every frame carries a visible "SANDBOX" banner): 07 purchasing workflow (approval pause),
  08 bulk configuration, 09 bulk progress. No real order is placed anywhere.

Recordings are assembled from step frames with ffmpeg (1 frame = 1 s, steps held 2-4 s).
Usage: ecommerce-gateway/sale-fox-backend-main/.venv/bin/python tools/capture_evidence.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "ecommerce-gateway" / "sale-fox-backend-main"
FRONTEND = ROOT / "ecommerce-gateway" / "sale-fox-frontend-main"
EVID = ROOT / "evidence"
SHOTS, RECS = EVID / "screenshots", EVID / "recordings"
FRAMES = Path(tempfile.mkdtemp(prefix="salefox_frames_"))
LIVE = "http://127.0.0.1:5077"
SANDBOX_PORT = 5098

from selenium import webdriver  # noqa: E402
from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.common.keys import Keys  # noqa: E402


class Recorder:
    def __init__(self, driver):
        self.d = driver
        self.reels: dict[str, list[tuple[Path, int]]] = {}

    def frame(self, reels, hold=2):
        path = FRAMES / f"f{len(list(FRAMES.iterdir())):05d}.png"
        self.d.save_screenshot(str(path))
        for reel in reels:
            self.reels.setdefault(reel, []).append((path, hold))
        return path

    def shot(self, name, reels=(), hold=3):
        path = self.frame(reels, hold)
        shutil.copy(path, SHOTS / name)
        print("  screenshot", name)

    def build(self):
        for reel, frames in self.reels.items():
            listfile = FRAMES / f"{reel}.txt"
            with listfile.open("w") as fh:
                for p, hold in frames:
                    fh.write(f"file '{p}'\nduration {hold}\n")
                fh.write(f"file '{frames[-1][0]}'\n")
            out = RECS / f"{reel}.mp4"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listfile),
                            "-vf", "scale=1500:-2,format=yuv420p", "-r", "10", "-c:v", "libx264", str(out)], check=True)
            print("  recording", out.name, f"({sum(h for _, h in frames)} s)")


def chrome():
    o = webdriver.ChromeOptions()
    o.add_argument("--headless=new")
    o.add_argument("--window-size=1500,1000")
    o.add_argument("--hide-scrollbars")
    d = webdriver.Chrome(options=o)
    d.set_page_load_timeout(40)
    return d


def wait(d, js, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if d.execute_script(js):
                return True
        except Exception:
            pass
        time.sleep(0.4)
    return False


def search(d, q):
    box = [e for e in d.find_elements(By.CSS_SELECTOR, "input") if e.is_displayed()][0]
    box.clear()
    box.send_keys(q)
    box.send_keys(Keys.ENTER)
    wait(d, "return [...document.querySelectorAll('.scraper-chip')].filter(c=>/\\(/.test(c.innerText)).length>=10", 90)
    time.sleep(2)


def nav(d, label):
    d.execute_script("[...document.querySelectorAll('a,button,li,div,span')].find(x=>x.childElementCount===0&&x.textContent.trim()===arguments[0]).click()", label)


def live_part(rec):
    d = rec.d
    walk, srch = "complete_application_walkthrough", "product_search_and_comparison"
    d.get(LIVE)
    wait(d, "return document.querySelectorAll('input').length>0")
    time.sleep(2)
    rec.shot("01-dashboard.png", (walk, srch))
    box = [e for e in d.find_elements(By.CSS_SELECTOR, "input") if e.is_displayed()][0]
    box.send_keys("samsung galaxy s25")
    rec.frame((walk, srch), 2)
    box.send_keys(Keys.ENTER)
    time.sleep(3)
    rec.frame((walk, srch), 2)  # stores scanning
    wait(d, "return [...document.querySelectorAll('.scraper-chip')].filter(c=>/\\(/.test(c.innerText)).length>=10", 90)
    time.sleep(2)
    d.execute_script("window.scrollTo(0, 250)")
    rec.shot("02-product-search.png", (walk, srch))
    d.execute_script("[...document.querySelectorAll('.scraper-chip')].find(c=>c.innerText.includes('Flipkart')).click()")
    time.sleep(2)
    rec.shot("03-platform-selection.png", (walk, srch))
    d.execute_script("[...document.querySelectorAll('.scraper-chip')].find(c=>c.innerText.includes('Flipkart')).click()")  # clear filter
    time.sleep(1.5)
    d.execute_script("""const cards=[...document.querySelectorAll('.product-card')];
        const c=cards.find(c=>/Galaxy S25 5G \\(12GB RAM, 256GB/.test(c.innerText))||cards[0];
        const b=c.querySelector('.card-view-offers-btn'); b.scrollIntoView({block:'center'}); b.click();""")
    wait(d, "return document.querySelectorAll('.offers-tab-btn').length>0")
    time.sleep(8)
    rec.shot("06-product-details.png", (walk, srch))
    d.execute_script("[...document.querySelectorAll('.offers-tab-btn')].find(e=>e.textContent.includes('ompar')).click()")
    rec.frame((walk, srch), 2)
    wait(d, "return document.querySelector('.lpc') && !document.querySelector('.lpc').innerText.includes('Reading offers')", 90)
    d.execute_script("document.querySelector('.lpc').scrollIntoView()")
    time.sleep(1)
    rec.shot("04-price-comparison.png", (walk, srch), 4)
    d.execute_script("const l=[...document.querySelectorAll('.lpc-link')]; if(l[0]) l[0].click(); if(l[1]) l[1].click();")
    time.sleep(1)
    d.execute_script("const r=document.querySelector('.lpc-offers-row'); if(r) r.scrollIntoView({block:'center'})")
    time.sleep(1)
    rec.shot("05-bank-offers.png", (walk, srch), 4)
    d.get(LIVE)
    wait(d, "return document.querySelectorAll('input').length>0")
    search(d, "vivo t4 lite")
    d.execute_script("window.scrollTo(0, 250)")
    rec.shot("12-error-handling.png", (walk, srch), 4)  # not-sold / blocked / related states, reasons on chips
    nav(d, "Orders")
    wait(d, "return document.querySelectorAll('tbody tr').length>0")
    time.sleep(2)
    d.execute_script("const h=[...document.querySelectorAll('h2')].find(x=>x.textContent.includes('Order Tracking')); if(h) h.scrollIntoView({block:'start'})")
    time.sleep(1)
    rec.shot("10-order-tracking.png", (walk,), 4)
    nav(d, "Price Alerts")
    time.sleep(3)
    d.execute_script("const h=[...document.querySelectorAll('h2,h3')].find(x=>/Price|Alert|Watching/.test(x.textContent)); if(h) h.scrollIntoView({block:'start'})")
    time.sleep(1)
    rec.shot("11-price-drop-alerts.png", (walk,), 4)


# ---------------------------------------------------------------------------
# sandbox (simulated; banner on every frame)
# ---------------------------------------------------------------------------

BANNER = """(() => { if (document.getElementById('sbx')) return; const b=document.createElement('div'); b.id='sbx';
 b.textContent='SANDBOX: simulated data, demo accounts. No real order is placed.';
 b.style.cssText='position:fixed;top:0;left:0;right:0;z-index:2147483647;background:#b91c1c;color:#fff;font:600 15px sans-serif;text-align:center;padding:6px';
 document.body.appendChild(b); })();"""


def start_sandbox():
    tmp = Path(tempfile.mkdtemp(prefix="salefox_sbx_"))
    accounts = {"flipkart": [{"account": n, "label": f"Demo buyer {n}", "email": f"demo.buyer{n}@example.com", "gst_number": ""}
                             for n in (1, 2, 3)]}
    (tmp / "accounts.json").write_text(json.dumps(accounts))
    os.environ.update({"SALEFOX_DB": str(tmp / "sbx.sqlite3"), "PRICE_WATCH_DIR": str(tmp / "watch"), "PORT": str(SANDBOX_PORT),
                       "SALEFOX_API_TOKEN": "sandbox-token", "SALEFOX_RATE_LIMIT": "0", "AUTOMATION_ACCOUNTS_FILE": str(tmp / "accounts.json"),
                       "FRONTEND_DIR": str(FRONTEND), "AUTOMATION_CHECKOUT_DISABLED": ""})
    os.environ.pop("AUTOMATION_ORDERS_LOG", None)
    sys.path.insert(0, str(BACKEND))
    os.chdir(BACKEND)
    import app as appmod
    appmod.DATA_DIR = tmp / "data"

    def fake(slug, payload, progress_callback=None):
        if slug != "flipkart":
            return []
        return [{"title": "vivo T4 Lite 5G (Prism Blue, 128 GB)", "price": "₹14,999", "price_num": 14999.0, "in_stock": True,
                 "url": "https://www.flipkart.com/vivo-t4-lite/p/itm-demo?pid=DEMO1", "seller": "Flipkart", "brand": "vivo",
                 "_match": "exact", "_source_brand": "flipkart"}]
    appmod.run_scraper = fake
    from werkzeug.serving import make_server
    server = make_server("127.0.0.1", SANDBOX_PORT, appmod.app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, tmp


def sandbox_part(rec):
    from unified_automation import ENGINES
    import bulk_runner
    d = rec.d
    walk, bulk = "complete_application_walkthrough", "bulk_purchase_workflow"
    base = f"http://127.0.0.1:{SANDBOX_PORT}"
    d.get(base)
    wait(d, "return document.querySelectorAll('input').length>0")
    d.execute_script(BANNER)
    search(d, "vivo t4 lite")
    d.execute_script(BANNER)
    eng = ENGINES["flipkart"]
    with eng.lock:
        eng.state.update(status="awaiting_confirmation", current_step=4, progress=90,
                         final_pending={"label": "Place Order", "total": "₹15,038", "approval_id": "sandbox01", "since": time.strftime("%H:%M:%S"),
                                        "price_warning": None})
        eng.state["logs"] = ["[SANDBOX] Buy Now → signed in → address → Order Summary → Cash on Delivery selected",
                             "[HANDOFF] FINAL STEP REACHED: 'Place Order' · total ₹15,038. Nothing has been submitted."]
    d.execute_script("""const btn=[...document.querySelectorAll('button')].filter(b=>b.textContent.trim()==='Order with bot (COD)');
        for (const b of btn){ let c=b; while(c && !(c.innerText||'').includes('₹')) c=c.parentElement;
          if (c && /flipkart/i.test(c.innerText)) { b.click(); return; } }""")
    wait(d, "return document.body.innerText.includes('Final step reached')", 30)
    d.execute_script(BANNER)
    time.sleep(1)
    rec.shot("07-purchasing-workflow.png", (walk, bulk), 4)
    with eng.lock:
        eng.state.update(status="idle", final_pending=None)
    time.sleep(2)
    d.execute_script("""const t=[...document.querySelectorAll('input')].find(i=>i.getAttribute('aria-label')==='Total units'); if(t){
        const set=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set; set.call(t,'5'); t.dispatchEvent(new Event('input',{bubbles:true}));
        t.scrollIntoView({block:'center'});}""")
    time.sleep(1)
    d.execute_script(BANNER)
    rec.shot("08-bulk-purchase-configuration.png", (walk, bulk), 4)
    # simulated bulk progress: a job in the sandbox DB with units in different states
    plan = bulk_runner.plan_orders(5, 1, [1, 2, 3])
    batch = bulk_runner.new_batch("Flipkart", "vivo T4 Lite 5G (Prism Blue, 128 GB)", 5, 1, [1, 2, 3], "cod", 5, len(plan))
    reqs = [{"account": o["account"], "quantity": 1, "_index": o["index"]} for o in plan]
    bulk_runner._save_job(batch)
    bulk_runner._ensure_items(batch, reqs)
    for idx, st, oid, det in ((1, "CONFIRMED", "OD-SANDBOX-0001", ""), (2, "CONFIRMED", "OD-SANDBOX-0002", ""),
                              (3, "AWAITING_APPROVAL", "", "Place Order · ₹15,038"), (4, "PENDING", "", ""), (5, "PENDING", "", "")):
        bulk_runner._set_item(batch["id"], idx, status=st, order_id=oid, detail=det)
    batch.update(status="running", orders_done=2, units_done=2, message="Placing order 3 of 5 (profile 3, qty 1). Waiting for approval.")
    eng.bulk = batch
    d.get(base)
    wait(d, "return document.querySelectorAll('input').length>0")
    search(d, "vivo t4 lite")
    d.execute_script("""const btn=[...document.querySelectorAll('button')].filter(b=>b.textContent.trim()==='Order with bot (COD)');
        for (const b of btn){ let c=b; while(c && !(c.innerText||'').includes('₹')) c=c.parentElement;
          if (c && /flipkart/i.test(c.innerText)) { b.click(); return; } }""")
    wait(d, "return !!document.querySelector('.bulk-units')", 30)
    d.execute_script("document.querySelector('.bulk-units').scrollIntoView({block:'center'})")
    d.execute_script(BANNER)
    time.sleep(1)
    rec.shot("09-bulk-purchase-progress.png", (walk, bulk), 5)


def main():
    for p in (SHOTS, RECS):
        p.mkdir(parents=True, exist_ok=True)
    d = chrome()
    rec = Recorder(d)
    try:
        print("LIVE part (real app :5077)")
        live_part(rec)
        print("SANDBOX part (:5098, simulated)")
        server, tmp = start_sandbox()
        try:
            sandbox_part(rec)
        finally:
            server.shutdown()
            shutil.rmtree(tmp, ignore_errors=True)
    finally:
        d.quit()
    rec.build()
    shutil.rmtree(FRAMES, ignore_errors=True)


if __name__ == "__main__":
    main()
