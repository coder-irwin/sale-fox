# Change log (local only, no GitHub/cloud)

## 2026-12-09
- Recording with real orders on the 5 stores; live fixes (JioMart COD cart + confirm, approval total, order IDs,
  Reliance Pay Now, Amazon UPI false paid, UI polling for new runs / bulk order 2, late buttons, Flipkart cancel timing).
- Dashboard cancel for JioMart and Croma; one automatic cancel retry; JioMart tracking of JM… orders.
- Documentation rewritten from the code; API table and database schema generated (`tools/gen_api_doc.py`, `db.py`).
- Recordings and evidence screenshots excluded from publishing; sanitized publish + CI success.

Working copy: `ecommerce-gateway/` (unzipped from client's `ecommerce-gateway.zip`, which stays untouched as the pristine original).
Originals of every edited file are in `backups/original/`.

---

## Step 1a: the client's JioMart scraper + new tests (2026-12-05 ~19:55)

| File | Change | Backup |
|---|---|---|
| `sale-fox-backend-main/scrapers/brand_scrapers/jiomart/jiomart_scraper.py` | Replaced with the client's file (sha1 `8d705c75…`); product URLs now `/product/{slug}`. **+1 line:** `import urllib.parse` (missing import → crash when a product has no slug). | `backups/original/jiomart_scraper.py.orig` |
| `sale-fox-backend-main/test_app.py` | Replaced with the new `test_app.py` (sha1 `607ab5aa…`); adds a JioMart URL test. Unchanged otherwise. | `backups/original/test_app.py.orig` |

**Verified:**
- pyflakes: clean
- Unit tests: 13/14 pass. The only failure is the known Xiaomi test (empty Xiaomi data; not a showcase store)
- Live: "vivo t4 lite" → ₹19,499; "iphone 15" → ₹74,900; product URL opens (HTTP 200)
- A product with no slug now falls back to a search URL instead of crashing

**Undo:** `cp backups/original/jiomart_scraper.py.orig ecommerce-gateway/sale-fox-backend-main/scrapers/brand_scrapers/jiomart/jiomart_scraper.py` (same for `test_app.py`).

---

## Step 1b: run the app locally (no code changes) (2026-12-05 ~20:00)

Ports: 5000 = macOS AirPlay, 5050 and 5055 = other local Python servers (left alone). **App runs on 5077.**

```bash
cd "ecommerce-gateway/sale-fox-backend-main"
PORT=5077 HOST=127.0.0.1 FRONTEND_DIR="$(cd ../sale-fox-frontend-main && pwd)" .venv/bin/python app.py > ../../logs/backend.log 2>&1
# open http://127.0.0.1:5077
```

**Verified:** `/health` OK, 10 brands listed, built UI served at `/`. A JioMart scrape through the API
(same call the UI makes) completed with 1 product, ₹19,499, new `/product/` URL.
Side effect: `data/jiomart/jiomart_products.json|csv` now hold this latest scrape (normal app behaviour; originals in the zip).
Logs: `logs/backend.log`.

---

## Step 2: price comparison shows only real scraped prices (2026-12-05 ~20:30)

| File | Change |
|---|---|
| `frontend/src/services/offersService.js` | `getCrossPlatformComparison`: **removed invented prices** (`basePrice + [0,499,-500,200,-350]`) and the hard-coded `inStock: true`. A store without a scraped listing now shows **"Not found"** (with a search link), and only real listings can be "Lowest". Picks the cheapest in-stock real match per store. Bank savings only count if the offer is **eligible** (before, an ineligible offer's discount could still be subtracted). Added the fields the product page expected (`listedPriceFormatted`, `storeIcon`, `productUrl`, `bankDiscountFormatted`); that table's price column used to be blank. |
| same file | **Bug fix:** model matching was case-sensitive ("vivo T4 Lite" ≠ "Vivo T4 Lite"), so most cross-store matches failed and fell back to fake prices. Now case-insensitive, and "64 GB" (with a space) is stripped too. **New `isSameModel`:** "T4" no longer matches "T4 Lite", "iPhone 15" ≠ "15 Pro", "S24" ≠ "S24 Ultra". |
| `frontend/src/App.jsx` | Removed the 6 **hand-written "Flipkart" products** (e.g. iPhone 15 at ₹65,999) that were mixed into real results and used in comparisons. |
| `frontend/src/components/BankOffersAndComparisonModal.jsx` | Handles "Not found" rows; banner says how many stores had real data; shows which listing was matched; removed the made-up `25499` price fallback. |
| `frontend/src/components/ProductInfo.jsx` | Removed the made-up `25499` price and **₹1,000 savings** fallbacks; shows "No bank offer applies" when none is eligible. |

Backups: `backups/original/{offersService.js,App.jsx,BankOffersAndComparisonModal.jsx,ProductInfo.jsx}.orig`

**Verified:**
- `tools/test_comparison.mjs`: 21/21 pass (no invented prices, lowest only among real listings, variant safety, real data from the running backend)
- Real data example: Galaxy M07 matched on Flipkart ₹12,199 / Amazon ₹11,999 (lowest) / Samsung ₹12,999; other stores "Not found"
- `npm run build` OK; the served bundle no longer contains the fake products
- oxlint: no new issues (the modal's 11 `rules-of-hooks` errors were already in the original, from an early `return` before hooks)

**Still true (to address later):** bank offers are a static list in code, not scraped. The effective price is "indicative".

---

## Step 3: Reliance reports "blocked" instead of a silent "0 products" (2026-12-05 ~20:45)

| File | Change |
|---|---|
| `backend/scrapers/brand_scrapers/reliance/reliance_scraper.py` | Counts HTTP 403 answers (`_note_block`) on the 3 fetch paths. If nothing was scraped **and** the site answered 403, the job now fails with: *"Reliance Digital blocked automated access (HTTP 403)… this does NOT mean the product is unavailable"*. The UI already shows per-store errors, so this appears next to Reliance. No change to how requests are made (no bot-protection bypass). |
| `tools/run_app.sh` | New: one command to start the app on :5077 (`--build` rebuilds the UI first). |

Backup: `backups/original/reliance_scraper.py.orig`

**Verified:** offline: blocked → error; empty-but-allowed → `[]` with no error; working site → products. Live via API: job `status: error` with the message above. Backend tests: 13/14 (same known Xiaomi failure).

**Reliance still has no prices.** Needs decision D1 (ask the original developer how it was scraped before / use the logged-in browser / mark unavailable).

---

## Step 4: Order tracking dashboard (PRD) (2026-12-05 ~21:15)

| File | Change |
|---|---|
| `backend/automation/order_log.py` | **New.** Appends one row per checkout run to `backend/data/orders/orders.csv` (thread-safe). Columns: time, platform, account, email ID, GST, address, product, URL, qty, payment method, **order ID** (auto-extracted: Flipkart `OD…`, Amazon `123-1234567-1234567`, `RD…`, `JM…`, `CR…`), status, details, card last 4. Excel export neutralises formula-like text (`=…`). |
| `backend/automation/unified_automation.py` | `AutomationEngine.run_context` (set when a checkout starts: account, product, URL, qty, payment method, GST). `record_order()` is called from **`finish_flow`** (end of every store's payment step) and **`handle_pipeline_error`** (failed / stopped), once per run, and never raises. Covers all 8 checkout stores without touching each payment file. Statuses: Confirmed / Awaiting confirmation / Awaiting UPI payment / Not placed / Failed / Stopped. |
| `backend/app.py` | `GET /api/orders` (newest first) and `GET /api/orders/export.csv` (UTF-8 with BOM so Excel shows ₹ correctly). |
| `backend/test_orders.py` | **New**, 6 tests (no browser, no orders). `test_app.py` left exactly as the client sent it. |
| `frontend/src/components/OrdersPage.jsx` + `.css` | **New** "Order Tracking" page: Excel-style table, totals (confirmed / awaiting / failed), filter by platform & status, search, auto-refresh every 10 s, **Export to Excel (CSV)** button. |
| `frontend/src/components/Sidebar.jsx`, `App.jsx` | "Orders" item in the sidebar (Account section) → the page. |

Backups: `backups/original/{unified_automation.py,app.py,Sidebar.jsx}.orig` (App.jsx backup from Step 2).

**Verified:** `test_orders.py` 6/6; `test_app.py` 13/14 (same known Xiaomi failure); pyflakes: no new warnings (3 were already there); oxlint: one false-positive warning on the new page; build OK; live `/api/orders` → `{"count":0}`, export downloads `orders.csv` with headers. **The real log is empty because no real order has been placed.**

**Note:** login email in the log comes from `AUTOMATION_CUSTOMER_EMAIL` until Step 5 (per-account IDs) is done.

---

## Step 5: Multiple IDs + GST per profile (PRD) (2026-12-05 ~21:45)

| File | Change |
|---|---|
| `backend/accounts.json` | **New, local only** (added to `.gitignore`). Login ID + default GST for profiles 1-5 per store. Flipkart = the 5 rediffmail IDs from the client. Amazon/Croma/JioMart/Reliance empty, waiting for IDs. **No passwords** (stores use OTP). |
| `backend/automation/accounts.py` | **New.** Loads + validates the file (account 1-5, email format, **GSTIN format**), `account_for()`, `profiles_for()`. |
| `backend/automation/unified_automation.py` | `engine.login_email()`: the profile's ID, falling back to `AUTOMATION_CUSTOMER_EMAIL`. Used at all 3 login points (Flipkart, Croma, generic Amazon/JioMart/Reliance) instead of one global email. `/start` resolves the profile, uses its default GST unless one is typed, and **rejects an invalid GSTIN with HTTP 400 before any browser opens**. `/config` returns `accounts` (5 slots). The login ID and GST go into the order log. |
| `backend/.gitignore` | + `accounts.json`, `data/orders/` |
| `backend/test_accounts.py` | **New**, 10 tests. `test_orders.py` now sets its file paths per test, so suites can run together. |
| `frontend/.../SamsungBulkBotModal.jsx` (checkout screen) | Profile cards show the configured ID/GST. The **GST field is shown for every store** (was Croma-only), pre-filled with the profile's default, uppercased, max 15 chars. The hint says plainly that GST is **typed into the store's checkout page only on Croma**; for the others it is recorded with the order. |

Backups: `backups/original/{SamsungBulkBotModal.jsx,backend.gitignore}.orig`

**Verified:** all suites together, in both orders: 30 tests, 29 pass (known Xiaomi). Live: `/config` lists the 5 Flipkart IDs; invalid GST → 400 and the engine stays idle; order log still empty. Lint: no new issues. Build OK.

**Important for real use:** each Chrome profile keeps its own login. Profile N must be signed in **once** with ID N (OTP goes to that rediffmail inbox). If a profile is already signed in as someone else, the run uses that session.

---

## Step 6: Bug fixes (2026-12-05 ~22:15)

| Fix | File | Problem → change |
|---|---|---|
| A | `backend/automation/payment_systems/reliance_payment.py` | COD XPath matched **any radio** (`or @type='radio'`) and any label containing "COD" (e.g. "Apply coupon **COD**E"). **If no COD option was found it still clicked "Confirm Order"**, submitting whatever method was selected. Now only real COD controls match; if none is found it stops with "Nothing was submitted". It also returned `False` for "awaiting confirmation", which made the run show as an error; it now returns `True` like the other stores. |
| B | `frontend/.../SamsungBulkBotModal.jsx` | CSV card import **prepended** new cards to the old list, but the backend **replaces** its list, so `card_index` could charge a different card than the one highlighted. The UI now shows exactly the imported list. |
| C | `backend/scrapers/brand_scrapers/croma/croma_scraper.py` | CSV writer had a fixed column list; the extra `bank_offers` key made it fail on row 1 → **header-only CSV** + error in log. Added `extrasaction="ignore"`. (Inside the app the data was already re-saved correctly by `app.py`; standalone runs lost the CSV.) |
| D | not applied | See "Xiaomi" below. |

New test file: `backend/test_bugfixes.py` (8 tests). The Reliance XPath is checked against real HTML with `lxml` (installed into the backend `.venv`).
Backups: `backups/original/{reliance_payment.py,croma_scraper.py}.orig` (SamsungBulkBotModal backup from Step 5).

**Proof the bugs were real (run against the original code):**
- A: on a page **without** COD, the old XPath matched `Apply coupon CODE`, the UPI radio and the card radio
- C: the original `_save_results` logged the error and wrote **0 CSV rows**

**Verified:** 38 backend tests, 37 pass (known Xiaomi). Lint clean. UI build OK. Live Croma scrape via API → 5 products, CSV has 5 rows, no save error.

**Xiaomi (decision needed, not changed):** `scrapers/xiaomi/xiaomi_scraper.py` does **not scrape**: it only re-reads `data/xiaomi/xiaomi_products.json`, and if the search matches nothing it returns **every** phone in the file. the original developer's repo has a 10-phone file dated Nov 24. Copying it would make the test pass but show **stale prices for any search**, so it stays empty. Options: build a real Xiaomi scraper, or hide Xiaomi from "All sources".

---

## Step 7: Price-drop alerts (PRD 3.4) (2026-12-05 ~23:00)

**How it works:** ♡ on a product card → the product is watched (store, product link, price). A background checker (every **30 min**, `PRICE_WATCH_INTERVAL_MIN`; `0` = off) re-runs that store's **real scraper**, finds the **same listing by its link** (Amazon by ASIN, Flipkart by page + `pid` variant; tracking parameters ignored), or by exact title if the link changed. If the price fell → alert (old → new, ₹ and %, "target reached" flag). Shown as a **banner across the app** + on the **Price Alerts** page, and emailed if SMTP env vars are set. If the product isn't found or the store blocks the request (Reliance 403), that is shown as an error and **no price is changed or invented**. Other variants/products are never used.

| File | Change |
|---|---|
| `backend/price_watch.py` | **New.** Watch list + alerts as JSON in `backend/data/price_watch/` (git-ignored); checking; one check run at a time; scheduler. Refuses search-page links (not unique per product). |
| `backend/app.py` | `GET/POST /api/price-watch`, `DELETE /api/price-watch/<id>`, `POST /api/price-watch/check` (runs in background), `GET /api/price-alerts`, `POST /api/price-alerts/read`. Scheduler starts only when the app is run (not in tests). |
| `backend/scraper_registry.py` | Croma engine no longer writes `data/croma/*` itself (same as the existing JioMart/Reliance handling); `app.py` saves search results. Stops price checks overwriting the Croma catalog. |
| `backend/test_price_watch.py` | **New**, 16 tests (fake scraper). |
| `frontend/src/services/priceWatchService.js` | **New.** API calls. Its own store detection, because `offersService.normalizeChannelKey` silently returns `"jiomart"` for unknown stores. |
| `frontend/.../ProductCard.jsx` | ♡ (did nothing before) now turns on a price alert and shows the result/error under it. |
| `frontend/.../WishlistPage.jsx` | Empty placeholder → **Price Alerts** page: drops (new ones highlighted, mark all read), watched products (added at / last / lowest / last checked / status), Remove, **Check prices now**. |
| `frontend/src/App.jsx`, `Sidebar.jsx` | Green "🔔 Price drop…" banner (polled every 60 s and on page change); sidebar "Wishlist" → "Price Alerts". |

Backups: `backups/original/{scraper_registry.py,ProductCard.jsx,WishlistPage.jsx}.orig`

**Verified:**
- 54 backend tests, 53 pass (known Xiaomi). Lint: no new issues. Build OK.
- **Real check on 4 stores** (JioMart, Flipkart, Croma, Amazon; scratch folder, deleted): each product found again by link, same price, 0 false alerts.
- **Live via API:** watched a real Flipkart Galaxy S25 saved at ₹57,999 (Nov 28). Live check found the same listing at **₹59,499 (price went up) → correctly no alert**. Test watch removed afterwards, so the list is empty.

---

## Step 8 (overnight, Task 1): bank offers labelled "indicative"; unverified claims removed

Bank offers come from a hard-coded list in `offersService.js`, not from the stores, so the UI no longer calls them "authentic"/"live".

| File | Change |
|---|---|
| `BankOffersAndComparisonModal.jsx` | Subtitle: "Scraped store prices • N bank offers from a saved list (indicative; confirm on the store)". "Get at ₹X with Big Savings!" → "About ₹X after the best bank offer (indicative)", or "No bank offer applies". "Effective Price" → "(indicative)". **Removed** the "Lowest EMI ₹X/mo × 24m" line (price ÷ 24, not a real EMI offer) and the hard-coded "⚡ Fast Delivery Available" pill. The comparison banner notes that prices are scraped and offers indicative. |
| `ProductInfo.jsx` | "(indicative)" on the effective price; "Active Bank Offers" → "Bank Offers… (indicative: confirm on the store)"; removed "authentic". |
| `ProductCard.jsx` | "Eff:" was shown even when the offer was **not eligible** (min order not met), i.e. a discount that doesn't apply. Now shown only for an eligible offer, as "Eff*" with an "indicative" tooltip. |

Verified: build OK; comparison tests 21/21; old wording gone (grep); lint 0 on ProductInfo/ProductCard (modal's 11 are the pre-existing hook errors → Task 3).

---

## Step 9 (overnight, Task 2): no more invented ratings / delivery / seller claims

Four places gave products a **made-up rating**: JioMart scraper **4.2**, Reliance scraper **4.3**, UI transform **"4.3/5"** for *every* store, product page **"4.4/5"** (labelled "Verified Customer Ratings"). The live JioMart API returns `0.0` for "not rated", so before this fix every JioMart phone showed 4.2 ★.

| File | Change |
|---|---|
| `backend/.../jiomart/jiomart_scraper.py` (the client's file) | missing or 0 rating → `None` (was 4.2) |
| `backend/.../reliance/reliance_scraper.py` | missing or 0 rating → `None` (was 4.3) |
| `frontend/src/services/searchService.js` | rating "" instead of "4.3/5"; delivery fallback "In stock"/"Currently unavailable" instead of "Express Delivery Available"; seller fallback = store name instead of "X Official Store" (real seller text is still used when scraped) |
| `frontend/.../ProductCard.jsx` | shows "No rating" when there is none; delivery line only when there is text |
| `frontend/.../ProductInfo.jsx` | "No rating" instead of "4.4/5"; "Verified Customer Ratings" → "Store rating" (only when present) |

Backup: `backups/original/searchService.js.orig` (others backed up earlier).
Effect on filters: "min rating" now excludes unrated phones instead of letting them through on a fake 4.3.

**Verified:** `test_bugfixes.py` 10/10 (incl. 0.0 → None); **live JioMart ratings now `[None]`** (were 4.2); lint: no new issues (2 old unused-var warnings in searchService); build OK; grep finds no `"4.x/5"` defaults left.

---

## Step 10 (overnight, Task 3): comparison modal follows React's hook rules

`BankOffersAndComparisonModal.jsx` returned early (`if (!product) return null`) **before** its hooks: 11 `rules-of-hooks` errors, and React can crash when the modal switches between having and not having a product. Now a thin wrapper does the null check and renders `BankOffersAndComparisonModalBody`, whose hook code is unchanged. Each product also gets fresh modal state.

New `tools/test_render.mjs`: renders the modal, product card and product page in Node (React server rendering, real components) and checks the visible text: 9/9 pass (modal empty without product; "indicative" wording; no old claims; "No rating"; real Flipkart price + "Not found" rows on the product page).

**Verified:** oxlint 11 → **0**; build OK; render test 9/9.

---

## Step 11: Visual check in a real (headless) browser + fixes for what it showed

Chromium installed into the project (`.playwright-browsers/`, 586 MB, from the backend README's `playwright install chromium`). `tools/look.py` + `tools/_step_*.py` drive the app and save screenshots to `screenshots/`. **Checked by eye:** home, live search "vivo t4 lite" (all stores), product cards, offers + comparison popup, product page, Orders, Price Alerts (♡ add → listed → removed), checkout popup (**opened only**; engine stayed `idle`). No console errors.

**Problems the screens showed, now fixed:**

| Seen on screen | Cause | Fix |
|---|---|---|
| "Best Deal: Flipkart ₹13,499" while viewing the **64 GB** phone; that deal was the **128 GB** model | matcher ignored storage | `extractStorageGB()` + like-for-like only (`offersService.js`). Now: 64 GB → Flipkart 64 GB ₹16,999 / Amazon 64 GB ₹16,849; JioMart (only 128 GB) "Not found" |
| Footer: "All offers dynamically parsed from live e-commerce platforms & bank partner APIs" | false claim | "Prices are scraped…; bank offers are from a saved list (indicative)" |
| Every Croma card "★ 4.2/5" | `croma_scraper.py` default `4.2` | → `None`. Live: unrated phones now "No rating", real 5.0 kept |
| "Amazon Prime" on every Amazon card, "Flipkart Assured" on every Flipkart card | badge from store config, not listing (0 of 3 saved Amazon items are Prime) | Prime only when `is_prime`; else store name. **The "Prime only" filter now works**; before, it matched every Amazon/Flipkart card |
| "Cart (3)" | hard-coded number | "Cart" |
| Reliance chip "(Offline)"; Vivo "(Offline)" on a 409 busy | any error shown as Offline | "(Blocked by site)" / "(Busy, try again)" / "(Error)" + full reason on hover |
| Ratings "3.2 out of 5 stars/5", "4.322/5" | raw strings + "/5" appended | normalised to one decimal: "3.2/5" |
| Orders & Price Alerts subtitle unreadable (grey on dark purple) | my pages inherited the dark `.main-content` background | light card in `OrdersPage.css` |
| "CromaCurrent View" run together | no spacing | margin |

Backups: `backups/original/{BigSearchBar.jsx,Navbar.jsx}.orig` (others earlier).
**Verified:** comparison tests (incl. 7 new storage checks) all pass; render test 9/9; lint: no new issues; build OK; backend 56 tests, 55 pass (known Xiaomi); final screenshots `screenshots/14_final_search_top.png` etc. Watch list and order log left empty.

**Seen but NOT changed (needs decision):**
- **Apple / Oppo / Vivo "scrapers" serve hand-written catalogs** (`AUTHENTIC_*_CATALOG`, typed-in prices and ratings). Oppo returns only typed-in data and falls back to "relevant flagships" when nothing matches; Vivo uses typed-in prices unless a live match is found; Apple mixes live and typed-in. They appear under **"All 10 Stores"**, so typed-in prices can look live. Recommendation for Monday: search only the 5 showcase stores, or label these three "catalog (not live)".
- **"Login"** button does nothing.
- Store filter counts (e.g. "All 10 Stores (72)", "Oppo (54)") include the saved catalog, not just the current search ("Showing 18").
- Croma shows review counts (e.g. 71) with no average rating; Croma may keep the average under another field. Not guessed.

---

## Step 12: Bulk purchasing (PRD 3.3): N units as separate orders, one after another

**Behaviour:** total units ÷ units per order (1-10, the existing cart cap) → orders; the last takes the remainder; optional rotation over profiles 1-5. Each order runs the normal single-order checkout for that store, **synchronously, one at a time**, with a 5 s pause between orders, and is written to the Orders log with a **Batch** tag (`B-1a2b3c 3/10`). **Fail-closed:** the batch stops at the first order that is not cleanly `completed` (failed / stopped / not placed / awaiting UPI or bank approval / awaiting confirmation); later orders are never attempted. Stop cancels the running order and starts no more. Starting needs **two confirmations**: a tick box **and** typing the total units. **Every planned order is validated up front** with the single-order rules (profile ID, GST, card/UPI, product link), so one bad order means nothing starts. Max 500 units.

| File | Change |
|---|---|
| `backend/automation/unified_automation.py` | The `/start` checks are moved into `validate_checkout_request` / `begin_run` / `pipeline_call` (same checks, messages and pipeline arguments; existing tests unchanged). New `/bulk/start`, `/bulk/status`, `/bulk/stop`. A single `/start` is refused while a batch runs and vice versa. `engine.bulk`, batch tag in `run_context`. |
| `backend/automation/bulk_runner.py` | **New.** `plan_orders`, `run_batch` (fail-closed loop), `run_one_order`. |
| `backend/automation/order_log.py` | New `batch` column. If an existing CSV has older columns it is kept as `orders_old_<time>.csv` and a fresh file is started (no misaligned rows). |
| `backend/test_bulk.py` | **New**, 11 tests. **Real store pipelines are patched to fail the test if called.** |
| `frontend/.../SamsungBulkBotModal.jsx` | "📦 Bulk purchase (many orders)" panel: total units, units per order, profiles to rotate, live plan + estimate, tick box + typed total, Start/Stop, progress per order (polls every 2 s). |
| `frontend/.../WishlistPage.jsx`, `OrdersPage.jsx`, `offersService.js` | Lint clean-up (first load on next tick; removed unused `basePrice`). |

Backups: `backups/original/*.before_bulk.*`

**Bug caught by the tests before any real use:** `run_batch` had a stray parameter, so the API's call shifted the arguments and **every real batch would have crashed immediately**. Fixed.

**Verified:**
- Backend: 67 tests (both suite orders), 66 pass (known Xiaomi). Lint: no new warnings.
- Frontend: lint recounted properly (my earlier counter missed "warning" lines). No file is worse than the original; modal 11 → 0; build OK; comparison + render tests pass.
- Live API: no tick → refused; wrong typed total → refused; batch status `idle`; checkout engine `idle`.
- **By eye (headless browser):** Start stays disabled until total + tick + correct typed total; plan reads "3 orders (10 per order, last one 5), rotating profiles 1, 2"; **Start was not pressed**; engine stayed `idle`.

**Not tested for real:** an actual multi-order run against a store needs signed-in profiles and places real orders (decision D2).

---

## Step 13: Final check (Task 5)

**Results:**
- Backend: 69 tests, **68 pass** (known Xiaomi); lint clean.
- Frontend: build OK; comparison 28 checks + render 9 checks pass; **lint issues 20 (original) → 9 (all pre-existing)**.
- Live via API (`tools/live_check.py`):

| Query | Amazon | Flipkart | Croma | JioMart | Reliance |
|---|---|---|---|---|---|
| vivo t4 lite | 3 | 9 | 5 | 1 | blocked (403) |
| iphone 15 | 0* | 2 | 2 | 1 | blocked |
| samsung galaxy s24 | 9 | 13 | 0 | 12** | blocked |

\* Was **11 wrong phones**. **Bug found and fixed:** Amazon matched "iphone 15" to *iPhone 17/17e/16e* because "15" appears in the screen size "15.40 cm". Flipkart's matcher had the same flaw ("15W" also matched). Both now require the model number to be a real model number, not a measurement. `amazon_scraper.py` / `flipkart_scraper.py` (backups `*.orig`), 2 new tests with the real titles (14 cases each).
\*\* JioMart's own fallback (the client's file) returns other Samsung phones (A07, A26) when no S24 is in stock. **Checked by eye:** the UI filters them out. The S24 search shows 53 real S24 listings and "Lowest Price Found: ₹49,999 on Flipkart (Galaxy S24)"; no A07 shown.

"Exit code 143" notices are the old server instance being stopped on restart (SIGTERM), not failures.

---

## Step 14: Apple / Oppo / Vivo stores hidden for the demo

Their "scrapers" serve hand-written catalogs (typed-in prices), so they are hidden. **One switch:** `HIDDEN_STORES` in `frontend/src/services/scrapersConfig.js`. Remove an id to show that store again. No scraper code is deleted; the backend is unchanged.

| File | Change |
|---|---|
| `scrapersConfig.js` | `HIDDEN_STORES`, `isHiddenChannel()`, `ALL_STORES_LABEL` ("All 7 Stores", computed) |
| `BigSearchBar.jsx` | Pills built from the active stores (were a hard-coded list of 10); every "10"/"ten" → real count |
| `App.jsx` | Saved products from hidden stores are filtered out of the catalog; default "All N Stores" |
| `ScraperDropdown.jsx`, `BankOffersAndComparisonModal.jsx`, `ProductCard.jsx` | "All N Stores", "(N Stores)" tab, tooltip without a number |
| `offersService.js` | Hidden stores left out of the comparison table |
| `tools/test_comparison.mjs` | Now asserts hidden stores are **absent** |

Snapshot of every touched file before this step: `backups/before_hide/`.

**Verified in the browser (screenshots 17-20):**
- Headline, badge, button, placeholder and pills all say **7**.
- Dropdown lists exactly the 7 stores (an apparent duplicate was my selector reading the button label too).
- **The browser sent scrape requests only for amazon, croma, flipkart, jiomart, reliance, samsung, xiaomi.**
- No Apple/Oppo/Vivo catalog products on the home grid (65 shown, was 72 with Oppo's catalog).
- Comparison tab "(7 Stores)", 7 rows.
- Vivo-brand phones from Croma/Flipkart/Amazon/JioMart still appear.
- No console errors.

Tests: comparison all pass (incl. new "hidden stores absent"), render 9/9, build OK, frontend lint 9 (unchanged, pre-existing). `DEMO.md` updated to match.

**Seen, pre-existing, not changed (cosmetic):** before any search the engine line says "7/7 RESPONDED" while the chips are still grey; home-page store counts come from each store's last saved search.

---

## Side effects during the audit (not intended edits)

- `sale-fox-backend-main/data/croma/croma_products.json|csv` was overwritten by a live Croma test run (the Croma scraper writes its own output). The original is still inside `ecommerce-gateway.zip` and can be restored with:
  `unzip -o ecommerce-gateway.zip 'ecommerce-gateway/sale-fox-backend-main/data/croma/*' -d .`
- Frontend `node_modules/` was deleted and reinstalled with `npm ci` (the zipped copy was built for another OS and couldn't run). `dist/` was built.
- Backend `.venv/` was created and `requirements.txt` + `pyflakes` installed.

---

## Step 15: Search showed 0 results for a pasted full product title (reported by user)

**Symptom:** searching *"Acer Nitro ED340CUR J0 34-inch UWQHD Curved Gaming Monitor | 3440x1440 | 120Hz | … | 2Wx2 Speakers"* showed "0 products". **The backend was fine:** Amazon scraped 80+ live results (incl. the exact J0 at ₹20,999) and JioMart 22.
**Cause (measured):** `filterProducts` in `frontend/src/services/searchService.js` keeps a product only if **every word** of the search is in its title. The pasted spec list ("34-inch", "usb-c", "90w", "pd", "99%", "srgb", "2wx2") is never repeated word for word by a store, so all results were dropped.
**Fix:** match only the product-name part, **before the first "|"**; treat hyphens as spaces ("34-inch" = "34 Inch"); escape special characters ("2.1", "+") instead of silently falling back.
**Verified:**
- Old vs new filter on the real data: Amazon 0 → **1 (the exact J0, ₹20,999)**; JioMart 0 → 0 (it only sells the X0 and other models, so correct).
- 14 phone queries: **identical results old vs new** (`tools/_compare_filter.mjs`).
- In the browser: "Amazon (1)", "Showing 1 product", "Lowest Price Found: ₹20,999 on Amazon" (screenshot 21).
- Build OK, lint unchanged (9), comparison + render tests pass.

Backup: `backups/original/searchService.before_filterfix.js`.
**Limit (checked in code):** Flipkart's scraper only keeps phones (`is_valid_phone_handset`), so non-phone products (monitors etc.) come only from Amazon and JioMart. Croma also returned 0 for this monitor (not investigated further). **Correction:** I first wrote "the PRD is about phones", which is wrong. The PRD says "search for any particular product" and uses a phone only as an example. The existing scrapers were built phone-only, so that's a gap (see the open questions).

---

## Step 16: Only the searched product is saved/shown (server-side relevance gate)

**Problem (seen on screen):** after a monitor search, the store pills ("Amazon (89)", "JioMart (22)") and the All Products grid showed many *other* monitors. Stores saved everything they returned.
**Fix:** `backend/product_query.py`: `matches_query()` is a line-by-line port of the UI filter (`parseSmartQuery` + `filterProducts`); `is_accessory_for_other()` drops "Case / Tempered Glass … **for** X" unless the search asks for an accessory. `scraper_registry.run_scraper` applies both to every store **before saving**. Also in both UI and server: "55 inches" = "55 inch".
**Verified:**
- **Parity:** server and UI make the same decision on all 27 fixture queries (`tools/filter_fixture.json`, expected output generated from the real frontend code; `test_product_query.py`).
- Live: monitor search → Amazon kept 1 of 80, JioMart 0 of 11 (doesn't sell that model). Galaxy S24 → JioMart's "other Samsung phones" fallback (A07…) now dropped (0 of 12).
- Phone searches give the same counts as before.

## Step 17: Any product, not only phones (Flipkart, JioMart, Croma, Amazon)

**PRD:** "Search for any particular product by entering its name" (see `proof/PRD_highlighted_full.png`: "product" appears 21 times, "phone" only 3 times as an example).
**Approach:** `is_non_phone_query()` spots non-phone searches (monitor, laptop, TV, earbuds, …). For those, each scraper skips its phone-only rules; the gate keeps only the searched product. **Phone searches go through exactly the original code** (verified per store on the same pages: identical titles, prices and links).

| Store | Phone-only rule found | Non-phone mode |
|---|---|---|
| Flipkart | `is_valid_phone_handset`; non-phone cards use another layout (title in `a.pIpigb[title]`) | reads those cards (non-phone mode only); brand = first word of title |
| JioMart (the client's file) | smartphone category filter, handset/price-floor check, phone model rules, "other brand phones" fallback | all skipped in non-phone mode |
| Croma | `is_strict_match` (drops earbuds as "accessories") | skipped in non-phone mode |
| Amazon | phone brand rules + mobiles category when it sees Samsung/Sony… | skipped in non-phone mode |

**Also removed (invented data):** Flipkart **random seller names** (`VERIFIED_FLIPKART_SELLERS`, picked by hash) → empty (UI shows "Flipkart"); Flipkart default rating 4.3 → real rating or none; "Verified Flipkart Reviews" → real review count; Flipkart stock now read from the card ("Currently unavailable" was shown as "In stock"); Croma default rating 4.2 → none; JioMart seller "Official Store / Express Delivery" → "JioMart".

**Verified live through the app (`tools/live_check.py`):**

| Search | Amazon | Flipkart | Croma | JioMart |
|---|---|---|---|---|
| hp victus laptop | 39 | 22 | 13 | 7 |
| boat airdopes | 45 | 22 | 37 | 12 |
| sony bravia 55 inch tv | 6* | 10 | 7 | 5 |
| samsung monitor | 29* | 28 | 21 | 5 |
| vivo t4 lite | 3 | 9 | 5 | 1 |
| iphone 15 | 0 | 2 | 2 | 1 |

\* Amazon numbers after its fix (direct scraper run). Reliance: blocked (403) for every search.
Honest zeros: Croma doesn't sell Acer monitors or the Airdopes 141; JioMart doesn't sell the ED340CUR J0.
**Tests:** new `test_store_parsing.py` uses real saved Flipkart HTML (`tests_data/`). It caught that my title fallback was also active in phone mode; now non-phone only. All suites: 77 tests, 76 pass (known Xiaomi).
Backups: `backups/original/*.before_anyproduct.py`, `scraper_registry.before_gate.py`, `searchService.before_filterfix.js`.

---

## Step 18: Live product details: real offers, delivery, max quantity, colour, specs (no saved/invented data)

**Requested fields:** name, model, specification, colour, price, bank offers, other offers, delivery estimate, max quantity.
Search-result pages don't carry offers, delivery or order limits, so **`backend/product_details.py`** reads the store's **own product page / product API** when a product is opened (`GET /api/product-details?store=&url=`, 10-minute cache). Every field is real or `null` ("Not available from <store>"). Errors are reported, never filled in.

| Field | Amazon | Flipkart | JioMart | Croma |
|---|---|---|---|---|
| Delivery date | ✅ standard + fastest | ✅ "Delivery by …" | ❌ not in API | ❌ |
| Max quantity / order | only if the page has a quantity dropdown (test page: none) | ❌ not on page | ✅ `moq.maximum` (5) | ❌ |
| Bank offers | ✅ offer cards | ✅ `bankOfferGrid` (bank, card, ₹ off, terms, validity) | ❌ | ❌ |
| Other offers | ✅ (e.g. Partner/GST) | — | ❌ | ❌ |
| Colour / model | ✅ / – | ✅ / ✅ | ✅ / ✅ | ❌ |
| Seller | ✅ real | ✅ real (e.g. MYTHANGLORYRetail) | JioMart | ❌ |
| Specs | ✅ | ✅ (spec block) | ✅ | ❌ |

Croma renders offers/delivery with JavaScript (not in the HTML we receive); Reliance blocked (403).

**Removed invented data found while doing this:**
- the typed-in bank-offer list (`PLATFORM_BANK_OFFERS`) is **switched off** (`USE_SAVED_OFFER_LIST = false`): no saved offers, savings or "effective price" anywhere; the offers popup and product page show **live offers only**
- product page **fake PIN checker**: answered "Available for delivery at <any PIN> in 1-2 days!" and defaulted to "Delivery available by tomorrow (Free)" → removed
- product page **fake default specs** ("Snapdragon 6 Gen 1, 6000 mAh, 50MP…") shown for any product without specs, including iPhones → removed
- card strip "BEST OFFER: Bank Offers Available / View Offers (n)" → "Live offers, delivery & stock / Check live"
- Amazon seller fallback "Amazon Verified Seller" / "Amazon Seller" → empty

New UI: `LiveProductDetails.jsx` (offers popup "Live Offers & Details" tab + product page). Shows source and fetch time.
**Verified:**
- `test_product_details.py`: 10 tests on real saved pages (`tests_data/amazon_pdp.html`, `flipkart_pdp.html`, `jiomart_product.json`); each expected value read by eye from the page.
- Live through the API on one product per store.
- **In the browser:** Flipkart popup shows 12 real offers, "Wednesday, 9 Dec", MYTHANGLORYRetail; Amazon product page shows 3 offers, delivery "Tuesday, 8 December · fastest Today 2 pm - 6 pm", seller Baltica!; no fake PIN text, no fake specs (screenshots 24, 25).
- Render test 14/14, comparison tests pass, backend 87 tests (86 + known Xiaomi), frontend lint unchanged (9, pre-existing).

**Limit:** delivery dates are for the store's default location (no PIN is sent yet).
Snapshot before this step: `backups/before_liveoffers/`.

---

## Step 19: Store health monitor (catches store website changes) + "any product" wording

**What it does:** every 6 h (`STORE_HEALTH_INTERVAL_HOURS`, 0 = off; first run 1 min after start) and on "Check now", each store gets a **real** test search (`STORE_HEALTH_QUERY`, default "vivo t4 lite") through the normal search code, plus a live product-page read of the first result. Status per store:
- **failing**: search error / blocked / 0 results (typical sign of a page-layout change)
- **degraded**: results lack title, price or link, or the product page no longer shows fields known to be there (Amazon & Flipkart: delivery, bank offers, seller; JioMart: max quantity, colour)
- **ok**

An alert is stored (and emailed if SMTP is set) **only when a store gets worse**. History is kept in `backend/data/store_health/`.

| File | Change |
|---|---|
| `backend/store_health.py` | **New** (checks, history, alerts, scheduler) |
| `backend/app.py` | `GET /api/store-health`, `POST /api/store-health/check`; scheduler started with the app |
| `backend/test_store_health.py` | **New**, 7 tests (fake stores: layout change → failing, missing fields → degraded, alert only on worsening) |
| `frontend/.../StoreHealthPage.jsx`, `Sidebar.jsx`, `App.jsx` | **Store Health** page (sidebar → Account) |
| `frontend/.../BigSearchBar.jsx` | "Type any smartphone" → "Type any product (e.g. iPhone 15, HP Victus laptop, Sony Bravia 55 inch TV)"; placeholder "Search any product across 7 stores…" |

**Verified:** live run: Amazon / Flipkart / Croma / JioMart **ok** (Amazon & Flipkart product page: delivery, bank offers, seller found; JioMart: max quantity, colour), Reliance **failing** (403). On screen (screenshot 26): same table; log shows "Store-health scheduler: every 6.0 hour(s)". Lint unchanged (9), build OK.

---

## Step 20: Flexible search ("i phone 17" returned nothing) + labelled related results

**Root cause:** stores and the exact-match gate saw "i phone 17" as the words "i" + "phone" + "17"; "phone" is a noise word, so the store search itself returned nothing usable. The codebase has **no LLM/AI API** (a search for AI / LLM SDKs found nothing); search understanding is rule-based.

| Change | Where |
|---|---|
| `normalize_query` / `normalizeQuery` (identical rules backend + UI): "i phone"→"iphone", "iphone17"→"iphone 17", "one plus"→"oneplus", "air pods", "mac book", "red mi"… Model codes like s24, a07, ED340CUR, XV272U untouched | `product_query.py`, `searchService.js` (`parseSmartQuery` uses it) |
| If a store has **no exact match**, keep its closest **real** listings (≥ half the search words, no cases/skins/chargers/"compatible" listings, max 10), marked `_match: "related"` | `scraper_registry.py` |
| Phone searches with 0 exact results get **one wider retry** without the store's phone-only filters (results added, never replacing; always "related") | `product_query.any_product_mode`, `scraper_registry.py` |
| UI: orange **"Related (not exact)"** tag; chip says "no exact match, N related"; related listings are **never** used for Lowest Price or Cross-Platform Comparison | `ProductCard.jsx`, `App.jsx`, `App.css`, `offersService.js` |
| Store pills now count **the current search's** results (they counted the whole saved catalog from page load, e.g. "Amazon (34)" from an earlier laptop search while searching iPhone) | `App.jsx` |

**Verified:**
- UI filter output unchanged on the original 27 parity queries; parity fixture extended to 33 (6 spacing queries), backend = UI on all.
- Tests: 101 backend (100 pass; Xiaomi data test as before), render + comparison pass, lint 9, build OK.
- Live: "i phone 17" 0/0/0/0 → **6/10/10/5 exact** (Amazon/Flipkart/Croma/JioMart). "one plus 13": Flipkart 7 exact; Amazon 10, Croma 10 (OnePlus 13s), JioMart 8 related. "iphone 99": Flipkart/Croma/JioMart related, Amazon 0 (only skins/cases, correctly skipped). Phone/laptop searches unchanged (vivo t4 lite 3/9/5/1).
- Screen (27, 28): related cards tagged; banner "Lowest Price ₹54,901 on Flipkart (OnePlus 13)" ignores cheaper related phones; pills 8/7/10/10 = 35.

---

## Step 21: Pipeline analysis + HLD/LLD; GSTIN check-character fix

- **Found while running Pipeline B through the real routes:** GSTIN `22AAAAA0000A1Z0` (right format, wrong check character) was **accepted**. `automation/accounts.py` now verifies the 15th character (`gst_check_char`); 3/3 real-format GSTINs still pass. Test fixtures in `test_accounts.py` / `test_orders.py` used made-up GSTINs with wrong check characters and were corrected.
- Docs: `docs/PIPELINE_ANALYSIS.md`, `docs/HLD.md`, `docs/LLD.md`. Raw runs: `analysis/pipeline_a_results.json` (live), `analysis/pipeline_b_dryrun.txt` (routes + validation, no browser, no order). Benchmark script: `tools/pipeline_a_bench.py`.
- Tests: 101 backend, 100 pass (Xiaomi data test as before).

---

## Step 22: Live checkout runs (no order placed) + fixes found on the real sites

**Safety first: final-step approval** (`automation/review_guard.py`, on by default; `AUTOMATION_REQUIRE_FINAL_APPROVAL=0` turns it off).
- Every Selenium action goes through `driver.execute`. While a checkout runs, a click on "Place Order / Confirm Order / Pay ₹… / Verify & pay…" **pauses** the run (`awaiting_confirmation`, `final_pending` = button + total + URL).
- The live view shows an orange panel: **✅ Approve & place order** (`POST /approve-final`; the same click goes through, then confirm dialog, Order ID and order log as usual) or **✖ Stop**.
- Cart pages are exempt; only the pipeline thread is guarded.
- **Tests:** 11 with a real headless Chrome, covering element/span/JS/CDP/ActionChains clicks, approve, stop, cart exemption, switch-off.

**Found by running each store live (Flipkart, Amazon, Croma, JioMart; product boAt earbuds ₹574–899, COD, qty 1), and fixed:**

| # | Problem seen on screen / in logs | Fix |
|---|---|---|
| 1 | After a server restart the profile's Chrome stayed open/locked → every run failed "already open outside the current session" | `chrome_session.py`: fixed DevTools port per profile → re-attach; leftover window (incl. zombie + orphan chromedriver) closed gracefully and relaunched |
| 2 | Flipkart typed the **email into the phone box** (stayed empty), then logged "Requested a verification code" anyway | Click "Use Email-ID" (native click), type, **verify** the value, press Continue, **wait for the OTP screen** before saying so. Screenshot proof: "verification code we've sent you on sd***@rediffmail.com" |
| 3 | Flipkart OTP could be typed into the **header search box**; "Verify" could hit the header **Login** | OTP + button search limited to the login drawer |
| 4 | After 3 min without OTP the pipeline **continued as if logged in** | Now stops: "login was not completed … Nothing was ordered" |
| 5 | Amazon/JioMart: "no login box on the product page" = **"signed-in profile is active"** (fresh profile) | Login decided from the real page (sign-in URL, login form, "Login to proceed"); user logs in in the live window, run resumes by itself (5 min) |
| 6 | Amazon: Buy Now **not clicked**, errors swallowed, run continued to "payment stage" | Store's own button (`#buy-now-button` …), verified; stops with a clear message if missing |
| 7 | JioMart "Select your location" overlay blocked Add to Cart | Select manually → PIN → suggestion → Confirm Location |
| 8 | JioMart has **no Buy Now**; qty-1 runs never reached the cart | Add-to-cart stores go through the cart; item presence verified (waits for the page to render) |
| 9 | JioMart cart URL `/checkout/cart` now shows "We couldn't find the page" (so "cart is clean" was false) | `/cart/bag` (the site's own cart link); a 404 cart page now stops the run |
| 10 | "Compatible with Boat Airdopes 141" case returned as an exact Airdopes match | accessory guard also matches "compatible with" / "fits" |
| 11 | Selenium stack traces shown to the user | Plain message, e.g. "The checkout Chrome window was closed … Nothing was ordered" |

**Where each store stops now (all verified live, screenshots `screenshots/checkout_*`):**
- **Flipkart:** product → Buy Now → login drawer → email → **OTP sent**; needs the code.
- **Amazon:** product → Buy Now → **Amazon sign-in** (needs a manual login; Amazon asks for a password).
- **JioMart:** location → cart (₹799, delivery tomorrow) → **"Login to proceed"** (needs a manual login).
- **Croma:** Add to Cart → cart **empty** (not fixed yet).
- **Reliance:** site blocks automation (403).

Address → payment → final approval could not be reached without a logged-in profile.

**Tests:** 113 backend (112 pass; Xiaomi data test as before), lint 9, build OK. **No order was placed.**

---

## Step 23: Payment gateway: COD, GST (Flipkart/Amazon), dummy cards, tracking, own-account run

| Change | Where |
|---|---|
| **GST bug:** Flipkart never received the GSTIN (`pipeline_call` passed `""`), yet the order log would show it | pass GSTIN + legal business name; new `_flipkart_apply_gst` on Order Summary ("Use GST Invoice" → GSTIN + name → save → **verify GSTIN on page**), **fail-closed** before payment |
| Amazon GST | stops before payment unless the GSTIN is visibly on the order (needs an Amazon Business account with it saved) |
| GST only where automated (Flipkart, Amazon, Croma); Flipkart requires the business name | `validate_checkout_request` |
| GST registry: Client Co Pvt Ltd 07QQQQQ0002Q1ZZ, Client Co B 07QQQQQ0001Q1Z0 (both pass the check-digit test; state 07 = Delhi) | `accounts.json` `_gst_registry`; checkout form has a GST picker that fills the business name |
| Login IDs may be a 10-digit mobile; **Flipkart profile 1 = 80******45** (the client's `sdfsgesg@` kept under `_spare_ids`) | `accounts.py`, `accounts.json` |
| **COD is the default** payment method (backend + UI) | |
| **Dummy test cards** (published test numbers, `test: true`) loaded by the app; filled into a **local** card form in a test; **refused for real stores** | `dummy_cards.json`, `test_dummy_cards.py`, `run_app.sh` |
| Orders page: **Cancel / manage** link (Flipkart/Amazon My Orders) on Confirmed/Awaiting rows | `OrdersPage.jsx` |
| Flipkart login box kept a stray "0" (React field ignores clear) → select-all + delete + verify | `_flipkart_request_otp` |
| Flipkart run continued on the product page when Buy Now did not open checkout | now stops with the page's reason ("not deliverable to this account's saved address", out of stock, …) |
| OTP wait 5 min (`AUTOMATION_OTP_WAIT_S`) | |

**Live (own account, profile 1, COD, GST Client Co, nothing ordered):** logged in as "Akaash" (OTP entered in the window). Two products (boAt Airdopes 141 teal, vivo T4 Lite 64 GB) show **"Not deliverable in your location"** → the run stops correctly before checkout. Account cart has 6 items (Buy Now ignores them; bulk/cart path would not).

**Tests:** 118 backend (117 pass; Xiaomi data test as before), lint 9, build OK.

---

## Step 24: First real end-to-end Flipkart order (COD), then cancelled; fixes from it

**Run (user-approved at the final step, 6 Dec 16:54):** your account (profile 1, 80******45) · boAt Airdopes 141 Elite ANC · COD · ₹1,653 · Greater Noida 201306 → **OD100000000000000008**, Order Confirmed → **cancelled on Flipkart** (reason "test order"; COD, nothing paid). Dashboard row: Confirmed → Cancelled. Only one order was created (checked on My Orders).

| Found in the real run | Fix |
|---|---|
| Buy Now: clicked a wrapper (JS click did nothing) and could fall back to **Add to cart** for qty 1 (cart went 6 → 7) | innermost "Buy now", real click, no Add-to-cart fallback; truthful log |
| COD "selected" while the UPI QR stayed active | real click on "Cash on Delivery"; selected only when its Place Order button appears |
| COD greyed out ("Unavailable", 10-minute delivery ₹19k phone) reported as selected | stops: "COD is UNAVAILABLE for this order" |
| Place Order clicked **8 times** while the button stayed visible | max 2 clicks (5 s apart) + max 3 in the confirmation loop |
| Success page "Thanks for shopping with us!" not recognised → recorded "pending", no Order ID | recognised; Order ID read from My Orders (newest matching card) |
| Product not deliverable to the account's address → run continued on the product page | stops with Flipkart's reason |
| GST: "Use GST Invoice" not offered on that order (and address UP vs GSTIN Delhi) | GST step stops before payment (as designed) |
| Dashboard could not record Order ID / cancellation | `POST /api/orders/update` (order_id, status, status_title, details), `order_log.update_order`; "Cancelled" status style |

Tests: 119 backend (118 pass; Xiaomi data test as before), lint 9, build OK.

---

## Step 25: All 5 platforms recorded live; order tracking; dashboard approval verified; unattended runner

| Change | Verified |
|---|---|
| **Croma**: Buy Now/Add to Cart stay inactive until a PIN is set → "Enter Pincode" + `#apply-pincode-btn`, then JS click `button.pdp-add-to-cart` | live: item in cart, Checkout active, stops at login |
| Croma OTP: no more "OTP screen active" when it is not; **no more "continuing checkout" after an OTP timeout** (stops) | code |
| **Reliance Digital**: site loads in the checkout Chrome (only the search requests are 403) | live: Buy Now → login |
| Croma / JioMart / Reliance profile 1 = **80******45**; shared pipeline types the number and requests the OTP; OTP typed in the app is entered on the store | code (needs your phone) |
| **Order tracking** (`order_tracking.py`): status from the store's My Orders card ("Delivery expected …", "Shipped", "Delivered on …", "Cancelled …", "Refund completed"); every 3 h + "Refresh tracking"; Orders page "Tracking (live)" column | live: OD100000000000000008 → Cancelled · "Cancelled Today, Dec 06"; 3 tests |
| **Dashboard approval panel verified in a real run**: search → card → Start store checkout → Start Checkout Flow → panel "Final step reached… ₹1,653" with ✅ Approve / ✖ Stop → Stop pressed in the UI → cancelled (no order) | headless UI + live Flipkart |
| Panel/ GST picker layout (buttons were clipped) | screenshot 29 |
| Optional **per-order price cap** `auto_approve_max_total` (needs `confirm_auto_place`): final click goes ahead only if the page total ≤ cap; otherwise pauses | real-Chrome test |
| `tools/run_order_plan.py` + `tools/order_plan.json` (4 proposed COD orders, no caps) | lint |
| `docs/PLATFORM_FLOWS.md`: recorded flow per platform | — |

Tests: 123 backend (122 pass; Xiaomi data test as before), lint 9, build OK. No order placed in this step.

---

## Step 26: Logins with 80******45 (background browsers) + first real Amazon order

**Logins (OTP typed by the user in chat, entered by the bot; browsers run headless = no windows / no focus stealing, `AUTOMATION_BROWSER_MODE=background`):**
- **JioMart ✅** logged in (cart ₹799, delivery 8 Dec). Account has **no saved delivery address** → cart shows "Add Address" → run stops with that reason.
- **Reliance Digital ✅** logged in (OTP); reaches `/cart/order-review` (₹1,799, free delivery 8 Dec). **No saved address** ("Please add delivery address to continue") → stops with that reason.
- **Amazon ✅** logged in via **"Sign in with an OTP"** (no password typed; OTP came by WhatsApp).
- **Croma ❌** number entered; Croma replied "Something went wrong please try again after sometime" (store-side). Croma guest cart has 5 test items → must be cleared before any Croma order.

**Real order (user said yes at the final step):** Amazon · boAt 2026 Airdopes 141 · Pay on Delivery · **₹913** (₹899 + ₹14 COD fee) · to Akaash Tripathi, 201318 · **ORDER # 404-0000000-0000006** (verified on Your Orders) · arriving 7 Dec · not cancelled. Dashboard row Confirmed; tracking "Placed – Arriving tomorrow".

**Bugs found in these live runs and fixed:**
| Bug | Fix |
|---|---|
| Croma/Reliance/Amazon/JioMart COD: "**Order Placed – Awaiting Confirmation**" even when no Place Order button was clicked (Croma wrote a false order row) | stops "nothing was ordered" if not clicked; "Place Order clicked – confirmation not seen" otherwise; false row corrected to "Not placed" |
| Croma login box not found (placeholder changed); a missing box was skipped | new selector; opens via cart Checkout; stops if not found |
| Generic: "**login detected**" while an OTP page was loading; "**checkout open**" matched 'checkout' in the sign-in URL's query | login confirmed by two checks 3 s apart; `/ap/`, `/ax/` = sign-in pages; checkout check uses the URL path only |
| After login the run went to payment from the product page | presses Buy Now again and requires a checkout/cart page, else stops |
| Reliance "Enter full name" prompt after first login | Skip (no personal data typed) |
| "No COD option" shown instead of the real reason (no saved address) | clear "account has no saved delivery address" message |
| Amazon: Continue control, password page (now "Sign in with an OTP"), WhatsApp OTP box | handled |
| **Amazon Order ID** taken from an unrelated number on the thank-you page (522-…) | read from **Your Orders** (newest matching order); dashboard corrected to 404-0000000-0000006 |
| Order tracking only for Flipkart | **Amazon** tracking (Your Orders: Arriving / Delivered / Cancelled) |

Tests: 124 backend (123 pass; Xiaomi data test as before).

---

## Step 27: Dashboard cancel; second real Flipkart order; addresses

- **Real order (user said "place orders"):** Flipkart · boAt Airdopes 141 Elite ANC · COD · **₹1,653** · **OD100000000000000013** (ID read from My Orders automatically; one order only) · tracking "Placed – Delivery expected by Thu Dec 10". Not cancelled.
- **Cancel from the dashboard** (`order_cancel.py`, `POST /api/orders/cancel` with `confirm: true`, Orders page "Cancel order → Confirm cancel"): Flipkart (flow run end to end on 6 Dec) and Amazon (cancel page inspected; submit not run). Row becomes "Cancelled" only when the store shows it. 1 API test.
- **JioMart address saved** (Home: 118 B, Siddh Baba Temple Road, Khairpur Gurjar, Knowledge Park V, Greater Noida 201306). JioMart checkout then shows **no Cash on Delivery** for this item (UPI/Cards/Netbanking/Wallets only) → run stops with that reason.
- **Reliance**: address form filled except the required **Email** (not saved; waiting for the email to use).
- **Croma**: login refused by Croma ("Something went wrong…") from the background browser, twice.
- Croma no longer adds the same item on every run; generic pipeline treats "Go to Cart" as already-in-cart.

Orders now on the dashboard: Amazon 404-0000000-0000006 (₹913, arriving 7 Dec) · Flipkart OD100000000000000013 (₹1,653, 10 Dec) · Flipkart OD100000000000000008 (cancelled test).
Tests: 125 backend (124 pass; Xiaomi data test as before).

---

## Step 28: Reliance address; COD availability; Croma blocked; status

- **Reliance**: address saved with the user's email (Home: 118 B, Siddh Baba Temple Road, Khairpur Gurjar Knowledge Park V, Gautam Buddha Nagar, UP 201306). Order review: boAt Nirvana Ion ₹1,799, free delivery 11 Dec, **"Get GST Invoice"** checkbox present. Payment page (JioOnePay) offers **EMI / UPI / Netbanking only – no COD**.
- **JioMart**: same JioOnePay page – **no COD** (UPI / Cards / Netbanking / Wallets / CRED).
- **Croma**: login refused by Croma ("Something went wrong please try again after sometime") in background and in a visible window; Checkout button now does nothing in the bot browser. Cart emptied (6 test items removed, needed a "Yes" per item). Stopped trying to avoid the number being blocked.
- New: per-run **visible browser** (`show_browser: true` on /start); Croma "signed-in" detection via Checkout; generic "already in cart" message uses the store name.

---

## Step 29: Full pipeline run (all 5 stores); COD-not-available status; cart safety

**`tools/full_pipeline_run.py "boat airdopes"`** (search → compare → checkout to the final step → dashboard; Stop at the final pause, no orders):
| Store | Search | Checkout result |
|---|---|---|
| Flipkart | 48 results | ✅ final step: Place Order **₹936** (boAt Airdopes 219, ₹899 + fees) |
| Amazon | 34 results | ✅ final step: Place your order **₹813** (first item had no Buy Now → next item) |
| JioMart | 14 results | **COD not available** (payment page: UPI/cards/netbanking/wallets only) |
| Reliance | blocked (403) → known product | **COD not available** (EMI/UPI/netbanking only) |
| Croma | 37 results (search works) | checkout switched off (Croma refuses automated logins) |
Lowest price: Croma ₹574 · Amazon ₹798 · JioMart ₹799 · Flipkart ₹899 · Reliance ₹1,799.

**Changes**
- "COD not available" is its own status: live view banner + header pill, Orders row (orange), clear message.
- Croma checkout switched off (`AUTOMATION_CHECKOUT_DISABLED`, default `croma`); search & comparison still on.
- **Cart safety:** the original "clean the cart first" step removed 4 items from the user's Amazon cart (incl. a SanDisk drive ₹1,499) during the first run. Now: no cart clean-up on Buy Now stores (Amazon/Flipkart, qty 1); on cart-checkout stores every removed item is named in the log.
- Amazon "Go to Cart" side panel was mistaken for "already in cart" → limited to Reliance's product page.
- Runner tries the next-cheapest item when a product page has no Buy Now / is not deliverable.
- Checkout buttons that render late (JioMart "Proceed to pay") are waited for (15 s).
- Rediffmail OTP reader: mailbox profile for jk***@rediffmail.com opened (`tools/open_mailbox.py`); waiting for a one-time manual login.
Tests: 126 backend (125 pass; Xiaomi data test as before).

## Step 30: Flipkart OTP read automatically from rediffmail
- `otp_mailbox.py`: re-uses a mailbox Chrome profile (`~/.sale-fox/chrome-profiles/mailbox/<id>`, logged in once by a person via `tools/open_mailbox.py`), waits for the inbox list to render, and takes only codes received after the OTP request.
- Flipkart login on a rediffmail ID starts the reader automatically; the code is submitted like one typed in the app.
- Live: Flipkart ID 2 (jk***@rediffmail.com) logged in with the code read from the inbox and reached Place Order ₹1,653 (COD); stopped there, no order.
- First in-app attempt missed the code (inbox still showing loading placeholders); fixed by waiting for rows. Test: `test_otp_mailbox.py`.

## Step 31: Cancellations from the dashboard (Flipkart + Amazon live)
- Flipkart OD100000000000000013 cancelled from the dashboard; Flipkart shows "Cancelled Today, Dec 06".
- Amazon 404-0000000-0000006: first live run of the Amazon cancel flow. Fixed: it picked the header's search-category <select> instead of the reason list, and the item tick box was hidden (JS click + verified). Amazon then answered "Attempting to cancel requested items. We'll email you when there's an update." (order being prepared for shipment).
- New honest status **"Cancellation requested"**: a request is never shown as "Cancelled". Tracking promotes it to "Cancelled" once Amazon's My Orders says so.

## Step 32: GST account found, Reliance search unblocked, demo prep
- **Flipkart ID 2 = "Client Co" business account** (`tools/account_audit.py flipkart 2`, read-only):
  - WORK address "Client Co Pvt Ltd", [client locality];
  - past orders include Samsung S24 ×3.
  - GST test: Samsung Galaxy F07 → Order Summary already showed GSTIN 07QQQQQ0002Q1ZZ → COD → Place Order ₹12,197. Stopped, nothing ordered.
  - Earbuds (boAt 141 Elite) are not GST-invoice eligible, so the run stops before payment, as designed.
- Checked the Flipkart cart counts: the account page still shows 17, and the "14" in the checkout header is a different counter. Flipkart's checkout never removes cart items.
- **Reliance search unblocked:**
  - plain requests get 403, so search now runs in the Reliance checkout profile's real Chrome (own tab) and reads the site's listing data;
  - the live stock check also runs through that browser;
  - verified: "iphone 17" 5 listings in stock (matches Buy Now on the product page), "samsung galaxy s25" 9 listings / 3 in stock;
  - "samsung galaxy f07" → "Reliance lists no 'samsung galaxy f07'" instead of a false "blocked".
- Removed two Reliance stock rules (`ship_from_store`/`pick_at_store` false) that marked buyable warehouse-shipped items "Out of Stock".
- Orders page: **Placed orders only** filter.
- `docs/DEMO_SCRIPT.md`: run-of-show for Monday.
- Tests: 129, 128 pass (Xiaomi data test as before).

## Step 33: Checkout E2E closed: autonomous run on all stores + price check
- **Autonomous run** (`tools/full_pipeline_run.py "boat airdopes"`, 20:27, no input, no orders):
  - search on 5 stores, then compare (Croma ₹574 lowest);
  - checkout: Flipkart Place Order ₹936 ✅, Amazon Place your order ₹813 ✅, JioMart / Reliance "COD not available", Croma off;
  - dashboard: 3 orders, all Cancelled (Amazon confirmed by tracking).
- **Price check** (`review_guard.price_jump`):
  - the final step compares the checkout total with the searched price (`expected_price`, sent by the dashboard and the runner);
  - over +15% + ₹150 → warning in the log and approval panel, and **no auto-approval**;
  - found live: Flipkart listed ₹899, checkout ₹1,198 (item ₹1,159 + fees).
- Runner: tries up to 8 candidates when items are not deliverable / have no Buy Now; never auto-approves on a price warning.
- `docs/PLATFORM_FLOWS.md` status table brought up to date.
- Tests: 132, 131 pass (Xiaomi data test as before).

## Step 34: All rediffmail IDs automatic; Reliance earbuds; verified status
- IDs 3–5 mailboxes logged in by the user. They had landed in each other's profiles (found via rediffmail's `Rl` login cookie), so the profile folders were swapped to match. `otp_mailbox.check_identity` now refuses a mismatched inbox.
- **Flipkart IDs 3, 4, 5:** first login fully automatic (OTP read from each inbox in 3–8 s, live 21:04–21:06). Each reached Place Order ₹1,653; stopped.
- Audit (read-only): all are Client Co business accounts with [client locality], Delhi addresses. GST test (Samsung F07, 07QQQQQ0002Q1ZZ): GST shown on the order for IDs 2–5, Place Order ₹12,197; stopped.
- Reliance: non-phone searches (earbuds, TVs…) list all products ("boat airdopes" → 23 results, 10 in stock, from ₹999). Phone searches are unchanged.
- Final autonomous run 21:13: all 5 stores searched; Flipkart ₹936 / Amazon ₹813 reach Place Order; JioMart/Reliance COD not available; Croma search only.
- `docs/VERIFIED_STATUS.md`: the done & verified summary. Tests 134, 133 pass.

## Step 35: Real orders (phone / earbuds / universal) + live offers & GST prices on the dashboard
**Orders (user approved item + total; COD; kept):**
| # | Store / account | Item | Total | Result (verified on the store) |
|---|---|---|---|---|
| 1 | Flipkart ID 2 (Client Co, GST) | Samsung Galaxy F07 | ₹12,197 (GST 07QQQQQ0002Q1ZZ) | placed OD100000000000000014, then **cancelled by the seller**: "cancelled as per seller policy restrictions applicable to this brand" |
| 2 | Flipkart ID 3 (Client Co) | boAt Airdopes 219 | ₹931 | ✅ OD100000000000000015, "Order Confirmed", delivery by Thu 10 Dec |
| 3 | Amazon (80******45) | SanDisk Cruzer Blade 64 GB | ₹863 | ✅ 404-0000000-0000002, arriving Tuesday |
- Exactly one order per item on each store (checked My Orders / Your Orders).
- Tracking verified live for all three. A store/seller cancellation now turns the row "Cancelled by Flipkart / seller" automatically (it previously stayed "Confirmed").

**Live offers & GST (`price_breakdown.py`, `/api/offers/compare`, `/api/offers/gst-check`):**
- Every bank / card / cashback offer is shown with the price after it, plus the best price:
  - Flipkart: page data (`bankOfferGrid`);
  - Amazon: the full "See all offers & discounts" sheet, read in the Amazon profile's Chrome.
- Minimum-order offers are marked "not applicable"; EMI interest savings are shown but never subtracted.
- GST invoice is **verified, never assumed**:
  - Amazon: product page text;
  - Flipkart: a checkout run with the GSTIN that stops before payment (F07 ✅ GSTIN shown; boAt 141 Elite ❌ no GST invoice).
- "After GST credit" (price ÷ 1.18) is shown only where GST is verified.
- Dashboard: Check live → Cross-Platform Price Comparison shows store rows (Listed / Best with an offer / GST invoice / After GST credit / Order (COD)), expandable offer lists and per-column lowest.
  - Verified in the real UI (F07: Flipkart ₹11,999 → ₹11,399; Amazon ₹11,995 → ₹11,280; after GST ₹10,165).
  - "Order (COD)" opens the checkout window for that store's listing.
- Tests: 138, 137 pass (Xiaomi data test as before).

## Step 36: All orders cancelled; offers on all 5 stores; auto GST account; tracking emails; dry run
- **All 6 orders cancelled**, each verified on the store's own order page:
  - Amazon pendrive 404-0000000-0000002: cancelled from the dashboard.
  - Flipkart boAt 219 OD100000000000000015: cancelled after a fix. The order page renders "Cancel" late, so the bot now waits up to 20 s instead of a fixed 5 s.
- **Phone replacement (Amazon F07):** stopped at the final step. Amazon's total was ₹12,339 (item ₹12,319 + ₹20 Pay-on-Delivery fee) vs ₹11,995 searched, above the approved ₹12,100. Nothing ordered; waiting for the user's yes.
- **Offers on all 5 stores** (`price_breakdown.py`):
  - Reliance: "View All" bank offers in its browser profile; price from page data;
  - JioMart: every offer with the store's own "Effective Price";
  - Croma: "Instant discount of Rs.N on X Bank Credit Card" + NeuCoins.
  - Live S25 256 GB: Amazon ₹61,699 → ₹58,515; Flipkart ₹66,499 → ₹61,749; Croma ₹80,999 → ₹66,999; JioMart/Reliance ₹84,999 → ₹70,999.
- Comparison limited to the 5 ordering stores. The Samsung brand-store scraper reported "S25 FE" at ₹12,999 (EMI/exchange price) and made the banner say "lowest: Samsung ₹12,999".
- **Order window:** a phone on Flipkart auto-picks ID 2 (Client Co) + GST 07QQQQQ0002Q1ZZ, with a note shown; the button on every search result reads "Order with bot (COD)".
- **Emails:** tracking changes (shipped / out for delivery / delivered / cancelled) are emailed as well as order results, once `tools/mail.env` holds SMTP settings (user-entered).
- **Dry run 22:32:**
  - search 5 stores;
  - Flipkart ₹936 / Amazon ₹813 reach Place Order;
  - JioMart / Reliance "COD not available"; Croma compare-only;
  - all 6 orders show Cancelled.
- Tests: 140, 139 pass (Xiaomi data test as before).

## Step 37: Samsung store scraper: real prices only
- **Root cause of "S25 at ₹12,999":** when Samsung's catalogue had no price for a model (ctaType "learnMore" = not sold online), the scraper **invented one** from a hard-coded keyword table ("S24" → ₹74,999, anything else → ₹12,999). Removed: such models are now skipped.
- **Selling price** = the lower of `promotionPrice` / `price`; MRP = the higher. Samsung lists promotionPrice above price on some colours (S25 Ultra Special Colour: price ₹1,41,999, promotion ₹1,49,999), and the old code took the higher one.
- **Fallback cache:** served only if it is less than 24 h old and only items with real prices. The old cache (with invented prices) was moved to `backups/original/samsung_cache_before_pricefix/`.
- **Comparison:** new and refurbished ("Certified Re-Newed") listings are never matched with each other. Samsung's store is back in the comparison (listed price only).
- **Verified:**
  - S25 256 GB Navy: scraper ₹91,499 / MRP ₹94,999 = samsung.com product page.
  - S25 FE ₹59,999; S25 Ultra ₹1,29,999.
  - Galaxy F07: not sold on samsung.com, so 0 results (before: invented price).
- Tests: 140, 139 pass (Xiaomi data test as before).

## Step 38: Card workflow checked end to end ("card check" mode) + 2 Flipkart bugs fixed
- **Card check mode:** selecting a dummy test card in the order window (or `card_form_check: true`) runs the real checkout with "Credit / Debit Card":
  - the run opens the store's card-entry form, confirms a card-number field is visible, and stops;
  - no card number, expiry or CVV is typed; nothing is ordered;
  - Orders row: "Card check passed".
- Real orders by card still refuse dummy cards.
- **Live:**
  - Amazon: "Add a new credit or debit card" form open, fields empty ✅
  - Flipkart ID 2 (boAt 141 Elite): card form (Card Number / Valid Thru / CVV empty; "Pay ₹1,624" not clicked) ✅
  - Dashboard shows the card-check note when a dummy card is selected ✅
- **Bug fixed: false "payment options are on screen".** The check read hidden page source (always mentions UPI / COD) and accepted the order-summary URL (/viewcheckout). It now uses visible text and the /payments page only.
- **Bug fixed: Flipkart Minutes.** For some items/addresses Flipkart switches to "6 Minutes delivery" and replaces Continue with "Set Location" (map pin). The run now stops with that exact reason instead of failing later with "no card option" (boAt 219 on ID 3).
- Tests: 140, 139 pass (Xiaomi data test as before).
