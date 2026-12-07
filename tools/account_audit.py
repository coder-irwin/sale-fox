"""Read-only audit of a logged-in store profile: name, saved addresses, GST details, recent orders.
Opens the profile's own Chrome (headless) - nothing is clicked except navigation, nothing is changed.
Usage: account_audit.py flipkart 2"""
import json, re, sys, time
from pathlib import Path
from selenium import webdriver
from selenium.webdriver.common.by import By

store, account = sys.argv[1], int(sys.argv[2])
profile = Path.home() / ".sale-fox" / "chrome-profiles" / store / f"account_{account}"
o = webdriver.ChromeOptions()
o.add_argument(f"--user-data-dir={profile}")
o.add_argument("--headless=new"); o.add_argument("--window-size=1440,1000")
o.add_argument("--user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36")
d = webdriver.Chrome(options=o)
PAGES = {"flipkart": [("account", "https://www.flipkart.com/account/?rd=0&link=home_account"),
                      ("addresses", "https://www.flipkart.com/account/addresses"),
                      ("orders", "https://www.flipkart.com/account/orders")]}
out = {}
try:
    for name, url in PAGES[store]:
        d.get(url); time.sleep(6)
        lines = [l.strip() for l in d.find_element(By.TAG_NAME, "body").text.split("\n") if l.strip()]
        out[name] = {"url": d.current_url, "lines": lines[:120]}
        shot = Path(__file__).resolve().parents[1] / "screenshots" / f"audit_{store}_{account}_{name}.png"
        d.save_screenshot(str(shot))
    out["gstins_seen"] = sorted(set(re.findall(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b", json.dumps(out))))
finally:
    d.quit()
dest = Path(__file__).resolve().parents[1] / "logs" / f"audit_{store}_{account}.json"
dest.write_text(json.dumps(out, indent=1, ensure_ascii=False))
print("saved", dest)
