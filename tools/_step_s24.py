import time, urllib.request
st = lambda: {b["id"]: b["status"] for b in json.load(urllib.request.urlopen("http://127.0.0.1:5077/api/brands"))}
while "running" in st().values(): time.sleep(2)
page.fill("input.big-search-input-field", "samsung galaxy s24")
page.click("button.big-search-submit-btn")
t = time.time(); time.sleep(4)
while "running" in st().values() and time.time() - t < 180: time.sleep(3)
time.sleep(5)
body = page.inner_text("body")
import re
m = re.search(r"Lowest Price Found:[^\n]*", body); print("banner:", m.group(0) if m else "(none)")
m = re.search(r"Showing \d+ products[^\n]*", body); print(m.group(0) if m else "")
titles = page.evaluate("() => [...document.querySelectorAll('.product-info h3')].map(h => h.innerText.trim())")
prices = page.evaluate("() => [...document.querySelectorAll('.product-info')].map(p => (p.innerText.match(/₹[\\d,]+/)||[''])[0])")
for t_, p_ in zip(titles, prices): print("  ", p_.rjust(9), "|", t_[:80])
shot("16_s24_search")
