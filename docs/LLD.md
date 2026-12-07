# Sale-Fox: Low-Level Design (LLD), 7 Dec 2026
Code root: `ecommerce-gateway/sale-fox-backend-main` (backend) and `ecommerce-gateway/sale-fox-frontend-main` (React).

## 1. Backend modules
| Module | Responsibility |
|---|---|
| `app.py` | Flask app; REST routes; scrape jobs (one thread per store); schedulers start; serves the built dashboard |
| `security.py` | token (`~/.sale-fox/api_token`, 0600), session cookie (HMAC), Host / Origin guard, CORS allowlist, rate limits, `/login`, security headers, error masking |
| `scraper_registry.py` | store table (`SCRAPERS`), loads each store's scraper, normalises products (+ provenance), status model (`result_status`, `classify_error`, `STATUS_TEXT`) |
| `scrapers/brand_scrapers/*` | Amazon, Flipkart, Croma, JioMart, Reliance, Samsung scrapers |
| `scrapers/official_stores.py` | live vivo / OPPO / Mi / Apple official-store readers (`StoreError` statuses) |
| `product_query.py` | query normalisation, exact vs related matching (`_split_glued`), accessory / refurb filters |
| `product_details.py` | live product page details (delivery, stock, offers text, GST text) |
| `price_breakdown.py` | offers per store → `parse_offer` (eligibility, kind, saving, price_after) → `best` + explanation; GST checks |
| `price_watch.py` | watches, observations, thresholds, dedupe, notifications, scheduler |
| `order_tracking.py` / `order_cancel.py` | read My Orders, update tracking; cancel with verification |
| `store_health.py` | periodic store checks |
| `otp_mailbox.py` | reads OTP codes from the account's rediffmail inbox in its own Chrome profile (only codes received after the request) |
| `db.py` | SQLite connection / transaction helpers, migrations v1–v2, legacy import, audit, backup |
| `automation/unified_automation.py` | checkout engines per store (state machine: idle → starting → running → awaiting_otp / awaiting_confirmation → completed / stopped / error); Flask blueprint per store |
| `automation/review_guard.py` | detects the final button (`FINAL_RE`), pauses, approval nonce, price-jump check, `final_total` |
| `automation/payment_systems/*` | per-store payment step: COD, UPI / Net Banking boundary, card-check stop |
| `automation/bulk_runner.py` | bulk plan, persistent state machine, retries, reconciliation, pause / resume / cancel, recovery |
| `automation/order_log.py` | orders + events in SQLite, masking, status labels |
| `automation/accounts.py` / `chrome_session.py` | account profiles (`accounts.json`), Chrome profile dirs and DevTools ports |

## 2. Main flows
**Search:**
1. `POST /api/brands/<slug>/scrape` for each store (parallel);
2. the store scraper runs → `normalize` → `matches_query` / `related_score`;
3. `result_status`;
4. saved to `data/<slug>/` and returned via `/status` + `/products`.

**Compare:**
1. `POST /api/offers/compare` with up to 10 items;
2. for ordering stores, `price_breakdown.breakdown(store, url, listed)`; other stores return the listed price only.

**Checkout (single):**
1. `POST /api/automation/<store>/start` → `validate_checkout_request` → engine thread;
2. Chrome profile → product → Buy Now → login (OTP from mailbox or operator) → address / GST → payment method;
3. `review_guard` pauses at the final button with `approval_id`;
4. operator `POST /approve-final {approval_id}` → click → read the Order ID → `record_order`.

**Bulk:**
1. `POST /bulk/start` → `plan_orders` → job + items in SQLite;
2. each item runs the single flow;
3. outcomes are mapped to item states (see BULK_PURCHASING_DESIGN.md).

**Price watch:**
1. scheduler → `check_watch`: re-scrape → same listing → observation;
2. threshold check → notification (dedupe key) → email (optional).

## 3. Key data structures
- **Normalised product:** `title, price, price_num, url, in_stock, seller, brand, _match, _source_brand, _source_type, _source_url, _checked_at, _currency`.
- **Offer:** `bank, card, kind (instant|cashback|emi), saving, price_after, applicable, eligibility, note, min_order, text`.
- **Engine state:** `status, current_step, progress, logs[], screenshot, current_url, final_pending{label,total,approval_id,since,price_warning}, notification`.
- **Database:** see DATABASE_DESIGN.md.

## 4. Error handling
- **Scrapers:** exceptions are classified (`classify_error`) into BLOCKED_BY_STORE / RATE_LIMITED / STORE_NOT_REACHABLE / TEMPORARY_ERROR / PARSE_ERROR; the UI shows the reason; no fallback to stale or invented data (Samsung cache < 24 h only, labelled).
- **Checkout:** `handle_pipeline_error` records Not placed / Failed / COD not available / card_check, with the reason and a screenshot path.
- **API:** errors are returned as JSON; unexpected exceptions → generic 500 with `request_id` (details only in the server log).

## 5. Frontend (React 19 + Vite)
| Component | Purpose |
|---|---|
| `App.jsx` | layout, sidebar pages |
| `BigSearchBar.jsx` + `searchService.js` | parallel scrape, chips with status reasons |
| `ProductCard.jsx` | product card, "Order with bot (COD)", watch heart |
| `BankOffersAndComparisonModal.jsx` + `LivePriceComparison.jsx` | details / live offers / cross-store comparison |
| `SamsungBulkBotModal.jsx` | checkout window for every ordering store: profile, GST, payment, live screen, approval panel, bulk controls |
| `OrdersPage.jsx` | orders table, filters, sort, paging, detail, reveal, export |
| `WishlistPage.jsx` | price alerts + watch conditions |
| `vite.config.js` | dev server on 127.0.0.1 with token-injecting proxy |
