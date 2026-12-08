# Scalefox (Sale-Fox) — High-Level Design

Updated 9 Dec 2026 from the code in `ecommerce-gateway/`. Every component named here exists in that tree.

## 1. Purpose

One local web app that lets an operator (the client's buying team):

1. search a product on 10 Indian stores at once and compare every listing, colour, storage, bank offer and GST
   invoice availability;
2. order it on the 5 ordering stores (Amazon, Flipkart, JioMart, Croma, Reliance Digital) with a bot that drives
   the store's own website in the operator's signed-in browser profiles;
3. buy in bulk: N units split into orders of K units, rotated over several store accounts;
4. track, cancel and audit every order, and get price-drop alerts.

The bot never pays on its own: every order stops at the store's final button until a person approves it in the
dashboard, and every payment (UPI QR scan, card OTP, bank login) is done by the person.

## 2. Context

```
 Operator (browser) ──HTTP──▶ Flask app (127.0.0.1:5077) ──▶ SQLite (orders, bulk jobs, prices, alerts, audit)
        ▲                         │
        │ live view / QR /        ├──▶ Search & compare: store websites / product APIs (10 stores)
        │ approval bar            └──▶ Checkout automation: Selenium → Chrome, one profile per store account
        │                                   (background headless, or a visible window on the second screen
        └───────────────────────────────────  when a person must log in / enter an OTP)
 Person's phone (UPI app, bank OTP) ──────▶ store / bank pages (never through the app)
```

Everything runs on one Mac. The signed-in Chrome profiles (`~/.sale-fox/chrome-profiles/<store>/account_N`) are the
store sessions; the app stores no store passwords.

## 3. Components

| Component | Code | Responsibility |
|---|---|---|
| Web UI | `sale-fox-frontend-main/src` (React + Vite, built to `dist/`, served by Flask) | Search, compare, order window (single + bulk), Orders, Price Alerts, Store Health, Settings |
| API server | `sale-fox-backend-main/app.py`, `security.py` | REST API, auth token / session cookie, Host/Origin checks, rate limits, background schedulers |
| Search | `scraper_registry.py`, `scrapers/`, `product_query.py`, `product_identity.py` | Parallel search on 10 stores, product identity (brand/model/storage/colour), relevance ranking |
| Compare & offers | `compare_everywhere.py`, `price_breakdown.py`, `product_details.py` | Same model on every store; bank offers with conditions; GST invoice availability |
| Checkout automation | `automation/unified_automation.py` | One `AutomationEngine` per store: browser profile, cart, address, GST, payment step, result |
| Payment steps | `automation/payment_systems/*` | Store-specific payment pages (COD, UPI QR, cards, net banking) |
| Approval guard | `automation/review_guard.py` | Intercepts any click on a final button ("Place order", "Pay ₹…", "Generate QR code", …) and waits for approval |
| Payment watcher | `automation/upi_watch.py` | After approval: shows the store's QR in the UI and watches the store page for paid / failed / expired |
| Bulk runner | `automation/bulk_runner.py`, `automation/bulk_quantity.py` | Bulk plans, account rotation, idempotent units, pause/resume/stop, rehearsal mode |
| Accounts & GST | `automation/accounts.py` (`accounts.json`, git-ignored) | Login ID and default GSTIN per store profile; GSTIN validation |
| Order log | `automation/order_log.py`, `db.py` | Every run recorded with store, profile, GST, amount, order ID, status, event history |
| Tracking | `order_tracking.py` | Reads each store's My Orders (every 3 h / on demand) |
| Cancellation | `order_cancel.py` | Cancels an order on Flipkart, Amazon, JioMart or Croma from the dashboard, verified on the store |
| Price alerts | `price_watch.py` | Watched products re-checked every 30 min; drop alerts |
| Store health | `store_health.py` | Real test search + product page per ordering store every 6 h |
| OTP mailbox | `otp_mailbox.py` | Reads Flipkart login OTPs from the account's rediffmail inbox |

## 4. Key flows

**Search → compare.** `POST /api/brands/<slug>/scrape` per store (the UI starts all 10 in parallel) → listings are
grouped into one card per product → `POST /api/compare-everywhere` finds the same model on every store →
`POST /api/offers/compare` reads bank offers and GST availability (cached 15 min).

**Single order.** `POST /api/automation/<store>/start` → engine opens the profile, empties the cart of other items,
adds the product, sets quantity, address (delivery PIN 110058 by default), GST, payment method → the approval guard
pauses at the final button (`final_pending` in `/status`, with the store's own total) → the person presses Approve
(`/approve-final` with the one-time `approval_id`) or Stop → result read from the store page (order ID) → order log.
UPI / bank / card results go to the payment watcher, which marks the order Confirmed only when the store shows it.

**Bulk.** `POST /api/automation/<store>/bulk/start` with total units, units per order and profiles → the plan is
persisted (`bulk_jobs`, `bulk_items`) → each unit runs the single-order flow on its profile, each approval shown in
the UI → a paid UPI order continues automatically; failures stop or pause the batch; rehearsal stops every unit at its
final step.

**After the order.** Tracking reads My Orders; Cancel runs the store's own cancel flow and verifies it; price watches
and store health run on schedules.

## 5. Safety design (why the bot cannot buy by itself)

1. Approval guard on every final click (button text, element under the pointer, keyboard Enter, scripted clicks),
   plus explicit `confirm_final()` for clicks without "pay" wording (Croma's bank tile, JioMart's
   "Pay cash on delivery" on its cart page, Reliance "Pay Now").
2. Approval needs the one-time `approval_id` shown with the store's total; a price-jump warning is shown when the
   checkout total is far above the searched price.
3. Fail-closed checks before payment: right product and quantity in the cart, delivery address, GSTIN on the order.
4. Payment secrets stay with the person: UPI PIN, card OTP and bank login happen on the store/bank page; card
   numbers are only typed from the operator's own configured cards (test runs use "card check", which stops at the
   card form).
5. Bulk is idempotent: each unit has an idempotency key; an approved-but-unconfirmed unit is never retried
   automatically (REQUIRES_REVIEW).

## 6. Deployment

Single Mac (`tools/run_app.sh`): builds the UI, starts Flask on 127.0.0.1:5077 with background Chrome profiles; a
visible window opens on the configured second screen only for steps a person must do (bank login, OTP, manual login).
`Dockerfile` / `docker-compose.yml` run the API only (no store browsers). Hosting for remote access is not decided.

## 7. Store coverage

| Store | Search | Compare/offers | Order | Bulk | GST | Track | Cancel |
|---|---|---|---|---|---|---|---|
| Amazon | ✅ | ✅ | ✅ | ✅ | needs Amazon Business | ✅ | ✅ |
| Flipkart | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| JioMart | ✅ | ✅ | ✅ | ✅ | ✅ (GST register check) | ✅ | ✅ |
| Croma | ✅ | ✅ | ✅ (no COD) | ✅ | ✅ | ✅ | ✅ |
| Reliance Digital | ✅ | ✅ | ✅ (no COD on low-value items) | ✅ (1 account) | blocked by Reliance's GST check | ✅ | – |
| Samsung, Apple, vivo | ✅ | ✅ | code exists, no accounts | – | – | – | – |
| OPPO, Mi | ✅ | ✅ | – | – | – | – | – |

Details per store: `docs/STORE_INTEGRATIONS.md`. Module internals: `docs/LLD.md`. Endpoints: `docs/API_DOCUMENTATION.md`.
