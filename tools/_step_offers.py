import time
page.click("button.store-tab-pill:has-text('Croma')"); time.sleep(1.5)
card = page.locator(".wishlist-button").first.locator("xpath=ancestor::*[contains(@class,'product')][1]")
print("first card text:", page.locator("button.card-view-offers-btn:has-text('View Offers')").first.locator("xpath=ancestor::div[3]").inner_text()[:300].replace("\n"," | "))
page.locator("button.card-view-offers-btn:has-text('View Offers')").first.click(); time.sleep(1.5)
shot("04_offers_modal")
print("modal text (first 700):", page.locator(".offers-modal-subtitle").inner_text())
tab = page.locator("button:has-text('Price Comparison'), button:has-text('Compare')").last
print("tabs found:", page.locator("button:has-text('Comparison')").count())
page.locator("button:has-text('Comparison')").last.click(); time.sleep(1)
shot("05_comparison_tab")
rows = page.evaluate("() => [...document.querySelectorAll('.comparison-row')].map(r => r.innerText.replace(/\\s+/g,' ').trim())")
print("\n".join(rows))
print("banner:", page.locator(".comparison-header-banner").inner_text().replace("\n"," | "))
