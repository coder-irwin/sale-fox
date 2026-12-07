# Database design (Phase 9)

**Engine:** SQLite 3, one file `sale-fox-backend-main/data/salefox.sqlite3` (env `SALEFOX_DB`).
- WAL journal (readers never block the writer);
- `foreign_keys = ON`, `busy_timeout` 15 s;
- writes in `BEGIN IMMEDIATE` transactions (`db.transaction()`).
- Code: `sale-fox-backend-main/db.py`.

**Why SQLite:** single operator, single machine, zero-ops, transactional, file-level backup. The schema avoids SQLite-only features, so a later move to PostgreSQL is mechanical (types: TEXT / INTEGER / REAL).

```mermaid
erDiagram
    platforms ||--o{ customer_accounts : has
    products ||--o{ price_observations : "priced at"
    products ||--o{ bank_offers : "offers seen"
    orders ||--o{ order_events : history
    bulk_jobs ||--o{ bulk_items : units
    price_watches ||--o{ notifications : alerts
    gst_profiles {
        TEXT gstin PK
        TEXT legal_name
    }
    orders {
        INTEGER id PK
        TEXT recorded_at
        TEXT store
        TEXT account
        TEXT login_email
        TEXT gst_number
        TEXT delivery_address
        TEXT product_name
        TEXT product_url
        TEXT quantity
        TEXT payment_method
        TEXT order_id
        TEXT status
        TEXT status_title
        TEXT details
        TEXT card_last4
        TEXT batch
        REAL unit_price
        REAL total_amount
        TEXT idempotency_key UK
    }
    bulk_jobs {
        TEXT id PK
        TEXT store
        TEXT request_json
        INTEGER total_units
        INTEGER units_per_order
        TEXT status
    }
    bulk_items {
        INTEGER id PK
        TEXT job_id FK
        INTEGER idx
        INTEGER account
        INTEGER quantity
        TEXT status
        TEXT idempotency_key UK
        INTEGER attempts
        TEXT order_id
    }
    price_watches {
        TEXT id PK
        TEXT platform
        TEXT url
        REAL target_price
        REAL baseline_price
        REAL last_price
    }
    notifications {
        TEXT id PK
        TEXT watch_id FK
        REAL old_price
        REAL new_price
        TEXT dedupe_key UK
    }
    audit_log {
        INTEGER id PK
        TEXT at
        TEXT action
        TEXT target
    }
```

## Tables
| Table | Purpose | Keys / constraints / indexes |
|---|---|---|
| `schema_version` | applied migrations | version |
| `platforms`, `customer_accounts`, `gst_profiles` | reference data (accounts.json stays the source for logins today) | UNIQUE (platform, profile_no) |
| `products`, `price_observations`, `bank_offers` | price history / offers for watches and comparisons | UNIQUE (platform, url); `CHECK price > 0`; index (product_id, observed_at) |
| `orders` | every checkout run (the Orders page) | UNIQUE (recorded_at, store), UNIQUE idempotency_key; indexes store, status, order_id, batch |
| `order_events` | append-only history per order (recorded, updated: Order ID found, cancelled…) | FK orders ON DELETE CASCADE; index (order_row, at) |
| `bulk_jobs` | one bulk purchase (request, plan, status) | index (store, created_at); CHECKs on units |
| `bulk_items` | one unit / order of a job, with its state machine | FK bulk_jobs; UNIQUE (job_id, idx); UNIQUE idempotency_key |
| `price_watches`, `notifications` | price-drop monitoring + alert history | UNIQUE (platform, url); notifications.dedupe_key UNIQUE (no duplicate alerts) |
| `audit_log` | approvals, reviews, legacy import, cancellations | index at |

## Personal data
- `orders` holds account login IDs, GSTINs and delivery addresses. They stay on this machine; the file is git-ignored (`**/*.sqlite3*`).
- The Orders page masks them in summary views (Phase 8).
- Card data is never stored (only label + last 4 for real cards, in memory).

## Backup & recovery
- **Online backup:** `.venv/bin/python db.py backup backups/salefox_$(date +%F).sqlite3` (SQLite backup API, safe while the app runs).
- **Restore:** stop the app, copy the backup over `data/salefox.sqlite3`, delete `-wal` / `-shm`, start.
- **Recommended:** a daily backup, and a copy before every upgrade.
