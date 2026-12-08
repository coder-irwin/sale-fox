# Sale-Fox E-Comm Gateway: Audit and 12-Hour Plan

> **Historical document** (6 Dec 2026). It records the state at that time and is kept for history. Current state: [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md), design: [HLD](docs/HLD.md) / [LLD](docs/LLD.md), open items: [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) and [docs/DEVELOPMENT_ROADMAP.md](docs/DEVELOPMENT_ROADMAP.md).

Written 2026-12-05 (Sat), about 19:45. Showcase is Monday 2026-12-07.
Showcase stores: **Amazon, Flipkart, Reliance Digital, JioMart, Croma**.

---

## 1. What we received (everything is in this folder)

| Item | Where | What it is |
|---|---|---|
| `ecommerce-gateway.zip` | unzipped to `ecommerce-gateway/` | The full existing codebase (backend + frontend) |
| `Product Requirements Document (PRD).docx` | root | Client requirements (summarised in section 2) |
| `test_app.py` | root | **New** test file. It replaces `sale-fox-backend-main/test_app.py` and adds a test for the new JioMart URL |
| `scrapers/jiomart_scraper.py` | root/scrapers | the client's JioMart file. It replaces `sale-fox-backend-main/scrapers/brand_scrapers/jiomart/jiomart_scraper.py` |
| `ecommerce-gateway/creds.txt` | zip | The 5 rediffmail IDs plus their password (Flipkart login) |

**GitHub repo `original-developer/ecommerce-gateway`** (cloned to `repo-ecommerce-gateway/`): one commit, 2026-11-24.
It is **older than the zip** (zip files are dated Nov 25–28). The zip has much more work in
`amazon_payment.py` (1073 vs 168 lines), `flipkart_payment.py` (1008 vs 265), `jiomart_payment.py` (277 vs 147) and
`unified_automation.py` (2345 vs 2199). → **Use the zip as the base.** Take only two things from the repo:
its Xiaomi data (fixes the failing test) and its **port 5050** (on this Mac, port 5000 is taken by macOS AirPlay,
and 5050 is already used by another local Python server, so we'll run on a free port such as 5055).

**Difference between the client's JioMart file and the existing one:** only the product URL changes,
`/p/digital/{slug}/{id}` → `/product/{slug}`. The file also has Unix (LF) line endings instead of CRLF.
The new `test_app.py` expects exactly this URL, so the two files go together.

---

## 2. What the client wants (PRD)

1. **Price scraper.** Search a phone, choose all sources or a single store, and get price and bank offers per store. Compare and highlight the lowest. *(The PRD heading says "Bugs Fixing", so this part already exists.)*
2. **Payment gateway / checkout.** Pick the cheapest store and buy using **multiple ready IDs** and **multiple GST numbers**, paying by UPI, COD, Net Banking, Debit Card or Credit Card (cards come from a CSV).
3. **Bulk purchase.** For example 100 units, bought one by one or in sets until the count is reached.
4. **Order tracking dashboard.** An Excel-style table: Order ID, email ID, GST, address, platform, status.
5. **Price-drop alert.** Notify when a price goes down.
6. **Deployment.** The PRD marks this "maybe, not confirmed".

---

## 3. What we have (codebase map)

```
ecommerce-gateway/
├── sale-fox-backend-main/          Flask API on :5000
│   ├── app.py                      routes: /api/brands, /api/brands/<s>/scrape|status|products, /api/products, /api/export
│   ├── scraper_registry.py         10 stores → scraper class + adapter
│   ├── scrapers/brand_scrapers/*   one scraper per store (HTTP/JSON APIs; Amazon uses a parallel "turbo" fetch)
│   ├── automation/
│   │   ├── unified_automation.py   Selenium checkout pipelines: Apple, Croma, Flipkart, generic (Amazon/Reliance/JioMart/Samsung/Vivo)
│   │   ├── payment_systems/*.py    per-store payment step: COD / UPI / cards (+ EMI & netbanking on Croma only)
│   │   └── bulk_quantity.py        sets the cart quantity (cap 10)
│   ├── data/<store>/*.json|csv     last scrape output
│   └── test_app.py                 13 unit tests
└── sale-fox-frontend-main/         React 19 + Vite on :5173 (proxies /api → :5000)
    ├── src/App.jsx                 search, results grid, modals
    ├── src/services/searchService.js   triggers scrape → polls status → loads products
    ├── src/services/offersService.js   HARD-CODED bank offers + cross-store comparison
    └── src/components/SamsungBulkBotModal.jsx  the checkout UI (all stores): profile 1-5, card CSV import, payment method, qty, OTP box, live screen
```

How checkout works: the backend opens a **visible Chrome** with a saved profile
(`~/.sale-fox/chrome-profiles/<store>/account_N`). The UI streams screenshots. OTPs are typed into the UI.
The bot clicks through to the payment step. **It places real orders.**

---

## 4. Verified status (tests run today)

### Unit tests: 12 of 13 pass
- ❌ `test_xiaomi_adapter_uses_existing_catalog_without_network`: Xiaomi's saved data is empty. Not a showcase store.

### Live scrape, query "vivo t4 lite", PIN 110058

| Store | Result | Notes |
|---|---|---|
| JioMart | ✅ 1 product, ₹19,499, 2s | Works. Still on the old URL until the client's file is swapped in |
| Flipkart | ✅ 9 products, 2s | Works |
| Croma | ✅ 5 products, 1s | Works. The same variant appears at ₹16,999 and ₹10,999 (two SKUs, needs a check). Non-fatal CSV save error (`bank_offers` not in fieldnames) |
| Amazon | ✅ 3 products, 7–12s | Works. No `bank_offers` from the scraper; the UI uses a hard-coded list |
| **Reliance Digital** | ❌ **0 products** | **Akamai blocks the scraper: HTTP 403 "Access Denied" on the API and the homepage.** The headless Selenium fallback also returns 0. **Blocker. See decision D1.** |

### Frontend
- ✅ `npm ci` and `npm run build` succeed. The zipped `node_modules` came from another OS and was reinstalled.

---

## 5. Bugs and gaps found (by priority)

### P0: will look wrong or break in the demo
1. **Reliance scraper returns nothing** (403 from Akamai). Decision D1.
2. **Fake prices in the comparison view.** `sale-fox-frontend-main/src/services/offersService.js:1636`: when a store has no matching product, it **invents** a price (`basePrice + [0, 499, -500, 200, -350]`) and sets `inStock: true` (line 1672). So "lowest price" can be fabricated. → Show "Not found" instead.
3. **Bank offers are hard-coded**, not scraped (`offersService.js` `PLATFORM_BANK_OFFERS`, and the JioMart/Reliance scrapers embed static lists). They are fine to demo if labelled "indicative" but must not be presented as live.
4. **the client's JioMart file is not in place yet**, and it has a bug: `urllib.parse.quote` is used but `urllib` is never imported (`jiomart_scraper.py:347`). Products without a slug crash it.
5. **JioMart rating is made up**: missing ratings default to `4.2` (`jiomart_scraper.py:316`).
6. **Backend can't find the frontend build**: `app.py:22` defaults to `../sale-fox-frontend`, but the folder is `sale-fox-frontend-main`. Fix by setting `FRONTEND_DIR` or renaming.

### P1: PRD features missing or partial
7. **Multiple IDs**: profiles account_1…5 exist, but login always uses **one** `AUTOMATION_CUSTOMER_EMAIL` (`unified_automation.py:1405, 1810`). → Map account_N to the Nth rediffmail ID (Flipkart) and to a per-store ID list.
8. **Multiple GST numbers**: GST input exists **only for Croma** (UI `isCroma`). Flipkart is passed `""` (`unified_automation.py:2191`). No GST list per account.
9. **Net Banking**: implemented **only on Croma**. Amazon, Flipkart, JioMart and Reliance offer only COD / UPI / cards.
10. **Bulk 100 units**: the current cap is **10 per order** (`bulk_quantity.py:11`) in a single cart. There's no "repeat N orders one by one / rotate accounts" loop.
11. **Order tracking dashboard**: **does not exist.** Only Flipkart COD appends a row to `~/.sale-fox/orders.csv`. No API, no UI table.
12. **Price-drop alert**: **does not exist** (only an SMTP order email in `dispatch_order_email`).
13. **Deployment**: nothing for the unified app (the Dockerfile is for the legacy Node scraper). The PRD says "not confirmed".

### P2: correctness / hygiene
14. Reliance COD: the XPath includes `or @type='radio'`, so it may click **any** radio button, not COD (`reliance_payment.py:47`). When there's no confirmation it returns `False` (line 72) → the pipeline reports an error even though it already set "awaiting confirmation".
15. Card CSV import: the UI prepends new cards to the old ones, but the backend **replaces** its list, so card indexes can point at the wrong card (`SamsungBulkBotModal.jsx:363`).
16. The zip contains a real Chrome profile `sale-fox-backend-main/reliance_profiles/` (with `Login Data`, `Cookies` etc.) and `creds.txt` with a plaintext password. Keep both out of any repo or shared build.
17. Xiaomi unit test fails (empty data). Not a showcase store.

---

## 6. Plan for the next 12 hours (showcase-first)

| # | Task | Est. | Depends on |
|---|---|---|---|
| 1 | Swap in the client's JioMart file + new `test_app.py`; fix `urllib` import; run tests | 0:15 | - |
| 2 | Remove fake comparison prices → "Not available on this store" | 0:30 | - |
| 3 | Fix `FRONTEND_DIR`, start backend + built UI on one port, demo search "vivo t4 lite", all sources | 0:30 | 1 |
| 4 | **Reliance**: follow decision D1 | 1–2h | D1 |
| 5 | Multi-ID: account_N ↔ ID list (rediffmail for Flipkart) via `.env`/accounts file; show the ID in the UI | 1:30 | D3 |
| 6 | GST for all 5 stores + a GST list to pick from | 1:00 | D3 |
| 7 | **Order tracking**: write every checkout result (time, store, account/email, GST, address, product, qty, method, order ID, status) to `data/orders.csv`; `/api/orders` + Excel-style table + CSV export in the UI | 2:30 | - |
| 8 | Bulk N orders: loop "N orders × qty per order", optionally rotating accounts, stop on first failure, each logged to the orders table | 2:00 | 7, D2 |
| 9 | Price-drop alert: store the last price per product; re-scrape on a timer; in-app alert + optional email | 2:00 | - |
| 10 | Small fixes: Reliance COD radio, card-index mismatch, Croma CSV error | 0:45 | - |
| 11 | End-to-end dry run per store up to the payment page (COD, no final click unless D2 says so) + demo script | 1:30 | 3, 5 |

Order of work: **1 → 2 → 3 → 4 → 7 → 5 → 6 → 8 → 9 → 10 → 11**.
Items 1–3 + 7 are the minimum for a solid showcase. Net Banking for the other 4 stores and deployment come after Monday unless the client insists.

---

## 7. Decisions needed from you / the client

- **D1 – Reliance Digital.** The site blocks automated requests (Akamai 403). Options:
  (a) ask the client / the original developer how they scraped it before (data/reliance is empty in the zip too, so it may never have worked);
  (b) scrape Reliance through the same **visible, logged-in Chrome profile** that checkout already uses;
  (c) show Reliance as "temporarily unavailable" in the demo.
- **D2 – Real orders in the demo?** Checkout **places real orders**. For the showcase, stop at the payment page, or place a COD order and cancel it?
- **D3 – Data needed:** which IDs go with which store (rediffmail = Flipkart only?), the GST numbers, delivery address(es), and test cards/UPI ID if card/UPI flows will be shown. Each store profile also needs **one manual login** (OTP goes to the rediffmail inbox or phone).
- **D4 – Deadline:** is "12 hours" a hand-off to the client tonight/tomorrow morning, or just "ready before Monday"?
