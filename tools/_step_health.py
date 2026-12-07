import time
page.click("button.sidebar-link:has-text('Store Health')"); time.sleep(2)
page.locator(".orders-page").screenshot(path="screenshots/26_store_health.png")
print(page.locator(".orders-page").inner_text()[:700])
print("\nsearch placeholder:", page.locator("input.big-search-input-field").get_attribute("placeholder"))
