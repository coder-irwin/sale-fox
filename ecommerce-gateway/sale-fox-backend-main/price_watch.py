"""Price-drop alerts (PRD 3.4).

A "watch" is one product on one store. A background checker re-runs that store's real scraper,
finds the same product by its link (or exact title), and raises an alert when the price goes down.
Nothing is estimated: if the product cannot be found or the store blocks the request, the check
is recorded as an error and no price is changed.

Storage (since 7 Dec 2026): SQLite (db.py) - price_watches, products + price_observations (history),
notifications (alert history; dedupe_key UNIQUE per watch / price / day). Optional thresholds per watch:
target price, minimum drop in ₹ or % (measured from the last alerted price). Legacy JSON files are imported once.
"""

from __future__ import annotations

import json
import logging
import os
import re
import smtplib
import threading
import time
import uuid
from datetime import datetime
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

logger = logging.getLogger("price-watch")

BACKEND_ROOT = Path(__file__).resolve().parent
WATCH_STORES = {"amazon", "flipkart", "croma", "jiomart", "reliance"}
MAX_HISTORY = 200
MAX_ALERTS = 500

_lock = threading.RLock()
_check_lock = threading.Lock()


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _dir() -> Path:
    return Path(os.environ.get("PRICE_WATCH_DIR", str(BACKEND_ROOT / "data" / "price_watch"))).expanduser()


def _dbpath() -> Optional[Path]:
    """Tests set PRICE_WATCH_DIR: they get their own database there. The app uses the main database."""
    return _dir() / "price_watch.sqlite3" if os.environ.get("PRICE_WATCH_DIR") else None


def _db():
    import db
    return db


def _watch_from_row(conn, r) -> Dict[str, Any]:
    hist = conn.execute("SELECT observed_at, price FROM price_observations WHERE product_id = ? ORDER BY id DESC LIMIT ?",
                        (r["product_id"], MAX_HISTORY)).fetchall() if r["product_id"] else []
    return {
        "id": r["id"], "key": r["watch_key"], "store": r["platform"], "title": r["title"], "product_url": r["url"],
        "query": r["query"] or "", "target_price": r["target_price"], "min_drop_amount": r["min_drop_amount"],
        "min_drop_percent": r["drop_percent"], "first_price": r["first_price"], "last_price": r["last_price"],
        "lowest_price": r["lowest_price"], "in_stock": None if r["in_stock"] is None else bool(r["in_stock"]),
        "created_at": r["created_at"], "last_checked": r["last_checked"], "last_error": r["last_error"],
        "last_alert_price": r["last_alert_price"],
        "history": [{"time": h["observed_at"], "price": h["price"]} for h in reversed(hist)],
    }


# ---------------------------------------------------------------------------
# Product identity
# ---------------------------------------------------------------------------

def product_key(store: str, url: str) -> str:
    """Stable identity for a product link (ignores tracking parameters)."""
    parsed = urlparse(str(url or "").strip())
    host = (parsed.hostname or "").lower().removeprefix("www.")
    path = parsed.path.rstrip("/")
    if store == "amazon":
        match = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})", parsed.path, re.I)
        if match:
            return f"amazon:{match.group(1).upper()}"
    if store == "flipkart":
        pid = parse_qs(parsed.query).get("pid", [""])[0]  # pid identifies the exact variant
        return f"flipkart:{path}{'?pid=' + pid if pid else ''}"
    return f"{store}:{host}{path}"


def _norm_title(title: str) -> str:
    return re.sub(r"\s+", " ", str(title or "").lower()).strip()


def search_query_for(title: str) -> str:
    """Short model query from a long listing title: text before '(', '|' or ','."""
    head = re.split(r"[(|,]", str(title or ""), maxsplit=1)[0]
    return re.sub(r"\s+", " ", head).strip()[:80] or str(title or "")[:80]


def _price(product: Dict[str, Any]) -> Optional[float]:
    for key in ("price_num", "priceNum"):
        value = product.get(key)
        if isinstance(value, (int, float)) and value > 0:
            return float(value)
    digits = re.sub(r"[^\d.]", "", str(product.get("price") or ""))
    try:
        value = float(digits)
        return value if value > 0 else None
    except ValueError:
        return None


def _in_stock(product: Dict[str, Any]) -> bool:
    return product.get("in_stock", product.get("inStock", True)) is not False


# ---------------------------------------------------------------------------
# Watch list
# ---------------------------------------------------------------------------

def list_watches() -> List[Dict[str, Any]]:
    with _db().connection(_dbpath()) as conn:
        rows = conn.execute("SELECT * FROM price_watches WHERE active = 1 ORDER BY created_at").fetchall()
        return [_watch_from_row(conn, r) for r in rows]


def add_watch(store: str, product_url: str, title: str, price: Any, query: str = "", target_price: Any = None,
              min_drop_amount: Any = None, min_drop_percent: Any = None) -> Dict[str, Any]:
    store = str(store or "").strip().lower()
    if store not in WATCH_STORES:
        raise ValueError(f"Price watch supports {', '.join(sorted(WATCH_STORES))}; got '{store}'.")
    parsed = urlparse(str(product_url or ""))
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("A real product link (http/https) is required to watch a price.")
    if re.search(r"/(search|searchb|s)(/|$)", parsed.path.lower()):
        # Search-page links are not unique per product, so they cannot identify what to watch.
        raise ValueError("This listing only has a search-page link, not a product page, so it can't be watched.")
    title = str(title or "").strip()
    if not title:
        raise ValueError("A product title is required.")
    start_price = _price({"price": price, "price_num": price if isinstance(price, (int, float)) else None})
    if start_price is None:
        raise ValueError("The product's current price is required.")

    def positive(value, name):
        if value in (None, ""):
            return None
        number = float(value)
        if number <= 0:
            raise ValueError(f"{name} must be positive.")
        return number

    target = positive(target_price, "Target price")
    min_amount = positive(min_drop_amount, "Minimum drop (₹)")
    min_percent = positive(min_drop_percent, "Minimum drop (%)")
    key = product_key(store, product_url)
    with _db().transaction(_dbpath()) as conn:
        existing = conn.execute("SELECT * FROM price_watches WHERE watch_key = ?", (key,)).fetchone()
        if existing:
            return _watch_from_row(conn, existing)  # already watched
        conn.execute("INSERT OR IGNORE INTO products (platform, url, title, first_seen) VALUES (?, ?, ?, ?)",
                     (store, product_url, title, _now()))
        product_id = conn.execute("SELECT id FROM products WHERE platform = ? AND url = ?", (store, product_url)).fetchone()[0]
        conn.execute("INSERT INTO price_observations (product_id, price, in_stock, source_type, source_url, observed_at)"
                     " VALUES (?, ?, 1, 'watch_added', ?, ?)", (product_id, start_price, product_url, _now()))
        watch_id = uuid.uuid4().hex[:12]
        conn.execute("INSERT INTO price_watches (id, platform, url, title, target_price, drop_percent, baseline_price,"
                     " last_price, created_at, watch_key, query, first_price, lowest_price, in_stock, min_drop_amount,"
                     " product_id, last_alert_price) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (watch_id, store, product_url, title, target, min_percent, start_price, start_price, _now(), key,
                      (query or search_query_for(title)).strip(), start_price, start_price, 1, min_amount, product_id, None))
        return _watch_from_row(conn, conn.execute("SELECT * FROM price_watches WHERE id = ?", (watch_id,)).fetchone())


def update_watch(watch_id: str, target_price: Any = None, min_drop_amount: Any = None, min_drop_percent: Any = None) -> Dict[str, Any]:
    """Change a watch's alert conditions. Empty value = condition off (alert on any drop)."""
    def opt(value, name):
        if value in (None, ""):
            return None
        number = float(value)
        if number <= 0:
            raise ValueError(f"{name} must be positive.")
        return number
    values = (opt(target_price, "Target price"), opt(min_drop_percent, "Minimum drop (%)"), opt(min_drop_amount, "Minimum drop (₹)"))
    with _db().transaction(_dbpath()) as conn:
        cur = conn.execute("UPDATE price_watches SET target_price = ?, drop_percent = ?, min_drop_amount = ? WHERE id = ?",
                           values + (watch_id,))
        if cur.rowcount == 0:
            raise KeyError("Watch not found.")
        return _watch_from_row(conn, conn.execute("SELECT * FROM price_watches WHERE id = ?", (watch_id,)).fetchone())


def remove_watch(watch_id: str) -> bool:
    with _db().transaction(_dbpath()) as conn:
        cur = conn.execute("DELETE FROM price_watches WHERE id = ?", (watch_id,))
        return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Alerts
# ---------------------------------------------------------------------------

def list_alerts() -> List[Dict[str, Any]]:
    """Notification history, newest first."""
    with _db().connection(_dbpath()) as conn:
        rows = conn.execute("SELECT * FROM notifications WHERE kind = 'price_drop' ORDER BY created_at DESC, rowid DESC LIMIT ?",
                            (MAX_ALERTS,)).fetchall()
    out = []
    for r in rows:
        alert = json.loads(r["payload_json"]) if r["payload_json"] else {
            "id": r["id"], "title": r["title"], "old_price": r["old_price"], "new_price": r["new_price"], "time": r["created_at"]}
        alert["read"] = bool(r["read"])
        alert["notified"] = r["delivery"] or alert.get("notified")
        out.append(alert)
    return out


def mark_alerts_read() -> int:
    with _db().transaction(_dbpath()) as conn:
        return conn.execute("UPDATE notifications SET read = 1 WHERE read = 0").rowcount


def _send_email(alert: Dict[str, Any]) -> str:
    recipient = os.environ.get("AUTOMATION_NOTIFICATION_EMAIL", "").strip()
    host, user, password = os.environ.get("SMTP_HOST"), os.environ.get("SMTP_USER"), os.environ.get("SMTP_PASS")
    if not (recipient and host and user and password):
        return "email not configured"
    msg = MIMEText(
        f"{alert['title']}\nStore: {alert['store']}\n"
        f"Price: ₹{alert['old_price']:,.0f} -> ₹{alert['new_price']:,.0f} "
        f"(-₹{alert['drop_amount']:,.0f}, -{alert['drop_percent']}%)\n{alert['product_url']}\n",
        "plain", "utf-8",
    )
    msg["Subject"] = f"[Price drop] {alert['store'].title()}: {alert['title'][:60]} now ₹{alert['new_price']:,.0f}"
    msg["From"], msg["To"] = user, recipient
    try:
        with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", 587)), timeout=10) as server:
            server.starttls()
            server.login(user, password)
            server.send_message(msg)
        return "email sent"
    except Exception:
        logger.exception("Price-drop email failed.")
        return "email failed"


# ---------------------------------------------------------------------------
# Checking
# ---------------------------------------------------------------------------

ScrapeFn = Callable[[str, Dict[str, Any], Callable[[int, str], None]], List[Dict[str, Any]]]


def _default_scrape(store: str, payload: Dict[str, Any], progress: Callable[[int, str], None]):
    from scraper_registry import run_scraper
    return run_scraper(store, payload, progress)


def _find_listing(watch: Dict[str, Any], results: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    for product in results:
        if product_key(watch["store"], product.get("url") or product.get("product_url") or "") == watch["key"]:
            return product
    wanted = _norm_title(watch["title"])
    for product in results:
        if _norm_title(product.get("title") or product.get("name")) == wanted:
            return product
    return None


def check_watch(watch: Dict[str, Any], scrape: ScrapeFn = _default_scrape) -> Optional[Dict[str, Any]]:
    """Re-scrape one watch; update it in place. Returns the new alert, if any."""
    watch["last_checked"] = _now()
    payload = {"query": watch["query"], "pages": 1, "pincode": "110058",
               "min_price": None, "max_price": None, "in_stock_only": False}
    try:
        results = scrape(watch["store"], payload, lambda _p, _m: None)
    except Exception as exc:
        watch["last_error"] = f"Check failed: {exc}"
        return None
    listing = _find_listing(watch, results or [])
    if listing is None:
        watch["last_error"] = "Product not found in this check (no price change recorded)."
        return None
    new_price = _price(listing)
    if new_price is None:
        watch["last_error"] = "Listing found but it has no price (maybe out of stock)."
        watch["in_stock"] = False
        return None

    watch["last_error"] = None
    watch["in_stock"] = _in_stock(listing)
    old_price = watch["last_price"]
    watch["history"] = (watch.get("history") or []) + [{"time": _now(), "price": new_price}]
    watch["history"] = watch["history"][-MAX_HISTORY:]
    watch["last_price"] = new_price
    watch["lowest_price"] = min(watch.get("lowest_price") or new_price, new_price)

    if new_price >= old_price:
        return None
    drop = old_price - new_price
    target = watch.get("target_price")
    target_reached = bool(target and new_price <= target)
    # thresholds are measured from the last alerted price (or the first price), so small steps add up
    reference = watch.get("last_alert_price") or watch.get("first_price") or old_price
    total_drop = reference - new_price
    min_amount, min_percent = watch.get("min_drop_amount"), watch.get("min_drop_percent")
    if (min_amount or min_percent) and not target_reached:
        if not ((min_amount and total_drop >= min_amount) or (min_percent and total_drop / reference * 100 >= min_percent)):
            return None
    return {
        "id": uuid.uuid4().hex[:12],
        "watch_id": watch["id"],
        "time": _now(),
        "store": watch["store"],
        "title": watch["title"],
        "product_url": watch["product_url"],
        "old_price": old_price,
        "new_price": new_price,
        "drop_amount": round(drop, 2),
        "drop_percent": round(drop / old_price * 100, 1),
        "target_reached": target_reached,
        "in_stock": watch["in_stock"],
        "source": listing.get("_source_url") or listing.get("url") or watch["product_url"],
        "read": False,
    }


def _store_check(watch: Dict[str, Any], alert: Optional[Dict[str, Any]], prices_seen: bool) -> Optional[Dict[str, Any]]:
    """Persist one check: watch state, a price observation, and the alert (deduplicated per watch/price/day)."""
    with _db().transaction(_dbpath()) as conn:
        row = conn.execute("SELECT product_id FROM price_watches WHERE id = ?", (watch["id"],)).fetchone()
        if not row:
            return None  # removed meanwhile
        if prices_seen:
            conn.execute("INSERT INTO price_observations (product_id, price, in_stock, source_type, source_url, observed_at)"
                         " VALUES (?, ?, ?, 'live_check', ?, ?)",
                         (row["product_id"], watch["last_price"], 1 if watch.get("in_stock") else 0, watch["product_url"], _now()))
        conn.execute("UPDATE price_watches SET last_price = ?, lowest_price = ?, in_stock = ?, last_checked = ?, last_error = ?"
                     " WHERE id = ?", (watch["last_price"], watch.get("lowest_price"),
                                       None if watch.get("in_stock") is None else int(bool(watch.get("in_stock"))),
                                       watch.get("last_checked"), watch.get("last_error"), watch["id"]))
        if not alert:
            return None
        dedupe = f"{watch['id']}:{alert['new_price']:.2f}:{alert['time'][:10]}"
        cur = conn.execute("INSERT OR IGNORE INTO notifications (id, kind, watch_id, title, message, old_price, new_price, channel,"
                           " delivery, created_at, read, dedupe_key, payload_json) VALUES (?, 'price_drop', ?, ?, ?, ?, ?, 'dashboard',"
                           " '', ?, 0, ?, ?)",
                           (alert["id"], watch["id"], watch["title"],
                            f"{watch['title']}: ₹{alert['old_price']:,.0f} → ₹{alert['new_price']:,.0f}",
                            alert["old_price"], alert["new_price"], alert["time"], dedupe, json.dumps(alert, ensure_ascii=False)))
        if cur.rowcount == 0:
            return None  # same drop already notified today: no duplicate
        conn.execute("UPDATE price_watches SET last_alert_price = ? WHERE id = ?", (alert["new_price"], watch["id"]))
        return alert


def check_all(scrape: ScrapeFn = _default_scrape, only_id: Optional[str] = None) -> Dict[str, Any]:
    """Check every watch (or one). Only one check run at a time."""
    if not _check_lock.acquire(blocking=False):
        return {"status": "busy"}
    try:
        targets = [w for w in list_watches() if not only_id or w["id"] == only_id]
        new_alerts = []
        for watch in targets:
            before = watch.get("last_price")
            history_len = len(watch.get("history") or [])
            alert = check_watch(watch, scrape)  # network call outside any lock
            prices_seen = len(watch.get("history") or []) > history_len
            stored = _store_check(watch, alert, prices_seen)
            if stored:
                stored["notified"] = _send_email(stored)
                with _db().transaction(_dbpath()) as conn:
                    conn.execute("UPDATE notifications SET delivery = ? WHERE id = ?", (stored["notified"], stored["id"]))
                new_alerts.append(stored)
                logger.info("Price drop: %s %s -> %s", watch["title"], before, stored["new_price"])
        return {"status": "done", "checked": len(targets), "alerts": len(new_alerts)}
    finally:
        _check_lock.release()


def is_checking() -> bool:
    return _check_lock.locked()


def start_scheduler(interval_minutes: float) -> Optional[threading.Thread]:
    """Background loop. interval_minutes <= 0 disables it."""
    if interval_minutes <= 0:
        logger.info("Price-watch scheduler disabled.")
        return None

    def loop():
        while True:
            time.sleep(interval_minutes * 60)
            try:
                result = check_all()
                logger.info("Scheduled price check: %s", result)
            except Exception:
                logger.exception("Scheduled price check failed.")

    thread = threading.Thread(target=loop, name="price-watch", daemon=True)
    thread.start()
    logger.info("Price-watch scheduler: every %s minute(s).", interval_minutes)
    return thread
