# API documentation (7 Dec 2026)
**Base URL:** `http://127.0.0.1:5077`. All `/api/*` routes need **either**:
- the header `X-SaleFox-Token: <token>` (token in `~/.sale-fox/api_token` or `SALEFOX_API_TOKEN`); or
- the `salefox_session` cookie (set automatically when the dashboard page loads in local mode, or after `/login`).

**Errors:**
- JSON `{"error": "..."}`;
- 401 not authenticated; 403 foreign Origin; 421 unknown Host; 429 rate limited;
- 500 `{"error":"Internal error","request_id":…}`.

## Auth
| Method | Path | Notes |
|---|---|---|
| GET / POST | `/login` | form login with the token (when `SALEFOX_REQUIRE_LOGIN=1`) |
| POST | `/api/logout` | clears the cookie |
| GET | `/health` | `{"status":"healthy"}`, no auth |

## Search & products
| Method | Path | Body / query | Returns |
|---|---|---|---|
| GET | `/api/brands` | – | the 10 stores, with names and status |
| POST | `/api/brands/<slug>/scrape` | `{"query":"vivo t4 lite"}` | starts a job (202) |
| GET | `/api/brands/<slug>/status` | – | `status, progress, message, result_status, result_reason, checked_at` |
| GET | `/api/brands/<slug>/products` | – | normalised products (with provenance) |
| GET | `/api/products` | – | all stores' last results |
| GET | `/api/brands/<slug>/export/<json\|csv>`, `/api/export/<format>` | – | file download |
| GET | `/api/product-details?store=&url=` | – | live details (delivery, stock, offers text) |

## Offers & GST
| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/api/offers/breakdown?store=&url=&listed=` (`price=` also accepted) | – | `{offers[], best{price,saving,bank,eligibility,explanation}, gst, fetched_at, source}` |
| POST | `/api/offers/compare` | `{"items":[{"store","url","price"}]}` (first 8 used, 5 in parallel) | one breakdown per item; non-ordering stores → listed only |
| POST | `/api/offers/gst-check` | `{"store","url"}` | starts a checkout probe that stops before payment |
| GET | `/api/offers/gst-checks` | – | recorded GST check results |
| GET | `/api/payment-systems` | – | payment methods per store |

## Checkout automation (per store: `/api/automation/<store>/…`, stores amazon, flipkart, croma, jiomart, reliance, samsung, apple, vivo)
| Method | Path | Body | Notes |
|---|---|---|---|
| GET | `config` | – | profiles (masked), payment methods, cards (label / last4 only) |
| GET | `status` | – | engine state incl. `final_pending.approval_id` |
| GET | `screen`, `live-view` | – | latest screenshot / live view page |
| POST | `start` | `{url, product_name, quantity, account, payment_method (cod\|upi\|netbanking\|cards), upi_id?, bank_name?, gst_profile?, card_form_check?, expected_price?}` | 409 if busy; validated |
| POST | `submit-otp` | `{"otp":"123456"}` | operator-entered code |
| POST | `approve-final` | `{"approval_id":"…"}` | **one-time**; wrong / missing → 409 |
| POST | `stop` | – | stops the run (nothing clicked) |
| POST | `click-place-order` | – | **retired → 410** |
| POST | `import-cards` | CSV upload | keeps label / brand / last4 only for real cards |
| POST | `launch-browser` | `{account}` | opens the profile for manual sign-in |
| POST | `bulk/start` | `{…start fields, total_units, units_per_order, accounts[], confirm_bulk: true, confirm_total_units: <same number>, pause_seconds?}` | creates a bulk job; both confirmations required |
| GET | `bulk/status`, `bulk/jobs` | – | current job + units; recent jobs |
| POST | `bulk/pause`, `bulk/resume` (`{job_id?}`), `bulk/stop` | – | 409 when no job |
| POST | `bulk/review` | `{job_id, index, resolution: confirmed\|not_placed}` | only REQUIRES_REVIEW units |

## Orders
| Method | Path | Notes |
|---|---|---|
| GET | `/api/orders` | masked summary; `?reveal=1` full values (audited) |
| GET | `/api/orders/<row_id>/events` | event history |
| POST | `/api/orders/tracking/refresh` | re-read My Orders |
| POST | `/api/orders/cancel` | `{store, recorded_at, confirm: true}`; result verified on the store (202) |
| POST | `/api/orders/update` | `{store, recorded_at, order_id?, status?, status_title?, details?}` manual correction (event logged) |
| GET | `/api/orders/export.csv` | CSV (formulas neutralised; contains personal data) |

## Price watch & alerts
| Method | Path | Body |
|---|---|---|
| GET / POST | `/api/price-watch` | POST `{store, url, title, price, target_price?, min_drop_amount?, min_drop_percent?}` |
| PATCH | `/api/price-watch/<id>` | any of the three conditions (null clears) |
| DELETE | `/api/price-watch/<id>` | – |
| POST | `/api/price-watch/check` | check now (all or `{id}`) |
| GET | `/api/price-alerts` | notification history |
| POST | `/api/price-alerts/read` | mark read |

## Store health
`GET /api/store-health`, `POST /api/store-health/check`.

## Example
```bash
T=$(cat ~/.sale-fox/api_token)
curl -s -H "X-SaleFox-Token: $T" -X POST http://127.0.0.1:5077/api/brands/flipkart/scrape \
     -H 'Content-Type: application/json' -d '{"query":"samsung galaxy f07"}'
curl -s -H "X-SaleFox-Token: $T" http://127.0.0.1:5077/api/brands/flipkart/products | jq '.[0]'
```
