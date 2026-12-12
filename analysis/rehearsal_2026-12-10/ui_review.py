"""Look at the order / bulk window like a user (10 Dec 2026). Real built dashboard + real backend rules and the
real accounts file (read only); store search results are fixed sample cables (no store is contacted, nothing ordered).
Screenshots: shots/ui_<store>_<case>.png ; notes: ui_review.json
"""
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

OUT = Path(__file__).resolve().parent
BACKEND = OUT.parents[1] / "ecommerce-gateway" / "sale-fox-backend-main"
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "automation"))
TMP = Path(tempfile.mkdtemp(prefix="ui_review_", dir=OUT))
PORT = 5097
os.environ.update({"SALEFOX_DB": str(TMP / "ui.sqlite3"), "PRICE_WATCH_DIR": str(TMP / "watch"), "PORT": str(PORT),
                   "SALEFOX_API_TOKEN": "ui-review-token", "SALEFOX_RATE_LIMIT": "0",
                   "FRONTEND_DIR": str(OUT.parents[1] / "ecommerce-gateway" / "sale-fox-frontend-main"),
                   "AUTOMATION_CARDS_FILE": str(BACKEND / "dummy_cards.json")})
os.environ.pop("SALEFOX_REQUIRE_LOGIN", None)
os.chdir(BACKEND)


def product(store, title, price, url):
    return {"title": title, "price": f"₹{price:,}", "price_num": float(price), "url": url, "in_stock": True,
            "seller": store.title(), "brand": "Generic", "_match": "exact", "_source_brand": store}


FIX = {
    "flipkart": [product("flipkart", "Portronics Konnect X Type C Cable 1 m", 159, "https://www.flipkart.com/p/itm8649f18449560?pid=ACCGWSFQZFWTCPG8")],
    "amazon": [product("amazon", "Portronics Type C Cable 1 m (Amazon listing)", 127, "https://www.amazon.in/dp/B0DRCKMGW5")],
    "jiomart": [product("jiomart", "Urbn 60 W Pro Cord Type C Cable Black", 199, "https://www.jiomart.com/product/x-155827790")],
    "croma": [product("croma", "Croma Type C to Type C Cable 1.5M Red", 199, "https://www.croma.com/x/p/323255")],
    "reliance": [product("reliance", "Reliance Reconnect Type C Cable 1 m", 339, "https://www.reliancedigital.in/product/x-9568694")],
}


def fake_run_scraper(slug, payload, progress_callback=None):
    return [dict(p) for p in FIX.get(slug, [])]


def main():
    import app as appmod
    from werkzeug.serving import make_server
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
    appmod.DATA_DIR = TMP / "data"  # never write sample results into the real product caches (10 Dec 2026)
    patch.object(appmod, "run_scraper", fake_run_scraper).start()
    server = make_server("127.0.0.1", PORT, appmod.app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    o = webdriver.ChromeOptions()
    o.add_argument("--headless=new")
    o.add_argument("--window-size=1500,1300")
    d = webdriver.Chrome(options=o)
    js = d.execute_script
    notes = {}

    def wait(cond, t=30):
        end = time.time() + t
        while time.time() < end:
            if js(cond):
                return True
            time.sleep(0.3)
        raise TimeoutError(cond[:80])

    def set_input(label, value):
        js("const i=document.querySelector(`[aria-label='${arguments[0]}']`); const s=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;"
           " s.call(i, arguments[1]); i.dispatchEvent(new Event('input',{bubbles:true}));", label, str(value))

    def modal_text():
        return js("const m=[...document.querySelectorAll('div')].find(x=>x.innerText && x.innerText.includes('Bulk purchase (many orders)') && x.getBoundingClientRect().width>500 && x.getBoundingClientRect().width<1400); return m ? m.innerText : document.body.innerText")

    d.get(f"http://127.0.0.1:{PORT}")
    js("localStorage.setItem('salefox_setup_prompted','1')")
    d.get(f"http://127.0.0.1:{PORT}")
    wait("return document.querySelectorAll('input').length > 0")
    box = [e for e in d.find_elements(By.CSS_SELECTOR, "input") if e.is_displayed()][0]
    box.send_keys("type c cable", Keys.ENTER)
    wait("return [...document.querySelectorAll('.scraper-chip')].filter(c => /\\(/.test(c.innerText)).length >= 5", 60)
    time.sleep(2)
    if js("return !!document.querySelector('.mg-toggle')"):
        js("[...document.querySelectorAll('.mg-toggle button')].find(b => b.innerText.startsWith('All store listings')).click()")
    time.sleep(3); print("cards:", js("return [...document.querySelectorAll('.product-card')].map(c=>c.innerText.split('\\n').slice(0,3).join(' | '))"))
    d.save_screenshot(str(OUT / "shots" / "ui_results.png"))

    cases = {
        "amazon": [("payment", None), ("bulk", {"total": 10, "per": 1, "method": "cod"})],
        "flipkart": [("bulk", {"total": 9, "per": 3, "method": "cod"})],
        "jiomart": [("bulk", {"total": 8, "per": 4, "method": "cod"})],
        "croma": [("payment", None), ("bulk", {"total": 4, "per": 2, "method": "upi"})],
        "reliance": [("bulk", {"total": 6, "per": 2, "method": "cod", "tick": 2})],
    }
    for store, steps in cases.items():
        opened = js("""const btns=[...document.querySelectorAll('button')].filter(b=>b.textContent.trim()==='Order with bot');
            for (const b of btns){ let c=b; while(c && !(c.innerText||'').includes('₹')) c=c.parentElement;
              if (c && new RegExp(arguments[0],'i').test(c.innerText)) { b.click(); return true; } } return false;""",
                    {"reliance": "reliance", "jiomart": "jiomart", "croma": "croma", "amazon": "amazon", "flipkart": "flipkart"}[store])
        if not opened:
            notes[store] = "no 'Order with bot' button found on its card"
            continue
        wait("return document.body.innerText.includes('Bulk purchase (many orders)')")
        time.sleep(2)
        rec = {"methods_shown": js("return [...document.querySelectorAll('button strong')].map(s=>s.innerText).filter(t=>/cash|upi|card|net ?bank|emi/i.test(t))")}
        for kind, args in steps:
            if kind == "payment":
                d.save_screenshot(str(OUT / "shots" / f"ui_{store}_window.png"))
                continue
            js("const b=[...document.querySelectorAll('button strong')].find(s=>new RegExp(arguments[0],'i').test(s.innerText)); if (b) b.closest('button').click();",
               {"cod": "cash", "upi": "upi"}[args["method"]])
            set_input("Total units", args["total"])
            set_input("Units per order", args["per"])
            if args.get("tick"):
                js("const l=[...document.querySelectorAll('label')].find(x=>x.innerText.trim()===String(arguments[0]) && x.querySelector('input[type=checkbox]')); if (l && !l.querySelector('input').checked) l.querySelector('input').click();", args["tick"])
            time.sleep(1)
            js("const s=[...document.querySelectorAll('h3')].find(h=>h.innerText.includes('Bulk purchase')); if (s) s.scrollIntoView({block:'start'});")
            time.sleep(0.5)
            d.save_screenshot(str(OUT / "shots" / f"ui_{store}_bulk.png"))
            text = modal_text()
            rec["bulk_case"] = args
            rec["warnings"] = [l.strip() for l in text.splitlines() if l.strip().startswith("⚠")]
            rec["plan"] = [l.strip() for l in text.splitlines() if l.strip().startswith("Plan:")]
            rec["start_enabled_with_rehearsal"] = None
            js("const r=document.querySelector(\"[aria-label='Rehearsal']\"); if (r && !r.checked) r.click();")
            time.sleep(0.5)
            rec["start_enabled_with_rehearsal"] = js("const b=[...document.querySelectorAll('button')].find(b=>b.innerText.trim()==='Start rehearsal'); return b ? !b.disabled : null")
            rec["badge"] = js("return [...document.querySelectorAll('.section-badge')].map(b=>b.innerText)")
        notes[store] = rec
        js("const c=[...document.querySelectorAll('button')].find(b=>/^(×|✕|Close)$/.test(b.innerText.trim()) || b.getAttribute('aria-label')==='Close'); if (c) c.click();")
        time.sleep(1)
        d.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
        time.sleep(1)
    (OUT / "ui_review.json").write_text(json.dumps(notes, indent=1, ensure_ascii=False))
    print(json.dumps(notes, indent=1, ensure_ascii=False)[:4000])
    d.quit()
    server.shutdown()


if __name__ == "__main__":
    main()
