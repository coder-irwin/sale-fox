# Sale-Fox: end-to-end pipeline analysis (6 Dec 2026)

> **Historical document** (6 Dec 2026). It records the state at that time and is kept for history. Current state: [docs/PROJECT_STATUS.md](../docs/PROJECT_STATUS.md), design: [HLD](../docs/HLD.md) / [LLD](../docs/LLD.md), open items: [docs/KNOWN_ISSUES.md](../docs/KNOWN_ISSUES.md) and [docs/DEVELOPMENT_ROADMAP.md](../docs/DEVELOPMENT_ROADMAP.md).

**Sources:** the code in `ecommerce-gateway/` plus runs made today.
- Raw outputs: `analysis/pipeline_a_results.json`, `analysis/pipeline_b_dryrun.txt`.
- Repro scripts: `tools/pipeline_a_bench.py` (Pipeline A); Pipeline B was run as an inline script whose output is the dry-run file.

| | Pipeline A: Search & price intelligence | Pipeline B: Checkout & purchase |
|---|---|---|
| Purpose | Find a product on every store, show real prices/offers/delivery, compare, watch prices | Buy a product on a store with a chosen ID, GST and payment method (single or bulk) |
| **How it was run today** | **Live, end to end**, through the running app (127.0.0.1:5077), exactly as the UI calls it: 3 searches × 7 stores + product details + price-watch | **Up to the point where a browser would open**: real Flask routes, real validation, real engine locking, real bulk planning. `threading.Thread` was swapped for a recorder, so the store pipeline thread was **recorded, not started**. Plus 27 fake-checkout unit tests. **No live checkout**: it places real orders. |

There is **no LLM / ML model** in either pipeline. A search of the code for AI / LLM SDKs and API keys found nothing. Query understanding, relevance, offer parsing and matching are all rule-based (regex and HTML/JSON parsing).

---

## 1. Pipeline A: search → results → details

### 1.1 Stages (what happens, which component, data in/out)

| # | Stage | Component | Data in → out |
|---|---|---|---|
| A1 | User types a query | `BigSearchBar.jsx` → `searchService.searchAcrossConfiguredScrapers` | text → trimmed query |
| A2 | Query normalisation | `normalizeQuery` + `parseSmartQuery` (UI), same rules as `product_query.normalize_query` (backend) | "i phone 17" → "iphone 17"; price phrases ("under 20k"), rating ("4 star") and brand extracted |
| A3 | Fan-out | UI sends **7 parallel** `POST /api/brands/<slug>/scrape` (jiomart, reliance, flipkart, amazon, croma, samsung, xiaomi; 6 s timeout) | `{query, pages:3, pincode:110058, min/max_price…}` → `202 started` or `409 busy` |
| A4 | Request validation + job slot | `app.start_scrape`: query required, pages 1–10, prices ≥ 0, min ≤ max; **one running job per store** (`job_lock`); daemon thread `_run_job` | job state `running` |
| A5 | Store scrape | `scraper_registry.run_scraper` → store class loaded by file path → store-specific call (table 1.3) | raw product dicts |
| A6 | Relevance gate | `matches_query` (port of the UI filter) + `is_accessory_for_other` | raw → exact matches |
| A7 | Wider retry (phone searches with 0 exact on amazon/flipkart/croma/jiomart) | `any_product_mode()` → one more scrape without the store's phone-only filters; results **added** | + extra raw listings |
| A8 | Related fallback (still 0 exact) | `related_score ≥ 0.5`, no add-on listings (`is_add_on_listing`), top 10 | each product tagged `_match: exact/related`, `_match_query` |
| A9 | Persist | `app._save_products` → `data/<slug>/<slug>_products.json` + `.csv` (temp file + atomic replace) | files; job `completed`, count |
| A10 | Poll + fetch | UI polls `GET /status` every **1 s** (≤ 180 polls, 3 s timeout); on completed with the same query → `GET /products` (10 s timeout) | JSON products |
| A11 | Transform + filter | `transformUniversalScrapedItem` (no invented fields) → `filterProducts` (same rules as A6; "related" kept only for the same normalised query) | cards streamed into the grid; chip text; pills count; **lowest price uses exact matches only** |
| A12 | Live details (on click "Check live") | `GET /api/product-details?store&url` → `product_details.get_details` (host check, 10-min cache) → Amazon curl / Flipkart urllib / JioMart API → extractors | delivery, bank & other offers, seller, colour, model, specs, max qty, stock; `missing[]`, `note` |
| A13 | Comparison | `offersService` (client): same model (`isSameModel`) + same storage; **exact listings only** | per-store price or "Not found" |
| A14 | Background | `price_watch` every 30 min (re-runs the store search, matches by URL key, alert on drop); `store_health` every 6 h (canary search + details) | `data/price_watch/*.json`, `data/store_health/*.json`, optional SMTP email |

### 1.2 Measured results (live, today, 7 stores in parallel like the UI)

| Search | Wall time | Amazon | Flipkart | Croma | JioMart | Reliance | Samsung | Xiaomi |
|---|---|---|---|---|---|---|---|---|
| vivo t4 lite (phone) | **11.1 s** | 11.1 s · 3 exact | 2.0 s · 9 | 1.0 s · 5 | 3.0 s · 1 | 9.1 s · **403** | 1.0 s · 0 | 1.0 s · 0 |
| hp victus laptop | **7.3 s** | 7.3 s · 34 | 5.3 s · 23 | 1.2 s · 13 | 1.2 s · 7 | 7.3 s · **403** | 1.1 s · 0 | 1.2 s · 0 |
| one plus 13 (no exact on 3 stores) | **11.6 s** | 11.6 s · 10 related | 4.6 s · 7 exact | 3.7 s · 10 related | 2.5 s · 8 related | 7.6 s · **403** | 2.2 s · 0 | 1.7 s · 0 |

Times include the UI-style 1-second polling. `GET /products` took 1–54 ms, with payloads of 0–75 KB.

**Inside the process** (direct `run_scraper` timing):

| Search | Store | Normal call | Wider retry | Total |
|---|---|---|---|---|
| one plus 13 | Amazon | 11.14 s, 0 results | 7.63 s, 48 raw | 18.9 s |
| one plus 13 | Croma | 1.13 s, 0 results | 5.21 s, 30 raw | 6.4 s |
| vivo t4 lite | Amazon | 5.97 s | none | 6.0 s |

The relevance gate costs almost nothing: about **78,000 titles/s**.

**Live details** (`/api/product-details`):

| Store | Time | Fields found |
|---|---|---|
| Amazon | 1.7–1.9 s | delivery, bank & other offers, seller, colour, specs, stock (model on 1 of 3) |
| Flipkart | 0.8–1.5 s | bank offers, seller, colour, model, specs; delivery on 2 of 3 |
| JioMart | 2–327 ms (cache hits) | specs, model, seller, stock; colour/max qty on 2 of 3 / 1 of 3 |
| Croma | 1–4 ms | none, with a note (offers and delivery load with JavaScript) |

**Price-watch check** returns 202 in 3 ms; the check itself runs in the background.

**Store health** (earlier run): Amazon 12.4 s, Flipkart 2.1 s, Croma 0.7 s, JioMart 0.9 s, Reliance 14.4 s (failing, 403).

### 1.3 How each store is fetched (from the code)

| Store | Search transport | Details transport |
|---|---|---|
| Amazon | `curl` subprocess + urllib, HTML parsing (Selenium code present, driver=None in the API path) | curl, product page HTML |
| Flipkart | urllib + curl subprocess, HTML parsing | urllib, page HTML + embedded `bankOfferGrid` JSON |
| Croma | `curl_cffi` / requests, Croma search API JSON | not available (JS-rendered) |
| JioMart | `requests.Session`, JioMart search API JSON | JioMart product API JSON |
| Reliance | `requests.Session` → **HTTP 403 (Akamai)** every time | – |
| Samsung | `requests.Session` (samsung.com) | – |
| Xiaomi | adapter over an existing catalog file (none exists → 0) | – |

### 1.4 Pipeline A: bottlenecks, errors, inefficiencies

| # | Finding (measured / from code) | Impact | Suggested improvement |
|---|---|---|---|
| A-1 | **Amazon is always the slowest** (6–12 s; 18.9 s with the wider retry). Wall time = slowest store. | Search feels slow | Fetch Amazon pages in parallel / fewer pages for exact-model searches; show other stores immediately (already streamed) |
| A-2 | **Reliance burns 7–9 s per search on a guaranteed 403** (3 requests) | Wasted calls, red chip | Circuit-breaker: skip Reliance while Store Health says "failing", re-test on the 6-h check |
| A-3 | **Xiaomi is searched every time and always returns 0** (no catalog file); Samsung returns 0 for non-Samsung searches | 2 useless jobs per search | Remove Xiaomi from `SCRAPERS_CONFIG` (or give it a live source); call Samsung only for Samsung queries |
| A-4 | **1-second polling** × 7 stores | Up to 1 s extra latency, ~70 status calls per search | Server-Sent Events or one `/search` endpoint that streams per-store results |
| A-5 | **One result file per store, last search wins**; second search on a busy store → `409` | Two users/tabs overwrite each other; not multi-user | Job IDs per search (`/api/search/<id>`), results keyed by job, TTL cleanup |
| A-6 | Wider retry adds 5–8 s on stores with no exact match | Slower "no exact" searches | Run the wider retry concurrently with the normal call, or only when the normal call returned 0 raw results |
| A-7 | Legacy phone-only filters inside each scraper duplicate the central gate | Two places to maintain; the reason "one plus 13" needed a retry on Amazon/Croma | Move to "scrapers return everything, gate decides" store by store, verified with saved-HTML tests |
| A-8 | Croma details unavailable; JioMart colour/max-qty present on some products only; delivery dates for the store's default location | Gaps in the details panel | Headless browser for Croma; send the user's PIN to stores |
| A-9 | Flask development server (`app.run(threaded=True)`) although `waitress` is in requirements; `CORS(app)` for all origins; **no authentication** | Fine on 127.0.0.1, not for deployment | Waitress/gunicorn behind HTTPS reverse proxy + login; CORS limited to the UI origin |
| A-10 | UI bundle 364 KB JS + 77 KB CSS (one chunk) | Slower first load on mobile | Code-split pages (Orders, Store Health, checkout modal) |

---

## 2. Pipeline B: checkout & bulk purchase

### 2.1 Stages

| # | Stage | Component | Data in → out |
|---|---|---|---|
| B1 | User opens checkout on a card | `SamsungBulkBotModal.jsx` (all stores): profile 1–5, payment method, UPI ID, GST, card (CSV import), quantity | form → JSON |
| B2 | Request validation | `validate_checkout_request`: account 1–5; quantity whole 1–10 (>1 needs `confirm_auto_place`); product name ≤ 250; URL must be http(s) on that store's domain; payment method allowed for the store; UPI ID for UPI; card exists for card/EMI; GSTIN format **+ check character** (added today); login ID + default GST from `accounts.json` | `400` with a reason, or a normalised request |
| B3 | Reserve the engine | bulk-batch guard → `begin_run` under `engine.lock` (one active run per store), resets state, stores `run_context` (account, login email, GST, product, qty, payment, batch) | `202 started` / `409 busy` |
| B4 | Select pipeline | `pipeline_call`: Flipkart → `run_flipkart_pipeline`, Croma → `run_croma_pipeline`, Apple → `run_apple_pipeline`, others → `run_generic_store_pipeline` | function + args |
| B5 | Browser | visible Chrome via Selenium, persistent profile `~/.sale-fox/chrome-profiles/<store>/account_N`; screen streamed to the UI (`/screen`, `/live-view`) | live window |
| B6 | Store flow (Flipkart example, from its logs/steps) | product page → PIN deliverability → **Buy Now** (retry once) → verify cart quantity → login: saved session, else type login ID → **OTP** (`status=awaiting_otp`, user types it in the UI, `/submit-otp`; 3-min wait) → address → order summary → Continue | step 1–4, progress 10→82 % |
| B7 | Payment | `handle_platform_payment` → store class in `automation/payment_systems/` (COD / UPI / cards; Croma also EMI, net banking, GST) | success or `RuntimeError` |
| B8 | Finish & record | `finish_flow` / `handle_pipeline_error` → `record_order` (once per run) → `data/orders/orders.csv` (ORDER_FIELDS incl. order_id, login_email, gst, address, status, batch) → optional e-mail | Orders page, Excel export |
| B-bulk | Bulk | `/bulk/start`: total 1–500, ≤ 10/order, distinct profiles, **tick + typed total**; every planned order is validated with B2 **before** starting; `run_batch` runs orders **one at a time**, pause between, **stops at the first order that is not confirmed** | batch status, rows tagged with batch id |

### 2.2 Measured results (dry run through the real routes; no browser opened)

| Request | Result |
|---|---|
| no JSON body / no product name / account 7 | 400, clear reason |
| Amazon URL on Flipkart, `javascript:` URL | 400 "product_url must belong to Flipkart." |
| net banking on Flipkart, UPI without ID, card with none configured | 400, clear reason |
| quantity 5 without confirmation / 11 / "2.5" | 400 |
| **GSTIN `22AAAAA0000A1Z0` (wrong check character)** | **was 202 (accepted)**. **Fixed today**: now 400. 3 of 3 real-format GSTINs still pass. |
| valid COD, profile 2, GST 27AAPFU0939F1ZV | 202; engine `starting`; recorded call: `run_flipkart_pipeline(engine, 2, 'vivo T4 Lite 5G', url, 0, 'cod', '', 1, '')`; log shows login ID jk***@rediffmail.com |
| second start while reserved / single start during a bulk batch | 409 |
| stop | 200 → status `cancelled` |
| bulk: no tick / tick only / wrong typed total / duplicate profiles / 501 units | 400 each |
| bulk valid 25 units, 10/order, profiles [1,2] | 202; plan (1:p1×10, 2:p2×10, 3:p1×5); `run_batch` recorded, not run |
| plan 100 units, 10/order, 5 profiles | 10 orders, profiles 1→5 rotating |
| fake-checkout tests (bulk, order log, accounts) | 27/27 pass after fixing two test fixtures that used made-up GSTINs |

**From the code (not run):**
- The Flipkart pipeline has **28.3 s of fixed `time.sleep`** before payment.
- There are **81 `time.sleep` calls** in `unified_automation.py` and **54** in `payment_systems/`.

### 2.3 Pipeline B: bottlenecks, errors, risks

| # | Finding | Impact | Suggested improvement |
|---|---|---|---|
| B-1 | **Never run live** on any store; selectors date from the original developer's version | Unknown success rate; biggest risk | One watched COD order per store with a test ID, then cancel; save HTML of each step for regression tests |
| B-2 | **135 fixed sleeps** (≥ 28 s on Flipkart before payment) | Slow (100 units = 10 orders × ≥ 30 s + OTP + pauses) and brittle on slow pages | Replace with explicit Selenium waits on the next element |
| B-3 | GSTIN check character not verified | Mistyped GST accepted | **Fixed today** (`accounts.gst_check_char`) |
| B-4 | GST typed on the store page only on Croma; net banking only on Croma | PRD gap | Add GST/business-invoice step per store (needs logged-in sessions) |
| B-5 | One engine per store → one checkout per store at a time; bulk is sequential | Throughput limit (by design, safer) | Parallel engines per profile later, after B-1 |
| B-6 | Visible Chrome + manual OTP (rediffmail inbox for Flipkart) | Needs a desktop session and a person | Keep human-in-the-loop; consider a mail-reading OTP helper only with the client's approval |
| B-7 | Engine and bulk state are in memory | Restart loses run/batch progress (order rows already written stay) | Persist batch state to disk |
| B-8 | One global delivery address (`AUTOMATION_CUSTOMER_*`) | PRD wants per-order addresses | Address per profile in `accounts.json` |
| B-9 | Cards: CSV import kept in memory only, or `AUTOMATION_CARDS_FILE` | Good for safety; re-import after restart | Keep |

---

## 3. Step-by-step comparison

| Aspect | Pipeline A (search) | Pipeline B (checkout) |
|---|---|---|
| Trigger | Every search; background schedulers | Explicit user action (+ double confirmation for bulk) |
| Side effects | Read-only on stores; writes local JSON/CSV | **Places real orders, moves money** |
| External I/O | HTTP (curl, urllib, requests, curl_cffi) to search pages/APIs | Real Chrome (Selenium) on store checkout |
| Concurrency | 7 stores in parallel; 1 job per store | 1 run per store; bulk orders sequential |
| Human in the loop | None | Login OTP, card 3-D Secure, UPI approval, captcha |
| Validation | Query/pages/prices; host check for details | 12+ checks incl. domain, payment, GSTIN checksum, confirmations |
| Failure mode | Store shows "Blocked / Error / no match"; others continue | Fail-closed: stop, record status, bulk stops at first problem |
| State | Files per store (last search wins) + caches | In-memory engine state + `orders.csv` |
| Typical latency (measured) | 7–12 s per search (Amazon-bound); details 0.8–1.9 s | Not measured live; ≥ 28 s fixed waits on Flipkart before payment |
| Test coverage | Unit + parity (33 queries) + saved real pages + live runs | Unit tests with fake checkouts; dry run through routes; **no live run** |
| Verification status | **Verified live today** | **Verified up to the browser hand-off only** |

## 4. Changes made during this analysis
1. **GSTIN check character** validation (`automation/accounts.py`). Two test fixtures (`test_accounts.py`, `test_orders.py`) used made-up GSTINs and were corrected.
2. (Same session, before the analysis) flexible search: normalisation, the wider retry, labelled related results, and store pills counting the current search. See `CHANGES.md` Step 20.

Backend tests after the changes: **101 run, 100 pass**. The one failure, `test_xiaomi_adapter_uses_existing_catalog_without_network`, needs a Xiaomi catalog that doesn't exist and was failing before these changes too.
