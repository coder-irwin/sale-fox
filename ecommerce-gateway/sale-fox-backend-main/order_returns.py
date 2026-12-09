"""Return a delivered order (9 Dec 2026).

No order has been delivered yet, so the stores' return pages have not been seen live. Until they have, the
dashboard's "Return" opens the order's page in the right store profile, in a visible window on the second screen,
and the person picks the item, reason and pickup there (a return is the person's decision, like a payment).
Once a delivered order exists, the steps can be recorded and automated like order_cancel.py.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict

from order_log import update_order

logger = logging.getLogger(__name__)

# The order's own page on each store; "Return" / "Return or replace items" is shown there once delivered.
RETURN_PAGES = {
    "Amazon": "https://www.amazon.in/gp/your-account/order-details?orderID={order_id}",
    "Flipkart": "https://www.flipkart.com/account/order_details?order_id={order_id}",
    "JioMart": "https://www.jiomart.com/profile/orders",
    "Croma": "https://www.croma.com/my-account/orders",
    "Reliance Digital": "https://www.reliancedigital.in/c/order/tracking",
}


def is_delivered(row: Dict[str, Any]) -> bool:
    """Delivered per the order row or the latest tracking read of the store's My Orders page."""
    import order_tracking
    stage = (order_tracking.load().get(row.get("order_id") or "", {}) or {}).get("stage", "")
    text = f"{row.get('status', '')} {row.get('status_title', '')} {stage}".lower()
    return "delivered" in text and "not delivered" not in text and "undelivered" not in text


def open_return_page(row: Dict[str, Any]) -> Dict[str, Any]:
    """Open the order's page for a return in the store profile's visible window. Raises ValueError / RuntimeError."""
    from unified_automation import ACTIVE_RUN_STATUSES, get_engine

    store, order_id = row.get("store", ""), row.get("order_id", "")
    if store not in RETURN_PAGES:
        raise ValueError(f"Returns are not available for {store}.")
    if not order_id:
        raise ValueError("This row has no Order ID.")
    if not is_delivered(row):
        raise ValueError("Only delivered orders can be returned (refresh tracking first; cancel orders that are not delivered).")
    engine = get_engine(store.lower())
    with engine.lock:
        if engine.state.get("status") in ACTIVE_RUN_STATUSES:
            raise RuntimeError(f"A {store} checkout is running; try again when it has finished.")
    url = RETURN_PAGES[store].format(order_id=order_id)
    if engine.driver is not None:  # reopen as a visible window for the person
        try:
            engine.driver.quit()
        except Exception:  # noqa: BLE001
            pass
        engine.driver = None
        engine.driver_account = None
    engine.show_browser = True
    try:
        engine.launch_browser(int(row.get("account") or 1), initial_url=url)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Return page did not open")
        raise RuntimeError(f"The {store} window did not open: {str(exc).splitlines()[0][:160]}")
    engine.log(f"Return: opened {store} order {order_id} (profile {row.get('account')}) on the second screen. "
               "Choose the item, reason and pickup there; the app does not submit returns.", "HANDOFF")
    update_order(row["recorded_at"], store, {
        "details": (str(row.get("details", "")) + f" | Return page opened from the dashboard on "
                    f"{datetime.now().strftime('%d %b %H:%M')}.").strip(" |"),
    })
    return {"status": "opened", "order_id": order_id, "url": url}
