"""Order tracking: current status of every logged order, read from the store's own "My Orders" page.

For each store/profile that has orders with an Order ID in the order log, the profile's own (already
logged-in) Chrome window opens My Orders; each order card's status line ("Delivery expected by Thu Dec 10",
"Shipped", "Out for delivery", "Delivered on Aug 17", "Cancelled Today, Dec 06", "Refund completed") is
stored in data/orders/tracking.json and shown on the Orders page. No OTP is needed; nothing is clicked
except navigation. Runs on demand (POST /api/orders/tracking/refresh) and every ORDER_TRACKING_INTERVAL_HOURS.

Stores: Flipkart and Amazon (verified live 6 Dec 2026); JioMart and Croma (read live on real past orders 8 Dec 2026);
Reliance Digital (My Orders page read live; no order on the account yet, so its card layout is read generically by
"Order ID" labels). Others are reported as "not supported yet".
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger("order-tracking")
BACKEND_ROOT = Path(__file__).resolve().parent
_lock = threading.Lock()
_run_lock = threading.Lock()

MY_ORDERS = {"Flipkart": "https://www.flipkart.com/account/orders",
             "Amazon": "https://www.amazon.in/gp/css/order-history",
             "JioMart": "https://www.jiomart.com/profile/orders",
             "Croma": "https://www.croma.com/my-account/orders",
             "Reliance Digital": "https://www.reliancedigital.in/c/order/tracking?orderTab=10&oldOrderTab=1"}
LOGIN_HINTS = {"Flipkart": "login", "Amazon": "signin", "JioMart": "login", "Croma": "login", "Reliance Digital": "login"}
FINAL_STAGES = {"Delivered", "Cancelled", "Refunded", "Returned", "Payment failed"}

# First match wins (most final first).
_STAGES = [
    ("Cancelled", re.compile(r"\bcancel+ed\b", re.I)),
    ("Refunded", re.compile(r"\brefund (completed|initiated|processed)\b", re.I)),
    ("Returned", re.compile(r"\breturn(ed| completed)\b", re.I)),
    ("Delivered", re.compile(r"\bdelivered on\b|\byour item has been delivered\b|^delivered\b|\border delivered\b", re.I | re.M)),
    ("Payment failed", re.compile(r"\bpayment (failed|unsuccessful|declined)\b", re.I)),
    ("Payment pending", re.compile(r"\bpayment pending\b|\bpayment .{0,20}still in process\b", re.I)),
    ("Out for delivery", re.compile(r"\bout for delivery\b", re.I)),
    ("Shipped", re.compile(r"\bshipped\b|\bin transit\b|\bdispatched\b", re.I)),
    ("Placed", re.compile(r"\bdelivery expected by\b|\border has been placed\b|\border (confirmed|placed)\b|\barriving\b|"
                          r"\bunder process\b|\bprocessing\b|\bpacked\b", re.I)),
]


def _path() -> Path:
    return Path(os.environ.get("ORDER_TRACKING_FILE", str(BACKEND_ROOT / "data" / "orders" / "tracking.json")))


def load() -> Dict[str, Dict[str, Any]]:
    path = _path()
    if not path.exists():
        return {}
    with _lock:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}


def _save(data: Dict[str, Dict[str, Any]]) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with _lock:
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        temp.replace(path)


def parse_card(text: str) -> Dict[str, str]:
    """Stage + the store's own status words from one My Orders card."""
    parts = [p.strip() for p in re.split(r"\s*\|\s*|\n", text or "") if p.strip()]
    # the status line with a date ("Delivered, Jan 09", "Delivered on Aug 17") beats a bare heading ("Delivered")
    lines = [p for p in parts if any(rx.search(p) for _s, rx in _STAGES)]
    detail = next((p for p in lines if re.search(r"\d", p)), lines[0] if lines else "")
    for stage, rx in _STAGES:
        if rx.search(text or ""):
            return {"stage": stage, "detail": detail}
    return {"stage": "Unknown", "detail": detail}


def read_cards(store: str, driver) -> Dict[str, str]:
    """order_id -> the store's own card text, from a My Orders page that is already open in `driver`."""
    cards: Dict[str, str] = {}
    for _ in range(10):
        time.sleep(1)
        if store == "Amazon":
            # Your Orders: one block per order, "ORDER PLACED … ORDER # 407-… … Arriving tomorrow / Delivered … / Cancelled".
            text = driver.execute_script("return document.body.innerText") or ""
            for block in re.split(r"(?i)order placed", text)[1:]:
                match = re.search(r"ORDER #\s*(\d{3}-\d{7}-\d{7})", block)
                if match:
                    cards[match.group(1)] = block.split(match.group(0), 1)[1]
        elif store == "Flipkart":
            rows = driver.execute_script(
                "return [...document.querySelectorAll(\"a[href*='order_details']\")].map(a => [a.href, a.innerText])") or []
            for href, text in rows:
                match = re.search(r"order_id=(OD\d+)", href or "")
                if match:
                    cards[match.group(1)] = text or ""
        elif store == "JioMart":
            # each order card is a link /profile/orders/shipment/<shipment id> with the status ("Delivered, Jan 09",
            # "Arriving today · Order Confirmed"). Older shipment ids are "<order id>-01"; newer ones (9 Dec 2026:
            # 6B18543401ECF9FC37E9F9Q for order JM6B18543401ECF970C8) differ, so the detail page's "Order ID" is read.
            rows = driver.execute_script(
                "return [...document.querySelectorAll(\"a[href*='/profile/orders/shipment/']\")].map(a => [a.href, a.innerText])") or []
            by_href: Dict[str, str] = {}
            for href, text in rows:
                by_href[href] = (by_href.get(href, "") + "\n" + (text or "")).strip()
            for href, text in list(by_href.items())[:12]:
                old = re.search(r"/shipment/([0-9]{15,20}[A-Z])-\d+$", href or "")
                if old:
                    cards[old.group(1)] = text
                    continue
                try:
                    driver.get(href)
                    time.sleep(4)
                    detail = driver.execute_script("return document.body.innerText") or ""
                    oid = re.search(r"Order ID\s*\n?\s*([A-Z0-9]{10,30})", detail)
                    if oid:
                        cards[oid.group(1)] = text
                except Exception:
                    continue
        else:
            # Croma ("Order ID: SOA… | Order Date | product | Order Delivered | View Details") and Reliance Digital:
            # one block per "Order ID" label in the page text.
            text = driver.execute_script("return document.body.innerText") or ""
            blocks = re.split(r"(?i)\border\s*(?:id|no\.?|number)\s*[:#]?\s*", text)[1:]
            for block in blocks:
                match = re.match(r"([A-Z0-9][A-Z0-9-]{7,24})", block.strip(), re.I)
                if match and sum(c.isdigit() for c in match.group(1)) >= 5:
                    cards[match.group(1)] = block[:400]
            if re.search(r"no orders to show|no current orders|you have not placed any order", text, re.I):
                break
        if cards:
            break
    return cards


def _default_cards(store: str, account: int) -> Dict[str, str]:
    """order_id -> card text, from the profile's logged-in My Orders page."""
    from unified_automation import ACTIVE_RUN_STATUSES, get_engine

    engine = get_engine({"Reliance Digital": "reliance"}.get(store, store.lower()))
    with engine.lock:
        if engine.state.get("status") in ACTIVE_RUN_STATUSES:
            raise RuntimeError(f"A {store} checkout is running; tracking will retry later.")
    driver = engine.launch_browser(account, initial_url=MY_ORDERS[store])
    cards = read_cards(store, driver)
    if not cards and LOGIN_HINTS.get(store, "login") in (driver.current_url or "").lower():
        raise RuntimeError(f"{store} profile {account} is not logged in.")
    return cards


def refresh(read_cards: Callable[[str, int], Dict[str, str]] = _default_cards,
            orders: Optional[List[Dict[str, str]]] = None) -> Dict[str, Any]:
    """Update tracking for every logged order that has an Order ID and is not already final."""
    if not _run_lock.acquire(blocking=False):
        return {"status": "busy"}
    try:
        if orders is None:
            from order_log import read_orders  # automation/ is on sys.path when app.py runs
            orders = read_orders()
        data = load()
        wanted: Dict[tuple, List[Dict[str, str]]] = {}
        for row in orders:
            oid = row.get("order_id")
            if not oid or data.get(oid, {}).get("stage") in FINAL_STAGES:
                continue
            try:
                account = int(row.get("account") or 1)
            except ValueError:
                account = 1
            wanted.setdefault((row.get("store", ""), account), []).append(row)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        summary = {"checked": 0, "updated": 0, "errors": []}
        for (store, account), rows in wanted.items():
            if store not in MY_ORDERS:
                for row in rows:
                    data[row["order_id"]] = {**data.get(row["order_id"], {}), "store": store,
                                             "stage": "Not supported yet", "checked_at": now}
                continue
            try:
                cards = read_cards(store, account)
            except Exception as exc:  # noqa: BLE001 - report, keep going with other profiles
                summary["errors"].append(f"{store} profile {account}: {exc}")
                continue
            for row in rows:
                oid = row["order_id"]
                summary["checked"] += 1
                if oid not in cards:
                    data[oid] = {**data.get(oid, {}), "store": store, "stage": "Not found on My Orders",
                                 "checked_at": now}
                    continue
                parsed = parse_card(cards[oid])
                previous = data.get(oid, {})
                history = previous.get("history", [])
                if parsed["stage"] != previous.get("stage"):
                    history = history + [{"time": now, "stage": parsed["stage"], "detail": parsed["detail"]}]
                    summary["updated"] += 1
                    if previous.get("stage"):  # a real change (not the first read): email it if mail is configured
                        try:
                            from unified_automation import dispatch_order_email
                            dispatch_order_email(store, f"{row.get('product', '')[:80]} ({oid})",
                                                 f"Order {parsed['stage']}", parsed["detail"], "")
                        except Exception:  # noqa: BLE001 - tracking must not fail because mail failed
                            logger.exception("Tracking email failed")
                if parsed["stage"] == "Cancelled" and row.get("status") in ("Cancellation requested", "Confirmed"):
                    # requested from the dashboard and now confirmed, or cancelled by the store/seller itself
                    by_store = row.get("status") == "Confirmed"
                    try:
                        from order_log import update_order
                        update_order(row["recorded_at"], store, {
                            "status": "Cancelled",
                            "status_title": f"Cancelled by {store} / seller" if by_store else "Cancelled",
                            "details": (row.get("details", "") + (
                                f" | Cancelled by {store} or its seller (not from this dashboard); seen on My Orders {now}."
                                if by_store else f" | Cancelled (confirmed on {store} My Orders {now}).")).strip(" |")})
                    except Exception:  # noqa: BLE001
                        logger.exception("Could not mark %s cancelled", oid)
                data[oid] = {"store": store, "account": account, "stage": parsed["stage"],
                             "detail": parsed["detail"], "checked_at": now, "history": history[-50:]}
        _save(data)
        return {"status": "done", **summary}
    finally:
        _run_lock.release()


def is_running() -> bool:
    return _run_lock.locked()


def start_scheduler(interval_hours: float) -> Optional[threading.Thread]:
    if interval_hours <= 0:
        logger.info("Order-tracking scheduler disabled.")
        return None

    def loop():
        time.sleep(120)
        while True:
            try:
                result = refresh()
                logger.info("Order tracking: %s", result)
            except Exception:  # noqa: BLE001
                logger.exception("Order tracking failed")
            time.sleep(interval_hours * 3600)

    thread = threading.Thread(target=loop, daemon=True, name="order-tracking")
    thread.start()
    logger.info("Order-tracking scheduler: every %.1f hour(s).", interval_hours)
    return thread
