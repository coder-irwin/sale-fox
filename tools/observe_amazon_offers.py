"""Open an Amazon product in the signed-in Amazon profile and click every offer card like a person; record all offers."""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ecommerce-gateway/sale-fox-backend-main/automation"))
import chrome_session
from selenium import webdriver
from selenium.webdriver.common.by import By
OUT = Path(__file__).resolve().parents[1] / "analysis" / "observe_2026-12-07"
url = sys.argv[1]
port = chrome_session.debug_port("amazon", 1)
print("amazon profile alive:", chrome_session.devtools_alive(port))
o = webdriver.ChromeOptions(); o.debugger_address = f"127.0.0.1:{port}"
d = webdriver.Chrome(options=o)
d.switch_to.new_window("tab")
try:
    d.get(url); time.sleep(6)
    d.execute_script("window.scrollTo(0, 500)"); time.sleep(1)
    d.save_screenshot(str(OUT / "amazon_1_offer_cards.png"))
    cards = d.execute_script("""
      const out=[]; for (const c of document.querySelectorAll('#itembox-InstantBankDiscount, #itembox-NoCostEmi, #itembox-Cashback, #itembox-Partner, [id^=itembox-], .vsx__offers-holder .a-carousel-card, #vsxoffers_feature_div .a-carousel-card')) {
        out.push((c.innerText||'').replace(/\\n+/g,' | ').slice(0,200)); } return out""")
    print("OFFER CARDS ON PAGE:"); [print("  ", c) for c in cards]
    links = d.execute_script("""return [...document.querySelectorAll('a, span.a-declarative, [role=button]')].filter(e=>e.offsetParent && /\\d+\\s+offers?|see all offers|all offers/i.test(e.innerText||'')).map(e=>(e.innerText||'').trim().slice(0,60))""")
    print("CLICKABLE 'N offers' LINKS:", links)
    results = {}
    n = len(links)
    for i in range(n):
        els = [e for e in d.find_elements(By.XPATH, "//*[self::a or self::span or @role='button']") if e.is_displayed() and __import__('re').search(r"\d+\s+offers?|see all offers|all offers", e.text or "", __import__('re').I)]
        if i >= len(els): break
        label = els[i].text.strip()
        d.execute_script("arguments[0].scrollIntoView({block:'center'}); arguments[0].click();", els[i]); time.sleep(3)
        sheet = d.execute_script("""const s=[...document.querySelectorAll('.a-sheet-content, #vsx-offers-side-sheet, [id*=side-sheet], .a-popover-wrapper, [role=dialog]')].filter(e=>e.offsetParent && (e.innerText||'').length>40);
           return s.map(e=>e.innerText).join('\\n----\\n')""")
        results[label] = sheet
        d.save_screenshot(str(OUT / f"amazon_2_sheet_{i}.png"))
        print(f"\\n=== clicked '{label}' -> sheet text ({len(sheet)} chars):"); print(sheet[:1500])
        d.execute_script("document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}))"); 
        for b in d.find_elements(By.CSS_SELECTOR, ".a-sheet-close, [data-action=a-sheet-close], .a-button-close, [aria-label=Close]"):
            try:
                if b.is_displayed(): b.click()
            except Exception: pass
        time.sleep(1.5)
    (OUT / "amazon_offers.json").write_text(json.dumps({"cards": cards, "links": links, "sheets": results}, indent=1, ensure_ascii=False))
finally:
    d.close()
