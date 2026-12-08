# Database design

Updated 9 Dec 2026, generated from `ecommerce-gateway/sale-fox-backend-main/db.py` (SQLite, file `SALEFOX_DB`,
default `data/salefox.sqlite3`). Schema changes are numbered migrations applied at start-up (`schema_version`).

## platforms

```sql
CREATE TABLE platforms (
  slug TEXT PRIMARY KEY, name TEXT NOT NULL, ordering INTEGER NOT NULL DEFAULT 0
);
```

## customer_accounts

```sql
CREATE TABLE customer_accounts (
  id INTEGER PRIMARY KEY, platform TEXT NOT NULL REFERENCES platforms(slug), profile_no INTEGER NOT NULL, login_ref TEXT, label TEXT, UNIQUE (platform, profile_no)
);
```

## gst_profiles

```sql
CREATE TABLE gst_profiles (
  gstin TEXT PRIMARY KEY, legal_name TEXT NOT NULL
);
```

## products

```sql
CREATE TABLE products (
  id INTEGER PRIMARY KEY, platform TEXT NOT NULL, url TEXT NOT NULL, title TEXT NOT NULL, brand TEXT, first_seen TEXT NOT NULL, UNIQUE (platform, url)
);
```

## price_observations

```sql
CREATE TABLE price_observations (
  id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE, price REAL NOT NULL CHECK (price > 0), mrp REAL, in_stock INTEGER, source_type TEXT, source_url TEXT, observed_at TEXT NOT NULL
);
```

## bank_offers

```sql
CREATE TABLE bank_offers (
  id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE, bank TEXT, kind TEXT, saving REAL, price_after REAL, eligibility TEXT, text TEXT, observed_at TEXT NOT NULL
);
```

## orders

```sql
CREATE TABLE orders (
  id INTEGER PRIMARY KEY, recorded_at TEXT NOT NULL, store TEXT NOT NULL, account TEXT, login_email TEXT, gst_number TEXT, delivery_address TEXT, product_name TEXT, product_url TEXT, quantity TEXT, payment_method TEXT, order_id TEXT, status TEXT, status_title TEXT, details TEXT, card_last4 TEXT, batch TEXT, unit_price REAL, total_amount REAL, idempotency_key TEXT UNIQUE, UNIQUE (recorded_at, store)
);
```

## order_events

```sql
CREATE TABLE order_events (
  id INTEGER PRIMARY KEY, order_row INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE, at TEXT NOT NULL, event TEXT NOT NULL, detail TEXT
);
```

## bulk_jobs

```sql
CREATE TABLE bulk_jobs (
  id TEXT PRIMARY KEY, store TEXT NOT NULL, product_name TEXT, product_url TEXT, request_json TEXT NOT NULL, total_units INTEGER NOT NULL CHECK (total_units > 0), units_per_order INTEGER NOT NULL CHECK (units_per_order > 0), accounts_json TEXT NOT NULL, payment_method TEXT, pause_seconds REAL NOT NULL DEFAULT 5, status TEXT NOT NULL, message TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, finished_at TEXT
);
```

## bulk_items

```sql
CREATE TABLE bulk_items (
  id INTEGER PRIMARY KEY, job_id TEXT NOT NULL REFERENCES bulk_jobs(id) ON DELETE CASCADE, idx INTEGER NOT NULL, account INTEGER NOT NULL, quantity INTEGER NOT NULL CHECK (quantity > 0), status TEXT NOT NULL, idempotency_key TEXT NOT NULL UNIQUE, attempts INTEGER NOT NULL DEFAULT 0, order_recorded_at TEXT, order_id TEXT, detail TEXT, updated_at TEXT NOT NULL, UNIQUE (job_id, idx)
);
```

## price_watches

```sql
CREATE TABLE price_watches (
  id TEXT PRIMARY KEY, platform TEXT NOT NULL, url TEXT NOT NULL, title TEXT NOT NULL, target_price REAL, drop_percent REAL, baseline_price REAL, last_price REAL, last_checked TEXT, last_alert_price REAL, created_at TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, UNIQUE (platform, url)
);
```

Added by later migrations: `watch_key` TEXT, `query` TEXT, `first_price` REAL, `lowest_price` REAL, `in_stock` INTEGER, `last_error` TEXT, `min_drop_amount` REAL, `product_id` INTEGER.

## notifications

```sql
CREATE TABLE notifications (
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, watch_id TEXT REFERENCES price_watches(id) ON DELETE SET NULL, title TEXT, message TEXT, old_price REAL, new_price REAL, channel TEXT, delivery TEXT, created_at TEXT NOT NULL, read INTEGER NOT NULL DEFAULT 0, dedupe_key TEXT UNIQUE
);
```

Added by later migrations: `payload_json` TEXT.

## audit_log

```sql
CREATE TABLE audit_log (
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, actor TEXT, action TEXT NOT NULL, target TEXT, detail TEXT
);
```

## Relationships

- `orders` 1—n `order_events` (every status change); `bulk_jobs` 1—n `bulk_items` (one row per planned order;
  `order_recorded_at` links to `orders.recorded_at`); `products` 1—n `price_observations`, `bank_offers`;
  `price_watches` 1—n `notifications`.
- Idempotency: `orders.idempotency_key` and `bulk_items.idempotency_key` are unique, so a retried unit never
  creates a second row.
