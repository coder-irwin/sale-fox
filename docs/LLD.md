# Scalefox (Sale-Fox) — Low-Level Design

Updated 9 Dec 2026 from the code. Paths are relative to `ecommerce-gateway/sale-fox-backend-main/`.

## 1. Process layout

`app.py` builds the Flask app, registers the API, the per-store automation routes (`automation/unified_automation.py`
→ `attach_flask_automation_routes(...)` once per store in `PAYMENT_METHODS_BY_PLATFORM`), serves the built UI from `FRONTEND_DIST_DIR`, and starts three daemon schedulers:
price watch (`PRICE_WATCH_INTERVAL_MIN`, 30), store health (`STORE_HEALTH_INTERVAL_HOURS`, 6), order tracking
(`ORDER_TRACKING_INTERVAL_HOURS`, 3). `security.py` wraps every `/api/*` request (token header `X-SaleFox-Token` or the
`salefox_session` cookie set on the UI page, Host/Origin allowlist, per-IP rate limit). `db.audit()` writes the audit
log (revealing personal data on the Orders page, bulk review resolutions).

## 2. Checkout engine (`automation/unified_automation.py`)

### 2.1 `AutomationEngine` (one per store key: amazon, flipkart, jiomart, croma, reliance, samsung, apple, vivo)

State (`engine.state`, returned by `GET /api/automation/<store>/status`): `status`, `current_step` (1–5), `progress`,
`account`, `current_url`, `screenshot` (live view, refreshed ~3×/s), `logs` (last 120), `error`, `notification`,
`final_pending` (label, store total, approval_id, price_warning), `upi` (payment-watch state, see §5).

Statuses: `idle → starting → running → [awaiting_otp] → awaiting_confirmation (final_pending set) →
completed | awaiting_upi_qr | awaiting_bank | cancelled | error`. `ACTIVE_RUN_STATUSES` (starting, running,
awaiting_otp, awaiting_upi_qr, awaiting_bank, awaiting_confirmation) block a second run on the same store.

`launch_browser(account)`: re-attaches to the profile's Chrome on its DevTools port
(`AUTOMATION_DEVTOOLS_BASE_PORT` + offset, `chrome_session.py`), or starts it headless (background mode) / visible
(`show_browser`, on `AUTOMATION_WINDOW_POSITION`). `begin_run()` sets `show_browser` only for payment methods where a
person must act (net banking, cards, EMI) and never for card checks or rehearsals.

`finish_flow(success, title, reason, card_last4, product, status)`: refuses to report success when Stop was pressed
before approval; refuses an order ID already in the log (duplicate-order protection); records the order; starts the
payment watcher for `awaiting_upi_qr` / `awaiting_bank`.

### 2.2 Request validation (`validate_checkout_request`)

Fields: `product_url`, `product_name`, `quantity` (1–10), `account` (1–5), `payment_method` (per store from
`payment_systems.PAYMENT_METHODS_BY_PLATFORM`), `upi_id`, `bank_name` (required for net banking), `card_index`,
`card_form_check`, `gst_number` (+ `gst_business_name`, required by Flipkart; validated with the GSTIN check
character in `accounts.is_valid_gst`), `expected_price`, `auto_approve_max_total` (+ `confirm_auto_place`),
`rehearsal`. Dummy test cards are refused except in card-check mode (not on Reliance). The profile's default GSTIN
from `accounts.json` is used unless one is typed.

### 2.3 Pipelines (`pipeline_call` picks one)

| Pipeline | Stores | Steps |
|---|---|---|
| `run_flipkart_pipeline` | Flipkart | product → Buy now / cart (other items → Save for later) → quantity → address → GST ("Use GST Invoice") → payment step |
| `run_croma_pipeline` | Croma | delivery PIN → empty cart → Add to cart → Checkout → shipping (saved address, GST Number) → Juspay payment frame |
| `run_generic_store_pipeline` | Amazon, JioMart, Reliance, Samsung, vivo | product → Buy Now / Add to Cart → cart check (only this product) → quantity → JioMart GST / scheduled-cart handling → checkout → Reliance address switch + GST → payment step |
| `run_apple_pipeline` | Apple | as above, Apple Store pages |

Store-specific helpers in the same file: `_jiomart_gst`, `_jiomart_scheduled_cart` (cart "Pay cash on delivery" /
"Pay online"), `_finish_cart_order`, `_reliance_use_delivery_pincode`, `_reliance_gst`, `_amazon_empty_active_cart`,
`_flipkart_cart_only`, `continue_from_bulk_cart`, `_click_purchase_button`, `_evidence_shot`.

### 2.4 Payment systems (`automation/payment_systems/`)

`BasePaymentSystem`: `click_element_hard` (CDP mouse click only when the element under the point is the target,
otherwise an element click; a Stop always wins), `watch_order_confirmation` (visible text + success URL `order_id`),
`stop_if_card_check`, `bank_names`. One subclass per store; `get_payment_system(brand)` returns it.

| Store | COD | UPI | Cards | Net banking |
|---|---|---|---|---|
| Amazon | "Place your order" | "Scan and Pay with UPI" → "Pay with UPI" → QR | add card form | bank list → "Pay with Net Banking" |
| Flipkart | "Place Order" (+ COD confirm) | UPI tile → "Show QR code" | card form | bank → "Pay ₹…" |
| JioMart | cart "Pay cash on delivery" + confirm, or payment page | JioOnePay "Pay via QR Code" → "Generate QR code" | "Add new card" → Proceed → form | bank row → "Pay ₹…" |
| Croma | – (not offered) | Juspay UPI → "Generate QR Code" | Juspay card form | bank tile (= pay step, guarded) |
| Reliance | – (low-value items) | "Pay Now" → JioOnePay QR | after Pay Now (no card check) | after Pay Now → bank row |

## 3. Approval guard (`automation/review_guard.py`)

`install(driver)` wraps `driver.execute`. While a run is guarded (`guarded(engine)`), every element click, scripted
click/submit, CDP mouse press at a point, Enter/Space key and W3C pointer action is inspected: the target's text
(`_TEXT_JS`: own text, aria-label, aria-labelledby, wrapping `.a-button`) is matched against `FINAL_RE`. Real cart
pages (`CART_URL_RE`) are exempt. A match calls `_pause_for_approval`: reads the total (payment step's own reading
`checkout_total_text` first, then "order total / to pay / total" lines), applies the optional price cap, publishes
`final_pending` with a one-time `approval_id`, and waits up to `AUTOMATION_APPROVAL_TIMEOUT_S` (900 s). Stop or
timeout raises `AutomationCancelled`. `confirm_final(driver, label)` triggers the same pause for clicks that carry no
"pay" wording.

## 4. Bulk (`automation/bulk_runner.py`)

`plan_orders(total, per_order, accounts)` → units rotating over profiles. Unit states:
`PENDING → PREPARING → AWAITING_APPROVAL → APPROVED → SUBMITTED → CONFIRMED`, plus `FAILED`, `CANCELLED`,
`REQUIRES_REVIEW` (final click may have happened; never retried automatically), `REHEARSED`. Recoverable errors retry
with back-off (10 s, 30 s). A UPI unit waits for the payment watcher: paid → CONFIRMED and the batch continues;
not paid → FAILED and the batch pauses. Rehearsal: `_watch_approval` stops each unit at its final step and saves an
evidence screenshot. Jobs and units persist in SQLite (`bulk_jobs`, `bulk_items`) and are reconciled after a restart.

## 5. Payment watcher (`automation/upi_watch.py`)

`start_watch(engine, amount, seconds, kind)`; kind `upi` (12 min) or `bank` (15 min). Every 2.5 s: capture the QR
(square image/canvas/svg, also in iframes, blurred placeholders skipped) → `engine.state["upi"]["qr"]`; read page
text (page + iframes); `classify(url, text, qr_visible, start_url)`: failure wording → failed; a QR on screen or
"complete / revise your payment" → waiting; a success URL, or success wording / order number after leaving the
start page → paid. Paid → order row Confirmed + order ID; failed / expired → Not placed.

## 6. Order log, tracking, cancellation

`order_log.append_order` (idempotent by key), `update_order` (status, title, details, order_id; every change in
`order_events`), `ORDER_ID_RE` (Flipkart OD…, Amazon 123-1234567-1234567, Croma SOA…/EC…, JioMart JM…/17 digits +
letter) and `extract_order_id` (with an "Order ID:" label fallback).

`order_tracking.read_cards(store, driver)`: Amazon order blocks, Flipkart `order_details` links, JioMart shipment
links (detail page "Order ID"), Croma / Reliance "Order ID" blocks; `parse_card` → stage (Placed, Shipped, Out for
delivery, Delivered, Cancelled, Refunded, Returned, Payment pending, Payment failed). Results in
`data/orders/tracking.json`; a store-side cancellation updates the order row.

`order_cancel.CANCELLERS`: Flipkart, Amazon, JioMart, Croma; each verifies "Cancelled" on the store page; one automatic
retry with a fresh browser session.

## 7. Data model (`db.py`, SQLite, migrations in `MIGRATIONS`)

`platforms`, `customer_accounts`, `gst_profiles`, `products`, `price_observations`, `bank_offers`, `orders`,
`order_events`, `bulk_jobs`, `bulk_items`, `price_watches`, `notifications`, `audit_log`, `schema_version`.
Full columns: `docs/DATABASE_DESIGN.md`.

## 8. Frontend (`sale-fox-frontend-main/src`)

`App.jsx` (search page, sidebar tabs), `ModelGroupGrid.jsx` (one card per product), `ProductCard.jsx` (listing card,
"Order with bot"), `CompareEverywhere.jsx` (compare + offers + per-store Order), `SamsungBulkBotModal.jsx` (order
window: store warnings, profiles, GST, payment, live view, approval bar, UPI/bank panel, bulk controls),
`OrdersPage.jsx`, `StoreHealthPage.jsx`, `WishlistPage.jsx` (price alerts); services: `searchService.js`,
`offersService.js`, `priceWatchService.js`, `relevance.js`, `scrapersConfig.js`.
