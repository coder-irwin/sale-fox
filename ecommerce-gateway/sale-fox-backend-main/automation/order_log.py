"""Order tracking log shared by every checkout pipeline.

Each checkout run (confirmed, waiting for payment/confirmation, not placed, failed, or stopped) is stored as one
row in SQLite (`orders` + `order_events`, see db.py) so the dashboard can show an Excel-style order table.
The CSV in data/orders/ is legacy history (imported once); CSV export is generated from the database.
"""

from __future__ import annotations

import csv
import io
import os
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

BACKEND_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ORDERS_FILE = BACKEND_ROOT / "data" / "orders" / "orders.csv"

ORDER_FIELDS = [
    "recorded_at",
    "store",
    "account",
    "login_email",
    "gst_number",
    "delivery_address",
    "product_name",
    "product_url",
    "quantity",
    "payment_method",
    "order_id",
    "status",
    "status_title",
    "details",
    "card_last4",
    "batch",
    "owner",  # username of the client who started it; '' = admin (11 Dec 2026)
]

STATUS_LABELS = {
    "completed": "Confirmed",
    "awaiting_confirmation": "Awaiting confirmation",
    "awaiting_upi_qr": "Awaiting UPI payment",
    "awaiting_bank": "Awaiting bank login",  # Net Banking: Pay approved + clicked; the person logs in at the bank
    "cancelled": "Not placed",
    "stopped": "Stopped",
    "error": "Failed",
    "order_cancelled": "Cancelled",  # placed, then cancelled on the store
    "cod_unavailable": "COD not available",  # the store offers no Cash on Delivery for this item
    "card_check": "Card check passed",  # dummy-card run reached the store's card form; nothing typed or ordered
}

# Store order-ID shapes, all seen on the stores' own pages: Flipkart OD + 16-20 digits, Amazon 123-1234567-1234567,
# Croma SOA + digits (My Orders "Order ID: SOA122367184807", 8 Dec 2026), JioMart 17 digits + a letter
# ("Order ID 17679709101494874A", shipment "…-01", 8 Dec 2026). Shared by the payment systems and the UPI watcher.
# Croma online orders: EC + 12 digits ("Order # EC265343195137", My Orders, 8 Dec 2026).
# JioMart (9 Dec 2026): newer orders are "JM" + hex, e.g. order_id=JM6B18543401ECF970C8 on the success page.
ORDER_ID_RE = re.compile(r"\b(OD\d{16,20}|\d{3}-\d{7}-\d{7}|SOA\d{9,15}|EC\d{10,14}|JM[0-9A-F]{14,24}|\d{15,20}[A-Z])\b")
# Stores whose ID shape is not known yet (Reliance Digital: no order on the account so far): the ID printed next to
# an "Order ID / Order No." label, with at least 5 digits in it.
LABELLED_ID_RE = re.compile(r"order\s*(?:id|no\.?|number|#)\s*[:#]?\s*([A-Z0-9][A-Z0-9-]{7,24})", re.IGNORECASE)


def _plausible_id(value: str) -> bool:
    return bool(re.fullmatch(r"[A-Z0-9][A-Z0-9-]{7,24}", value or "", re.I)) and sum(c.isdigit() for c in value) >= 5

_lock = threading.Lock()


def orders_file() -> Path:
    return Path(os.environ.get("AUTOMATION_ORDERS_LOG", str(DEFAULT_ORDERS_FILE))).expanduser()


def extract_order_id(*texts: Optional[str]) -> str:
    for text in texts:
        match = ORDER_ID_RE.search(text or "")
        if match:
            return match.group(1)
    for text in texts:
        for match in LABELLED_ID_RE.finditer(text or ""):
            if _plausible_id(match.group(1)):
                return match.group(1)
    return ""


def _db():
    import sys
    root = str(BACKEND_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)
    import db
    return db


def _row(r) -> Dict[str, str]:
    return {field: "" if r[field] is None else str(r[field]) for field in ORDER_FIELDS}


def append_order(record: Dict[str, Any]) -> Dict[str, Any]:
    """Store one order row (SQLite, see db.py). Unknown keys are ignored; missing keys are stored empty.
    A repeated idempotency_key returns the existing row instead of creating a duplicate."""
    row = {field: "" if record.get(field) is None else str(record.get(field)) for field in ORDER_FIELDS}
    if not row["recorded_at"]:
        row["recorded_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db = _db()
    key = record.get("idempotency_key") or None
    with db.transaction() as conn:
        if key:
            hit = conn.execute("SELECT * FROM orders WHERE idempotency_key = ?", (key,)).fetchone()
            if hit:
                return _row(hit)
        # same second + store would collide on (recorded_at, store): keep both rows by nudging the time key
        stamp, n = row["recorded_at"], 1
        while conn.execute("SELECT 1 FROM orders WHERE recorded_at = ? AND store = ?", (row["recorded_at"], row["store"])).fetchone():
            row["recorded_at"] = f"{stamp}.{n}"
            n += 1
        cur = conn.execute(
            f"INSERT INTO orders ({', '.join(ORDER_FIELDS)}, unit_price, total_amount, idempotency_key) "
            f"VALUES ({', '.join('?' * len(ORDER_FIELDS))}, ?, ?, ?)",
            [row[f] for f in ORDER_FIELDS] + [record.get("unit_price"), record.get("total_amount"), key])
        conn.execute("INSERT INTO order_events (order_row, at, event, detail) VALUES (?, ?, ?, ?)",
                     (cur.lastrowid, row["recorded_at"], f"recorded:{row['status']}", row["status_title"]))
    return row


def read_orders() -> List[Dict[str, str]]:
    """Return all logged orders, newest first."""
    with _db().connection() as conn:
        rows = conn.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()
    return [_row(r) for r in rows]


def read_orders_full() -> List[Dict[str, Any]]:
    """Orders with the extra numeric columns (unit_price, total_amount), newest first."""
    with _db().connection() as conn:
        rows = conn.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()
    return [{**_row(r), "row_id": r["id"], "unit_price": r["unit_price"], "total_amount": r["total_amount"]} for r in rows]


def order_events(row_id: int) -> List[Dict[str, Any]]:
    with _db().connection() as conn:
        return [dict(r) for r in conn.execute("SELECT at, event, detail FROM order_events WHERE order_row = ? ORDER BY id",
                                              (row_id,))]


def _mask_id(value: str) -> str:
    value = value or ""
    if "@" in value:
        name, _, domain = value.partition("@")
        return (name[:2] + "***@" + domain) if name else value
    digits = re.sub(r"\D", "", value)
    if len(digits) >= 8:
        return digits[:2] + "*" * (len(digits) - 4) + digits[-2:]
    return value


def masked(row: Dict[str, Any]) -> Dict[str, Any]:
    """Summary view: login email / phone and address are masked (full values only on explicit reveal)."""
    out = dict(row)
    out["login_email"] = _mask_id(out.get("login_email", ""))
    address = out.get("delivery_address", "") or ""
    out["delivery_address"] = (address[:14] + "… " + address.split(",")[-1].strip()[-6:]) if len(address) > 24 else address
    out["details"] = re.sub(r"\b(\d{2})\d{6}(\d{2})\b", r"\1******\2", out.get("details", "") or "")
    return out


UPDATABLE_FIELDS = {"order_id", "status", "status_title", "details"}


def update_order(recorded_at: str, store: str, changes: Dict[str, Any]) -> Dict[str, str]:
    """Update one logged row (matched by recorded_at + store), e.g. the Order ID read from the store's
    My Orders page or 'Cancelled' after a cancellation. Only order_id/status/status_title/details change."""
    unknown = set(changes) - UPDATABLE_FIELDS
    if unknown:
        raise ValueError(f"These fields cannot be changed: {', '.join(sorted(unknown))}.")
    if "order_id" in changes and changes["order_id"] and not (ORDER_ID_RE.fullmatch(str(changes["order_id"]))
                                                              or _plausible_id(str(changes["order_id"]))):
        raise ValueError("order_id does not look like a store order ID.")
    with _db().transaction() as conn:
        match = conn.execute("SELECT * FROM orders WHERE recorded_at = ? AND store = ?", (recorded_at, store)).fetchall()
        if len(match) != 1:
            raise KeyError(f"Found {len(match)} rows for {store} at {recorded_at}.")
        sets = ", ".join(f"{k} = ?" for k in changes)
        conn.execute(f"UPDATE orders SET {sets} WHERE id = ?",
                     ["" if v is None else str(v) for v in changes.values()] + [match[0]["id"]])
        conn.execute("INSERT INTO order_events (order_row, at, event, detail) VALUES (?, ?, ?, ?)",
                     (match[0]["id"], datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "updated",
                      ", ".join(f"{k}={str(v)[:80]}" for k, v in changes.items())))
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (match[0]["id"],)).fetchone()
    return _row(row)


def _excel_safe(value: str) -> str:
    # Stop spreadsheet apps from treating scraped text such as "=HYPERLINK(...)" as a formula.
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def export_csv_text() -> str:
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=ORDER_FIELDS)
    writer.writeheader()
    for row in read_orders():
        writer.writerow({key: _excel_safe(value) for key, value in row.items()})
    return output.getvalue()
