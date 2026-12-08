# Sale-Fox Unified Backend

This directory is the standalone backend repository root. It contains the Flask API, scraper
registry and engines, checkout automation, and store-specific payment integrations.

## Layout

- `app.py`: Flask API, schedulers (price watch, store health, order tracking), serves the built UI.
- `security.py`: token / session cookie, Host / Origin checks, CORS allowlist, rate limits.
- `scraper_registry.py` + `scrapers/`: search on 10 stores — `brand_scrapers/` (Amazon, Croma, Flipkart, JioMart,
  Reliance Digital, Samsung) and `official_stores.py` (Apple, OPPO, vivo, Mi).
- `compare_everywhere.py`, `price_breakdown.py`, `product_details.py`, `product_identity.py`, `product_query.py`:
  compare, offers, GST availability, product identity, query understanding.
- `automation/`: checkout engines (`unified_automation.py`), payment systems, approval guard (`review_guard.py`),
  payment watcher (`upi_watch.py`), bulk (`bulk_runner.py`, `bulk_quantity.py`), accounts, order log.
- `order_tracking.py`, `order_cancel.py`, `price_watch.py`, `store_health.py`, `otp_mailbox.py`, `db.py` (SQLite).
- `data/`: product catalogs and runtime data (databases and order data are git-ignored).
- `legacy/`: previous standalone servers (not launched by the unified API).

Design and API documentation: `../../docs/` (HLD, LLD, API_DOCUMENTATION, STORE_INTEGRATIONS, DATABASE_DESIGN).

## Requirements and startup

Requirements: Python 3.12+, Google Chrome (checkout drives Chrome with Selenium; `playwright` is listed in
`requirements.txt` for legacy scrapers only).

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
../../tools/run_app.sh        # builds the UI and starts the API on http://127.0.0.1:5077
```

Started directly (`.venv/bin/python app.py`) the API listens on `HOST` / `PORT` (127.0.0.1:5000 by default);
`FRONTEND_DIR` / `FRONTEND_DIST_DIR` point it at the built UI.

## API overview

50 endpoints: search (`/api/brands/*`), compare and offers (`/api/compare-everywhere`, `/api/offers/*`), ordering per
store (`/api/automation/<store>/start`, `/status`, `/approve-final`, `/stop`, `/bulk/*`, …), orders (`/api/orders*`),
price alerts, store health. Full table generated from the code: `../../docs/API_DOCUMENTATION.md`.

Ordering stores with accounts: Amazon, Flipkart, JioMart, Croma, Reliance Digital (engines also exist for Samsung,
Apple, vivo). Every order stops for approval before the final click; UPI PIN, card OTP and bank login stay with the
person. Do not approve a final step unless you intend to place the order.

## Local configuration and data

Automation settings are optional. Put them in a local `.env` file in this backend directory, or
export them before starting the API. The automation module loads this `.env` file at startup.

- `AUTOMATION_PROFILE_ROOT`: browser profiles directory. Defaults to
  `~/.sale-fox/chrome-profiles`.
- `AUTOMATION_CARDS_FILE`: path to a private JSON file containing a list of cards. Each card
  should have `number`, `expiry`, and `cvv`; optional `label` and `brand` fields are supported.
- `AUTOMATION_CUSTOMER_NAME`, `AUTOMATION_CUSTOMER_FIRST_NAME`,
  `AUTOMATION_CUSTOMER_LAST_NAME`, `AUTOMATION_CUSTOMER_PHONE`,
  `AUTOMATION_CUSTOMER_EMAIL`, `AUTOMATION_CUSTOMER_ADDRESS`, `AUTOMATION_CUSTOMER_HOUSE`,
  `AUTOMATION_CUSTOMER_STREET`, `AUTOMATION_CUSTOMER_CITY`, `AUTOMATION_CUSTOMER_STATE`,
  `AUTOMATION_CUSTOMER_PINCODE`, `AUTOMATION_CUSTOMER_LANDMARK`, and `AUTOMATION_GST_NUMBER`:
  optional checkout details. A signed-in browser profile may already have the required details.
- `AUTOMATION_ACCOUNTS_FILE`: per-store login IDs and default GSTINs (`accounts.json`, never committed).
- `AUTOMATION_REQUIRE_FINAL_APPROVAL` (1), `AUTOMATION_APPROVAL_TIMEOUT_S` (900), `AUTOMATION_DEFAULT_PINCODE` (110058),
  `AUTOMATION_BROWSER_MODE` (`background` = headless), `AUTOMATION_WINDOW_POSITION` (visible windows).
- `SALEFOX_DB`: SQLite file (orders, bulk jobs, prices, alerts, audit); default `data/salefox.sqlite3`.
- `AUTOMATION_NOTIFICATION_EMAIL`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, and `SMTP_PASS`:
  optional email notification settings.

Never commit `.env`, card files, browser profiles, or personal customer details. Keep card files
outside the repository and restrict access to them.

Scrape results are written under `data/`. The backend `.gitignore` excludes `.env`, browser
profiles, Python caches, and legacy scraper output.

The old `legacy/amazon-node/Dockerfile` is only for the archived Node.js Amazon scraper; it does not
build this unified Flask backend.

## Tests

```bash
./.venv/bin/python -m unittest discover -p "test_*.py"     # 259 tests, no store contacted
FRONTEND_DIR=../sale-fox-frontend-main SALEFOX_E2E=1 ./.venv/bin/python -m unittest test_frontend_e2e   # dashboard E2E
```
