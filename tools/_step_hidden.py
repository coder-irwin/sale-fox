import time, re, urllib.request
reqs = []
page.on("request", lambda r: reqs.append(r.url) if "/api/brands/" in r.url and r.method == "POST" else None)
page.reload(wait_until="networkidle"); time.sleep(1.5)
txt = page.inner_text("body")
print("headline:", re.search(r"Compare Live Prices Across[^\n]*", txt).group(0))
print("badge   :", re.search(r"Live Multi-Store[^\n]*", txt).group(0))
print("button  :", page.locator("button.big-search-submit-btn").inner_text().replace("\n", " "))
print("placeholder:", page.locator("input.big-search-input-field").get_attribute("placeholder"))
print("pills   :", [p.replace("\n", " ") for p in page.locator("button.store-tab-pill").all_inner_texts()])
print("chips   :", [c.replace("\n", " ") for c in page.locator("button.scraper-chip").all_inner_texts()])
page.click("button.scraper-dropdown-btn"); time.sleep(0.5)
print("dropdown:", [o.strip() for o in page.locator("[class*=dropdown] li, [class*=dropdown-option], [role=option]").all_inner_texts()][:12])
page.keyboard.press("Escape"); time.sleep(0.3)
chans = page.evaluate("() => document.querySelectorAll('.product-card, [class*=product-card]').length")
# hidden-store products on the home grid: look for their store badges / sellers
grid = page.inner_text("body")
print("home grid mentions 'Oppo Official'/'Vivo Official'/'Apple Official':",
      [b for b in ["Oppo Official", "Vivo Official", "Apple Official"] if b in grid] or "none")
shot("17_hidden_home")
# search
page.fill("input.big-search-input-field", "vivo t4 lite")
page.click("button.big-search-submit-btn")
st = lambda: {b["id"]: b["status"] for b in json.load(urllib.request.urlopen("http://127.0.0.1:5077/api/brands"))}
t = time.time(); time.sleep(4)
while "running" in st().values() and time.time() - t < 180: time.sleep(3)
time.sleep(5)
print("\nstores the browser asked to scrape:", sorted({u.split('/api/brands/')[1].split('/')[0] for u in reqs}))
print("responded line:", re.search(r"Parallel Scraper Live Engine[^\n]*", page.inner_text("body"), re.I).group(0))
print("chips after search:", [c.replace("\n", " ") for c in page.locator("button.scraper-chip").all_inner_texts()])
shot("18_hidden_search")
page.locator("button.card-view-offers-btn:has-text('View Offers')").first.click(); time.sleep(1.2)
tab = page.locator("button:has-text('Comparison')").last
print("comparison tab:", tab.inner_text())
tab.click(); time.sleep(1)
rows = page.evaluate("() => [...document.querySelectorAll('.comparison-row')].map(r => r.innerText.replace(/\\s+/g,' ').trim().slice(0,40))")
print("comparison rows:", len(rows)); [print("   ", r) for r in rows]
shot("19_hidden_comparison")
