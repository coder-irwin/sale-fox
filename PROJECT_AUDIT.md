# PROJECT AUDIT: Sale-Fox E-Commerce Price Scraper & Bulk Purchasing Gateway

> **Historical document** (6 Dec 2026). It records the state at that time and is kept for history. Current state: [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md), design: [HLD](docs/HLD.md) / [LLD](docs/LLD.md), open items: [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) and [docs/DEVELOPMENT_ROADMAP.md](docs/DEVELOPMENT_ROADMAP.md).

**Audited:** 6 Dec 2026, 22:55–23:20 IST, by running the app and its tests on this Mac. The PRD source is `Product Requirements Document (PRD).docx`.

**Rule used:** a feature is marked as working only if it was executed and its result checked against the store's own page today. Anything known only from reading the code is labelled *code only*.

---

## 1. Architecture & technology stack

| Layer | Technology | Where |
|---|---|---|
| Backend API | Python 3.14, Flask + flask-cors, `threaded=True`, port 5077 (bound to 127.0.0.1) | `ecommerce-gateway/sale-fox-backend-main/app.py` |
| Scrapers | `requests` + BeautifulSoup + store JSON APIs; Selenium for blocked / JS-only pages | `scrapers/brand_scrapers/<store>/`, `scrapers/xiaomi/`, `scraper_registry.py` |
| Checkout automation | Selenium 4 driving real Chrome profiles (`~/.sale-fox/chrome-profiles/<store>/account_N`), one engine per store, headless "background" mode | `automation/unified_automation.py` (3,085 lines), `automation/payment_systems/*.py` |
| Safety layer | `review_guard` intercepts the final click (Place Order / Pay) until a human approves, or until an optional per-order price cap applies | `automation/review_guard.py` |
| Live offers / GST | Product-page readers for 5 stores + Flipkart GST check via checkout | `product_details.py`, `price_breakdown.py` |
| Orders | CSV order log + JSON tracking/cancel state; My-Orders readers | `automation/order_log.py`, `order_tracking.py`, `order_cancel.py` |
| Alerts / health | Price-watch scheduler (30 min), store-health scheduler (6 h), order tracking (3 h) | `price_watch.py`, `store_health.py` |
| OTP | Rediffmail inbox reader for Flipkart IDs 2–5 | `otp_mailbox.py` |
| Frontend | React 19 + Vite, served as a static build (`dist/`) by Flask | `ecommerce-gateway/sale-fox-frontend-main/src/` |
| Storage | **No database.** CSV/JSON files under `data/` | `data/orders/orders.csv`, `data/price_watch/`, `data/*/<store>_products.json` |
| Config | `accounts.json` (login IDs, GST registry), env vars set in `tools/run_app.sh` | |

**Runtime flow:**
1. Browser UI calls `/api/brands/<store>/scrape`.
2. The registry runs the store's scraper in a thread, filters for relevance and tags each result `_match` (exact / related).
3. The UI shows the results; "Check live" calls `/api/offers/compare` (one live product-page read per store).
4. "Order with bot (COD)" calls `/api/automation/<store>/start`.
5. The Selenium engine runs Buy Now → login/OTP → address → GST → payment, then pauses at the final click.
6. `/approve-final` places the order; the Order ID is read from My Orders and written to the order log.
7. Tracking refreshes from My Orders.

## 2. Repository structure

```
e-comm automation/
├── ecommerce-gateway/                 git repo (origin github.com/original-developer/ecommerce-gateway), 263 uncommitted changes; .gitignore only inside backend/ and frontend/
│   ├── sale-fox-backend-main/         Flask API, scrapers, automation, tests (18 test files)
│   │   ├── automation/                unified_automation.py, review_guard.py, chrome_session.py, order_log.py, accounts.py, payment_systems/
│   │   ├── scrapers/brand_scrapers/   amazon apple croma flipkart jiomart oppo reliance samsung vivo   (+ scrapers/xiaomi)
│   │   ├── legacy/                    an older copy of every scraper (~9k lines, unused)
│   │   └── data/                      CSV/JSON storage
│   └── sale-fox-frontend-main/        React app; tests/ holds ~30 manual "scratch_" Selenium scripts, no automated frontend tests
├── tools/                             run_app.sh, full_pipeline_run.py, account_audit.py, open_mailbox.py, run_order_plan.py, ~25 one-off _step_*.py
├── docs/                              HLD, LLD, PLATFORM_FLOWS, DEMO_SCRIPT, VERIFIED_STATUS, PIPELINE_ANALYSIS
├── CHANGES.md                         change log (38 steps)
└── backups/, logs/, screenshots/, proof/
```

Size: about 34k lines of Python (about 9k of it in `legacy/`), plus the React app.

## 3. Verified working (executed today; result checked on the store)

| Area | Evidence |
|---|---|
| Search on **Amazon, Flipkart, JioMart, Croma** | "vivo t4 lite": Amazon 3 results (₹16,849), Flipkart 9 (₹14,999), JioMart 1 (₹19,499), Croma 5 (₹10,999) |
| Search on **Reliance Digital** | Works through the Reliance browser profile (plain HTTP gets 403). "iphone 16" ₹69,900; "oppo reno 14" ₹44,999; earbuds 23 results. It does **not** list Vivo T4 Lite / V50 / Redmi Note 14 (store catalogue, not a bug). |
| Search on **Samsung** store | Real catalogue prices since today's fix: S25 256 GB ₹91,499 = samsung.com page |
| Relevance filtering | Exact vs related labels; refurbished ≠ new; S25 ≠ S25 FE; storage-size matching |
| **Live bank offers + price after each offer** | All 5 ordering stores. E.g. S25 256 GB: Amazon ₹61,699 → ₹58,515; Flipkart ₹66,499 → ₹61,749; Croma ₹80,999 → ₹66,999; JioMart/Reliance ₹84,999 → ₹70,999 |
| **GST verification** | Amazon from its product page; Flipkart from a checkout run that stops before payment (F07 ✅; boAt 141 Elite ❌) |
| **COD checkout** (Flipkart, Amazon) | 6 real orders placed with approval, all later cancelled; final step reached on every pipeline run today |
| JioMart / Reliance checkout | Reaches the payment page and correctly reports "COD not available" |
| **Approval pause + price-jump block** | Every real order paused at the final click; the price check is unit-tested on a live case (₹899 → ₹1,198) |
| **Card workflow** (card check mode) | Amazon and Flipkart card-entry forms reached and left empty; nothing typed |
| **Order tracking** | Status read from Flipkart / Amazon My Orders; seller cancellations update the row automatically |
| **Cancel from dashboard** | Flipkart and Amazon, verified on the store's page |
| **Multi-account login** | Flipkart IDs 1–5 (IDs 2–5 with OTP read automatically from the rediffmail inbox); Amazon / JioMart / Reliance with 80******45 |
| Autonomous run | `tools/full_pipeline_run.py`: search → compare → checkout to the final step → dashboard, 5 runs today |
| Backend tests | **140 run, 139 pass.** The failure is `test_xiaomi_adapter_uses_existing_catalog_without_network` (expects a Xiaomi catalogue that does not exist). |

## 4. Partially working

| Area | What works | What is missing |
|---|---|---|
| **Apple** scraper | Live variants read from apple.com configurators | Merged with a **hard-coded catalogue** (`AUTHENTIC_IPHONE_CATALOG`): 5 of the 6 "iPhone 16" results today came from it, showing ₹79,900 while apple.com shows ₹89,900. Live titles lose storage ("iPhone 16 (White, )"). |
| **Bulk purchasing** (PRD 3.3) | `/bulk/start`, `/bulk/status`, `/bulk/stop`, UI panel, `test_bulk.py`, `run_order_plan.py`; sequential orders, max 10 per order, per-account | Never run live in this audit (would place real orders). No pause / resume, no automatic retry, no persisted duplicate-order guard across restarts. |
| **Payment methods** (PRD: UPI, COD, Net Banking, Debit, Credit) | COD verified live; card path verified up to the card form | **UPI** code only (QR stage never run live). **Net Banking** is not offered for Amazon / Flipkart / JioMart / Reliance (only Croma's list has it, and Croma checkout is off). Real card payment is blocked by design (no raw card entry on real stores). |
| **Price-drop alerts** (PRD 3.4) | Scheduler, watch CRUD, alert list (`test_price_watch.py`) | **No watches configured**; never run end to end today. Notification goes to the dashboard only; email needs SMTP settings (`tools/mail.env`). |
| **Order dashboard** (PRD 5) | CSV-style table, tracking, cancel, "placed only" filter, CSV export; columns: date, store, account, login email, GST, address, product, URL, qty, payment, order ID, status, details | No unit price / total columns; no pagination or sorting; personal data not masked; no access control |
| Store health page | Runs every 6 h | Reported Reliance as "failing" for "vivo t4 lite" with "page layout may have changed", when Reliance simply does not list that phone (misleading message) |
| Croma | Search + offers | Checkout disabled: Croma refuses automated logins |
| Amazon GST invoice | Detected on the product page | Needs an Amazon Business account (client action) |

## 5. Broken

| ID | Problem | Evidence |
|---|---|---|
| B1 | **Vivo store returns 0 results**, even for "vivo t4 lite" (the PRD's own example) and "vivo v50" | Live search today. The scraper is built on a hard-coded `AUTHENTIC_VIVO_CATALOG`, not on vivo.com. |
| B2 | **Oppo store returns 0** for "oppo reno 14", and 10 unrelated "products" (none priced or exact) for "iphone 16" | Live search today. Built on a hard-coded `AUTHENTIC_OPPO_CATALOG` with gsmarena images. |
| B3 | **Xiaomi (MI) store returns 0** for "redmi note 14" | Live search today; the only failing unit test is also Xiaomi |
| B4 | Apple mixes stale hard-coded prices into results | See section 4 |
| B5 | Flipkart "Minutes" (quick-delivery) items need a map pin ("Set Location") | The run now stops with a clear reason, but cannot order those items |

## 6. Missing (vs. the PRD and the master prompt)

- **Database:** none. Orders, watches and history live in CSV/JSON; no migrations, indexes or transactions.
- **Authentication / authorisation:** none on any API, including `/start`, `/approve-final`, `/click-place-order`, `/import-cards`, `/orders/cancel`.
- **Net Banking** payment on the main stores.
- **Bulk:** pause/resume, retry with backoff, durable idempotency keys, sets of N.
- **Repo-root `.gitignore`** for secrets.
- **Deployment (PRD 3.5):** no Docker, no env template, no deployment guide. `npm run tunnel` (cloudflared) exists and would expose the unauthenticated API publicly.
- **Automated frontend tests:** `tests/` holds only manual scratch scripts.
- **Evidence package:** no `evidence/` folder; there are many working screenshots in `screenshots/`, but no recordings.
- **Docs requested by the master prompt:** API_DOCUMENTATION, DATABASE_DESIGN, DEVELOPMENT_ROADMAP, TEST_PLAN, TEST_RESULTS, BUG_REPORT, DEPLOYMENT_GUIDE, FINAL_DELIVERY_REPORT.

## 7. Bugs & technical debt

- `legacy/` duplicates every scraper (~9k lines), which is a confusion risk.
- About 25 one-off `tools/_step_*.py` and ~30 `tests/scratch_*.py` scripts.
- `unified_automation.py` is 3,085 lines in one file (all stores, routes, validation, bulk).
- Mixed line endings (CRLF and LF).
- 3 React lint warnings (setState in effect, missing hook dependencies) in `SamsungBulkBotModal.jsx`.
- Fixed sleeps throughout the Selenium flows; store layout changes break flows (6 such fixes today).
- Reliance search depends on the Reliance checkout browser profile staying logged in.

## 8. API & data audit

- **40 routes:**
  - 31 in `app.py`: health, brands / scrape / products / export, orders (list, tracking refresh, cancel, update, CSV), price-watch (CRUD, check), price-alerts, store-health, product-details, offers (breakdown, compare, gst-check, gst-checks), SPA fallback;
  - 14 per store under `/api/automation/<store>/`: config, status, screen, live-view, submit-otp, import-cards, launch-browser, start, bulk/start, bulk/status, bulk/stop, approve-final, click-place-order, stop.
- **Validation:** checkout requests are validated (`validate_checkout_request`: payment method per store, GSTIN checksum, quantity, price cap needs explicit confirmation, test cards refused). Most other routes check JSON shape only.
- **Data files:**
  - `orders.csv` holds personal data (emails, phone numbers, addresses, GSTINs) in plain text;
  - `accounts.json` holds login IDs;
  - `dummy_cards.json` / `demo_virtual_cards.csv` hold **test** card numbers with CVV (plus a "password" column in the CSV).

## 9. Security & performance

| Severity | Finding |
|---|---|
| **High** | `CORS(app)` allows **every origin**, and the API has **no authentication**. Any web page open in this Mac's browser could call `127.0.0.1:5077/api/automation/*/start` or `/approve-final`. Mitigated only by binding to 127.0.0.1; `npm run tunnel` would remove even that. |
| **High** | `creds.txt` (mailbox passwords) sits **untracked but not ignored** at the repo root, next to 263 uncommitted files. One `git add -A && git push` would publish it to GitHub. `accounts.json` and `data/orders/` are already ignored (backend `.gitignore`); the test-card files are not. |
| Medium | `/import-cards` accepts raw card numbers + CVV over HTTP and keeps them in process memory; the PRD wants cards "through csv". The master prompt forbids storing raw card numbers / CVV. |
| Medium | Personal data (addresses, phone numbers, emails) is shown unmasked on the Orders page and in the CSV export. |
| Low | Flask development server (`app.run`), not a production WSGI server. |
| Perf | A search on all 10 stores takes ~32 s (parallel threads). An offers compare takes ~7–25 s (browser tabs for 3 stores are serialised by a lock). Selenium runs are serial per store. |

## 10. Current execution status (23:20)

- **App:** running at http://127.0.0.1:5077 (`tools/run_app.sh`, background browser mode); `/health` healthy.
- **Schedulers:** price watch every 30 min, store health every 6 h, order tracking every 3 h.
- **Orders:** 6 real orders placed today, **all cancelled** and confirmed on the store pages. No active orders.
- **Pending decision:** Amazon Samsung F07 at ₹12,339 COD awaits the user's yes.
- **Tests:** 139 / 140 pass.

## 11. Recommended improvements (in priority order)

1. **Security first:**
   - restrict CORS to the app's own origin;
   - add an access token for all `/api/automation/*`, `/orders/*` and `/import-cards` routes;
   - add a repo-root `.gitignore` for `creds.txt` and the card files;
   - mask PII in the UI and exports.
2. **Data honesty:** remove the hard-coded catalogues from the Apple, Oppo and Vivo scrapers. Use live data only; mark a store "unavailable" when live data can't be read.
3. **Make MI / Oppo / Vivo live:** investigate their official store endpoints, or show them as "store not reachable" in the UI.
4. **Bulk system:** pause/resume, retries with backoff, durable idempotency (an order key per unit), "sets of N", and a live run with approval.
5. **Persistence:** SQLite (zero-ops) with migrations for orders, watches, price history and alerts; keep the CSV export.
6. **Payment methods:** run UPI live; Net Banking where the store offers it; cards via the store's saved cards (no raw entry).
7. **Deployment:** Dockerfile, gunicorn, `.env.example`, DEPLOYMENT_GUIDE.
8. **Tests and evidence:** automated frontend tests (Playwright or Selenium), the evidence folder with screenshots, and recordings.

---

## Walkthrough readiness audit (8 Dec 2026, 11:00–11:45 IST)

Method: static frontend↔backend route map, lint with `no-undef`, dependency checks, every sidebar page opened in a real
browser (console errors recorded), APIs compared with the SQLite rows, live store-health run, and a full walkthrough
driven through the dashboard UI (search → compare → offers & GST → order → approval step → stop → Orders page).
Nothing was ordered.

### 1. Frontend ↔ backend connectivity — VERIFIED
- 31 distinct API calls in the dashboard; all map to one of 58 backend routes (0 missing).
- 15 sidebar pages + header: all render, **0 browser console errors**.
- Fixed: **"Dashboard" page crashed the app to a blank screen** (`isBackendOnline` undefined); **store-page search
  banner would crash the same way** (`scraperProgress` undefined). `no-undef` is now on in `.oxlintrc.json` so CI catches it.
- Fixed: dead header "Login" / "Cart" buttons (no handler) → one "Orders" button that opens the order tracker.

### 2. API and database integration — VERIFIED
- `/api/orders` 157 rows = `orders` table 157 rows; order events recorded; CSV export 157 rows + header.
- Price watches / alerts read from `price_watches`; store health stored and served; tracking refresh runs (0 active
  orders to track: every real order is cancelled).

### 3. End-to-end workflow (live, 8 Dec 11:31–11:33)
| Step | Result |
|---|---|
| Search "samsung galaxy s25" | 10/10 stores answered (37 s); exact model first, FE / Edge / Ultra / refurbished separate |
| Compare on all stores | 6 stores sell it; lowest Amazon ₹55,999; every colour / storage priced |
| Bank offers & GST | ready 11 s after opening (Amazon 10, Flipkart 32, Croma 5, JioMart 14, Reliance 5 offers) |
| Order (Flipkart, account 2, COD) | approval step "Place Order" ₹59,967 in 20 s; Stop → cancelled |
| Order log / Orders page | run recorded (row 158, status Stopped) and shown at the top |
| Bulk (all 5 stores, earlier today) | each reaches its approval step (see E2E_VERIFICATION_REPORT.md, 8 Dec) |

### 4. Data authenticity — VERIFIED
- No random / dummy / hard-coded product data in the dashboard or scrapers (scrapers' typed-in bank offers and random
  ratings / review counts were removed 7 Dec; a test now guards it).
- Fixed: Settings claimed "Flipkart Catalog API / Amazon MWS: Connected" (never used) → real description + Store
  Health link. Price Comparison page described a "Flipkart vs Amazon" tool → describes the real 10-store comparison.
- Fixed: Dashboard "Connected Marketplaces: 2 (Flipkart & Amazon)" → real count (10 searched, 5 ordering).
- Fixed: Croma GST shown as "not confirmed (needs sign-in)" → GST number field seen at Croma checkout (7 Dec).
- Fixed: "Order with bot (COD)" on every card (Croma has no COD) → "Order with bot"; comparison offers ordering on all 5.

### 5. Ten retailers — actual status
| Store | Search & compare | Offers & GST | Ordering | Bulk |
|---|---|---|---|---|
| Amazon | ✅ | ✅ | ✅ COD / UPI / cards / netbanking | ✅ 1 account (up to 10 units per order) |
| Flipkart | ✅ | ✅ | ✅ | ✅ 5 accounts |
| Reliance Digital | ✅ (browser profile) | ✅ | ✅ UPI QR / cards (address auto-switched to [client locality]) | ✅ 1 account |
| JioMart | ✅ | ✅ | ✅ UPI QR / cards | ✅ 1 account |
| Croma | ✅ | ✅ | ✅ UPI QR / cards / EMI / netbanking (no COD) | ✅ 1 account |
| Samsung | ✅ | listed price only | code exists, no signed-in account | ⛔ needs account |
| Apple | ✅ | listed price only | code exists (cards), no signed-in account | ⛔ needs account |
| vivo | ✅ | listed price only | code exists, no signed-in account | ⛔ needs account |
| OPPO | ✅ | listed price only | not built | ⛔ |
| Mi | ✅ | listed price only | not built | ⛔ |

Store Health (live, 11:30): Amazon, Flipkart, Croma, JioMart, Reliance all **ok**. Fixed false alarms: Reliance was
"failing" only because it does not sell the test phone (now a second phone decides); Flipkart "degraded" because its
page shows a delivery date only after a location is chosen (now reported as such, not as a failure).

### 6. Dependencies & configuration — VERIFIED
`pip check` clean; every imported package is in `requirements.txt` (fastapi / purchase_bot imports are optional);
`npm audit` 0 vulnerabilities; Croma checkout on by default in `tools/run_app.sh`.

### 7. Tests
Backend 224 tests OK (11 skipped by design); dashboard E2E 10/10; frontend lint 0 errors.

### 8. Remaining external dependencies / blocked
Amazon accounts 2–5 (mobile numbers + SMS OTP), brand-store accounts (Samsung / Apple / vivo), GSTINs, Amazon
Business, SMTP, hosting — see EXTERNAL_REQUIREMENTS.md. OPPO / Mi ordering not built.

### 9. Walkthrough readiness
**Ready for the walkthrough on the 5 P0 stores** (search, comparison, offers & GST, single and bulk ordering to the
approval step, order tracking). **Not 100% of the PRD:** multi-account bulk beyond Flipkart, brand-store ordering and
GST invoices with client GSTINs wait on the external items above.
