import time
# --- product page
page.click("button.store-tab-pill:has-text('Croma')"); time.sleep(1.5)
page.locator(".product-info h3").first.click(); time.sleep(1.5)
shot("07_product_page", full_page=False)
txt = page.inner_text("body")
for key in ["No rating", "Store rating", "indicative", "Not found", "4.4/5", "Verified Customer Ratings", "authentic"]:
    print(f"  product page contains {key!r}: {key in txt}")
# --- orders page
page.click("button.sidebar-link:has-text('Orders')"); time.sleep(1.5)
shot("08_orders")
print("orders page:", page.locator(".orders-page").inner_text()[:250].replace("\n", " | "))
# --- price alerts: add a watch from a card, view page, remove it
page.click("button.sidebar-link:has-text('All Products')"); time.sleep(1)
page.click("button.store-tab-pill:has-text('Croma')"); time.sleep(1.5)
page.locator(".wishlist-button").first.click(); time.sleep(2)
print("after ♡:", page.locator("[role=status]").first.inner_text())
shot("09_heart_clicked")
page.click("button.sidebar-link:has-text('Price Alerts')"); time.sleep(2)
shot("10_price_alerts")
print("alerts page:", page.locator(".orders-page").inner_text()[:500].replace("\n", " | "))
page.locator("button:has-text('Remove')").first.click(); time.sleep(1.5)
print("after remove, watching:", page.locator("h3:has-text('Watching')").inner_text())
# --- checkout modal: OPEN ONLY (no launch / start)
page.click("button.sidebar-link:has-text('All Products')"); time.sleep(1)
page.click("button.store-tab-pill:has-text('Flipkart')"); time.sleep(1.5)
page.locator("button:has-text('Start store checkout')").first.click(); time.sleep(2.5)
shot("11_checkout_modal")
body = page.inner_text("body")
for key in ["salefox.demo6@rediffmail.com", "salefox.demo3@rediffmail.com", "GST number", "No ID set"]:
    print(f"  checkout shows {key!r}: {key in body}")
import urllib.request, json as J
print("engine status after opening modal:", J.load(urllib.request.urlopen("http://127.0.0.1:5077/api/automation/flipkart/status"))["status"])
