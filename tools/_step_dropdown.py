import time
page.click("button.scraper-dropdown-btn"); time.sleep(0.6)
opts = page.evaluate("""() => [...document.querySelectorAll('[class*=scraper-dropdown] *')]
  .filter(e => e.offsetParent && e.children.length === 0 && e.innerText.trim())
  .map(e => e.innerText.trim())""")
print("visible leaf texts in dropdown:", opts)
page.locator("[class*=scraper-dropdown]").first.screenshot(path="screenshots/20_dropdown.png")
