"""Open one search result per store in a clean headless Chrome and check the search price is shown on the page."""
import json, re, sys, time
from pathlib import Path
from selenium import webdriver
ROOT = Path(__file__).resolve().parents[1]
rows = json.load(open(ROOT / "logs" / "price_accuracy.json"))
picked, out = {}, []
for r in rows:
    if r.get("verdict") == "NO_PAGE_PRICE" and r["store"] not in picked:
        picked[r["store"]] = r
o = webdriver.ChromeOptions(); o.add_argument("--headless=new"); o.add_argument("--window-size=1400,1000")
o.add_argument("--user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
d = webdriver.Chrome(options=o); d.set_page_load_timeout(45)
for store, r in picked.items():
    want = int(r["search_price"])
    try:
        d.get(r["url"]); time.sleep(8)
        text = d.execute_script("return document.body.innerText")
        prices = sorted({int(x.replace(",", "")) for x in re.findall(r"₹\s?([\d,]{4,})", text)})
        found = want in prices
        blocked = bool(re.search(r"access denied|captcha|are you a robot|request blocked", text, re.I))
        verdict = "MATCH (price on page)" if found else ("BLOCKED (store refused headless browser)" if blocked else "NOT FOUND")
        out.append({"store": store, "search_price": want, "verdict": verdict, "page_prices_sample": prices[:8], "title": r["title"]})
    except Exception as e:
        out.append({"store": store, "search_price": want, "verdict": f"ERROR {type(e).__name__}", "title": r["title"]})
    print(f"{store:9} ₹{want:,} -> {out[-1]['verdict']}  {out[-1].get('page_prices_sample', '')}")
d.quit()
(ROOT / "logs" / "page_price_check.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
