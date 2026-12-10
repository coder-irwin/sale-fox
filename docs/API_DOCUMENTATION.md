# Scalefox (Sale-Fox) — API reference

Updated 9 Dec 2026. Base URL: `http://127.0.0.1:5077`. The endpoint table below is generated from the route
decorators in the code (`python3 tools/gen_api_doc.py`); request fields are the ones the handlers read.

## Authentication and limits (`security.py`)

- Every `/api/*` call needs the token header `X-SaleFox-Token: <token>` (token in `~/.sale-fox/api_token`,
  `SALEFOX_API_TOKEN`), or the `salefox_session` cookie the UI page sets for the local browser.
- Host and Origin must be on the allowlist (`SALEFOX_ALLOWED_HOSTS`, `SALEFOX_ALLOWED_ORIGINS`; localhost by default).
- Per-client rate limit (`SALEFOX_RATE_LIMIT=1` on). Errors are JSON: `{"error": "…"}` with 400 / 401 / 403 / 404 /
  409 / 429.
- `<store>` in automation paths: `amazon`, `flipkart`, `jiomart`, `croma`, `reliance`, `samsung`, `apple`, `vivo`.

## Endpoints

<!-- GENERATED:routes -->
| Method | Path | Handler | Source |
|---|---|---|---|
| GET | `/health` | `health` | app.py |
| GET | `/api/brands` | `list_brands` | app.py |
| GET | `/api/payment-systems` | `list_payment_systems` | app.py |
| GET | `/api/products` | `all_products` | app.py |
| GET | `/api/brands/<slug>/status` | `get_status` | app.py |
| POST | `/api/brands/<slug>/scrape` | `start_scrape` | app.py |
| GET | `/api/brands/<slug>/products` | `brand_products` | app.py |
| GET | `/api/brands/<slug>/export/<format>` | `export_brand` | app.py |
| GET | `/api/export/<format>` | `export_all` | app.py |
| GET | `/api/orders` | `list_orders` | app.py |
| GET | `/api/orders/<int:row_id>/events` | `order_event_history` | app.py |
| POST | `/api/orders/tracking/refresh` | `refresh_order_tracking` | app.py |
| POST | `/api/orders/cancel` | `cancel_order_route` | app.py |
| POST | `/api/orders/return` | `return_order_route` | app.py |
| POST | `/api/orders/update` | `update_order_route` | app.py |
| GET | `/api/orders/export.csv` | `export_orders` | app.py |
| GET | `/api/price-watch` | `list_price_watches` | app.py |
| POST | `/api/price-watch` | `add_price_watch` | app.py |
| DELETE | `/api/price-watch/<watch_id>` | `delete_price_watch` | app.py |
| POST | `/api/price-watch/check` | `check_price_watches` | app.py |
| GET | `/api/price-alerts` | `list_price_alerts` | app.py |
| POST | `/api/price-alerts/read` | `read_price_alerts` | app.py |
| GET | `/api/setup/overview` | `setup_overview_route` | app.py |
| PUT | `/api/setup/profiles/<store>` | `setup_profiles_route` | app.py |
| PUT | `/api/setup/cards` | `setup_cards_route` | app.py |
| PUT | `/api/setup/defaults` | `setup_defaults_route` | app.py |
| PUT | `/api/setup/email` | `setup_email_route` | app.py |
| POST | `/api/setup/signin` | `setup_signin_route` | app.py |
| POST | `/api/setup/signin/check` | `setup_signin_check_route` | app.py |
| GET | `/api/setup/status` | `setup_status_route` — What the app has loaded from the client setup (tools/apply_setup.py): profiles, GST, saved cards, email. | app.py |
| POST | `/api/notifications/test` | `notification_test_route` | app.py |
| GET | `/api/store-rules` | `store_rules_route` | app.py |
| GET | `/api/store-health` | `store_health_route` | app.py |
| POST | `/api/store-health/check` | `store_health_check_route` | app.py |
| GET | `/api/product-details` | `product_details_route` — Live details (offers, delivery, max quantity, colour, specs) from the store's own product page. | app.py |
| GET | `/api/offers/breakdown` | `offers_breakdown_route` — Every price for one product on one store: listed, each bank/cashback offer applied, best, GST credit. | app.py |
| POST | `/api/offers/compare` | `offers_compare_route` — Breakdown for several store listings at once (one per store), read in parallel. | app.py |
| POST | `/api/compare-everywhere` | `compare_everywhere_route` — One click on any product: the same model on all 10 stores, every storage and colour (compare_everywhere.py). | app.py |
| POST | `/api/offers/gst-check` | `offers_gst_check_route` — Flipkart: verify GST invoice availability by a checkout run that stops before payment (no order). | app.py |
| GET | `/api/offers/gst-checks` | `offers_gst_checks_route` | app.py |
| GET | `/api/<path:_path>` | `unknown_api_route` | app.py |
| GET | `/` | `frontend_index` | app.py |
| GET | `/<path:path>` | `frontend_asset` | app.py |
| GET | `/api/automation/<store>/config` | `get_cfg` | unified_automation.py |
| GET | `/api/automation/<store>/status` | `get_st` | unified_automation.py |
| GET | `/api/automation/<store>/screen` | `get_sc` | unified_automation.py |
| GET | `/api/automation/<store>/live-view` | `live_v` | unified_automation.py |
| POST | `/api/automation/<store>/submit-otp` | `sub_otp` | unified_automation.py |
| POST | `/api/automation/<store>/import-cards` | `imp_cards` | unified_automation.py |
| POST | `/api/automation/<store>/launch-browser` | `launch_b` | unified_automation.py |
| POST | `/api/automation/<store>/start` | `start_bot` | unified_automation.py |
| POST | `/api/automation/<store>/bulk/check` | `bulk_check` — Instant check of a bulk plan while the person types: errors, warnings with the store's reason, smart plan. | unified_automation.py |
| POST | `/api/automation/<store>/bulk/start` | `bulk_start` | unified_automation.py |
| GET | `/api/automation/<store>/bulk/status` | `bulk_status` | unified_automation.py |
| POST | `/api/automation/<store>/bulk/pause` | `bulk_pause` | unified_automation.py |
| POST | `/api/automation/<store>/bulk/resume` | `bulk_resume` | unified_automation.py |
| GET | `/api/automation/<store>/bulk/jobs` | `bulk_jobs` | unified_automation.py |
| POST | `/api/automation/<store>/bulk/review` | `bulk_review` | unified_automation.py |
| POST | `/api/automation/<store>/bulk/stop` | `bulk_stop` | unified_automation.py |
| POST | `/api/automation/<store>/approve-final` | `approve_final` | unified_automation.py |
| POST | `/api/automation/<store>/click-place-order` | `click_place_order` | unified_automation.py |
| POST | `/api/automation/<store>/stop` | `stop_bot` | unified_automation.py |
<!-- /GENERATED:routes -->

## Search and compare

| Call | Body / query | Returns |
|---|---|---|
| `POST /api/brands/<slug>/scrape` | `{"query": "samsung galaxy s25"}` | `{"status": "started"}`; poll `GET /api/brands/<slug>/status` (`status`, `count`, `progress`, `result_status`) and read `GET /api/brands/<slug>/products` |
| `POST /api/compare-everywhere` | `{"title": "...", "store": "...", "refresh": false}` | the same model on every store: rows per store with storage variants, colours, prices, best listing, lowest |
| `POST /api/offers/compare` | `{"items": [{"store", "url", "price"}...], "refresh": false}` | bank offers per listing (bank, card, saving, price after, eligibility) + GST invoice availability; cached 15 min |
| `GET /api/offers/breakdown` | `?store=&url=&price=` | one listing's offers and best price |
| `GET /api/product-details` | `?store=&url=&price=` | live product page details |
| `POST /api/offers/gst-check` | `{"store", "url", "title", "account"}` | starts a checkout-page GST check; results in `GET /api/offers/gst-checks` |

## Ordering (per store)

### `POST /api/automation/<store>/start` — one order
```json
{"product_url": "https://...", "product_name": "...", "quantity": 1, "account": 1,
 "payment_method": "cod | upi | cards | emi | netbanking", "upi_id": "", "bank_name": "HDFC Bank",
 "card_index": 0, "card_form_check": false, "gst_number": "", "gst_business_name": "",
 "expected_price": 199, "auto_approve_max_total": null, "confirm_auto_place": false, "rehearsal": false}
```
202 `{"status": "started", "brand": "...", "account": n}`; 400 with the reason (invalid GSTIN, method not offered on
the store, bank missing, dummy card outside card-check mode, card check on Reliance, …); 409 if a run or a bulk
purchase is active for the store.

### `GET /api/automation/<store>/status`
`status`, `current_step`, `progress`, `account`, `current_url`, `screenshot` (data URL), `logs`, `error`,
`notification`, `final_pending` (`label`, `total`, `approval_id`, `price_warning`, `url`), `upi`
(`state`: waiting / paid / failed / expired / stopped, `kind`: upi / bank, `qr` data URL, `amount`, `deadline`,
`order_id`, `detail`).

### `POST /api/automation/<store>/approve-final`
`{"approval_id": "<from final_pending>"}` → the paused click is performed. Stale or replayed ids are refused.

### `POST /api/automation/<store>/stop` — stop the run (before approval nothing is submitted).
### `POST /api/automation/<store>/submit-otp` — `{"otp": "123456"}` for store login OTPs.
### `POST /api/automation/<store>/launch-browser` — open the profile (`{"account": n, "show_browser": true}` for a manual login).
### `GET /api/automation/<store>/config` — profiles (login IDs, default GST), payment methods, cards.

### Bulk
- `POST …/bulk/start`: start fields plus `{"total_units": 10, "units_per_order": 1, "accounts": [1, 2],
  "confirm_bulk": true, "confirm_total_units": "10", "pause_seconds": 5, "rehearsal": false}` → plan with one unit per
  order. Real bulks need both confirmations; rehearsals do not.
- `GET …/bulk/status` (current batch + units), `GET …/bulk/jobs`, `POST …/bulk/pause`, `POST …/bulk/resume`
  (`{"job_id"}`), `POST …/bulk/stop`, `POST …/bulk/review` (`{"job_id", "index", "resolution": "confirmed" |
  "not_placed", "order_id"}` for REQUIRES_REVIEW / SUBMITTED units).

## Orders

| Call | Body / query | Notes |
|---|---|---|
| `GET /api/orders` | `?reveal=1` shows login IDs / addresses in full (audited) | rows + tracking stage/detail, cancel state, `tracking_running` |
| `GET /api/orders/<id>/events` | – | event history of one row |
| `POST /api/orders/tracking/refresh` | – | reads My Orders now (409 while running) |
| `POST /api/orders/cancel` | `{"recorded_at", "store", "confirm": true}` | Flipkart, Amazon, JioMart, Croma; 202 then poll `/api/orders` (`cancel_state`) |
| `POST /api/orders/update` | `{"recorded_at", "store", "order_id" / "status" / …}` | manual correction |
| `GET /api/orders/export.csv` | – | CSV export |

## Price alerts and health

- `GET/POST /api/price-watch` (`{"store", "product_url", "title", "price", "target_price", "min_drop_amount",
  "min_drop_percent", "query"}`), `DELETE /api/price-watch/<id>`, `POST /api/price-watch/check`,
  `GET /api/price-alerts`, `POST /api/price-alerts/read`.
- `GET /api/store-health`, `POST /api/store-health/check`.

## External integrations

The stores expose no public ordering API for this use: ordering drives each store's own website in the signed-in
browser profile (Selenium + Chrome DevTools). Search uses the stores' web pages / product endpoints
(`scraper_registry.py`, `scrapers/`). Payments happen on the store's or bank's own pages (UPI QR, card OTP, bank login).
Email alerts use SMTP (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`) when configured.
