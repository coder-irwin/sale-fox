"""Use the new one-click comparison like a person and save screenshots."""
import sys, time
from pathlib import Path
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
OUT = Path(__file__).resolve().parents[1] / "analysis" / "observe_2026-12-07"
q = sys.argv[1] if len(sys.argv) > 1 else "samsung galaxy s25"
o = webdriver.ChromeOptions(); o.add_argument("--headless=new"); o.add_argument("--window-size=1500,1250")
d = webdriver.Chrome(options=o); d.set_page_load_timeout(40)
def wait(js, t=120):
    end = time.time() + t
    while time.time() < end:
        try:
            if d.execute_script(js): return True
        except Exception: pass
        time.sleep(0.5)
    return False
slug = q.replace(" ", "_")
d.get("http://127.0.0.1:5077"); wait("return document.querySelectorAll('input').length>0")
box = [e for e in d.find_elements(By.CSS_SELECTOR, "input") if e.is_displayed()][0]
box.send_keys(q); box.send_keys(Keys.ENTER)
wait("return [...document.querySelectorAll('.scraper-chip')].filter(c=>/\\(/.test(c.innerText)).length>=10"); time.sleep(2)
d.execute_script("document.querySelector('.mg-toggle').scrollIntoView({block:'start'}); window.scrollBy(0,-80)")
print("model cards:", d.execute_script("return [...document.querySelectorAll('.mg-card')].map(c=>c.querySelector('.mg-name').innerText + ' | ' + c.querySelector('.mg-meta').innerText).slice(0,8)"))
d.save_screenshot(str(OUT / f"{slug}_new_1_grouped.png"))
t0 = time.time()
d.execute_script("document.querySelector('.mg-compare').click()")
ok = wait("return document.querySelector('.ce-table')", 150)
print(f"compare view loaded: {ok} in {time.time()-t0:.1f}s")
time.sleep(1); d.save_screenshot(str(OUT / f"{slug}_new_2_compare.png"))
print(d.execute_script("return (document.querySelector('.ce-modal')||{}).innerText||''")[:1800])
d.execute_script("[...document.querySelectorAll('.ce-action')].find(b=>/bank offers/i.test(b.innerText)).click()")
t0 = time.time()
ok = wait("return ![...document.querySelectorAll('.ce-action')].some(b=>/Reading every offer/.test(b.innerText)) && document.body.innerText.includes('Re-read offers')", 200)
print(f"offers loaded: {ok} in {time.time()-t0:.1f}s")
time.sleep(1); d.save_screenshot(str(OUT / f"{slug}_new_3_offers.png"))
d.execute_script("const b=[...document.querySelectorAll('.ce-linkbtn')].find(x=>/^All \\d+ offers/.test(x.innerText)); if(b) b.click()")
time.sleep(1.5)
d.execute_script("const e=document.querySelector('.ce-offers'); if(e) e.scrollIntoView({block:'center'})"); time.sleep(0.5)
d.save_screenshot(str(OUT / f"{slug}_new_4_all_offers.png"))
print("--- offers columns:", d.execute_script("return [...document.querySelectorAll('.ce-table tbody tr')].map(r=>r.children[0].innerText.split('\\n')[0]+' | '+(r.children[3]?r.children[3].innerText.replace(/\\n/g,' '):'')+' | '+(r.children[4]?r.children[4].innerText:''))"))
d.quit()
