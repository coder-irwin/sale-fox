"""Fail-closed quantity selection helpers shared by checkout pipelines."""

import re
import time
from typing import Any

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select

MAX_BULK_QUANTITY = 10

_STORE_SELECTORS = {
    "amazon": (
        "select#quantity",
        "select[name='quantity']",
        "input#quantity",
        "input[name*='quantity' i]",
    ),
    "apple": (
        "select[name*='quantity' i]",
        "select[id*='quantity' i]",
        "input[name*='quantity' i]",
        "input[id*='quantity' i]",
        "select[aria-label*='quantity' i]",
        "input[aria-label*='quantity' i]",
    ),
    "croma": (
        "select[name*='quantity' i]",
        "select[id*='quantity' i]",
        "input[name*='quantity' i]",
        "input[id*='quantity' i]",
        "input[class*='quantity' i]",
    ),
    "flipkart": (
        "select[name*='quantity' i]",
        "input[name*='quantity' i]",
        "input[aria-label*='quantity' i]",
        "input[class*='qty' i]",
    ),
    "jiomart": (
        "input[class*='qty' i]",
        "input[id*='qty' i]",
        "input[name*='qty' i]",
        "input[name*='quantity' i]",
        "[class*='qty' i][class*='value' i]",
        "[class*='quantity' i][class*='value' i]",
        "[class*='qty' i]",
        "[class*='quantity' i]",
    ),
    "reliance": (
        "select[name*='quantity' i]",
        "input[name*='quantity' i]",
        "input[name*='qty' i]",
        "input[class*='qty' i]",
    ),
    "samsung": (
        "input[class*='quantity' i]",
        "input[class*='qty' i]",
        "[class*='quantity']",
        "[class*='qty']",
    ),
    "vivo": (
        "input.quantity",
        "input.qty",
        ".cart-item input[type='number']",
        "input[name*='quantity' i]",
        "input[name*='qty' i]",
    ),
}

_GENERIC_SELECTORS = (
    "select[name*='quantity' i]",
    "select[id*='quantity' i]",
    "select[class*='quantity' i]",
    "select[aria-label*='quantity' i]",
    "input[name*='quantity' i]",
    "input[id*='quantity' i]",
    "input[class*='quantity' i]",
    "input[aria-label*='quantity' i]",
    "input[name*='qty' i]",
    "input[id*='qty' i]",
    "input[class*='qty' i]",
    "input[aria-label*='qty' i]",
    "[class*='quantity' i][class*='value' i]",
    "[class*='qty' i][class*='value' i]",
)

_JIOMART_PRODUCT_QUANTITY_SCRIPT = """
const tokens = arguments[0], threshold = 0.6;
const visible = e => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
const skip = new Set(['SCRIPT','STYLE','NOSCRIPT','HEAD','TITLE','META','LINK']);
function findQty(root) {
  for (const e of root.querySelectorAll('input,span,div,p,b,strong')) {
    if (!visible(e)) continue;
    if (e.tagName === 'INPUT') {
      if (/^\\d{1,2}$/.test((e.value || '').trim())) return e;
      continue;
    }
    if (e.children.length === 0 && /^\\d{1,2}$/.test((e.innerText || '').trim())) return e;
  }
  return null;
}
for (const element of document.querySelectorAll('body *')) {
  if (skip.has(element.tagName) || !visible(element)) continue;
  const text = (element.innerText || '').trim();
  if (text.length < 8 || text.length > 160) continue;
  const words = new Set(text.toLowerCase().replace(/[^a-z0-9]+/g, ' ').split(' '));
  const matches = tokens.filter(token => words.has(token)).length;
  if (!tokens.length || matches / tokens.length < threshold) continue;
  let ancestor = element;
  for (let depth = 0; depth < 7 && ancestor; depth++) {
    ancestor = ancestor.parentElement;
    if (!ancestor) break;
    const quantity = findQty(ancestor);
    if (quantity) return quantity;
  }
}
return null;
"""


class BulkQuantityError(RuntimeError):
    """Raised when the store cannot confirm the exact requested quantity."""


def _read_quantity(element: Any) -> int | None:
    value = element.get_attribute("value") or element.text
    match = re.fullmatch(r"\s*(?:qty|quantity)?\s*[:x]?\s*(\d+)\s*", value or "", re.I)
    return int(match.group(1)) if match else None


def _find_visible_quantity_elements(driver: Any, store_key: str, product_name: str) -> list[Any]:
    elements: list[Any] = []
    seen: set[str] = set()
    selectors = (*_STORE_SELECTORS.get(store_key, ()), *_GENERIC_SELECTORS)
    if store_key == "jiomart":
        tokens = re.findall(r"[a-z0-9]+", product_name.lower())
        quantity_element = driver.execute_script(_JIOMART_PRODUCT_QUANTITY_SCRIPT, tokens)
        return [quantity_element] if quantity_element is not None else []

    for selector in selectors:
        for element in driver.find_elements(By.CSS_SELECTOR, selector):
            if element.is_displayed() and element.tag_name.lower() in {"input", "select"}:
                identity = getattr(element, "id", None) or repr(element)
                if identity not in seen:
                    seen.add(identity)
                    elements.append(element)
    if elements:
        return elements

    for selector in selectors:
        if selector.startswith(("input", "select")):
            continue
        for element in driver.find_elements(By.CSS_SELECTOR, selector):
            if element.is_displayed() and _read_quantity(element) is not None:
                identity = getattr(element, "id", None) or repr(element)
                if identity not in seen:
                    seen.add(identity)
                    elements.append(element)
    return elements


def _stepper_buttons(driver: Any, quantity_element: Any) -> tuple[Any | None, Any | None]:
    controls = driver.execute_script(
        """
        let node = arguments[0];
        for (let depth = 0; node && depth < 6; depth++) {
          const parent = node.parentElement;
          if (!parent) break;
          const buttons = [...parent.querySelectorAll('button,[role="button"]')];
          const plus = buttons.find(button => {
            const label = `${button.getAttribute('aria-label') || ''} ${button.textContent || ''} ${button.className || ''}`.toLowerCase();
            return /increase|increment|plus/.test(label) || button.textContent.trim() === '+';
          });
          const minus = buttons.find(button => {
            const label = `${button.getAttribute('aria-label') || ''} ${button.textContent || ''} ${button.className || ''}`.toLowerCase();
            return /decrease|decrement|minus/.test(label) || button.textContent.trim() === '-';
          });
          if (plus || minus) return { plus, minus };
          const siblings = [...parent.children];
          const index = siblings.indexOf(node);
          if (index >= 0 && siblings.length >= 3) {
            return { plus: siblings[index + 1], minus: siblings[index - 1] };
          }
          node = parent;
        }
        return null;
        """,
        quantity_element,
    )
    return (controls or {}).get("plus"), (controls or {}).get("minus")


_AMAZON_ROW_JS = """
const root = document.querySelector('#sc-active-cart') || document.querySelector('#activeCartViewForm');
if (!root) return null;
const rows = [...root.querySelectorAll('[data-asin]')].filter(e => e.getAttribute('data-asin') &&
  e.querySelector("[aria-label^='Increase'], [aria-label^='Decrease'], [data-a-selector='value'], input[name='quantityBox']"));
const seen = new Set(), unique = rows.filter(e => { const a = e.getAttribute('data-asin'); if (seen.has(a)) return false; seen.add(a); return true; });
if (unique.length !== 1) return {count: unique.length};
const r = unique[0];
const box = r.querySelector("input[name='quantityBox']");
const val = box ? box.value : ((r.querySelector("[data-a-selector='value']") || {}).innerText || r.getAttribute('data-quantity'));
return {count: 1, value: parseInt(String(val).trim(), 10), plus: r.querySelector("button[aria-label^='Increase'], [aria-label^='Increase']")};
"""


def _amazon_cart_quantity(driver: Any, quantity: int) -> int | None:
    """Amazon's cart (Dec 2026) has a '- 1 +' stepper (aria-label 'Increase quantity by one'), and a text box at 10;
    the old <select> is gone. Press + in the active cart row until the shown value is the target."""
    for _ in range(quantity + 4):
        row = driver.execute_script(_AMAZON_ROW_JS)
        if not row:
            return None
        if row.get("count") != 1:
            raise BulkQuantityError(f"Amazon's active cart holds {row.get('count')} different items; it must hold only "
                                    "this product. Checkout was stopped before payment.")
        value = row.get("value")
        if value == quantity:
            return quantity
        if value is None or value > quantity or row.get("plus") is None:
            return None
        try:
            row["plus"].click()
        except Exception:
            driver.execute_script("arguments[0].click();", row["plus"])
        time.sleep(2.5)  # Amazon updates the cart asynchronously
    return None


# The cart section comes first; the "Saved for later" list below has its own "Qty: 1" boxes, which must never be
# touched (8 Dec 2026: picking the shortest text chose a saved item). Take the first box in page order.
_FLIPKART_QTY_BOX_JS = """const boxes = [...document.querySelectorAll('div[style*="cursor: pointer"]')].filter(e => e.offsetParent &&
  /^Qty: ?\\d+$/.test((e.innerText || '').trim()));
const innermost = boxes.filter(e => !boxes.some(o => o !== e && e.contains(o)));
const saved = [...document.querySelectorAll('*')].find(e => e.childElementCount === 0 && /^saved for later/i.test((e.innerText || '').trim()));
const inCart = innermost.filter(e => !saved || (e.compareDocumentPosition(saved) & Node.DOCUMENT_POSITION_FOLLOWING));
return inCart[0] || null;"""


def _flipkart_cart_quantity(driver: Any, quantity: int) -> int | None:
    """Flipkart cart (Dec 2026): a 'Qty: 1' box opens a picker with 1, 2, 3 and 'more'; 'more' opens 'Enter Quantity'
    + APPLY (10 accepted for a Galaxy S25, 8 Dec 2026). Returns the quantity shown afterwards, or None."""
    from selenium.webdriver.common.action_chains import ActionChains
    box = driver.execute_script(_FLIPKART_QTY_BOX_JS)
    if box is None:
        return None
    if _read_quantity_text(box.text) == quantity:
        return quantity
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", box)
    time.sleep(0.5)
    ActionChains(driver).move_to_element(box).click().perform()
    time.sleep(1.5)
    anchor = box  # positions are compared on screen (getBoundingClientRect), not page coordinates
    near = """const b = arguments[0].getBoundingClientRect(), want = arguments[1];
      return [...document.querySelectorAll('div,span,li')].filter(e => e.offsetParent && e.childElementCount === 0 &&
        (e.innerText || '').trim().toLowerCase() === want).find(e => { const r = e.getBoundingClientRect();
        return Math.abs(r.x - b.x) < 160 && r.y > b.y - 5 && r.y < b.y + 260; }) || null;"""
    option = driver.execute_script(near, anchor, str(quantity)) if quantity <= 3 else None
    if option is not None:
        ActionChains(driver).move_to_element(option).click().perform()
    else:
        more = driver.execute_script(near, anchor, "more")
        if more is None:
            return None
        ActionChains(driver).move_to_element(more).click().perform()
        time.sleep(1.5)
        boxes = [i for i in driver.find_elements(By.CSS_SELECTOR, "input[placeholder='Quantity']") if i.is_displayed()]
        if not boxes:
            return None
        boxes[0].clear()
        boxes[0].send_keys(str(quantity))
        apply = [e for e in driver.find_elements(By.XPATH, "//*[normalize-space(.)='APPLY' or normalize-space(.)='Apply']")
                 if e.is_displayed() and not e.find_elements(By.XPATH, ".//*[normalize-space(.)='APPLY' or normalize-space(.)='Apply']")]
        if not apply:
            return None
        ActionChains(driver).move_to_element(apply[0]).click().perform()
    for _ in range(12):
        time.sleep(1)
        box = driver.execute_script(_FLIPKART_QTY_BOX_JS)
        if box is not None and _read_quantity_text(box.text) == quantity:
            return quantity
    return _read_quantity_text(box.text) if box is not None else None


_JIOMART_ROW_JS = """
const rows = [...document.querySelectorAll('.cart-item__quantityControls')].filter(e => e.offsetParent);
if (rows.length !== 1) return {count: rows.length};
const r = rows[0], shown = r.querySelector('.cart-item__quantityDisplay');
return {count: 1, value: parseInt(((shown || {}).innerText || '').trim(), 10),
        plus: r.querySelector('.cart-item__quantityBtnPlus'), minus: r.querySelector('.cart-item__quantityBtnMinus')};
"""


_JIOMART_TO_PAY_JS = r"""
const m = (document.body ? document.body.innerText : '').match(/To pay\s*\n?\s*₹\s*([\d,]+(?:\.\d+)?)/i);
return m ? m[1].replace(/,/g, '') : null;
"""


def _wait_jiomart_to_pay(driver: Any, before: Any, units_before: int, quantity: int, seconds: float = 15) -> None:
    """9 Dec 2026: the count showed 2 but the approval bar read the 1-unit 'To pay' (₹199, not ₹398): JioMart
    refreshes the price summary after the count, sometimes seconds later. The cart holds only this item, so wait
    until 'To pay' is near units x (old To pay / old units) (delivery fees may differ) and steady for ~1.5 s."""
    try:
        expected = float(before) / max(1, units_before) * quantity
    except (TypeError, ValueError):
        return
    last, steady = None, 0
    for _ in range(int(seconds / 0.5)):
        now = driver.execute_script(_JIOMART_TO_PAY_JS)
        steady = steady + 1 if (now is not None and now == last) else 0
        last = now
        try:
            close = abs(float(now) - expected) <= max(100.0, expected * 0.05)
        except (TypeError, ValueError):
            close = False
        if close and steady >= 3:
            return
        time.sleep(0.5)


def _jiomart_cart_quantity(driver: Any, quantity: int) -> int | None:
    """JioMart cart (Dec 2026): '- 1 +' stepper (.cart-item__quantityBtnPlus / Minus, .cart-item__quantityDisplay).
    The count updates a moment after each click (9 Dec 2026: the click worked, the 0.25 s re-read was too early), so
    the row is re-read for up to ~6 s after every click. Returns the quantity shown afterwards, or None."""
    row = driver.execute_script(_JIOMART_ROW_JS)
    if not row or row.get("count") != 1 or not isinstance(row.get("value"), int):
        return None
    current = row["value"]
    units_before = current
    to_pay_before = driver.execute_script(_JIOMART_TO_PAY_JS) if current != quantity else None
    for _ in range(abs(quantity - current) + 2):
        if current == quantity:
            break  # fall through to the settle + 'To pay' wait below
        button = row.get("plus") if current < quantity else row.get("minus")
        if button is None or button.get_attribute("disabled") or button.get_attribute("aria-disabled") == "true":
            return current
        # a click right after the previous update is ignored (9 Dec 2026): let the cart settle, then a real click
        time.sleep(2)
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", button)
        try:
            button.click()
        except Exception:  # covered / stale: fall back to a script click on a fresh row
            fresh = driver.execute_script(_JIOMART_ROW_JS) or {}
            target = fresh.get("plus") if current < quantity else fresh.get("minus")
            if target is None:
                return current
            driver.execute_script("arguments[0].click();", target)
        before = current
        for _ in range(30):  # up to ~15 s; while JioMart updates, the count is replaced by a spinner (no number)
            time.sleep(0.5)
            row = driver.execute_script(_JIOMART_ROW_JS) or {}
            if isinstance(row.get("value"), int) and row["value"] != before:
                break
        if not isinstance(row.get("value"), int) or row["value"] == before:
            return before  # the store did not change it (limit for this item)
        current = row["value"]
    time.sleep(1.5)  # make sure the number has settled
    row = driver.execute_script(_JIOMART_ROW_JS) or {}
    if row.get("value") == quantity:
        if to_pay_before is not None:
            _wait_jiomart_to_pay(driver, to_pay_before, units_before, quantity)
    return row.get("value") if isinstance(row.get("value"), int) else None


def _read_quantity_text(text: str) -> int | None:
    m = re.search(r"(\d+)", text or "")
    return int(m.group(1)) if m else None


def _store_quantity_message(driver: Any) -> str:
    """A store's own quantity-limit notice on screen (Reliance 11 Dec 2026: "Maximum quantity allowed for the product
    has been exceeded"), else ''."""
    try:
        return str(driver.execute_script("""
          const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
          const hit = [...document.querySelectorAll('[role=alert], [class*=toast i], [class*=snackbar i], [class*=notification i], div, span, p')]
            .filter(e => vis(e) && e.childElementCount < 3 && /(maximum|max\\.?) (quantity|qty|limit)|quantity (limit|exceeded)|only \\d+ (unit|item)s? (per|allowed)/i
              .test((e.innerText || '').trim()) && (e.innerText || '').length < 160);
          return hit.length ? hit[hit.length - 1].innerText.trim().replace(/\\s+/g, ' ').replace(/^[^A-Za-z]+/, '') : '';""") or "").strip()
    except Exception:
        return ""


def set_checkout_quantity(driver: Any, store: str, quantity: int, product_name: str = "") -> int:
    """Set and verify quantity on the current product/cart page, or fail closed."""
    if not isinstance(quantity, int) or isinstance(quantity, bool) or not 1 <= quantity <= MAX_BULK_QUANTITY:
        raise ValueError(f"quantity must be an integer from 1 to {MAX_BULK_QUANTITY}.")

    store_key = store.strip().lower().replace(" digital", "").replace(" ", "")
    if store_key == "amazon" and _amazon_cart_quantity(driver, quantity) == quantity:
        return quantity
    if store_key == "flipkart":
        got = _flipkart_cart_quantity(driver, quantity)
        if got == quantity:
            return quantity
        if got is not None:
            raise BulkQuantityError(f"Flipkart kept the quantity at {got}, not {quantity} (store limit for this item?). "
                                    "Checkout was stopped before payment.")
    if store_key == "jiomart":
        got = _jiomart_cart_quantity(driver, quantity)
        if got == quantity:
            return quantity
        if got is not None:
            raise BulkQuantityError(f"JioMart kept the quantity at {got}, not {quantity} (JioMart's per-order limit for "
                                    "this item). Checkout was stopped before payment.")
    if store_key == "croma" and not _find_visible_quantity_elements(driver, store_key, product_name):
        time.sleep(4)  # the cart renders late; look once more before deciding
        if not _find_visible_quantity_elements(driver, store_key, product_name):
            raise BulkQuantityError(
                f"Croma's cart has no quantity control for this item (Croma sells 1 unit per order; seen 9 Dec 2026), "
                f"so {quantity} units cannot go in one order. Use Units per order 1 with more orders / profiles. "
                "Checkout was stopped before payment.")
    elements = _find_visible_quantity_elements(driver, store_key, product_name)
    if len(elements) > 1:
        raise BulkQuantityError(
            f"{store} has multiple visible quantity controls. Clean the cart and retry; "
            "checkout was stopped before payment."
        )

    for element in elements:
        if element.tag_name.lower() == "select":
            options = Select(element).options
            option_values = {option.get_attribute("value") for option in options}
            target = str(quantity)
            if target not in option_values:
                continue
            Select(element).select_by_value(target)
        elif (
            element.tag_name.lower() == "input"
            and not element.get_attribute("disabled")
            and not element.get_attribute("readonly")
        ):
            element.clear()
            element.send_keys(str(quantity), Keys.TAB)
            driver.execute_script(
                "arguments[0].dispatchEvent(new Event('input', {bubbles: true}));"
                "arguments[0].dispatchEvent(new Event('change', {bubbles: true}));",
                element,
            )

        time.sleep(0.25)
        if _read_quantity(element) == quantity:
            return quantity

    for element in elements:
        current = _read_quantity(element)
        if current is None or current == quantity:
            continue
        plus_button, minus_button = _stepper_buttons(driver, element)
        if current < quantity and plus_button is None:
            continue
        if current > quantity and minus_button is None:
            continue

        for _ in range(abs(quantity - current)):
            button = plus_button if current < quantity else minus_button
            if button is None or not button.is_enabled():
                break
            try:
                button.click()
            except Exception:
                # 11 Dec 2026 (Reliance, 5 units): a store toast covered the "+" button and the raw Selenium text
                # reached the user. Show the store's own words instead.
                said = _store_quantity_message(driver)
                raise BulkQuantityError(
                    f"{store} stopped the quantity at {current}, not {quantity}."
                    + (f" {store} says: \u201c{said}\u201d" if said else "")
                    + " Checkout was stopped before payment; use fewer units per order.")
            time.sleep(0.25)
            said = _store_quantity_message(driver)
            if said and current < quantity:
                raise BulkQuantityError(f"{store} stopped the quantity below {quantity}. {store} says: \u201c{said}\u201d "
                                        "Checkout was stopped before payment; use fewer units per order.")
            current = _read_quantity(element)
            if current is None:
                break
            if current == quantity:
                return quantity
            plus_button, minus_button = _stepper_buttons(driver, element)

    raise BulkQuantityError(
        f"{store} did not expose a quantity control that could be set and verified at {quantity}. "
        "Checkout was stopped before payment."
    )
