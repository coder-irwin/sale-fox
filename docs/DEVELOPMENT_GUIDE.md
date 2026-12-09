# Development guide

Updated 9 Dec 2026.

## Layout
```
ecommerce-gateway/
  sale-fox-backend-main/     Flask API, search, offers, tracking, alerts, health  (Python 3.14, .venv)
    automation/              checkout engines, payment systems, approval guard, bulk, payment watcher
    scrapers/                store search scrapers (brand_scrapers/, official_stores.py)
    test_*.py                unit / API / UI tests
  sale-fox-frontend-main/    React + Vite UI (built into dist/, served by Flask)
tools/                       run script, rehearsal / recording / publishing helpers
docs/                        HLD, LLD, API, database, store integrations, design, status
```

## Run
```bash
tools/run_app.sh            # builds the UI, starts Flask on 127.0.0.1:5077 (logs/backend.log)
```
Defaults from the script: background (headless) store browsers, visible windows at `AUTOMATION_WINDOW_POSITION`,
OTP / login waits 900 s, dummy cards from `dummy_cards.json`. Token: `~/.sale-fox/api_token`.
Before restarting, check that no checkout or bulk job is running (`/api/automation/<store>/status`, `bulk_jobs`).

Key settings (env): `AUTOMATION_REQUIRE_FINAL_APPROVAL` (1), `AUTOMATION_APPROVAL_TIMEOUT_S` (900),
`AUTOMATION_DEFAULT_PINCODE` (110058), `AUTOMATION_ACCOUNTS_FILE`, `AUTOMATION_CARDS_FILE`, `PRICE_WATCH_INTERVAL_MIN`
(30), `STORE_HEALTH_INTERVAL_HOURS` (6), `ORDER_TRACKING_INTERVAL_HOURS` (3), `SALEFOX_DB`, `SALEFOX_API_TOKEN`,
`SALEFOX_ALLOWED_HOSTS/ORIGINS`, `SMTP_*`.

## Test
```bash
cd ecommerce-gateway/sale-fox-backend-main
.venv/bin/python -m unittest discover -p "test_*.py"                 # 259 tests, no store contacted
FRONTEND_DIR=../sale-fox-frontend-main SALEFOX_E2E=1 .venv/bin/python -m unittest test_frontend_e2e   # real UI in headless Chrome, mocked stores
```

## Phase 0: Account Setup page (in the dashboard)
Sidebar → **Account Setup** (opens by itself once on a new install with no accounts). Five steps:
1. **Store accounts:** per store a short guide (sign-in method, GST, cards, COD, tips), up to 5 profiles (name, login
   ID, GSTIN + business name checked while typing, Amazon Business), **Sign in** (the profile's window opens on the
   second screen at the store's page; the person types password / OTP; the badge turns green by itself) and **Check**.
2. **Cards:** name + last 4 + tick on which store profiles it is saved; "Open … saved cards" for Amazon / Flipkart.
3. **Payment defaults:** net-banking bank, UPI ID. 4. **Email alerts:** SMTP + Send test email. 5. **Review.**
Backend `account_setup.py`, `/api/setup/*`. Signed-in detection (each store's orders page) checked live on 9 Dec:
12 signed-in profiles on 5 stores read signed in; an empty browser reads signed out on all 5 (Reliance by its header
"Login" vs "User").

## Client setup from a file (plug and play, 9 Dec 2026)
1. `cp tools/client_setup.example.json tools/client_setup.json` (never committed / published) and fill in: login IDs,
   GSTIN + business name per profile, `amazon_business`, cards as **label + last 4 + which store profiles have the card
   saved**, default net-banking bank, UPI ID (optional), email (SMTP app password).
2. `.venv/bin/python tools/apply_setup.py --check` → errors / warnings + a store × method readiness grid; full card
   numbers, CVV, PIN, OTP and passwords are refused in this file.
3. `.venv/bin/python tools/apply_setup.py` → backs up and writes `accounts.json`, `cards.local.json` (0600; test cards
   kept), `tools/mail.env` (0600). Restart the app. Settings → **Client setup** shows what was loaded and has
   **Send test email**.
4. Optional, owner only: full card details (number, expiry, CVV) added by hand to `cards.local.json` let the app type
   a card that is not saved on a store ("both, saved first").

## Client test session
`.venv/bin/python tools/test_session.py --plan` lists the steps built from the loaded setup (per store: UPI QR, each
saved card, net banking with the default bank, a GST order where a profile has a GSTIN; Amazon GST only with Amazon
Business). Without `--plan` it runs them one by one, asking before each; a person approves each order on the
dashboard and pays (QR / bank / OTP). Report: `analysis/test_session_<time>.md` + `.json`.

## Live checks without ordering
- `python3 tools/checkout_to_pause.py <store> <account> <url> <method> "<name>"` — one run to the approval pause, then
  Stop (`EXTRA='{"rehearsal": true, "bank_name": "HDFC Bank", "card_form_check": true}'`).
- `python3 tools/bulk_rehearsal.py <store> <url> "<name>" <units> <per order> <profiles> [method] [gstin] [name]` —
  every order to its final step on its profile, nothing ordered, evidence screenshots.
- `tools/empty_test_carts.py [--remove]` — list / remove known test items from the profiles' carts.

## Recording the dashboard
`tools/record_ui.py` (Chrome screenshots → MP4, no screen-recording permission) with `rec_01_user_journey.py`,
`rec_single.py`, `rec_gateways.py`, `rec_bulk.py`, `rec_after.py`. Real orders are approved only when the store total
is within the amount the owner approved.

## Docs
`python3 tools/gen_api_doc.py` regenerates the endpoint table in `docs/API_DOCUMENTATION.md` from the code.

## Publishing
`python3 tools/publish_github.py [--dry-run]` copies the project to `.publish/sale-fox`, masks real IDs / phones /
addresses / GSTINs, refuses to push if any remain or tests fail, and pushes to the GitHub repo. Never commit
`accounts.json`, `creds.txt`, databases, logs, screenshots or recordings (see `.gitignore`).

## Adding a store
1. Search: a scraper in `scrapers/` + entry in `scraper_registry.py` and `services/scrapersConfig.js`.
2. Ordering: an `AutomationEngine` in `ENGINES`, a payment system in `payment_systems/` and its methods in
   `PAYMENT_METHODS_BY_PLATFORM`, purchase selectors, the store's final-button wording in `review_guard.FINAL_RE`.
3. Tracking / cancel: `MY_ORDERS` + `read_cards` branch in `order_tracking.py`; a function in
   `order_cancel.CANCELLERS`.
4. Warnings for the order window: `STORE_NOTES` in `SamsungBulkBotModal.jsx`.
