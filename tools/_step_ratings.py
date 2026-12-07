import time
page.click("button.store-tab-pill:has-text('All 10 Stores')"); time.sleep(1.5)
print("ratings on home cards:", sorted(set(page.evaluate("() => [...document.querySelectorAll('.product-rating')].map(r=>r.innerText.replace(/\\s+/g,' ').trim())"))))
