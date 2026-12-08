# Monday showcase: demo guide

> **Historical document** (7 Dec 2026). It records the state at that time and is kept for history. Current state: [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md), design: [HLD](docs/HLD.md) / [LLD](docs/LLD.md), open items: [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) and [docs/DEVELOPMENT_ROADMAP.md](docs/DEVELOPMENT_ROADMAP.md).

Everything runs locally on this Mac. **Checkout places REAL orders**: read section 4 before the demo.

---

## 1. Start the app (2 minutes before the demo)

```bash
cd ~/"e-comm automation"
./tools/run_app.sh          # add --build if the frontend code changed
```
Open **http://127.0.0.1:5077** in Chrome. Health check: http://127.0.0.1:5077/health should say `healthy`.
If the port is busy: `PORT=5088 ./tools/run_app.sh` and open that port instead.

**Warm up once before the client arrives:** search **"vivo t4 lite"**, and open **Store Health → Check now** (all 4 live stores should be OK; Reliance shows Failing).

---

## 2. Demo script (about 12 minutes)

| # | Show | Do | Say |
|---|---|---|---|
| 1 | **Search all stores** | Big search box: **vivo t4 lite** → "Search All 7 Stores" | "One search goes to every store's own search, live." Chips: Amazon 3, Flipkart 9, Croma 5, JioMart 1. |
| 2 | **Honest status** | Hover the red **Reliance Digital (Blocked by site)** chip | "Reliance blocks automated access right now; we show that instead of fake prices." |
| 3 | **Any product** | Search **hp victus laptop**, then **sony bravia 55 inch tv** | "Not only phones: laptops, TVs, earbuds, monitors, on all 4 live stores." |
| 4 | **Exact model only** | Paste a full title, e.g. *Acer Nitro ED340CUR J0 34-inch UWQHD Curved Gaming Monitor \| 3440x1440 \| 120Hz* | "Only that exact model comes back (Amazon ₹20,999, Flipkart ₹27,499), not other monitors." |
| 5 | **Live offers & details** | On a Flipkart card: **Check live** | "Read live from the product page: delivery date, seller, colour, model, stock, and the store's real bank offers with validity." (Flipkart shows ~12 offers; Amazon shows Cashback / EMI / Bank offers + delivery date; JioMart shows max quantity per order.) |
| 6 | **Compare** | Same popup → **Cross-Platform Price Comparison** | "Same model and same storage only. 'Not found' where a store has no such listing." |
| 7 | **Price-drop alert** | Click **♡** on a card → sidebar **Price Alerts** → **Check prices now** | "Re-checked every 30 minutes; banner when the price falls." Remove the watch afterwards. |
| 8 | **Store Health** | Sidebar **Store Health** | "Every 6 hours each store gets a real test search; if a website changes or blocks us, it turns red here and we get an alert." |
| 9 | **Checkout setup** | Flipkart card: **Start store checkout** | Show the 5 Flipkart IDs on profiles 1-5, GST field (invalid GSTIN refused), payment methods. **Don't press Launch/Start unless you decided to (section 4).** |
| 10 | **Bulk buying** | Scroll to **📦 Bulk purchase**: 25 total, 10 per order, profiles 1+2 | Plan "3 orders (10, 10, 5)", tick box + typed total. "Stops at the first unconfirmed order." **Don't press Start.** |
| 11 | **Order tracking** | Sidebar **Orders** | "Every checkout run: order ID, email ID, GST, address, store, status, batch. Export to Excel." (Empty until real orders are placed.) |

---

## 3. Don't do this in the demo

- ❌ Don't click **Login** or **Cart** in the header: they do nothing.
- ❌ Don't click the **Xiaomi Mi** filter: it has no data.
- ℹ️ Apple, Oppo and Vivo stores are hidden (typed-in catalog prices). Vivo/Apple/Oppo *phones* sold on Amazon, Flipkart, Croma or JioMart show normally. To show those stores again: remove their ids from `HIDDEN_STORES` in `ecommerce-gateway/sale-fox-frontend-main/src/services/scrapersConfig.js`, then `./tools/run_app.sh --build`.

---

## 4. Real checkout: only if you decided to

Before the demo, for each store you'll use:
1. Put the login IDs (and default GST) in `ecommerce-gateway/sale-fox-backend-main/accounts.json` (Flipkart's 5 rediffmail IDs are already there).
2. In the checkout popup press **Launch browser profile** for that profile and **log in once by hand** (OTP goes to that email/phone).
3. Use **Cash on Delivery** for a demo order and cancel it on the store afterwards.

Details: `PAYMENT_GATEWAY_STATUS.md`.

---

## 5. Known limits (say these if asked)

| Area | Status |
|---|---|
| Reliance Digital | Blocked by the site (HTTP 403) |
| Croma live details | Croma loads offers/delivery with JavaScript: "Not available" in the live panel (search prices work) |
| Delivery dates | For the store's default location (no PIN sent yet) |
| Max quantity | Shown only where the store exposes it (JioMart); Amazon/Flipkart pages don't |
| GST on checkout page / Net Banking | Croma only |
| Bulk buying | Tested with fake checkouts only; no real multi-order run yet |
| Apple / Oppo / Vivo / Xiaomi stores | Hidden or empty (not live data) |

---

## 6. If something goes wrong

| Problem | Fix |
|---|---|
| Page won't load | Run `./tools/run_app.sh` again; check `logs/backend.log` |
| A store chip says "Busy, try again" | A previous search is still running; wait 10 s and search again |
| "Port … already in use" | `PORT=5088 ./tools/run_app.sh` |
| Live details say "Could not read the product page" | The store was slow; close and reopen the popup (results are cached 10 min) |
| Checkout window stuck | Popup → **Stop**; close that Chrome window |

Tests: `cd ecommerce-gateway/sale-fox-backend-main && .venv/bin/python -m unittest test_*.py` (101 tests, 100 pass; the Xiaomi test needs data that doesn't exist).
