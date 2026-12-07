# Database migration (CSV / JSON → SQLite): 7 Dec 2026

## Plan (executed)
1. **Back up the legacy files:**
   - `backups/original/orders_before_sqlite.csv`;
   - `backups/original/price_watch_before_sqlite/`;
   - `backups/original/order_log.before_sqlite.py`.
2. **Create the schema:** `db.py` migration v1 (`python db.py migrate`).
3. **Import once (idempotent):**
   - `data/orders/orders.csv` → `orders`;
   - `data/price_watch/watchlist.json` → `price_watches`;
   - `alerts.json` → `notifications`;
   - recorded as `audit_log.action = 'legacy_import'` with counts. A second run is a no-op.
4. **Switch the code:** `order_log.append_order / read_orders / update_order / export_csv_text` now read and write SQLite, with the same signatures and row format, so the API, the dashboard, tracking and cancel are unchanged.
5. **Legacy files are NOT deleted or modified:** they remain as history next to the database.

## Result
| Item | Count |
|---|---|
| Orders imported | **100** (all rows of `orders.csv`, = 101 lines − header) |
| Watches / notifications imported | 0 / 0 (none were configured) |
| Real-DB orders after the full test suite | 100 (tests use their own temp DB, see below) |

## Rules
- **New migrations** are appended to `db.MIGRATIONS` (never edit an applied one). Each runs in one transaction; failures roll back.
- **Tests:** a test that sets `AUTOMATION_ORDERS_LOG` gets its own database next to that file (`<file>.sqlite3`); `tests_support.reset_order_store()` removes it. The real database is never touched by tests (checked: still 100 rows after a full run).
- **Rollback:** stop the app; restore `automation/order_log.py` from `backups/original/order_log.before_sqlite.py`; the CSV in `data/orders/` is still the pre-migration history.
