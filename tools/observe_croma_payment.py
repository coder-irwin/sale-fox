"""Observe Croma's payment page like a person: product -> Add to Cart -> Checkout -> Proceed To Payment, close the
"Additional Offers" pop-up, wait for the payment methods, read them (and any iframes), then empty the cart.
NEVER clicks Pay / Place Order. Usage: python tools/observe_croma_payment.py <product_url>"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ecommerce-gateway/sale-fox-backend-main"))
sys.path.insert(0, str(ROOT / "ecommerce-gateway/sale-fox-backend-main/automation"))
import price_breakdown as pb  # noqa: E402
from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.common.action_chains import ActionChains  # noqa: E402

OUT = ROOT / "analysis" / "observe_2026-12-07"


def body(d):
    return d.execute_script("return document.body ? document.body.innerText : ''") or ""


def empty_cart(d):
    for _ in range(4):
        d.get("https://www.croma.com/cart")
        time.sleep(7)
        b = [x for x in d.find_elements(By.CSS_SELECTOR, "button.cart-del") if x.is_displayed()]
        if not b:
            break
        d.execute_script("arguments[0].scrollIntoView({block:'center'})", b[0])
        b[0].click()
        time.sleep(2)
        for y in d.find_elements(By.XPATH, "//button[normalize-space(.)='Yes']"):
            if y.is_displayed():
                y.click()
                time.sleep(4)
                break
    return "your cart is empty" in body(d).lower()


def main():
    url = sys.argv[1]
    rep = {}
    with pb._browser_lock:
        d = pb.profile_tab("croma", "croma", 1)
        try:
            d.set_window_size(1400, 1000)
            d.get(url)
            time.sleep(8)
            d.execute_script("arguments[0].click()", d.find_element(By.CSS_SELECTOR, "button.pdp-add-to-cart"))
            time.sleep(5)
            d.get("https://www.croma.com/cart")
            time.sleep(8)
            co = [e for e in d.find_elements(By.XPATH, "//button[normalize-space(.)='Checkout']") if e.is_displayed()]
            ActionChains(d).move_to_element(co[0]).click().perform()
            time.sleep(9)
            rep["after_checkout_url"] = d.current_url
            p = d.execute_script("return [...document.querySelectorAll('div.btn-payment-checkout')].find(e=>e.offsetParent)")
            d.execute_script("arguments[0].scrollIntoView({block:'center'})", p)
            time.sleep(1)
            ActionChains(d).move_to_element(p).click().perform()
            time.sleep(8)
            rep["payment_url"] = d.current_url
            d.save_screenshot(str(OUT / "croma_pay_a_popup.png"))
            # the pop-up: record its markup, then close it the way a person does (the X in its top-right corner)
            rep["popup_html"] = d.execute_script("""
              const h = [...document.querySelectorAll('*')].find(e => e.childElementCount===0 && /^Additional Offers$/.test((e.textContent||'').trim()));
              if (!h) return null;
              let box = h; for (let i=0;i<6;i++) box = box.parentElement;
              return box.outerHTML.replace(/>[^<]{40,}</g, '>…<').slice(0, 2500);""")
            closers = d.execute_script("""
              const h = [...document.querySelectorAll('*')].find(e => e.childElementCount===0 && /^Additional Offers$/.test((e.textContent||'').trim()));
              if (!h) return [];
              const hr = h.getBoundingClientRect();
              return [...document.querySelectorAll('button,svg,[role=button],img,span,i')].filter(e => {
                 const r = e.getBoundingClientRect(); return r.width>6 && r.width<64 && r.height<64 && r.top < hr.top + 10 && r.top > hr.top - 80 && r.left > hr.left + 500; })
                 .map(e => { const r = e.getBoundingClientRect(); return {tag: e.tagName, aria: e.getAttribute('aria-label'), cls: String(e.className && e.className.baseVal !== undefined ? e.className.baseVal : e.className).slice(0,50), x: r.x + r.width/2, y: r.y + r.height/2}; });""")
            rep["popup_close_candidates"] = closers
            xb = [e for e in d.find_elements(By.CSS_SELECTOR, "button.paymentOffer-closeButton-hotfix") if e.is_displayed()]
            rep["close_button_found"] = bool(xb)
            if xb:
                ActionChains(d).move_to_element(xb[0]).click().perform()
                time.sleep(3)
            rep["popup_still_open"] = bool(d.execute_script("return [...document.querySelectorAll('*')].some(e => e.childElementCount===0 && /^Additional Offers$/.test((e.textContent||'').trim()) && e.getBoundingClientRect().height > 0)"))
            sizes = []
            for i in range(10):
                time.sleep(3)
                fr = [f for f in d.find_elements(By.TAG_NAME, "iframe") if "juspay" in (f.get_attribute("src") or "")]
                sizes.append(fr[0].rect["height"] if fr else None)
                if fr and fr[0].rect["height"] > 100:
                    break
            rep["juspay_heights_over_time"] = sizes
            d.save_screenshot(str(OUT / "croma_pay_b_methods.png"))
            jus = [f for f in d.find_elements(By.TAG_NAME, "iframe") if "juspay" in (f.get_attribute("src") or "")]
            rep["juspay_frame_visible"] = bool(jus and jus[0].is_displayed())
            rep["juspay_frame_rect"] = jus[0].rect if jus else None
            if jus:
                d.switch_to.frame(jus[0])
                for i in range(10):
                    jt = d.execute_script("return document.body ? document.body.innerText : ''") or ""
                    if len(jt) > 200:
                        break
                    time.sleep(2)
                rep["juspay_text"] = jt[:2500]
                tabs = [e for e in d.find_elements(By.XPATH, "//*[normalize-space(.)='UPI']") if e.is_displayed() and not e.find_elements(By.XPATH, ".//*[normalize-space(.)='UPI']")]
                rep["upi_tab"] = [(e.tag_name, e.get_attribute("id")) for e in tabs]
                if tabs:
                    ActionChains(d).move_to_element(tabs[0]).click().perform()
                    time.sleep(3)
                    rep["upi_text"] = d.execute_script("return document.body.innerText")[:1200]
                rep["juspay_inputs"] = d.execute_script("return [...document.querySelectorAll('input,button,[role=button]')].filter(e=>e.offsetParent).map(e=>[e.tagName, e.id||e.name||'', e.placeholder||'', (e.innerText||e.value||'').trim().slice(0,30)]).slice(0,40)")
                d.switch_to.default_content()
            rep["payment_text"] = body(d)[:1500]
            d.save_screenshot(str(OUT / "croma_pay_c_upi.png"))
            rep["iframes"] = [(f.get_attribute("src") or "")[:120] for f in d.find_elements(By.TAG_NAME, "iframe")]
        finally:
            try:
                rep["cart_emptied"] = empty_cart(d)
            except Exception as exc:  # noqa: BLE001
                rep["cart_error"] = str(exc)[:120]
            pb.close_profile_tab(d)
    (OUT / "croma_payment_observe.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False))
    print(json.dumps({k: v for k, v in rep.items() if k not in ("payment_text", "juspay_text", "popup_html")}, indent=1, ensure_ascii=False))
    print("POPUP HTML:", (rep.get("popup_html") or "")[:1200])
    print("UPI TEXT:", rep.get("upi_text", "").replace("\n", " | "))
    print("JUSPAY TEXT:", rep.get("juspay_text", "")[:1500].replace("\n", " | "))
    print("PAYMENT TEXT:", rep.get("payment_text", "")[:400].replace("\n", " | "))


if __name__ == "__main__":
    main()
