"""Store health monitor: catches store website changes (new page layout, blocked access) early.

On a schedule (STORE_HEALTH_INTERVAL_HOURS, default 6; 0 = off) each store gets a real test search
(the same code path as a user search) and, for the first result, a live product-details read.
Checks:
  search   - the search finished, returned products, and they have a title, a price and a link
  details  - the product-page reader still finds the fields it is known to find on that store
Each store is marked "ok", "degraded" (works but something is missing) or "failing", with reasons.
When a store's status gets worse, an alert is stored (and emailed if SMTP is configured).
Results: backend/data/store_health/ (latest.json, history.json). No synthetic data is ever produced.
"""

from __future__ import annotations

import json
import logging
import os
import smtplib
import threading
import time
from datetime import datetime
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger("store-health")

BACKEND_ROOT = Path(__file__).resolve().parent
STORES = ["amazon", "flipkart", "croma", "jiomart", "reliance"]
CANARY_QUERY = os.environ.get("STORE_HEALTH_QUERY", "vivo t4 lite")
# A store that simply does not sell the first phone is not broken (Reliance does not list the vivo T4 Lite: it was
# flagged "failing" on 8 Dec 2026). A second, widely sold phone decides.
FALLBACK_QUERY = os.environ.get("STORE_HEALTH_FALLBACK_QUERY", "samsung galaxy s25")
# Fields the product-page reader is known to extract on each store (verified 6 Dec 2026).
EXPECTED_DETAIL_FIELDS = {
    "amazon": ["delivery", "bank_offers", "seller"],
    "flipkart": ["bank_offers", "seller"],  # delivery needs a chosen location on Flipkart (8 Dec 2026), not checked
    "jiomart": ["max_quantity", "colour"],
    "croma": [],
    "reliance": [],
}
MAX_HISTORY = 300
RANK = {"ok": 0, "degraded": 1, "failing": 2}

_lock = threading.Lock()
_run_lock = threading.Lock()


def _dir() -> Path:
    return Path(os.environ.get("STORE_HEALTH_DIR", str(BACKEND_ROOT / "data" / "store_health"))).expanduser()


def _read(name: str, default):
    path = _dir() / name
    if not path.exists():
        return default
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def _write(name: str, data) -> None:
    path = _dir() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _default_search(store: str, query: str) -> List[Dict[str, Any]]:
    from scraper_registry import run_scraper
    payload = {"query": query, "pages": 1, "pincode": "110058", "min_price": None, "max_price": None}
    return run_scraper(store, payload, lambda _p, _m: None)


def _default_details(store: str, url: str) -> Dict[str, Any]:
    import product_details
    product_details._cache.pop(f"{store}|{url}", None)  # always a fresh read
    return product_details.get_details(store, url)


def check_store(store: str, search: Callable = _default_search, details: Callable = _default_details) -> Dict[str, Any]:
    started = time.time()
    result = {"store": store, "checked_at": _now(), "query": CANARY_QUERY, "status": "ok", "reasons": [],
              "products": 0, "with_price": 0, "detail_fields_found": [], "detail_fields_missing": [], "seconds": None}
    try:
        products = search(store, CANARY_QUERY)
    except Exception as exc:
        result["status"] = "failing"
        result["reasons"].append(f"Search failed: {exc}")
        products = []
    if result["status"] == "ok" and not products and FALLBACK_QUERY and FALLBACK_QUERY != CANARY_QUERY:
        try:
            products = search(store, FALLBACK_QUERY)
            if products:
                result["query"] = FALLBACK_QUERY
                result["note"] = f"'{CANARY_QUERY}' is not sold here; checked with '{FALLBACK_QUERY}'."
        except Exception as exc:
            result["status"] = "failing"
            result["reasons"].append(f"Search failed: {exc}")
    result["products"] = len(products)
    if result["status"] == "ok" and not products:
        result["status"] = "failing"
        result["reasons"].append(f"Search returned 0 products for '{CANARY_QUERY}' and '{FALLBACK_QUERY}' (page layout may have changed).")
    if products:
        complete = [p for p in products
                    if (p.get("title") or p.get("name")) and isinstance(p.get("price_num"), (int, float))
                    and p.get("price_num", 0) > 0 and str(p.get("url", "")).startswith("http")]
        result["with_price"] = len(complete)
        if len(complete) < len(products):
            result["status"] = "degraded"
            result["reasons"].append(f"{len(products) - len(complete)} of {len(products)} products lack a title, price or link.")
        expected = EXPECTED_DETAIL_FIELDS.get(store, [])
        if expected and complete:
            try:
                info = details(store, complete[0]["url"])
                fields = info.get("fields") or {}
                if info.get("error"):
                    raise RuntimeError(info["error"])
                found = [f for f in expected if fields.get(f) not in (None, [], "")]
                missing = [f for f in expected if f not in found]
                result["detail_fields_found"], result["detail_fields_missing"] = found, missing
                if missing:
                    result["status"] = "degraded" if result["status"] == "ok" else result["status"]
                    result["reasons"].append(f"Product page no longer shows: {', '.join(missing)}.")
            except Exception as exc:
                result["status"] = "degraded" if result["status"] == "ok" else result["status"]
                result["reasons"].append(f"Product page read failed: {exc}")
    result["seconds"] = round(time.time() - started, 1)
    return result


def _send_email(subject: str, body: str) -> str:
    recipient = os.environ.get("AUTOMATION_NOTIFICATION_EMAIL", "").strip()
    host, user, password = os.environ.get("SMTP_HOST"), os.environ.get("SMTP_USER"), os.environ.get("SMTP_PASS")
    if not (recipient and host and user and password):
        return "email not configured"
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"], msg["From"], msg["To"] = subject, user, recipient
    try:
        with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", 587)), timeout=10) as server:
            server.starttls()
            server.login(user, password)
            server.send_message(msg)
        return "email sent"
    except Exception:
        logger.exception("Store-health email failed.")
        return "email failed"


def run_checks(search: Callable = _default_search, details: Callable = _default_details,
               stores: Optional[List[str]] = None) -> Dict[str, Any]:
    """Check every store once. Only one run at a time."""
    if not _run_lock.acquire(blocking=False):
        return {"status": "busy"}
    try:
        previous = _read("latest.json", {}).get("stores", {})
        results, alerts = {}, []
        for store in stores or STORES:
            res = check_store(store, search, details)
            results[store] = res
            before = (previous.get(store) or {}).get("status")
            if before and RANK[res["status"]] > RANK.get(before, 0):
                alerts.append({"store": store, "from": before, "to": res["status"], "reasons": res["reasons"],
                               "time": res["checked_at"], "read": False})
        latest = {"checked_at": _now(), "stores": results}
        with _lock:
            _write("latest.json", latest)
            history = _read("history.json", [])
            history.append({"checked_at": latest["checked_at"],
                            "stores": {s: r["status"] for s, r in results.items()}})
            _write("history.json", history[-MAX_HISTORY:])
            if alerts:
                body = "\n".join(f"{a['store']}: {a['from']} -> {a['to']}: {'; '.join(a['reasons'])}" for a in alerts)
                note = _send_email(f"[Sale-Fox] Store health: {len(alerts)} store(s) got worse", body)
                for a in alerts:
                    a["notified"] = note
                _write("alerts.json", (_read("alerts.json", []) + alerts)[-MAX_HISTORY:])
        return {"status": "done", **latest, "alerts": alerts}
    finally:
        _run_lock.release()


def latest() -> Dict[str, Any]:
    with _lock:
        return {**_read("latest.json", {"checked_at": None, "stores": {}}),
                "alerts": list(reversed(_read("alerts.json", [])))[:50],
                "running": _run_lock.locked()}


def start_scheduler(interval_hours: float) -> Optional[threading.Thread]:
    if interval_hours <= 0:
        logger.info("Store-health scheduler disabled.")
        return None

    def loop():
        time.sleep(60)  # first check shortly after start-up, then on the interval
        while True:
            try:
                out = run_checks()
                logger.info("Store health: %s", {s: r["status"] for s, r in out.get("stores", {}).items()})
            except Exception:
                logger.exception("Store-health run failed.")
            time.sleep(interval_hours * 3600)

    thread = threading.Thread(target=loop, name="store-health", daemon=True)
    thread.start()
    logger.info("Store-health scheduler: every %s hour(s).", interval_hours)
    return thread
