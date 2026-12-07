import time, json, urllib.request
st = lambda: {b["id"]: b["status"] for b in json.load(urllib.request.urlopen("http://127.0.0.1:5077/api/brands"))}
def search(q):
    while "running" in st().values(): time.sleep(2)
    page.fill("input.big-search-input-field", q); page.click("button.big-search-submit-btn")
    t = time.time(); time.sleep(4)
    while "running" in st().values() and time.time() - t < 180: time.sleep(3)
    time.sleep(5)
cards = lambda: page.evaluate("""() => [...document.querySelectorAll('.product-card')].map(c => ({
  t: c.querySelector('.product-info h3')?.innerText.trim().slice(0, 45),
  rel: !!c.querySelector('.product-related-tag')}))""")
for q in ["one plus 13"]:
    search(q)
    cs = cards()
    print(f"\n### {q!r}: {len(cs)} cards, {sum(c['rel'] for c in cs)} labelled 'Related (not exact)'")
    print("   pills:", [p.replace("\n", " ") for p in page.locator("button.store-tab-pill").all_inner_texts()])
    print("   chips:", [c.replace("\n", " ")[:60] for c in page.locator(".scraper-status-chip, .status-chip").all_inner_texts()][:6])
    b = page.locator(".best-price-banner")
    print("   lowest-price banner:", b.inner_text().replace("\n", " ")[:140] if b.count() else "(none)")
    for c in cs[:3] + [c for c in cs if c["rel"]][:3]: print("    ", "RELATED" if c["rel"] else "exact  ", c["t"])
shot("27_related_results_oneplus13")
page.click("button.store-tab-pill:has-text('Croma')"); time.sleep(1.5)
page.locator(".product-card").first.screenshot(path="screenshots/28_related_card_croma.png")
