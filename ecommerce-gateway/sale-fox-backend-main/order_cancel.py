"""Cancel a placed order on the store, from the dashboard (Orders page -> Cancel order -> Confirm).

Uses the order's own logged-in browser profile (background browser, no OTP). Every step is checked on the
store's page; the Orders row only says "Cancelled" / "Cancellation requested" when the store shows it.

Flows (recorded live 6 Dec 2026):
- Flipkart: order_details -> "Cancel" -> dialog "Cancel Order" -> reason (select) + comment -> CONTINUE ->
  refund mode -> REQUEST CANCELLATION -> order page shows "Cancelled". (Run end to end on OD100000000000000008.)
- Amazon: progress-tracker/package/preship/cancel-items?orderID=… -> tick the item(s) -> reason ->
  "Request cancellation" -> Amazon confirms the request. (Run end to end on 5 orders, 9 Dec 2026.)
- JioMart and Croma: see _cancel_jiomart / _cancel_croma (both run end to end by hand on 9 Dec 2026).
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime
from typing import Any, Dict

logger = logging.getLogger("order-cancel")
_jobs: Dict[str, Dict[str, Any]] = {}
_lock = threading.Lock()
SUPPORTED = {"Flipkart", "Amazon", "JioMart", "Croma"}
COMMENT = "Cancelled from our ordering dashboard."


def jobs() -> Dict[str, Dict[str, Any]]:
    with _lock:
        return {k: dict(v) for k, v in _jobs.items()}


def _set(order_id: str, **fields) -> None:
    with _lock:
        _jobs.setdefault(order_id, {}).update(fields, updated_at=datetime.now().strftime("%H:%M:%S"))


def _visible(driver, xpath):
    from selenium.webdriver.common.by import By
    try:
        return [e for e in driver.find_elements(By.XPATH, xpath) if e.is_displayed()]
    except Exception:
        return []


def _body(driver) -> str:
    from selenium.webdriver.common.by import By
    return driver.find_element(By.TAG_NAME, "body").text


def _wait_for(probe, seconds: float):
    """Call probe() every 0.5 s until it returns something truthy (returned) or the time is up (None)."""
    end = time.time() + seconds
    while time.time() < end:
        try:
            found = probe()
            if found:
                return found
        except Exception:
            pass
        time.sleep(0.5)
    return None


def _cancel_jiomart(driver, order_id: str) -> str:
    """JioMart (done live 9 Dec 2026): My Orders -> the shipment whose detail shows this 'Order ID' -> 'Cancel Order'
    -> reason 'No longer needed' (radio name=cancelReason) -> 'Confirm' -> the shipment shows 'Cancelled'."""
    import re
    from selenium.webdriver.common.by import By
    driver.get("https://www.jiomart.com/profile/orders")
    links = _wait_for(lambda: driver.execute_script(
        "return [...new Set([...document.querySelectorAll(\"a[href*='/profile/orders/shipment/']\")].map(a => a.href))]"), 20) or []
    for href in links[:15]:
        old = re.search(r"/shipment/([0-9]{15,20}[A-Z])-\d+$", href)
        if old and old.group(1) != order_id:
            continue
        driver.get(href)
        text = _wait_for(lambda: (_body(driver) if "Order ID" in _body(driver) else ""), 15) or ""
        found = re.search(r"Order ID\s*\n?\s*([A-Z0-9]{10,30})", text)
        if not found or found.group(1) != order_id:
            continue
        if re.search(r"^\s*Cancelled\b", text, re.M):
            return "Cancelled"
        btn = _wait_for(lambda: [b for b in driver.find_elements(By.TAG_NAME, "button")
                                 if b.is_displayed() and b.text.strip() == "Cancel Order"], 10)
        if not btn:
            raise RuntimeError("JioMart shows no 'Cancel Order' for this order (already packed or shipped?).")
        driver.execute_script("arguments[0].scrollIntoView({block:'center'})", btn[0])
        btn[0].click()
        radios = _wait_for(lambda: driver.find_elements(By.CSS_SELECTOR, "input[type=radio][name=cancelReason]"), 10)
        if not radios:
            raise RuntimeError("JioMart's cancellation reasons did not open.")
        labels = driver.execute_script("return arguments[0].map(r => (r.closest('label') || r.parentElement).innerText.trim())", radios)
        pick = next((i for i, t in enumerate(labels) if "No longer needed" in t), len(radios) - 1)
        driver.execute_script("arguments[0].click()", radios[pick])
        conf = _wait_for(lambda: [b for b in driver.find_elements(By.TAG_NAME, "button") if b.is_displayed() and b.text.strip() == "Confirm"], 10)
        if not conf:
            raise RuntimeError("JioMart's 'Confirm' button was not found.")
        conf[0].click()
        time.sleep(5)
        driver.get(href)
        if _wait_for(lambda: re.search(r"^\s*Cancelled\b", _body(driver), re.M), 15):
            return "Cancelled"
        raise RuntimeError("JioMart did not show 'Cancelled' after the request. Check the order on JioMart.")
    raise RuntimeError(f"Order {order_id} was not found on this JioMart profile's My Orders.")


def _cancel_croma(driver, order_id: str) -> str:
    """Croma (done live 9 Dec 2026): My Orders -> this order's 'Track Order' -> 'Cancel Order' -> reason 'Product no
    longer required' -> 'Cancel Product' (#raise-request; Croma's mini-cart can cover it, so it is clicked directly)
    -> My Orders shows 'Cancelled on …' and 'Refund Initiated'."""
    from selenium.webdriver.common.by import By

    def card_text():
        t = _body(driver)
        i = t.find(order_id)
        return t[i:i + 300] if i >= 0 else ""

    driver.get("https://www.croma.com/my-account/orders")
    if not _wait_for(card_text, 20):
        raise RuntimeError(f"Order {order_id} was not found on this Croma profile's My Orders.")
    if "Cancelled" in card_text():
        return "Cancelled"
    track = driver.execute_script("""const id = arguments[0];
      const leaf = [...document.querySelectorAll('*')].find(e => e.childElementCount === 0 && (e.innerText || '').trim() === id);
      let n = leaf; for (let i = 0; i < 8 && n; i++) {
        const t = [...n.querySelectorAll('a,button,span')].find(x => (x.innerText || '').trim() === 'Track Order');
        if (t) return t; n = n.parentElement; }
      return null;""", order_id)
    if track is None:
        raise RuntimeError("Croma shows no 'Track Order' for this order (cannot open its cancel page).")
    driver.execute_script("arguments[0].click()", track)
    cancel_link = _wait_for(lambda: driver.execute_script(
        "return [...document.querySelectorAll('a,button,span')].find(e => (e.innerText || '').trim() === 'Cancel Order') || null"), 15)
    if cancel_link is None:
        raise RuntimeError("Croma shows no 'Cancel Order' for this order (already shipped?).")
    driver.execute_script("arguments[0].click()", cancel_link)
    if not _wait_for(lambda: order_id in _body(driver) and "Cancel Product" in _body(driver), 15):
        raise RuntimeError("Croma's cancel page did not open for this order.")
    radio = driver.execute_script("""return [...document.querySelectorAll('input[type=radio]')].find(i =>
        /Product no longer required/.test((i.closest('label') || i.parentElement).innerText)) || null""")
    if radio is None:
        raise RuntimeError("Croma's cancellation reasons were not found.")
    driver.execute_script("arguments[0].click()", radio)
    button = driver.find_element(By.ID, "raise-request")
    if button.text.strip() != "Cancel Product":
        raise RuntimeError("Croma's 'Cancel Product' button was not found.")
    driver.execute_script("arguments[0].scrollIntoView({block:'center'}); arguments[0].click();", button)
    time.sleep(6)
    driver.get("https://www.croma.com/my-account/orders")
    if _wait_for(lambda: "Cancelled" in card_text(), 20):
        return "Cancelled"
    raise RuntimeError("Croma did not show 'Cancelled' after the request. Check the order on Croma.")


CANCELLERS = {}  # filled below: store -> function(driver, order_id) -> "Cancelled" / "Cancellation requested"


def _cancel_flipkart(driver, order_id: str) -> str:
    from selenium.webdriver.support.ui import Select
    driver.get(f"https://www.flipkart.com/order_details?order_id={order_id}")
    first = []
    for _ in range(40):  # the order page renders its Cancel link late (seen 6 Dec: missed after a fixed 5 s)
        time.sleep(0.5)
        if "cancelled" in _body(driver).lower() and "cancelled," in _body(driver).lower():
            return "Cancelled"
        first = _visible(driver, "//*[self::button or self::a or self::div or self::span][normalize-space()='Cancel']")
        if first:
            break
    if first:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'})", first[-1])
        time.sleep(0.5)
    if not first:
        raise RuntimeError("Flipkart shows no Cancel option for this order (already shipped or cancelled?).")
    first[-1].click()
    # 9 Dec 2026: fixed waits missed slow steps ("reason form did not open", "REQUEST CANCELLATION not found");
    # each step now waits until it is on screen (up to ~15 s).
    confirm = _wait_for(lambda: _visible(driver, "//*[normalize-space()='Cancel Order']"), 15)
    if not confirm:
        raise RuntimeError("Flipkart did not show its 'Cancel Order' confirmation.")
    confirm[-1].click()
    selects = _wait_for(lambda: _visible(driver, "//select"), 15)
    if not selects:
        raise RuntimeError("Flipkart's cancellation reason form did not open.")
    Select(selects[0]).select_by_visible_text("My reasons are not listed here")
    boxes = _visible(driver, "//textarea")
    if boxes:
        boxes[0].send_keys(COMMENT)
    cont = _wait_for(lambda: [b for b in _visible(driver, "//button") if (b.text or "").strip().upper() == "CONTINUE"], 10)
    if not cont:
        raise RuntimeError("Flipkart's CONTINUE button was not found on the cancellation form.")
    cont[0].click()
    req = _wait_for(lambda: [b for b in _visible(driver, "//button")
                             if (b.text or "").strip().upper() == "REQUEST CANCELLATION"], 15)
    if not req:
        raise RuntimeError("Flipkart's REQUEST CANCELLATION button was not found.")
    req[0].click()
    time.sleep(5)
    driver.get(f"https://www.flipkart.com/order_details?order_id={order_id}")
    time.sleep(5)
    if "cancelled" in _body(driver).lower():
        return "Cancelled"
    raise RuntimeError("Flipkart did not show 'Cancelled' after the request. Check the order on Flipkart.")


def _cancel_amazon(driver, order_id: str) -> str:
    """Cancel items page (verified live 6 Dec 2026): item tick boxes (styled, the <input> itself is hidden),
    'Select a cancellation reason' <select> (the header's search-category <select> must NOT be used),
    'Request cancellation'."""
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import Select
    driver.get(f"https://www.amazon.in/progress-tracker/package/preship/cancel-items?orderID={order_id}")
    reason_xpath = "//select[option[@value='ORDER_WAS_CREATED_BY_MISTAKE'] or option[contains(., 'cancellation reason')]]"
    for _ in range(20):
        time.sleep(0.5)
        if driver.find_elements(By.XPATH, reason_xpath):
            break
    else:
        raise RuntimeError("Amazon's cancel page did not open (order may be shipped already: use Return instead).")
    boxes = driver.find_elements(By.XPATH, "//input[@type='checkbox']")  # only the item boxes on this page
    for box in boxes:
        if not box.is_selected():
            driver.execute_script("arguments[0].click();", box)
    time.sleep(1)
    if not boxes or not all(b.is_selected() for b in boxes):
        raise RuntimeError("Could not tick the item(s) on Amazon's cancel page.")
    select = Select(driver.find_element(By.XPATH, reason_xpath))
    values = [o.get_attribute("value") for o in select.options]
    select.select_by_value("ORDER_WAS_CREATED_BY_MISTAKE" if "ORDER_WAS_CREATED_BY_MISTAKE" in values else "OTHER_REASON")
    time.sleep(1)
    if not select.first_selected_option.get_attribute("value"):
        raise RuntimeError("Could not choose a cancellation reason on Amazon.")
    req = [b for b in _visible(driver, "//button | //input[@type='submit']")
           if (b.text or b.get_attribute("value") or "").strip().lower() == "request cancellation"]
    if not req:
        raise RuntimeError("Amazon's 'Request cancellation' button was not found.")
    req[0].click()
    time.sleep(6)
    text = _body(driver).lower()
    if any(k in text for k in ("has been cancelled", "have been cancelled", "cancelled successfully", "items cancelled", "cancellation successful")):
        return "Cancelled"
    if any(k in text for k in ("attempting to cancel", "cancellation request", "request received", "requested cancellation", "request to cancel")):
        return "Cancellation requested"
    raise RuntimeError("Amazon did not confirm the cancellation request. Check Your Orders.")


CANCELLERS.update({"Flipkart": _cancel_flipkart, "Amazon": _cancel_amazon, "JioMart": _cancel_jiomart, "Croma": _cancel_croma})


def cancel(row: Dict[str, str]) -> None:
    """Background job: cancel one logged order and update its Orders row."""
    from order_log import update_order
    from unified_automation import ACTIVE_RUN_STATUSES, get_engine
    import order_tracking

    store, order_id = row.get("store", ""), row.get("order_id", "")
    _set(order_id, state="running", message=f"Cancelling {order_id} on {store}…")
    try:
        engine = get_engine(store.lower())
        with engine.lock:
            if engine.state.get("status") in ACTIVE_RUN_STATUSES:
                raise RuntimeError(f"A {store} checkout is running; try again when it has finished.")
        result = None
        for attempt in range(2):  # one automatic retry (9 Dec 2026: 2 of 4 Flipkart cancels and a dropped browser
            try:                  # session failed once and succeeded on the second try)
                driver = engine.launch_browser(int(row.get("account") or 1))
                result = CANCELLERS[store](driver, order_id)
                break
            except Exception as exc:  # noqa: BLE001
                if attempt == 1 or "not found on this" in str(exc) or "shows no" in str(exc):
                    raise
                _set(order_id, state="running", message=f"Retrying once after: {str(exc).splitlines()[0][:120]}")
                time.sleep(3)
        update_order(row["recorded_at"], store, {
            # a request is not a cancellation: the row says "Cancelled" only when the store says so
            # (tracking promotes "Cancellation requested" to "Cancelled" once My Orders shows it)
            "status": "Cancelled" if result == "Cancelled" else "Cancellation requested",
            "status_title": result,
            "details": (row.get("details", "") + f" | {result} from the dashboard on "
                        f"{datetime.now().strftime('%d %b %H:%M')} (verified on {store}).").strip(" |"),
        })
        _set(order_id, state="done", message=f"{result} on {store} (verified on the store's page).")
        try:
            order_tracking.refresh()
        except Exception:  # noqa: BLE001
            pass
    except Exception as exc:  # noqa: BLE001
        logger.exception("Cancel failed")
        _set(order_id, state="error", message=str(exc).split("\nStacktrace:")[0][:300])


def start(row: Dict[str, str]) -> Dict[str, Any]:
    if row.get("store") not in SUPPORTED:
        raise ValueError(f"Cancelling from the dashboard is not available for {row.get('store')} yet.")
    if not row.get("order_id"):
        raise ValueError("This row has no Order ID, so there is nothing to cancel.")
    if row.get("status") == "Cancelled":
        raise ValueError("This order is already cancelled.")
    if jobs().get(row["order_id"], {}).get("state") == "running":
        raise RuntimeError("A cancellation is already running for this order.")
    threading.Thread(target=cancel, args=(dict(row),), daemon=True).start()
    _set(row["order_id"], state="running", message="Starting…")
    return {"status": "started", "order_id": row["order_id"]}
