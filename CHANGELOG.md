# Changelog

All notable changes. Step-by-step history up to 6 Dec 2026 (steps 1–38) is in [`CHANGES.md`](CHANGES.md).

## [Unreleased]
### Speed, search ranking, checkout screen (8 Dec 2026, 11:30)
- **Offers & GST 60–95 s → 11 s** (5 stores, measured): one lock per store browser instead of one global lock, so stores are read at the same time; 15-min cache per listing (0 s on reopen); offers start loading as soon as the comparison opens; "Re-read" forces fresh reads.
- **Search ranking:** results are ordered by closeness to the search (series words, nearest model number, fewer extra words). "iPhone 15" now lists iPhone 15 > 16 > 17 > 17 E > 18 Pro before Redmi / OnePlus / iQOO / OPPO "15" phones (checked in the dashboard). The flat listing's default "relevance" sort used to keep arrival order.
- **Checkout window:** the live store page was cropped (object-fit: cover) and squeezed into a fixed 330 px box. During a run the window now switches to a run layout: large live view showing the whole page, compact step row, sticky approval bar. Decorative emoji, fake browser dots and wrong "Windows desktop" text removed; form fields styled.
- **Approval total:** prefers "Order Total" (Amazon showed ₹10,035 "Total" vs ₹10,016 "Order Total").
- **Bulk form:** store rules (Amazon repeat orders, JioMart limit, UPI pause, signed-in profiles) and live warnings; server logs a warning for repeat Amazon orders on one profile.
- **Croma:** COD removed from its payment options (Croma has none).

### Bulk ready on all 5 P0 stores (8 Dec 2026, 10:25)
- **Verified live to the approval step (nothing ordered):** Amazon, Flipkart, Reliance, JioMart, Croma (totals in MASTER_TODO D7).
- **Fixed (Amazon):** cart cleaner mistook "was removed from Shopping Cart" notes for items; quantity now set with the new "- 1 +" stepper (old dropdown gone); "Proceed to Buy" presses only the main cart, never the Amazon Now cart.
- **Fixed (JioMart / Reliance):** "Generate QR code" is a guarded final step with the amount; the QR stays in the live view. JioMart's "Max limit reached" (per-customer limit) is reported as such.
- **Bulk:** a UPI order pauses the job ("pay, then Resume") instead of failing it.
- **Login:** a hidden (background) run that meets a sign-in page stops at once with the account to sign in, instead of waiting 15 min.
- **Croma checkout on by default** (`tools/run_app.sh`).
- **Accounts:** Flipkart ID 1 delivery address = [client locality]; 3 Flipkart test orders and the Amazon AI+ Pulse 2 order cancelled.
- **Tools:** `tools/bulk_to_pause.py`. **Docs:** `EXTERNAL_REQUIREMENTS.md`.

### Bulk buying fixes (7 Dec 2026, 21:05)
- **False "Order Confirmed":** after an approved "Place your order" Amazon created no new order (2nd / 3rd identical COD order within minutes), yet the bot reported the earlier order's ID as confirmed twice. Now a confirmation needs Amazon's thank-you page, and an order ID already in the order log is never a new confirmation (run ends "not confirmed, check Your Orders"; bulk marks it for review, never retries). Rows 132 / 134 corrected to "Not placed".
- **Amazon bulk cart cleaner:** worked on the whole page, including "Saved for later" and other carts, looped on a saved TV and failed every bulk run ("2 item(s) still in it"). Now only the active cart is emptied and verified.
- **Measured:** Amazon allows up to 10 units of the AI+ Pulse 2 in one order (the stepper switches to a text box at 10).

### Log review fixes (7 Dec 2026, 21:00)
- **Removed invented data:** typed-in bank offers on every Croma / JioMart / Reliance / Flipkart search result, random review counts (Croma, Samsung) and random 4.4–4.8 star ratings (Samsung, shown on cards). Missing values are now empty; offers come only from each product page.
- **Croma search speed:** stops after 3 pages with no match, and the wider "related" retry reads 3 pages instead of 15. "AI+ Pulse 2" compare: 90 s with a Croma timeout → 16.7 s.
- **Flipkart query:** "ai+ pulse 2" was sent as "AI+ + pulse 2" (word-boundary bug); now "AI+ pulse 2".
- **Tests:** `NoInventedDataTests` + Flipkart query test.

### Croma payment + Delhi addresses (7 Dec 2026, evening)
- **Fixed:**
  - Croma payment step rebuilt from observation: closes the "Additional Offers" pop-up, waits for the Juspay payment frame, works inside it (UPI "Generate QR Code", cards "Place Order & Pay"); live run reached the approval pause at ₹95,079;
  - Croma stops honestly when an item is out of stock for the delivery location, and never claims "payment page" while still on the cart;
  - Croma COD is refused with a clear message (Croma offers none);
  - approval guard: "Generate QR Code" is a final step; the pause shows the payable amount from the parent page when the button is inside a payment frame; button labels are no longer doubled.
- **Accounts:** [client locality] (New Delhi 110058) set as the delivery address on Croma, Amazon account 1 and JioMart account 1.
- **Tools:** `tools/observe_croma_payment.py` (reads Croma's payment page, never pays, empties the cart).
- **Tests:** Croma Juspay tests in `test_hardening.py`; 220 run, 0 failed.
### Compare everywhere + checkout hardening (7 Dec 2026, afternoon)
- **Added:**
  - `product_identity.py` and `compare_everywhere.py`; `POST /api/compare-everywhere`;
  - dashboard: one card per product + "Compare on all stores" view;
  - Flipkart all offers incl. No Cost EMI;
  - Amazon EMI-plans tab and background profile;
  - JioMart / Reliance GST status from checkout.
- **Fixed:**
  - "ai pulse 2" catalogue dump (3 special cases);
  - approval guard exemption for Reliance `/cart/order-review`;
  - unverified cart cleaning (Reliance / JioMart);
  - Reliance and JioMart UPI on JioOnePay;
  - Amazon challenge fallback;
  - stale profile tabs;
  - curl HTML in log.
- **Tests:** `test_compare_everywhere.py` (8), more `test_hardening.py`, E2E 10.
### End-to-end hardening (7 Dec 2026, afternoon): see docs/E2E_VERIFICATION_REPORT.md
- **Fixed:**
  - Amazon challenge pages reported as "not sold";
  - ₹0 / javascript-link products;
  - Croma and JioMart offer readers;
  - operator-Stop logging;
  - stale-tab 401 loop (self-reload);
  - Selenium telemetry;
  - missing product link → homepage checkout;
  - Flipkart hidden-text checkout detection;
  - `lxml` requirement;
  - `listed` / `price` parameter.
- **Added:** `test_hardening.py` (11); tools `stress_search.py`, `price_accuracy.py`, `page_price_check.py`, `offers_coverage.py`, `attack_api.py`, `checkout_to_pause.py`.
### Delivery (Phases 12–16, 7 Dec 2026)
- **Evidence:** 12 screenshots + 3 recordings (`tools/capture_evidence.py`).
- **Docs:** refreshed HLD / LLD; ARCHITECTURE, ADRs, API, deployment, roadmap, known issues, readiness, final delivery report.
- **Docker:** multi-stage image (non-root, read-only, waitress, healthcheck) + compose (127.0.0.1, login required); `SALEFOX_SERVER=waitress`.
- **Security fix:** in login mode, dashboard pages now redirect to `/login`.
- **UI:** bulk form plural wording; card header spacing.
- **Repo:** README, CONTRIBUTING, SECURITY, CODE_OF_CONDUCT, CI workflow; `tools/publish_github.py` publishes a sanitized copy (local files stay unmasked).
### QA (Phases 10–11, 7 Dec 2026)
- **Added** `test_frontend_e2e.py`: dashboard E2E in headless Chrome against an in-process app with a temp DB and mocked stores, 9 tests.
- **Fixed** the legacy order import copying real orders into a custom (test) database.
- **Docs:** TEST_PLAN, TEST_RESULTS, FRONTEND_TEST_RESULTS, BUG_REPORT, REGRESSION_REPORT.
### Price alerts & orders dashboard (Phases 7–8, 7 Dec 2026)
- **Price watch on SQLite:** price history per check; thresholds (target / min ₹ / min %); per-day duplicate prevention; notification history with delivery result; `PATCH /api/price-watch/<id>`; Price Alerts page edits conditions.
- **Orders:**
  - unit price / total recorded from the store's final screen;
  - `/api/orders` masks personal data (reveal audited);
  - `/api/orders/<row_id>/events`;
  - Orders page: sorting, pagination, date filters, detail view with history, "Show personal data".
- **Tests:** `test_price_alerts_db.py` (7), `OrdersPiiAndEventsTests` (2).
### Database & bulk purchasing (Phases 6 + 9, 7 Dec 2026)
- **Added** `db.py`:
  - SQLite (WAL, foreign keys, versioned migrations, indexes): orders, order_events, bulk_jobs, bulk_items, price_watches, notifications, products, price_observations, bank_offers, accounts, gst_profiles, audit_log;
  - one-time import of 100 legacy orders; `python db.py backup`.
- **Changed** `order_log` to SQLite (same API; append-only order_events); the CSV export is generated from the DB.
- **Rewrote** `bulk_runner`:
  - persistent per-unit state machine; retries only before submission;
  - REQUIRES_REVIEW for unknown outcomes; idempotency keys + reconciliation;
  - pause / resume / cancel; restart recovery; human review.
  - New routes: `bulk/pause`, `bulk/resume`, `bulk/jobs`, `bulk/review`.
  - Dashboard bulk panel shows Pause / Resume / Cancel and a unit table.
- **Tests:** `test_bulk_state.py` (12); suites updated for SQLite isolation (`tests_support.reset_order_store`).
### Comparison & purchasing (Phases 4–5, 7 Dec 2026)
- **Added:**
  - offer eligibility text ("only when paying with …", minimum order, cashback timing) and a one-line best-price explanation;
  - comparison rows link to the store page with the read time; stores without the model are listed (greyed).
- **Added** Net Banking (Flipkart, Amazon) and reworked UPI, both stopping at the payment boundary:
  - the final "Pay ₹X" / "Pay with Net Banking" / "Show QR code" click is held for approval with `approval_id`;
  - the UPI PIN / bank login stays with the person;
  - UPI ID optional (format-checked); bank required for Net Banking.
- **Fixed:** UPI used to report "payment active / success" even when nothing was clicked. Statuses are now recorded only after the approved click; new status "Awaiting bank login".
- **Docs:** `docs/PURCHASING_WORKFLOW.md`.
### Data integrity (Phase 3, 7 Dec 2026)
- **Added** `scrapers/official_stores.py`: live vivo e-store, OPPO price service, mi.com search API, apple.com buy pages.
- **Removed (retired to `legacy/retired_hardcoded_catalogues/`):** hard-coded Apple / OPPO / vivo / Xiaomi catalogues, invented fallback prices and ratings.
- **Added** store status model (`result_status`, `result_reason`, `checked_at` on `/api/brands/<store>/status`) and per-product provenance (`_source_type`, `_source_url`, `_checked_at`, `_currency`).
- **Fixed** glued model numbers ("Reno16") never matching a spaced search ("reno 16"), in backend and frontend.
- **Changed** the dashboard to show all 10 stores (`HIDDEN_STORES` empty); store chips explain empty results ("0 · not sold", "blocked by site", …).
- **Tests:** `test_official_stores.py` (recorded responses + status model); the Xiaomi test is replaced. Full suite green (166 pass + 1 live skipped).
### Security (Phase 2, 6 Dec 2026)
- **Added** `security.py`:
  - API token (`SALEFOX_API_TOKEN` or `~/.sale-fox/api_token`, 0600, rotatable);
  - HttpOnly + SameSite=Strict dashboard session; optional `/login` mode;
  - Host allowlist (DNS rebinding), Origin check, CORS allowlist;
  - rate limits on sensitive POSTs; safe error responses; security headers.
- **Added** a one-time `approval_id` on every final-step pause; `/approve-final` refuses missing / stale ids.
- **Retired** `/click-place-order` (410).
- **Changed** `/import-cards`: real cards keep only label / brand / last 4.
- **Removed** `npm run tunnel`; the Vite dev server is bound to 127.0.0.1 and its proxy adds the token.
- **Removed** the duplicate legacy order CSV written to `~/.sale-fox/orders.csv`.
- **Added** repo-root `.gitignore`, `.env.example`, `tests_support.py` (authenticated test client), `test_security.py` (18 tests).
- Tools (`full_pipeline_run.py`, `run_order_plan.py`, `checkout_probe.py`, `live_check.py`, `pipeline_a_bench.py`) send the token via `tools/_auth.py`.
