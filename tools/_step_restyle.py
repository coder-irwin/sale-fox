import time
page.click("button.sidebar-link:has-text('Orders')"); time.sleep(1.5)
page.locator(".orders-page").scroll_into_view_if_needed(); time.sleep(0.5)
page.locator(".orders-page").screenshot(path=str(__import__('pathlib').Path('screenshots/12_orders_restyled.png')))
c = page.evaluate("() => { const p = document.querySelector('.orders-header p'); const s = getComputedStyle(p); const b = getComputedStyle(document.querySelector('.orders-page')); return [s.color, b.backgroundColor]; }")
print("subtitle color / page background:", c)
page.click("button.sidebar-link:has-text('Price Alerts')"); time.sleep(1.5)
page.locator(".orders-page").screenshot(path=str(__import__('pathlib').Path('screenshots/13_alerts_restyled.png')))
