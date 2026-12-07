import time, urllib.request
def statuses():
    return {b["id"]: b["status"] for b in json.load(urllib.request.urlopen("http://127.0.0.1:5077/api/brands"))}
page.fill("input.big-search-input-field", "vivo t4 lite")
page.click("button.big-search-submit-btn")
t = time.time(); time.sleep(4)
while time.time() - t < 180:
    s = statuses()
    if "running" not in s.values():
        break
    time.sleep(3)
time.sleep(4)  # let the UI poll pick up final states
print(f"waited {time.time()-t:.0f}s; backend:", statuses())
for b in ["reliance", "amazon", "samsung", "vivo"]:
    st = json.load(urllib.request.urlopen(f"http://127.0.0.1:5077/api/brands/{b}/status"))
    print(f"  {b}: {st['status']} | {st['message'][:150]}")
chips = page.evaluate("() => [...document.querySelectorAll('.scraper-chip')].map(c => c.innerText.replace(/\\s+/g,' ').trim() + ' [' + c.className.replace('scraper-chip','').trim() + ']')")
print("UI chips:", " | ".join(chips))
shot("02_search_top")
page.mouse.wheel(0, 650); time.sleep(1)
shot("03_search_results")
print("cards:", page.evaluate("() => document.querySelectorAll('.wishlist-button').length"))
