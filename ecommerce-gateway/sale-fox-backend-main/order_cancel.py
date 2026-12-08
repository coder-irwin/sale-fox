"""Cancel a placed order on the store, from the dashboard (Orders page -> Cancel order -> Confirm).

Uses the order's own logged-in browser profile (background browser, no OTP). Every step is checked on the
store's page; the Orders row only says "Cancelled" / "Cancellation requested" when the store shows it.

Flows (recorded live 6 Dec 2026):
- Flipkart: order_details -> "Cancel" -> dialog "Cancel Order" -> reason (select) + comment -> CONTINUE ->
  refund mode -> REQUEST CANCELLATION -> order page shows "Cancelled". (Run end to end on OD100000000000000005.)
- Amazon: progress-tracker/package/preship/cancel-items?orderID=… -> tick the item(s) -> reason ->
  "Request cancellation" -> Amazon confirms the request. (Page inspected live; submit not yet run.)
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
SUPPORTED = {"Flipkart", "Amazon"}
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
    time.sleep(3)
    confirm = _visible(driver, "//*[normalize-space()='Cancel Order']")
    if not confirm:
        raise RuntimeError("Flipkart did not show its 'Cancel Order' confirmation.")
    confirm[-1].click()
    time.sleep(4)
    selects = _visible(driver, "//select")
    if not selects:
        raise RuntimeError("Flipkart's cancellation reason form did not open.")
    Select(selects[0]).select_by_visible_text("My reasons are not listed here")
    boxes = _visible(driver, "//textarea")
    if boxes:
        boxes[0].send_keys(COMMENT)
    cont = [b for b in _visible(driver, "//button") if (b.text or "").strip().upper() == "CONTINUE"]
    if not cont:
        raise RuntimeError("Flipkart's CONTINUE button was not found on the cancellation form.")
    cont[0].click()
    time.sleep(4)
    req = [b for b in _visible(driver, "//button") if (b.text or "").strip().upper() == "REQUEST CANCELLATION"]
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
        driver = engine.launch_browser(int(row.get("account") or 1))
        result = _cancel_flipkart(driver, order_id) if store == "Flipkart" else _cancel_amazon(driver, order_id)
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
