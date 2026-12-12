"""SQLite persistence for Sale-Fox (Phase 9).

One file database (default `data/salefox.sqlite3`, env SALEFOX_DB). WAL mode, foreign keys on, versioned
migrations in MIGRATIONS (applied in order, recorded in schema_version). `python db.py migrate` applies
migrations and imports the legacy CSV / JSON files once; `python db.py backup <file>` makes an online copy.

Legacy files are never deleted: after import they are left in place (read-only history). See
docs/DATABASE_DESIGN.md and docs/DATABASE_MIGRATION.md.
"""

from __future__ import annotations

import csv
import json
import os
import sqlite3
import sys
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

BACKEND_ROOT = Path(__file__).resolve().parent
_lock = threading.RLock()
_initialised: set[str] = set()


def db_path() -> Path:
    env = os.environ.get("SALEFOX_DB")
    if env:
        return Path(env).expanduser()
    legacy = os.environ.get("AUTOMATION_ORDERS_LOG")  # tests point this at a temp CSV: keep them isolated
    if legacy:
        return Path(legacy).expanduser().with_suffix(".sqlite3")
    return BACKEND_ROOT / "data" / "salefox.sqlite3"


MIGRATIONS = [
    # 1: core schema
    """
    CREATE TABLE platforms (
        slug TEXT PRIMARY KEY, name TEXT NOT NULL, ordering INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE customer_accounts (
        id INTEGER PRIMARY KEY, platform TEXT NOT NULL REFERENCES platforms(slug), profile_no INTEGER NOT NULL,
        login_ref TEXT, label TEXT, UNIQUE (platform, profile_no)
    );
    CREATE TABLE gst_profiles (
        gstin TEXT PRIMARY KEY, legal_name TEXT NOT NULL
    );
    CREATE TABLE products (
        id INTEGER PRIMARY KEY, platform TEXT NOT NULL, url TEXT NOT NULL, title TEXT NOT NULL,
        brand TEXT, first_seen TEXT NOT NULL, UNIQUE (platform, url)
    );
    CREATE TABLE price_observations (
        id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
        price REAL NOT NULL CHECK (price > 0), mrp REAL, in_stock INTEGER, source_type TEXT, source_url TEXT,
        observed_at TEXT NOT NULL
    );
    CREATE INDEX ix_obs_product_time ON price_observations(product_id, observed_at);
    CREATE TABLE bank_offers (
        id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
        bank TEXT, kind TEXT, saving REAL, price_after REAL, eligibility TEXT, text TEXT, observed_at TEXT NOT NULL
    );
    CREATE TABLE orders (
        id INTEGER PRIMARY KEY,
        recorded_at TEXT NOT NULL, store TEXT NOT NULL, account TEXT, login_email TEXT, gst_number TEXT,
        delivery_address TEXT, product_name TEXT, product_url TEXT, quantity TEXT, payment_method TEXT,
        order_id TEXT, status TEXT, status_title TEXT, details TEXT, card_last4 TEXT, batch TEXT,
        unit_price REAL, total_amount REAL, idempotency_key TEXT UNIQUE,
        UNIQUE (recorded_at, store)
    );
    CREATE INDEX ix_orders_store ON orders(store);
    CREATE INDEX ix_orders_status ON orders(status);
    CREATE INDEX ix_orders_order_id ON orders(order_id);
    CREATE INDEX ix_orders_batch ON orders(batch);
    CREATE TABLE order_events (
        id INTEGER PRIMARY KEY, order_row INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
        at TEXT NOT NULL, event TEXT NOT NULL, detail TEXT
    );
    CREATE INDEX ix_events_order ON order_events(order_row, at);
    CREATE TABLE bulk_jobs (
        id TEXT PRIMARY KEY, store TEXT NOT NULL, product_name TEXT, product_url TEXT, request_json TEXT NOT NULL,
        total_units INTEGER NOT NULL CHECK (total_units > 0), units_per_order INTEGER NOT NULL CHECK (units_per_order > 0),
        accounts_json TEXT NOT NULL, payment_method TEXT, pause_seconds REAL NOT NULL DEFAULT 5,
        status TEXT NOT NULL, message TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, finished_at TEXT
    );
    CREATE INDEX ix_bulk_jobs_store ON bulk_jobs(store, created_at);
    CREATE TABLE bulk_items (
        id INTEGER PRIMARY KEY, job_id TEXT NOT NULL REFERENCES bulk_jobs(id) ON DELETE CASCADE,
        idx INTEGER NOT NULL, account INTEGER NOT NULL, quantity INTEGER NOT NULL CHECK (quantity > 0),
        status TEXT NOT NULL, idempotency_key TEXT NOT NULL UNIQUE, attempts INTEGER NOT NULL DEFAULT 0,
        order_recorded_at TEXT, order_id TEXT, detail TEXT, updated_at TEXT NOT NULL,
        UNIQUE (job_id, idx)
    );
    CREATE INDEX ix_bulk_items_job ON bulk_items(job_id, idx);
    CREATE TABLE price_watches (
        id TEXT PRIMARY KEY, platform TEXT NOT NULL, url TEXT NOT NULL, title TEXT NOT NULL,
        target_price REAL, drop_percent REAL, baseline_price REAL, last_price REAL, last_checked TEXT,
        last_alert_price REAL, created_at TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, UNIQUE (platform, url)
    );
    CREATE TABLE notifications (
        id TEXT PRIMARY KEY, kind TEXT NOT NULL, watch_id TEXT REFERENCES price_watches(id) ON DELETE SET NULL,
        title TEXT, message TEXT, old_price REAL, new_price REAL, channel TEXT, delivery TEXT,
        created_at TEXT NOT NULL, read INTEGER NOT NULL DEFAULT 0, dedupe_key TEXT UNIQUE
    );
    CREATE TABLE audit_log (
        id INTEGER PRIMARY KEY, at TEXT NOT NULL, actor TEXT, action TEXT NOT NULL, target TEXT, detail TEXT
    );
    CREATE INDEX ix_audit_time ON audit_log(at);
    """,
    # 2: price watch details (thresholds, identity key, state) + alert payloads
    """
    ALTER TABLE price_watches ADD COLUMN watch_key TEXT;
    ALTER TABLE price_watches ADD COLUMN query TEXT;
    ALTER TABLE price_watches ADD COLUMN first_price REAL;
    ALTER TABLE price_watches ADD COLUMN lowest_price REAL;
    ALTER TABLE price_watches ADD COLUMN in_stock INTEGER;
    ALTER TABLE price_watches ADD COLUMN last_error TEXT;
    ALTER TABLE price_watches ADD COLUMN min_drop_amount REAL;
    ALTER TABLE price_watches ADD COLUMN product_id INTEGER REFERENCES products(id);
    CREATE UNIQUE INDEX ux_watch_key ON price_watches(watch_key);
    ALTER TABLE notifications ADD COLUMN payload_json TEXT;
    CREATE INDEX ix_notifications_time ON notifications(created_at)
    """,
    # 4 (11 Dec 2026): users (admin / client) and who placed each order. Existing orders belong to the admin ('').
    """
    CREATE TABLE users (
        username TEXT PRIMARY KEY, role TEXT NOT NULL CHECK (role IN ('admin', 'client')), pw_hash TEXT NOT NULL,
        created_at TEXT NOT NULL, disabled INTEGER NOT NULL DEFAULT 0
    );
    ALTER TABLE orders ADD COLUMN owner TEXT NOT NULL DEFAULT ''
    """,
]


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 15000")
    return conn


def migrate(conn: sqlite3.Connection) -> int:
    conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL, applied_at TEXT NOT NULL)")
    current = conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_version").fetchone()[0]
    for number, script in enumerate(MIGRATIONS, start=1):
        if number <= current:
            continue
        conn.execute("BEGIN")
        try:
            for statement in [s.strip() for s in script.split(";") if s.strip()]:
                conn.execute(statement)
            conn.execute("INSERT INTO schema_version VALUES (?, ?)", (number, now()))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return conn.execute("SELECT MAX(version) FROM schema_version").fetchone()[0]


@contextmanager
def connection(path: "Path | None" = None) -> Iterator[sqlite3.Connection]:
    path = Path(path) if path else db_path()
    with _lock:
        if not path.exists():  # file removed (tests, manual reset): migrate again
            _initialised.discard(str(path))
        conn = _connect(path)
        try:
            if str(path) not in _initialised:
                migrate(conn)
                if path == db_path() and not os.environ.get("SALEFOX_DB"):
                    # legacy CSV / JSON are imported only into the app's own database (or a test's CSV-derived one),
                    # never into a custom SALEFOX_DB such as the E2E test database
                    import_legacy(conn)
                _initialised.add(str(path))
            yield conn
        finally:
            conn.close()


@contextmanager
def transaction(path: "Path | None" = None) -> Iterator[sqlite3.Connection]:
    with connection(path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise


def audit(action: str, target: str = "", detail: str = "", actor: str = "dashboard") -> None:
    try:
        with connection() as conn:
            conn.execute("INSERT INTO audit_log (at, actor, action, target, detail) VALUES (?, ?, ?, ?, ?)",
                         (now(), actor, action, target[:200], detail[:1000]))
    except Exception:  # audit must never break the action itself
        pass


# ---------------------------------------------------------------------------
# One-time import of legacy files (idempotent: rows already present are skipped)
# ---------------------------------------------------------------------------

def _legacy_orders_csv() -> Path:
    return Path(os.environ.get("AUTOMATION_ORDERS_LOG", str(BACKEND_ROOT / "data" / "orders" / "orders.csv"))).expanduser()


def import_legacy(conn: sqlite3.Connection) -> dict:
    counts = {"orders": 0, "watches": 0, "notifications": 0}
    done = conn.execute("SELECT 1 FROM audit_log WHERE action = 'legacy_import' LIMIT 1").fetchone()
    if done:
        return counts
    csv_path = _legacy_orders_csv()
    if csv_path.exists():
        with csv_path.open(encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                cur = conn.execute(
                    "INSERT OR IGNORE INTO orders (recorded_at, store, account, login_email, gst_number, delivery_address,"
                    " product_name, product_url, quantity, payment_method, order_id, status, status_title, details,"
                    " card_last4, batch) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    tuple((row.get(k) or "") for k in ("recorded_at", "store", "account", "login_email", "gst_number",
                                                       "delivery_address", "product_name", "product_url", "quantity",
                                                       "payment_method", "order_id", "status", "status_title", "details",
                                                       "card_last4", "batch")))
                counts["orders"] += cur.rowcount
    watch_dir = BACKEND_ROOT / "data" / "price_watch"
    if not os.environ.get("AUTOMATION_ORDERS_LOG"):  # tests: no real watches imported
        for name, key in (("watchlist.json", "watches"), ("alerts.json", "notifications")):
            f = watch_dir / name
            if not f.exists():
                continue
            try:
                rows = json.loads(f.read_text(encoding="utf-8")) or []
            except ValueError:
                rows = []
            for r in rows:
                if key == "watches" and r.get("id") and r.get("url"):
                    conn.execute("INSERT OR IGNORE INTO price_watches (id, platform, url, title, target_price, drop_percent,"
                                 " baseline_price, last_price, last_checked, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                                 (r["id"], r.get("store", ""), r["url"], r.get("title", ""), r.get("target_price"),
                                  r.get("drop_percent"), r.get("baseline_price") or r.get("price"), r.get("last_price"),
                                  r.get("last_checked"), r.get("created_at") or now()))
                    counts["watches"] += 1
                if key == "notifications" and r.get("id"):
                    conn.execute("INSERT OR IGNORE INTO notifications (id, kind, watch_id, title, message, old_price, new_price,"
                                 " channel, delivery, created_at, read) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                                 (r["id"], "price_drop", None, r.get("title"), r.get("message"), r.get("old_price"),
                                  r.get("new_price"), "dashboard", r.get("email") or "", r.get("time") or now(),
                                  1 if r.get("read") else 0))
                    counts["notifications"] += 1
    conn.execute("INSERT INTO audit_log (at, actor, action, target, detail) VALUES (?, 'system', 'legacy_import', ?, ?)",
                 (now(), str(csv_path), json.dumps(counts)))
    return counts


def backup(dest: str) -> str:
    with connection() as conn:
        target = sqlite3.connect(dest)
        conn.backup(target)
        target.close()
    return dest


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "migrate"
    if cmd == "migrate":
        with connection() as c:
            v = c.execute("SELECT MAX(version) FROM schema_version").fetchone()[0]
            n = c.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        print(f"{db_path()}: schema v{v}, {n} orders")
    elif cmd == "backup":
        print("backup written:", backup(sys.argv[2]))
