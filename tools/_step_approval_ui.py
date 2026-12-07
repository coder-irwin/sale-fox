import time, json, urllib.request
st = lambda: {b["id"]: b["status"] for b in json.load(urllib.request.urlopen("http://127.0.0.1:5077/api/brands"))}
page.fill("input.big-search-input-field", "boat airdopes 141 elite"); page.click("button.big-search-submit-btn")
t = time.time(); time.sleep(4)
while "running" in st().values() and time.time() - t < 120: time.sleep(3)
time.sleep(4)
card = page.locator(".product-card", has_text="141 Elite").filter(has_text="Flipkart").first
print("card:", card.locator("h3").inner_text()[:70])
card.get_by_text("Start store checkout").click(); time.sleep(3)
print("modal header:", page.locator(".samsung-bulk-header").inner_text().replace("\n", " ")[:120])
time.sleep(0.5)
page.locator("button", has_text="Start Checkout Flow").first.scroll_into_view_if_needed(); page.locator("button", has_text="Start Checkout Flow").first.click()
t = time.time()
while time.time() - t < 120:
    if page.locator(".final-approval-panel").count(): break
    time.sleep(2)
time.sleep(2)
panel = page.locator(".final-approval-panel")
print("APPROVAL PANEL:", panel.inner_text().replace("\n", " ")[:300] if panel.count() else "NOT SHOWN")
panel.scroll_into_view_if_needed() if page.locator(".final-approval-panel").count() else None
page.screenshot(path="screenshots/29_dashboard_approval_panel.png")
print("approve button visible:", page.get_by_role("button", name="✅ Approve & place order").is_visible() if page.locator(".final-approval-panel").count() else None)
if panel.count():
    page.get_by_role("button", name="✖ Stop (don’t order)").click(); time.sleep(3)
    print("after Stop:", json.load(urllib.request.urlopen("http://127.0.0.1:5077/api/automation/flipkart/status"))["status"])
