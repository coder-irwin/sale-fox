import time
page.click("button.sidebar-link:has-text('Orders')"); time.sleep(3)
rows = page.locator(".orders-table tbody tr")
for i in range(min(rows.count(), 3)):
    print("ROW:", rows.nth(i).inner_text().replace("\n", " | ")[:260])
print("cancel buttons:", page.get_by_role("button", name="Cancel order").count())
page.locator(".orders-page").screenshot(path="screenshots/30_orders_cancel_tracking.png")
