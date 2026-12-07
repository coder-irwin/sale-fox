"""Use the dashboard like a person: search, open a product, open the comparison; save screenshots + what is shown."""
import json, sys, time
from pathlib import Path
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
OUT = Path(__file__).resolve().parents[1] / "analysis" / "observe_2026-12-07"
q = sys.argv[1] if len(sys.argv) > 1 else "samsung galaxy s25"
o = webdriver.ChromeOptions(); o.add_argument("--headless=new"); o.add_argument("--window-size=1500,1100")
d = webdriver.Chrome(options=o); d.set_page_load_timeout(40)
def wait(js, t=90):
    end = time.time() + t
    while time.time() < end:
        try:
            if d.execute_script(js): return True
        except Exception: pass
        time.sleep(0.5)
d.get("http://127.0.0.1:5077"); wait("return document.querySelectorAll('input').length>0")
box = [e for e in d.find_elements(By.CSS_SELECTOR, "input") if e.is_displayed()][0]
box.send_keys(q); box.send_keys(Keys.ENTER)
wait("return [...document.querySelectorAll('.scraper-chip')].filter(c=>/\\(/.test(c.innerText)).length>=10"); time.sleep(2)
slug = q.replace(" ", "_")
d.save_screenshot(str(OUT / f"{slug}_1_results.png"))
cards = d.execute_script("""return [...document.querySelectorAll('.product-card')].map(c=>c.innerText.replace(/\\n+/g,' | ').slice(0,160))""")
chips = d.execute_script("return [...document.querySelectorAll('.scraper-chip')].map(c=>c.innerText)")
# open the first card's offers/comparison
d.execute_script("const b=document.querySelector('.card-view-offers-btn'); b.scrollIntoView({block:'center'}); b.click()")
wait("return document.querySelectorAll('.offers-tab-btn').length>0"); time.sleep(6)
d.save_screenshot(str(OUT / f"{slug}_2_product.png"))
tabs = d.execute_script("return [...document.querySelectorAll('.offers-tab-btn')].map(e=>e.innerText)")
d.execute_script("[...document.querySelectorAll('.offers-tab-btn')].find(e=>e.textContent.includes('ompar')).click()")
wait("return document.querySelector('.lpc') && !document.querySelector('.lpc').innerText.includes('Reading offers')", 120); time.sleep(1)
d.save_screenshot(str(OUT / f"{slug}_3_compare.png"))
compare = d.execute_script("return (document.querySelector('.lpc')||{}).innerText || ''")
d.quit()
res = {"query": q, "chips": chips, "cards_shown": len(cards), "first_cards": cards[:12], "tabs": tabs, "compare_text": compare[:4000]}
(OUT / f"{slug}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
print(json.dumps({k: v for k, v in res.items() if k != "compare_text"}, indent=1, ensure_ascii=False)[:3000])
print("---- COMPARISON PANEL ----"); print(compare[:2500])
