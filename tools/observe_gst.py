"""Observe where Croma / JioMart / Reliance offer a GST invoice: product -> Add to Cart -> cart -> Checkout,
read the GST option, then remove the item again. NEVER clicks Place Order / Pay: nothing can be ordered.
Usage: python tools/observe_gst.py <store> <product_url>
"""
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ecommerce-gateway/sale-fox-backend-main/automation"))
import chrome_session  # noqa: E402
from selenium import webdriver  # noqa: E402
from selenium.webdriver.common.by import By  # noqa: E402

OUT = ROOT / "analysis" / "observe_2026-12-07"
CART = {"croma": "https://www.croma.com/cart", "jiomart": "https://www.jiomart.com/checkout/cart",
        "reliance": "https://www.reliancedigital.in/cart"}
FORBIDDEN = re.compile(r"place\s*order|pay\s*now|pay\s*₹|confirm\s*order|make\s*payment", re.I)


def visible_text(d):
    return d.execute_script("return document.body.innerText") or ""


def click_label(d, pattern, avoid=FORBIDDEN):
    for e in d.find_elements(By.XPATH, "//button | //a | //*[@role='button'] | //div[string-length(normalize-space(.))<30] | //span[string-length(normalize-space(.))<30]"):
        try:
            t = (e.text or "").strip()
            if t and len(t) < 40 and re.search(pattern, t, re.I) and not avoid.search(t) and e.is_displayed():
                d.execute_script("arguments[0].scrollIntoView({block:'center'}); arguments[0].click();", e)
                return t
        except Exception:
            continue
    return None


def gst_lines(text):
    return [l.strip()[:160] for l in text.splitlines() if re.search(r"\bGST|GSTIN|tax invoice|business|company name", l, re.I)]


def main():
    store, url = sys.argv[1], sys.argv[2]
    port = chrome_session.debug_port(store, 1)
    if not chrome_session.devtools_alive(port):
        from unified_automation import get_engine
        get_engine(store).launch_browser(1)
    o = webdriver.ChromeOptions()
    o.debugger_address = f"127.0.0.1:{port}"
    d = webdriver.Chrome(options=o)
    d.switch_to.new_window("tab")
    report = {"store": store, "url": url, "steps": []}
    try:
        d.get(url)
        time.sleep(7)
        report["product_page_gst"] = gst_lines(visible_text(d))
        clicked = click_label(d, r"^add to cart$")
        report["steps"].append({"add_to_cart": clicked})
        time.sleep(5)
        d.get(CART[store])
        time.sleep(7)
        cart = visible_text(d)
        report["cart_has_item"] = "S25" in cart
        report["cart_gst"] = gst_lines(cart)
        clicked = click_label(d, r"^(checkout|proceed to checkout|proceed|continue|buy now)$")
        report["steps"].append({"checkout": clicked})
        time.sleep(9)
        page = visible_text(d)
        report["checkout_url"] = d.current_url
        report["checkout_gst"] = gst_lines(page)
        report["checkout_sample"] = page[:900]
        report["login_needed"] = bool(re.search(r"enter (your )?(mobile|phone|email)|login|sign in|otp", page[:1500], re.I))
        d.save_screenshot(str(OUT / f"gst_{store}_checkout.png"))
        # tidy up: remove the S25 we added
        d.get(CART[store])
        time.sleep(6)
        removed = None
        for e in d.find_elements(By.XPATH, "//*[contains(., 'S25')]/ancestor::*[position()<8]//*[self::button or self::a or self::span or self::div][normalize-space(.)='Remove' or normalize-space(.)='REMOVE' or normalize-space(.)='Delete']"):
            if e.is_displayed():
                d.execute_script("arguments[0].click();", e)
                removed = True
                time.sleep(3)
                click_label(d, r"^(remove|yes|yes, remove|confirm)$")
                break
        report["removed_from_cart"] = removed
    finally:
        d.close()
    (OUT / f"gst_{store}.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
    print(json.dumps({k: v for k, v in report.items() if k != "checkout_sample"}, indent=1, ensure_ascii=False))
    print("checkout page starts:", report.get("checkout_sample", "")[:500].replace("\n", " | "))


if __name__ == "__main__":
    main()
