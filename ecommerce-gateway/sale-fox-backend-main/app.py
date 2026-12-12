from __future__ import annotations

import os as _os
_os.environ.setdefault("SE_AVOID_STATS", "true")  # Selenium Manager: no telemetry
import csv
import io
import json
import logging
import math
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

from flask import Flask, jsonify, request, send_file, send_from_directory
import security

from scraper_registry import SCRAPERS, STATUS_TEXT, classify_error, result_status, run_scraper


ROOT_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = Path(
    os.environ.get("FRONTEND_DIR", str(ROOT_DIR.parent / "sale-fox-frontend"))
).resolve()
DATA_DIR = ROOT_DIR / "data"
DIST_DIR = Path(
    os.environ.get("FRONTEND_DIST_DIR", str(FRONTEND_DIR / "dist"))
).resolve()
AUTOMATION_BACKEND_DIR = ROOT_DIR / "automation"
if str(AUTOMATION_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(AUTOMATION_BACKEND_DIR))

from payment_systems import PAYMENT_METHODS_BY_PLATFORM
from unified_automation import ENGINES, attach_flask_automation_routes
from order_log import export_csv_text, read_orders
import price_watch

PRICE_WATCH_INTERVAL_MIN = float(os.environ.get("PRICE_WATCH_INTERVAL_MIN", "30"))
STORE_HEALTH_INTERVAL_HOURS = float(os.environ.get("STORE_HEALTH_INTERVAL_HOURS", "6"))
ORDER_TRACKING_INTERVAL_HOURS = float(os.environ.get("ORDER_TRACKING_INTERVAL_HOURS", "3"))

DATA_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(level=logging.INFO)
# Selenium <-> chromedriver chatter ("Retrying…", "Connection pool is full") is noise when a Chrome window closes or
# the live screen polls during a step; it never changes a result, so only real errors from it are logged.
logging.getLogger("urllib3.connectionpool").setLevel(logging.ERROR)
app = Flask(__name__, static_folder=None)
security.install(app)  # token/cookie auth, Host + Origin checks, CORS allowlist, rate limits
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024
logger = logging.getLogger("unified-scraper")

for automation_store in PAYMENT_METHODS_BY_PLATFORM:
    if automation_store not in ENGINES:
        raise RuntimeError(f"No automation engine is registered for {automation_store}.")
    attach_flask_automation_routes(
        app,
        automation_store,
        url_prefix=f"/api/automation/{automation_store}",
    )

jobs: dict[str, dict[str, Any]] = {
    slug: {
        "status": "idle",
        "progress": 0,
        "message": "Ready",
        "query": "",
        "logs": [],
        "error": None,
    }
    for slug in SCRAPERS
}
job_lock = threading.RLock()


def _data_file(slug: str, suffix: str) -> Path:
    return DATA_DIR / slug / f"{slug}_products.{suffix}"


def _read_products(slug: str) -> list[dict[str, Any]]:
    saved_file = _data_file(slug, "json")
    if saved_file.exists():
        with saved_file.open(encoding="utf-8") as file:
            products = json.load(file)
            if not isinstance(products, list):
                raise ValueError(f"Saved {slug} catalog is not a JSON list.")
            import product_identity  # identity for catalogs saved before 7 Dec (model / storage / colour)
            return [product_identity.tag(p, slug) if isinstance(p, dict) else p for p in products]

    return []


def _save_products(slug: str, products: list[dict[str, Any]]) -> None:
    output_dir = DATA_DIR / slug
    output_dir.mkdir(parents=True, exist_ok=True)
    json_file = _data_file(slug, "json")
    csv_file = _data_file(slug, "csv")
    json_temp = json_file.with_suffix(".json.tmp")
    csv_temp = csv_file.with_suffix(".csv.tmp")

    with json_temp.open("w", encoding="utf-8") as file:
        json.dump(products, file, ensure_ascii=False, indent=2)
    json_temp.replace(json_file)

    columns = list(dict.fromkeys(key for product in products for key in product))
    with csv_temp.open("w", encoding="utf-8", newline="") as file:
        if columns:
            writer = csv.DictWriter(file, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            for product in products:
                writer.writerow({
                    key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
                    for key, value in product.items()
                })
    csv_temp.replace(csv_file)


def _record_progress(slug: str, progress: int, message: str) -> None:
    with job_lock:
        job = jobs[slug]
        job["progress"] = max(0, min(100, int(progress)))
        job["message"] = str(message)
        job["logs"].append(str(message))
        job["logs"] = job["logs"][-100:]


def _run_job(slug: str, payload: dict[str, Any]) -> None:
    try:
        _record_progress(slug, 10, f"Starting {SCRAPERS[slug]['name']} scraper")
        products = run_scraper(
            slug,
            payload,
            progress_callback=lambda progress, message: _record_progress(slug, progress, message),
        )
        _save_products(slug, products)
        outcome = result_status(products)
        with job_lock:
            jobs[slug].update({
                "status": "completed",
                "progress": 100,
                "message": f"Finished: {len(products)} products" if products else f"{SCRAPERS[slug]['name']}: {STATUS_TEXT[outcome]}",
                "error": None,
                "count": len(products),
                "result_status": outcome,
                "result_reason": STATUS_TEXT[outcome],
                "checked_at": _now(),
            })
    except Exception as exc:
        logger.exception("Scrape failed for %s", slug)
        outcome = classify_error(exc)
        with job_lock:
            jobs[slug].update({
                "status": "error",
                "progress": 100,
                "message": f"{STATUS_TEXT[outcome]}: {str(exc)[:200]}",
                "error": str(exc)[:300],
                "result_status": outcome,
                "result_reason": STATUS_TEXT[outcome],
                "checked_at": _now(),
            })


def _now() -> str:
    from datetime import datetime
    return datetime.now().isoformat(timespec="seconds")


def _valid_number(value: Any, field: str) -> float | None:
    if value in (None, ""):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be a number.") from exc
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"{field} must be a finite, non-negative number.")
    return number


@app.get("/health")
def health():
    return jsonify({"status": "healthy", "service": "Unified Scraper API"})


@app.get("/api/brands")
def list_brands():
    return jsonify([
        {
            "id": slug,
            "name": config["name"],
            "description": config["description"],
            "status": jobs[slug]["status"],
            "payment_automation": slug in PAYMENT_METHODS_BY_PLATFORM,
        }
        for slug, config in SCRAPERS.items()
    ])


@app.get("/api/payment-systems")
def list_payment_systems():
    return jsonify({
        "stores": [
            {
                "id": slug,
                "name": SCRAPERS[slug]["name"],
                "methods": PAYMENT_METHODS_BY_PLATFORM[slug],
            }
            for slug in PAYMENT_METHODS_BY_PLATFORM
        ]
    })


@app.get("/api/products")
def all_products():
    products = []
    for slug in SCRAPERS:
        for index, product in enumerate(_read_products(slug)):
            products.append({**product, "_source_brand": slug, "_source_id": f"{slug}-{index}"})
    return jsonify({"count": len(products), "products": products})


@app.get("/api/brands/<slug>/status")
def get_status(slug: str):
    if slug not in SCRAPERS:
        return jsonify({"error": f"Unknown scraper: {slug}"}), 404
    with job_lock:
        status = dict(jobs[slug])
    status["count"] = len(_read_products(slug))
    return jsonify(status)


@app.post("/api/brands/<slug>/scrape")
def start_scrape(slug: str):
    if slug not in SCRAPERS:
        return jsonify({"error": f"Unknown scraper: {slug}"}), 404
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return jsonify({"error": "The request body must be a JSON object."}), 400
    query = str(payload.get("query", "")).strip()
    if not query:
        return jsonify({"error": "A search query is required."}), 400

    try:
        pages = int(payload.get("pages", 1))
        if not 1 <= pages <= 10:
            raise ValueError("pages must be between 1 and 10.")
        min_price = _valid_number(payload.get("min_price"), "min_price")
        max_price = _valid_number(payload.get("max_price"), "max_price")
        if min_price is not None and max_price is not None and min_price > max_price:
            raise ValueError("min_price cannot exceed max_price.")
    except (TypeError, ValueError) as exc:
        return jsonify({"error": str(exc)}), 400

    payload.update({
        "query": query,
        "pages": pages,
        "min_price": min_price,
        "max_price": max_price,
        "pincode": str(payload.get("pincode", "110058")).strip() or "110058",
    })

    with job_lock:
        if jobs[slug]["status"] == "running":
            return jsonify({"error": "A scrape is already running for this store."}), 409
        jobs[slug].update({
            "status": "running",
            "progress": 0,
            "message": "Queued",
            "query": query,
            "logs": [],
            "error": None,
        })

    threading.Thread(target=_run_job, args=(slug, payload), daemon=True).start()
    return jsonify({"status": "started", "message": f"{SCRAPERS[slug]['name']} scrape started."}), 202


@app.get("/api/brands/<slug>/products")
def brand_products(slug: str):
    if slug not in SCRAPERS:
        return jsonify({"error": f"Unknown scraper: {slug}"}), 404
    products = _read_products(slug)
    return jsonify({"count": len(products), "products": products})


@app.get("/api/brands/<slug>/export/<format>")
def export_brand(slug: str, format: str):
    if slug not in SCRAPERS:
        return jsonify({"error": f"Unknown scraper: {slug}"}), 404
    if format not in {"json", "csv"}:
        return jsonify({"error": "Export format must be json or csv."}), 404
    products = _read_products(slug)
    if not products:
        return jsonify({"error": "No products are available to export."}), 404
    _save_products(slug, products)
    export_file = _data_file(slug, format)
    mime_type = "application/json" if format == "json" else "text/csv"
    return send_file(export_file, mimetype=mime_type, as_attachment=True)


@app.get("/api/export/<format>")
def export_all(format: str):
    if format not in {"json", "csv"}:
        return jsonify({"error": "Export format must be json or csv."}), 404
    products = [
        {**product, "_source_brand": slug}
        for slug in SCRAPERS
        for product in _read_products(slug)
    ]
    if not products:
        return jsonify({"error": "No products are available to export."}), 404
    if format == "json":
        payload = json.dumps(products, ensure_ascii=False, indent=2)
        return send_file(
            io.BytesIO(payload.encode("utf-8")),
            mimetype="application/json",
            as_attachment=True,
            download_name="all_products.json",
        )

    columns = list(dict.fromkeys(key for product in products for key in product))
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for product in products:
        writer.writerow({
            key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
            for key, value in product.items()
        })
    return send_file(
        io.BytesIO(output.getvalue().encode("utf-8")),
        mimetype="text/csv",
        as_attachment=True,
        download_name="all_products.csv",
    )


@app.get("/api/orders")
def list_orders():
    import order_tracking
    from order_log import masked, read_orders_full
    reveal = request.args.get("reveal") == "1"
    orders = [r for r in read_orders_full() if _owned(r)]  # a client sees only their own orders
    if reveal:
        import db
        db.audit("orders_reveal_pii", "orders", f"{len(orders)} rows")
    else:
        orders = [masked(row) for row in orders]  # personal data masked in the summary view
    tracking = order_tracking.load()
    import order_cancel
    cancel_jobs = order_cancel.jobs()
    for row in orders:  # live status from the store's My Orders page (order_tracking.py)
        t = tracking.get(row.get("order_id") or "", {})
        row["tracking_stage"] = t.get("stage", "")
        row["tracking_detail"] = t.get("detail", "")
        row["tracking_checked_at"] = t.get("checked_at", "")
        row["cancel_state"] = cancel_jobs.get(row.get("order_id") or "", {})
    return jsonify({"count": len(orders), "orders": orders, "tracking_running": order_tracking.is_running(),
                    "masked": not reveal})


@app.get("/api/orders/<int:row_id>/events")
def order_event_history(row_id: int):
    from order_log import order_events, read_orders_full
    row = next((r for r in read_orders_full() if int(r.get("row_id") or 0) == row_id), None)
    if row is None or not _owned(row):
        return jsonify({"error": "Order row not found."}), 404
    return jsonify({"row_id": row_id, "events": order_events(row_id)})


@app.post("/api/orders/tracking/refresh")
def refresh_order_tracking():
    import order_tracking
    if order_tracking.is_running():
        return jsonify({"status": "busy", "message": "Order tracking is already running."}), 409
    threading.Thread(target=order_tracking.refresh, daemon=True).start()
    return jsonify({"status": "started"}), 202


@app.post("/api/orders/cancel")
def cancel_order_route():
    import order_cancel
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or payload.get("confirm") is not True:
        return jsonify({"error": "Send confirm: true to cancel an order on the store."}), 400
    rows = [r for r in read_orders() if r.get("recorded_at") == payload.get("recorded_at") and r.get("store") == payload.get("store")]
    if len(rows) != 1 or not _owned(rows[0]):
        return jsonify({"error": "Order row not found."}), 404
    try:
        return jsonify(order_cancel.start(rows[0])), 202
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 409


@app.post("/api/orders/return")
def return_order_route():
    import order_returns
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "The request body must be a JSON object."}), 400
    rows = [r for r in read_orders() if r.get("recorded_at") == payload.get("recorded_at") and r.get("store") == payload.get("store")]
    if len(rows) != 1 or not _owned(rows[0]):
        return jsonify({"error": "Order row not found."}), 404
    try:
        return jsonify(order_returns.open_return_page(rows[0])), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 409


@app.post("/api/orders/update")
def update_order_route():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "The request body must be a JSON object."}), 400
    from order_log import update_order
    changes = {k: payload[k] for k in ("order_id", "status", "status_title", "details") if k in payload}
    try:
        row = update_order(str(payload.get("recorded_at", "")), str(payload.get("store", "")), changes)
    except KeyError as exc:
        return jsonify({"error": str(exc).strip("\"")}), 404
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(row)


@app.get("/api/orders/export.csv")
def export_orders():
    return send_file(
        io.BytesIO(export_csv_text().encode("utf-8-sig")),  # BOM so Excel shows ₹ and names correctly
        mimetype="text/csv",
        as_attachment=True,
        download_name="orders.csv",
    )


@app.get("/api/price-watch")
def list_price_watches():
    return jsonify({
        "watches": price_watch.list_watches(),
        "checking": price_watch.is_checking(),
        "interval_minutes": PRICE_WATCH_INTERVAL_MIN,
    })


@app.post("/api/price-watch")
def add_price_watch():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "The request body must be a JSON object."}), 400
    try:
        watch = price_watch.add_watch(
            store=payload.get("store"),
            product_url=payload.get("product_url"),
            title=payload.get("title"),
            price=payload.get("price"),
            query=payload.get("query", ""),
            target_price=payload.get("target_price"),
            min_drop_amount=payload.get("min_drop_amount"),
            min_drop_percent=payload.get("min_drop_percent"),
        )
    except (TypeError, ValueError) as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(watch), 201


@app.patch("/api/price-watch/<watch_id>")
def update_price_watch(watch_id: str):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "The request body must be a JSON object."}), 400
    try:
        watch = price_watch.update_watch(watch_id, payload.get("target_price"), payload.get("min_drop_amount"),
                                         payload.get("min_drop_percent"))
    except KeyError:
        return jsonify({"error": "Watch not found."}), 404
    except (TypeError, ValueError) as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(watch)


@app.delete("/api/price-watch/<watch_id>")
def delete_price_watch(watch_id: str):
    if not price_watch.remove_watch(watch_id):
        return jsonify({"error": "Watch not found."}), 404
    return jsonify({"status": "removed"})


@app.post("/api/price-watch/check")
def check_price_watches():
    payload = request.get_json(silent=True) or {}
    if price_watch.is_checking():
        return jsonify({"status": "busy", "message": "A price check is already running."}), 409
    only_id = payload.get("id") if isinstance(payload, dict) else None
    threading.Thread(target=price_watch.check_all, kwargs={"only_id": only_id}, daemon=True).start()
    return jsonify({"status": "started"}), 202


@app.get("/api/price-alerts")
def list_price_alerts():
    alerts = price_watch.list_alerts()
    return jsonify({"alerts": alerts, "unread": sum(1 for a in alerts if not a.get("read"))})


@app.post("/api/price-alerts/read")
def read_price_alerts():
    return jsonify({"marked_read": price_watch.mark_alerts_read()})


# ---------------- Phase 0: account setup from the dashboard (account_setup.py) ----------------
def _setup_call(fn, *args, **kwargs):
    import account_setup
    try:
        return jsonify(fn(*args, **kwargs)), 200
    except account_setup.SetupError as exc:
        return jsonify({"error": str(exc)}), 400
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 409


def _user():
    from flask import g
    return getattr(g, "user", None) or {"username": "admin", "role": "admin"}


def _is_admin() -> bool:
    return _user().get("role") == "admin"


def _owned(row) -> bool:
    """A client sees / acts on only the orders they started; the admin on all."""
    return _is_admin() or (row.get("owner") or "") == _user()["username"]


@app.get("/api/setup/overview")
def setup_overview_route():
    import account_setup
    return _setup_call(account_setup.overview, _user())


@app.put("/api/setup/profiles/<store>")
def setup_profiles_route(store):
    import account_setup
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("profiles"), list):
        return jsonify({"error": "Send {profiles: [...]}."}), 400
    return _setup_call(account_setup.save_profiles, store.lower(), data["profiles"], _user())


@app.put("/api/setup/cards")
def setup_cards_route():
    import account_setup
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("cards"), list):
        return jsonify({"error": "Send {cards: [...]}."}), 400
    return _setup_call(account_setup.save_cards, data["cards"])


@app.put("/api/setup/defaults")
def setup_defaults_route():
    import account_setup
    data = request.get_json(silent=True) or {}
    return _setup_call(account_setup.save_defaults, data.get("netbanking_bank", ""), data.get("upi_id", ""))


@app.put("/api/setup/email")
def setup_email_route():
    import account_setup
    d = request.get_json(silent=True) or {}
    return _setup_call(account_setup.save_email, d.get("notify_to"), d.get("smtp_host"), d.get("smtp_port"),
                       d.get("smtp_user"), d.get("smtp_app_password", ""))


@app.post("/api/setup/signin")
def setup_signin_route():
    import account_setup
    d = request.get_json(silent=True) or {}
    try:
        account = int(d.get("account", 1))
    except (TypeError, ValueError):
        return jsonify({"error": "account must be a number."}), 400
    page = str(d.get("page") or "")
    store = str(d.get("store", "")).lower()
    url = (account_setup.GUIDES.get(store, {}).get("cards_url") or "") if page == "cards" else ""
    try:
        account_setup.require_owner(store, account, _user())
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    return _setup_call(account_setup.open_signin, store, account, url)


@app.post("/api/setup/signin/check")
def setup_signin_check_route():
    import account_setup
    d = request.get_json(silent=True) or {}
    try:
        account = int(d.get("account", 1))
    except (TypeError, ValueError):
        return jsonify({"error": "account must be a number."}), 400
    try:
        account_setup.require_owner(str(d.get("store", "")).lower(), account, _user())
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    return _setup_call(account_setup.check_signin, str(d.get("store", "")).lower(), account)


@app.get("/api/setup/status")
def setup_status_route():
    """What the app has loaded from the client setup (tools/apply_setup.py): profiles, GST, saved cards, email.
    Login IDs and card numbers are not returned (counts, last 4 digits and masked email only)."""
    from accounts import load_accounts, setup_defaults
    from payment_systems.base_payment import load_cards
    try:
        accounts = load_accounts()
        cards = load_cards()
    except (OSError, ValueError) as exc:
        return jsonify({"error": f"Setup files have a problem: {exc}"}), 500
    stores = {}
    for store in ("amazon", "flipkart", "jiomart", "croma", "reliance"):
        rows = accounts.get(store, [])
        stores[store] = {
            "profiles": len(rows),
            "with_login": sum(1 for r in rows if r.get("email")),
            "gst_profiles": [r["account"] for r in rows if r.get("gst_number")],
            "cards": [{"label": c.get("label", ""), "last4": c["last4"], "profiles": (c.get("saved_on") or {}).get(store, []),
                       "full_details": not c.get("store_saved_only")}
                      for c in cards if not c.get("test") and (store in (c.get("saved_on") or {}) or not c.get("store_saved_only"))],
        }
    to = os.environ.get("AUTOMATION_NOTIFICATION_EMAIL", "").strip()
    email_ready = bool(to and os.environ.get("SMTP_HOST") and os.environ.get("SMTP_USER") and os.environ.get("SMTP_PASS"))
    masked = (to[:2] + "***" + to[to.find("@"):]) if "@" in to else ""
    return jsonify({"stores": stores, "defaults": setup_defaults(), "email": {"configured": email_ready, "to": masked}})


@app.post("/api/notifications/test")
def notification_test_route():
    from unified_automation import dispatch_order_email
    ok, message = dispatch_order_email("Scalefox", "Test email", "Test email from the dashboard",
                                       "If you can read this, order and price-drop emails will arrive here.", "")
    return jsonify({"sent": ok, "message": message}), (200 if ok else 409)


# ---------------- Admin (11 Dec 2026): users, every store account, every order (security.py: admin only) ----------------
@app.get("/api/admin/overview")
def admin_overview_route():
    import account_setup
    import users
    from accounts import load_accounts
    from order_log import read_orders_full
    import order_cancel
    accounts = load_accounts()
    stores = {}
    for store in account_setup.STORES:
        stores[store] = [{"account": r["account"], "label": r["label"], "login": r["email"], "owner": r.get("owner", "admin"),
                          "gst_number": r.get("gst_number", ""), "signin": account_setup.signin_state(store, r["account"])}
                         for r in accounts.get(store, [])]
    orders = read_orders_full()
    jobs = order_cancel.jobs()
    by_owner = {}
    for o in orders:
        who = o.get("owner") or "admin"
        stat = by_owner.setdefault(who, {"orders": 0, "confirmed": 0, "cancelled": 0})
        stat["orders"] += 1
        stat["confirmed"] += 1 if o.get("status") == "Confirmed" else 0
        stat["cancelled"] += 1 if (o.get("status") or "").startswith("Cancel") else 0
    recent = [{"id": o.get("row_id"), "recorded_at": o.get("recorded_at"), "store": o.get("store"), "account": o.get("account"),
               "owner": o.get("owner") or "admin", "product_name": o.get("product_name"), "status": o.get("status"),
               "order_id": o.get("order_id"), "total_amount": o.get("total_amount"), "payment_method": o.get("payment_method"),
               "cancel_state": jobs.get(o.get("order_id") or "", {})} for o in orders[:60]]
    return jsonify({"users": users.list_users(), "stores": stores, "orders_by_owner": by_owner, "recent_orders": recent,
                    "cancellable_stores": sorted(order_cancel.SUPPORTED)})


@app.post("/api/admin/users")
def admin_create_user_route():
    import users
    d = request.get_json(silent=True) or {}
    try:
        return jsonify(users.create(d.get("username"), d.get("password"), d.get("role") or "client")), 201
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.post("/api/admin/users/<username>")
def admin_update_user_route(username):
    import users
    d = request.get_json(silent=True) or {}
    try:
        return jsonify(users.update(username, password=d.get("password") or None,
                                    disabled=d["disabled"] if isinstance(d.get("disabled"), bool) else None))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.post("/api/admin/accounts/owner")
def admin_account_owner_route():
    """Give one store account to a user (or back to the admin)."""
    import account_setup
    import users
    d = request.get_json(silent=True) or {}
    store, owner = str(d.get("store", "")).lower(), str(d.get("owner") or "admin").lower()
    try:
        account = int(d.get("account"))
    except (TypeError, ValueError):
        return jsonify({"error": "account must be a number."}), 400
    if owner != "admin" and not users.get(owner):
        return jsonify({"error": f"No user '{owner}'."}), 400
    with account_setup._lock:
        data = account_setup._read_accounts_raw()
        rows = [e for e in (data.get(store) or []) if isinstance(e, dict)]
        hit = next((e for e in rows if int(e.get("account", 0) or 0) == account), None)
        if hit is None:
            return jsonify({"error": f"No {store} profile {account}."}), 404
        hit["owner"] = owner
        account_setup._write_accounts_raw(data)
    return jsonify({"store": store, "account": account, "owner": owner})


@app.get("/api/store-rules")
def store_rules_route():
    import store_rules
    return jsonify(store_rules.public_rules())


@app.get("/api/store-health")
def store_health_route():
    import store_health
    return jsonify({**store_health.latest(), "interval_hours": STORE_HEALTH_INTERVAL_HOURS})


@app.post("/api/store-health/check")
def store_health_check_route():
    import store_health
    if store_health._run_lock.locked():
        return jsonify({"status": "busy", "message": "A store-health check is already running."}), 409
    threading.Thread(target=store_health.run_checks, daemon=True).start()
    return jsonify({"status": "started"}), 202


@app.get("/api/product-details")
def product_details_route():
    """Live details (offers, delivery, max quantity, colour, specs) from the store's own product page."""
    import product_details
    try:
        details = product_details.get_details(request.args.get("store", ""), request.args.get("url", ""))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(details)


@app.get("/api/offers/breakdown")
def offers_breakdown_route():
    """Every price for one product on one store: listed, each bank/cashback offer applied, best, GST credit."""
    import price_breakdown
    try:
        listed = float(request.args.get("listed") or request.args.get("price") or 0) or None  # both names accepted
        return jsonify(price_breakdown.breakdown(request.args.get("store", ""), request.args.get("url", ""), listed))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.post("/api/offers/compare")
def offers_compare_route():
    """Breakdown for several store listings at once (one per store), read in parallel."""
    import price_breakdown
    from concurrent.futures import ThreadPoolExecutor
    payload = request.get_json(silent=True) or {}
    items = [i for i in (payload.get("items") or []) if isinstance(i, dict) and i.get("store") and i.get("url")][:8]
    if not items:
        return jsonify({"error": "Send items: [{store, url, price}]."}), 400

    def one(item):
        if str(item["store"]).lower() not in ("flipkart", "amazon", "jiomart", "croma", "reliance"):
            return {"store": item["store"], "url": item["url"], "listed": item.get("price"), "offers": [], "best": None,
                    "gst": {}, "title": item.get("title"), "note": "Listed price only (offers are read on the 5 ordering stores)."}
        try:
            result = price_breakdown.breakdown(str(item["store"]).lower(), item["url"], float(item.get("price") or 0) or None,
                                               refresh=bool(payload.get("refresh")))
        except Exception as exc:  # noqa: BLE001 - one store failing must not hide the others
            result = {"store": item["store"], "url": item["url"], "error": str(exc)[:200], "offers": [], "best": None,
                      "listed": item.get("price"), "gst": {}}
        result["title"] = item.get("title")
        return result

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(one, items))
    import time as _time
    return jsonify({"results": results, "fetched_at": _time.strftime("%Y-%m-%d %H:%M:%S")})


@app.post("/api/compare-everywhere")
def compare_everywhere_route():
    """One click on any product: the same model on all 10 stores, every storage and colour (compare_everywhere.py)."""
    import compare_everywhere
    from product_query import normalize_query
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not str(payload.get("title") or "").strip():
        return jsonify({"error": "Send {title, store} of the product to compare."}), 400
    title = str(payload["title"]).strip()[:400]
    store = str(payload.get("store") or "").strip().lower()

    def run_store(slug: str, query: str) -> dict[str, Any]:
        # re-use what the dashboard just searched (same words, < 15 min old) so the comparison opens fast
        with job_lock:
            job = dict(jobs.get(slug, {}))
        saved = _data_file(slug, "json")
        if (job.get("status") == "completed" and normalize_query(job.get("query", "")).lower() == normalize_query(query).lower()
                and saved.exists() and time.time() - saved.stat().st_mtime < 900):
            products = _read_products(slug)
            return {"products": products, "status": job.get("result_status") or result_status(products),
                    "reason": job.get("result_reason"), "cached": True}
        try:
            products = run_scraper(slug, {"query": query, "pages": 1, "min_price": None, "max_price": None,
                                          "pincode": "110058"}, lambda *_a: None)
        except Exception as exc:  # noqa: BLE001 - reported per store
            status = classify_error(exc)
            return {"products": [], "status": status, "reason": STATUS_TEXT.get(status, str(exc)[:160])}
        status = result_status(products)
        return {"products": products, "status": status, "reason": STATUS_TEXT.get(status)}

    return jsonify(compare_everywhere.compare(title, store, run_store, refresh=bool(payload.get("refresh"))))


@app.post("/api/offers/gst-check")
def offers_gst_check_route():
    """Flipkart: verify GST invoice availability by a checkout run that stops before payment (no order)."""
    import price_breakdown
    payload = request.get_json(silent=True) or {}
    if str(payload.get("store", "")).lower() != "flipkart" or not payload.get("url"):
        return jsonify({"error": "GST check runs on Flipkart product links (Amazon shows GST on the product page)."}), 400
    try:
        return jsonify(price_breakdown.start_gst_check(payload["url"], int(payload.get("account") or 2),
                                                       product_name=str(payload.get("title") or "")[:120])), 202
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 409


@app.get("/api/offers/gst-checks")
def offers_gst_checks_route():
    import price_breakdown
    return jsonify(price_breakdown.gst_checks())


@app.get("/api/<path:_path>")
def unknown_api_route(_path: str):
    return jsonify({"error": "API route not found."}), 404


@app.get("/")
def frontend_index():
    if not (DIST_DIR / "index.html").is_file():
        return jsonify({"message": "Unified frontend is not built. Run npm run dev in the unified dashboard folder."})
    return send_from_directory(DIST_DIR, "index.html")


@app.get("/<path:path>")
def frontend_asset(path: str):
    requested_path = (DIST_DIR / path).resolve()
    try:
        requested_path.relative_to(DIST_DIR.resolve())
    except ValueError:
        return jsonify({"error": "Not found."}), 404
    if requested_path.is_file():
        return send_from_directory(DIST_DIR, path)
    if (DIST_DIR / "index.html").is_file():
        return send_from_directory(DIST_DIR, "index.html")
    return jsonify({"error": "Not found."}), 404


if __name__ == "__main__":
    import bulk_runner
    recovered = bulk_runner.recover_interrupted()  # jobs cut off by a restart -> paused for review
    if recovered:
        logger.warning("%d bulk job(s) were interrupted by a restart and are now paused.", recovered)
    price_watch.start_scheduler(PRICE_WATCH_INTERVAL_MIN)  # 0 disables background checks
    import store_health
    store_health.start_scheduler(STORE_HEALTH_INTERVAL_HOURS)  # 0 disables store-health checks
    import order_tracking
    order_tracking.start_scheduler(ORDER_TRACKING_INTERVAL_HOURS)  # 0 disables order tracking
    port = int(os.environ.get("PORT", "5000"))
    host = os.environ.get("HOST", "127.0.0.1")
    if os.environ.get("SALEFOX_SERVER", "").lower() == "waitress":  # production WSGI server (Docker)
        from waitress import serve
        logger.info("Serving with waitress on %s:%s", host, port)
        serve(app, host=host, port=port, threads=int(os.environ.get("SALEFOX_THREADS", "16")))
    else:
        app.run(host=host, port=port, threaded=True)
