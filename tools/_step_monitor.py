import time, re, urllib.request
Q = "Acer Nitro ED340CUR J0 34-inch UWQHD Curved Gaming Monitor | 3440x1440 | 120Hz | 1ms VRB | 1500R | USB-C 90W PD | AMD FreeSync Premium | HDR10 | 99% sRGB | 2X HDMI 2.1 | DP 1.4 | 2Wx2 Speakers"
st = lambda: {b["id"]: b["status"] for b in json.load(urllib.request.urlopen("http://127.0.0.1:5077/api/brands"))}
page.fill("input.big-search-input-field", Q)
page.click("button.big-search-submit-btn")
t = time.time(); time.sleep(4)
while "running" in st().values() and time.time() - t < 180: time.sleep(3)
time.sleep(5)
body = page.inner_text("body")
for pat in [r"Search Results for[^\n]*", r"Showing \d+[^\n]*", r"Lowest Price Found:[^\n]*", r"No [^\n]*found[^\n]*", r"PARALLEL SCRAPER[^\n]*"]:
    m = re.search(pat, body, re.I); print(pat[:20], "->", m.group(0)[:150] if m else "(none)")
print("chips:", [c.replace("\n", " ") for c in page.locator("button.scraper-chip").all_inner_texts()])
print("cards shown:", page.locator(".product-info h3").count())
shot("21_monitor_search")
