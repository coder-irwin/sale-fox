"""How many units can one account buy per order? Add the product to the cart, press "+" until the store refuses,
record the highest quantity accepted and any limit message, then remove the item again. Background profiles only;
nothing is ordered. Usage: python tools/probe_qty_limits.py <compare json> <storage_gb>"""
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ecommerce-gateway/sale-fox-backend-main"))
sys.path.insert(0, str(ROOT / "ecommerce-gateway/sale-fox-backend-main/automation"))
import price_breakdown as pb  # noqa: E402
from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.support.ui import Select  # noqa: E402

LIMIT_RE = re.compile(r"[^\n]{0,60}(maximum|max\.?|limit|only \d+|cannot add|can't add|exceed|per customer|per order|not available in this quantity)[^\n]{0,60}", re.I)
STORES = {  # store: (profile dir, engine key, account, cart url)
    "flipkart": ("flipkart", "flipkart", 3, "https://www.flipkart.com/viewcart"),
    "amazon": ("amazon", "amazon", 1, "https://www.amazon.in/gp/cart/view.html"),
    "jiomart": ("jiomart", "jiomart", 1, "https://www.jiomart.com/cart/bag"),
    "reliance": ("reliance-digital", "reliance", 1, "https://www.reliancedigital.in/cart"),
    "croma": ("croma", "croma", 1, "https://www.croma.com/cart"),
}


def text(d):
    return d.execute_script("return document.body ? document.body.innerText : ''") or ""


def click_add(d, store):
    labels = r"^(add to cart|add to bag|add to basket)$"
    for e in d.find_elements(By.XPATH, "//button | //input[@type='submit' or @type='button'] | //*[@role='button']"):
        try:
            t = (e.text or e.get_attribute("value") or e.get_attribute("aria-label") or "").strip().lower()
            if re.match(labels, t) and e.is_displayed():
                d.execute_script("arguments[0].scrollIntoView({block:'center'})", e)
                try:
                    e.click()
                except Exception:
                    d.execute_script("arguments[0].click()", e)
                return True
        except Exception:
            continue
    if store == "croma":
        b = d.find_elements(By.CSS_SELECTOR, "button.pdp-add-to-cart")
        if b:
            d.execute_script("arguments[0].click()", b[0])
            return True
    if store == "flipkart":  # new layout: icon-only cart button next to "Buy now"
        b = [e for e in d.find_elements(By.XPATH, "//button[.//*[name()='svg']][not(normalize-space())]") if e.is_displayed()]
        for e in b:
            r = e.rect
            if r["y"] > 600:
                d.execute_script("arguments[0].click()", e)
                return True
    return False


def row_for(d, words):
    """Smallest element containing the product title and a quantity control."""
    return d.execute_script("""
      const words = arguments[0];
      const all = [...document.querySelectorAll('div,li,section,form')].filter(e => e.offsetParent &&
        words.every(w => (e.innerText||'').toLowerCase().includes(w)) && (e.innerText||'').length < 1500);
      all.sort((a,b) => (a.innerText||'').length - (b.innerText||'').length);
      for (const e of all) { if (e.querySelector('select, button, [role=button], input')) return e; }
      return null;""", words)


def qty_value(d, row):
    return d.execute_script("""
      const r = arguments[0]; if (!r) return null;
      const s = r.querySelector('select'); if (s) return s.value;
      const i = [...r.querySelectorAll('input')].find(i => /^\\d+$/.test(i.value)); if (i) return i.value;
      const t = [...r.querySelectorAll('*')].find(e => e.childElementCount===0 && /^\\s*(qty:?\\s*)?\\d{1,2}\\s*$/i.test(e.textContent||'') && e.offsetParent);
      return t ? t.textContent.replace(/\\D/g,'') : null;""", row)


def press_plus(d, row, store):
    if store == "amazon":
        s = d.execute_script("return arguments[0] ? arguments[0].querySelector('select') : null", row)
        if s:
            opts = d.execute_script("return [...arguments[0].options].map(o=>o.value)", s)
            return {"select_options": opts}
    plus = d.execute_script("""
      const r = arguments[0]; if (!r) return null;
      return [...r.querySelectorAll('button,[role=button],div,span')].find(e => e.offsetParent && (
        /^\\s*\\+\\s*$/.test(e.innerText||'') || /increase|plus|increment/i.test((e.getAttribute('aria-label')||'') + ' ' + String(e.className))));""", row)
    if not plus:
        return None
    try:
        plus.click()
    except Exception:
        d.execute_script("arguments[0].click()", plus)
    return True


def probe(store, url, title):
    sdir, key, account, cart = STORES[store]
    words = [w for w in re.findall(r"[a-z0-9]+", title.lower()) if len(w) > 2][:3]
    out = {"store": store, "account": account}
    with pb._browser_lock:
        d = pb.profile_tab(sdir, key, account)
        try:
            d.get(url)
            time.sleep(7)
            out["added"] = click_add(d, store)
            time.sleep(4)
            d.get(cart)
            time.sleep(7)
            row = row_for(d, words)
            out["in_cart"] = bool(row)
            if not row:
                out["note"] = "product not found in cart"
                return out
            seen = [qty_value(d, row)]
            res = press_plus(d, row, store)
            if isinstance(res, dict):  # Amazon: the quantity menu lists what one order allows
                out["max_per_order"] = max(int(v) for v in res["select_options"] if v.isdigit())
                out["how"] = "Amazon cart quantity menu"
            elif res is None:
                out["note"] = "no + control on this cart row (quantity fixed at 1?)"
            else:
                for _ in range(14):
                    time.sleep(2.5)
                    row = row_for(d, words) or row
                    seen.append(qty_value(d, row))
                    msg = LIMIT_RE.search(text(d))
                    if msg:
                        out["limit_message"] = msg.group(0).strip()[:160]
                    if len(seen) > 2 and seen[-1] == seen[-2] == seen[-3]:
                        break
                    if press_plus(d, row, store) is None:
                        break
                nums = [int(v) for v in seen if v and str(v).isdigit()]
                out["max_per_order"] = max(nums) if nums else None
                out["quantities_seen"] = seen
                out["how"] = "pressed + until the store stopped"
        finally:
            # leave the cart as it was: remove the probed product (real click, confirm pop-ups)
            try:
                d.get(cart)
                time.sleep(5)
                row = row_for(d, words)
                for _ in range(3):
                    if not row:
                        break
                    rm = d.execute_script("""return [...arguments[0].querySelectorAll('button,a,div,span,input')].find(e => e.offsetParent &&
                        /^(remove|delete)$/i.test((e.innerText||e.value||e.getAttribute('aria-label')||'').trim()) || /cart-del|delete-btn|quantityBtnMinus/.test(String(e.className)))""", row)
                    if not rm:
                        break
                    try:
                        rm.click()
                    except Exception:
                        d.execute_script("arguments[0].click()", rm)
                    time.sleep(2.5)
                    for c in d.find_elements(By.XPATH, "//*[contains(@class,'yes-btn')] | //*[@role='dialog']//button | //*[contains(@class,'modal')]//button"):
                        if c.is_displayed() and (c.text or "").strip().lower() in ("remove", "yes", "confirm", "delete"):
                            c.click()
                            time.sleep(2)
                            break
                    if store == "amazon":
                        break
                    d.get(cart)
                    time.sleep(4)
                    row = row_for(d, words)
                out["removed_after"] = not bool(row_for(d, words))
            except Exception as exc:  # noqa: BLE001
                out["cleanup_error"] = str(exc)[:120]
            pb.close_profile_tab(d)
    return out


def main():
    data = json.load(open(sys.argv[1]))
    gb = float(sys.argv[2])
    results = []
    for s in data["stores"]:
        if s["store"] not in STORES:
            continue
        L = [l for l in s["listings"] if (l["storage_gb"] or 0) == gb and l.get("in_stock") is not False]
        if not L:
            continue
        try:
            r = probe(s["store"], L[0]["url"], L[0]["title"])
        except Exception as exc:  # noqa: BLE001
            r = {"store": s["store"], "error": str(exc)[:200]}
        r["product"] = L[0]["title"][:60]
        results.append(r)
        print(json.dumps(r, ensure_ascii=False))
    (ROOT / "logs" / "qty_limits.json").write_text(json.dumps(results, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
