"""Re-run the 3 unclear cases, 11 Dec 2026 (rehearsals). Amazon COD: also capture Amazon's COD row itself."""
import json, os, shutil, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "rehearsal_2026-12-10"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "ecommerce-gateway", "sale-fox-backend-main", "automation"))
os.environ["MATRIX_TAG"] = "_phone"
import run_matrix as rm
from pathlib import Path
OUT = Path(__file__).resolve().parent
rm.OUT = OUT
for m in ("upi", "netbanking", "cards", "cod"):
    rm.EXTRA[m] = {**rm.EXTRA.get(m, {}), "confirm_auto_place": True}
PH = {"amazon": ("AI+ Pulse 2 4G (Black, 4GB RAM, 128GB)", "https://www.amazon.in/dp/B0HJ5WN4RG"),
      "flipkart": ("Ai+ Pulse 2 (Black, 128 GB)", "https://www.flipkart.com/ai-pulse-2-black-128-gb/p/itm982c299d0417e?pid=MOBHZPMCTFX3H4NM")}
for store, acc, method, q in (("amazon", 1, "cod", 2), ("flipkart", 2, "netbanking", 10), ("flipkart", 3, "cards", 10)):
    rm.PRODUCTS[store] = PH[store]
    rm.wait_idle(store, 180); time.sleep(5)
    rec = rm.single(store, method, acc, quantity=q, rehearsal=True)
    ok = rec.get("result") == "FINAL STEP" or "Card check passed" in json.dumps(rec.get("notification") or "")
    kept = f"shots/recheck_{store}_p{acc}_{method}_x{q}_{'OK' if ok else 'NO'}.png"
    if rec.get("screenshot") and (OUT / rec["screenshot"]).exists():
        shutil.copy2(OUT / rec["screenshot"], OUT / kept)
    if store == "amazon" and not ok:  # Amazon's own COD row, scrolled into view
        import chrome_session
        from selenium import webdriver
        o = webdriver.ChromeOptions(); o.debugger_address = f"127.0.0.1:{chrome_session.debug_port('amazon', acc)}"
        d = webdriver.Chrome(options=o)
        for h in d.window_handles:
            d.switch_to.window(h)
            if "/pay" in d.current_url: break
        d.execute_script("""const el = [...document.querySelectorAll('*')].filter(e => e.childElementCount < 4 && /Cash on Delivery\\/Pay on Delivery/.test(e.innerText||'')).pop();
                            if (el) el.scrollIntoView({block: 'center'});""")
        time.sleep(1)
        d.save_screenshot(str(OUT / "shots/recheck_amazon_p1_cod_x2_row.png"))
    print(f"{store} p{acc} {method} x{q} -> {'OK' if ok else 'NO'} | {(rec.get('final_total') or 'card form') if ok else rec.get('error')} | {kept}", flush=True)
