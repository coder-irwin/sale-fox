# Database migration (updated 9 Dec 2026)

Storage moved from CSV / JSON files to one SQLite database on 7 Dec 2026 (`db.py`, `data/salefox.sqlite3`,
`SALEFOX_DB`). WAL mode, foreign keys on.

- **Migrations:** numbered SQL blocks in `db.py` `MIGRATIONS`, applied in order at start-up and recorded in
  `schema_version`. Migration 1 creates the 13 tables; migration 2 adds price-watch fields (`watch_key`, `query`,
  `first_price`, `lowest_price`, `in_stock`, `last_error`, …). Full schema: [DATABASE_DESIGN.md](DATABASE_DESIGN.md).
- **Legacy import:** the old order CSV and price-watch JSON were imported once (`audit_log` action `legacy_import`);
  imported orders have no event history.
- **Commands:** `.venv/bin/python db.py migrate` (apply pending), `.venv/bin/python db.py backup`
  (→ `data/backups/salefox-<time>.sqlite3`).
- **Upgrade procedure:** stop the app (no checkout / bulk running) → backup → update code → migrate → start.
- **Not in the database:** order tracking cache (`data/orders/tracking.json`), GST checks (`data/gst_checks.json`),
  store health (`data/store_health/`), accounts (`accounts.json`) — all git-ignored.
