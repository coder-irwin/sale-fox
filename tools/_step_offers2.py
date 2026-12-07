import time
page.click("button.store-tab-pill:has-text('Croma')"); time.sleep(1.5)
page.locator("button.card-view-offers-btn:has-text('View Offers')").first.click(); time.sleep(1.2)
page.locator("button:has-text('Comparison')").last.click(); time.sleep(1)
print("viewing:", page.locator(".hero-product-title").inner_text())
for r in page.evaluate("() => [...document.querySelectorAll('.comparison-row')].map(r => r.innerText.replace(/\\s+/g,' ').trim().slice(0,110))"): print("  ", r)
print("banner:", page.locator(".comparison-header-banner h4").inner_text())
shot("06_comparison_fixed")
