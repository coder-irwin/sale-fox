# Changelog
## 2026-12-10 — Rehearsal matrix + fixes (analysis/rehearsal_2026-12-10/REPORT.md)
- Quantity re-checked after reloading the cart and on the checkout page; totals far below units × price are flagged.
- Bulk card checks continue to the next profile; JioMart waits for its cart to draw; Amazon Prime step declined
  ("No Thanks" + "Next step", never "Join"); Amazon COD "Unavailable" reported at once; Croma missing address reported.
- Plain messages for browser hangs / network errors (bulk retries once); single orders honour "rehearsal".
- Flipkart several units per order on Buy-Now-only listings (quantity set on the order summary).
- `store_rules.py` + `/bulk/check` + `/api/store-rules`: the order window and the backend share one set of store rules;
  instant errors / warnings / smart plan while typing; all set-up profiles ticked by default; ordering from the compare
  panel on every store; tidier order window. Tests: 331 backend + 25 browser.
## 2026-12-09 (night) — Phase 0: Account Setup page
- New sidebar page **Account Setup** (first-run): store accounts with per-store guides, live GSTIN check, Sign in in the
  profile's window with automatic signed-in detection, Check; cards (last 4 + where saved); payment defaults; email +
  test; review with progress. Search bar hidden on this page.
- Signed-in detection verified live both ways on all 5 stores. `tools/apply_setup.py` uses the same validation.
- Tests: 315 backend + 24 browser (incl. a full new-install setup run).
## 2026-12-09 (evening) — Plug-and-play client setup, saved cards, returns, test-session runner
- One client setup file + `tools/apply_setup.py` (validate, readiness grid, back up, write accounts / cards / email).
- Cards "both, saved first" on all 5 stores: saved card by last 4; CVV / OTP by the person (or CVV from the owner's
  local file); clear "not saved on this account" stop; card PIN / password typing removed.
- Settings → Client setup (what is loaded, masked) + Send test email; order window prefilled with the default bank /
  UPI ID; `GET /api/setup/status`, `POST /api/notifications/test`, `POST /api/orders/return`.
- Return order button for delivered orders (opens the order in the profile's window; person completes).
- `tools/test_session.py`: guided store × method session with an automatic report; `share_tunnel.sh` keeps the link
  when the app restarts. Tests: 302 backend + 23 browser.
## 2026-12-09 (afternoon) — Client demo follow-up: bulk quantity, Amazon repeat COD, remote access
- Amazon: a repeat COD order of the same item on the same account was switched by Amazon to the saved card
  ("Pay with credit card **0009"): now reported as such (never clicked); a real Amazon COD bulk with more than one
  order per profile is refused at start (rehearsal still allowed); "COD not available" names the quantity.
- Approval guard: "Pay with (credit / debit) card" buttons count as final steps.
- JioMart quantity: cart stepper (+ / −) with a wait for each update (the count and then "To pay" refresh seconds
  later); the approval bar showed the 1-unit total (₹199 for 2) — fixed, verified 1↔3 live and ₹398 for 2 units.
  JioMart caps some items per order (3 of a cable) and may drop COD above 1 unit; both reported.
- JioMart cart clean-up waits for each "−" (a 3-unit line was not emptied).
- Croma: its cart has no quantity control (1 unit per order); clear message + warning in the order window.
- Apple / official-store pages: one retry on a timeout. Dashboard: "Session expired — Reload" instead of polling
  price alerts with an expired session every minute.
- Remote access: `tools/share_tunnel.sh` (Cloudflare quick tunnel + sign-in mode). Tests: 266 backend, 11 UI.
- Sign-in over the tunnel: browsers send the login form with `Origin: null` (pages use `Referrer-Policy: no-referrer`), which was refused (403); accepted for POST /login only (token still required). The tunnel uses http2: QUIC dropped 47 times in 20 min on this network, http2 had 0 errors.
## 2026-12-09 (morning) — Follow-up fixes after the recording
- Dashboard cancel now covers JioMart and Croma (flows done live on 9 Dec), plus Flipkart / Amazon; Flipkart steps wait for each screen; every cancel retries once with a fresh browser.
- JioMart tracking reads new JM… orders via the shipment detail page (all 3 test orders tracked as Cancelled).
- Amazon: 'Place your order' / 'Pay with Net Banking' looked for up to 12 s (appeared late on profile 2).
- Product pages: wait up to 8 s for Buy Now / Add to Cart (Reliance 2nd order).
- Rehearsal sweep after the fixes: all 5 stores, both orders / profiles reached their final step; nothing ordered.

## 2026-12-09 — Showcase recording (all 5 stores) + fixes found live
- Recorded 22 clips + full 43-min video (analysis/recordings/): search → compare → real COD order; single orders, payment gateways (UPI QR / net banking / card) and bulk on all 5 stores; Orders page, tracking, dashboard cancellation, alerts, health.
- 10 real COD orders placed and cancelled (verified on each store); first live Amazon cancel from the dashboard.
- Fixes: JioMart scheduled-delivery cart (Pay cash on delivery = guarded + confirm pop-up); approval total ignores "MRP Total"; order numbers from visible text / success URL (JioMart JM…); Reliance Pay Now re-found after approval (UPI QR + net banking live); UPI watcher never "paid" while a QR / "complete your payment" shows; dashboard keeps polling for a new run / bulk order 2.

## 2026-12-08 (late night) — Module 4 cards + net banking
- Amazon UPI without a UPI ID: 'Scan and Pay with UPI' QR option (was wrongly reported as 'UPI not offered'); pauses at 'Pay with UPI'.
- Store warnings panel: card / net-banking and Amazon UPI notes per store.
- Card check (stop at the card form, nothing typed) on Amazon, Flipkart, JioMart, Croma; refused on Reliance with the reason.
- Net banking on JioMart and Reliance (JioOnePay bank rows + their 'Pay ₹…'); Croma bank choice automated (was a dead-end hand-off).
- Croma bank tile treated as a final step (review_guard.confirm_final); approval shows the store's own payable amount.
- Reliance card code rewritten: Pay Now (approval) → JioOnePay → card / bank steps (the old code typed into any 'card' input on order review).
- Card / bank payments: real window on the second screen for bank login / OTP; payment watcher covers them (paid / failed / timed out); bulk continues after paid.
- Fixes: hard click verifies the element under the point; guard reads text-less overlay buttons; 'paid' requires leaving the checkout page.
- Order IDs: Croma online orders EC + 12 digits. Tracking stages 'Payment pending' / 'Payment failed'.

## 2026-12-08 (night) — Module 3 order tracking
- Order tracking for JioMart (/profile/orders), Croma (/my-account/orders) and Reliance Digital (/c/order/tracking); read live on real past orders (JioMart 17679709101494874A, Croma SOA122367184807 → Delivered).
- Real order-ID shapes (Croma SOA…, JioMart 17 digits + letter) replace guessed CR…/JM…; one shared definition; "Order ID:" label fallback for Reliance.
- Tracking detail prefers the dated status line ("Delivered, Jan 09").

## 2026-12-08 (evening) — Module 2 GST + UPI QR hand-off
- JioMart GST invoice: cart 'Add GSTIN' → JioMart's GST-register check (name, Active) → verified 'GST invoice is enabled'; GSTIN removed from the cart for orders without GST. Live on profiles 1 and 2.
- Croma GST: shipping-step 'GST Number' filled and verified (exact value), evidence screenshot; field cleared for orders without GST; no silent fallback GSTIN.
- Reliance GST: 'Get GST Invoice' + GST Number, fail-closed on Reliance's check (its validator returned HTTP 500 for every GSTIN on 8 Dec) and on products without GST invoice (iPhone 17).
- UPI QR hand-off for all stores: store QR shown large in the order window, payment watched (paid → Confirmed + order ID; failed / expired → Not placed); bulk continues after a paid order.
- Store warnings panel: GST and UPI facts per store.


All notable changes. Step-by-step history up to 6 Dec 2026 (steps 1–38) is in [`CHANGES.md`](CHANGES.md).

## [Unreleased]
### Module 1: bulk rehearsal + multi-account (8 Dec 2026, 19:45) — evidence: analysis/evidence/2026-12-08/REPORT.md
- **Rehearsal mode** (`"rehearsal": true` on `/bulk/start`, checkbox in the bulk form): each order runs to its final step on its profile, a screenshot is saved, the order is stopped (never approved) and the batch moves to the next order / profile. New unit state REHEARSED; test added.
- **Verified live on all 5 stores, by eye:** Amazon sets of 2 on profiles 1→2 (Akaash → the client); Flipkart profiles 1→2→3 and sets of 2 on 4→5; JioMart 1→2; Croma 1→2; Reliance 2 orders on profile 1. 0 orders placed.
- **Accounts:** the client Singh added as profile 2 on Amazon, JioMart, Croma (signed in, [client locality] default address; Croma profile name + header location set). Reliance profile 2 blocked by Reliance (too many OTP requests).
- **Fixed:** JioMart checkout button briefly disabled (now waits for enabled); Reliance Buy Now that only fills the cart ("Go to Cart") continues through the cart; Flipkart variant not deliverable / out of stock reported as such; Croma checkout needs a profile name (set).

### Flipkart bulk + stop safety (8 Dec 2026, 16:00)
- **Flipkart bulk with several units per order now works** (verified to "Pay ₹5,97,980" for 10 × Galaxy S25, nothing paid): cart icon (no "Add to cart" text in the new layout), "Qty" picker incl. "more → Enter Quantity", cart "Place Order" div.
- **Cart safety:** a Flipkart cart order placed everything in the cart (account 1 held 8 items). Other items now go to "Save for later" (exact title + colour match) and the run stops if anything else remains; out-of-stock-for-110058 is reported as such.
- **Stop can no longer be swallowed:** after Stop, a payment step reported "Pay was approved and clicked". The click helper re-raises the stop and a stopped, unapproved run is never reported as paid.
- **Flipkart payment:** UPI / Net Banking marked "Unavailable" stop with that reason (no fallback to the card form); the UPI tile is clicked as a whole so "Show QR code" appears (approval step).
- Sponsored-ad title prefixes removed before grouping; log says where the browser really is (background / visible).
- Frontend: 7 lint warnings fixed (3 effect-timing warnings left on purpose); ranking helper moved to `services/relevance.js`.
- Docs: `docs/WALKTHROUGH_SCRIPT.md`, `CLIENT_UPDATE_2026-12-08.md`.

### Walkthrough readiness audit (8 Dec 2026, 11:45): see PROJECT_AUDIT.md
- **Fixed crashes:** Dashboard page blanked the app (`isBackendOnline` undefined); store-page search banner would too (`scraperProgress` undefined). `no-undef` lint rule enabled (browser env, Node for config files).
- **Fixed false / dead UI:** Settings "Flipkart Catalog API / Amazon MWS: Connected" (never used); "Connected Marketplaces: 2"; Price Comparison "Flipkart vs Amazon" text; dead Login / Cart buttons → Orders button; "Order with bot (COD)" → "Order with bot"; comparison "Order" on all 5 ordering stores; Croma GST status.
- **Reliance:** order review is switched to the [client locality] (110058) address when Buy Now keeps an older one; the run stops if it cannot switch.
- **Store health:** second test phone before calling a store "failing"; Flipkart delivery date (needs a chosen location) no longer counted as a failure.
- **Approval total** prefers "Order Total" (Amazon free-shipping credit).
- **Accounts:** Reliance + Flipkart ID 4 addresses = [client locality] 110058; leftover test items removed from 4 carts.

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
