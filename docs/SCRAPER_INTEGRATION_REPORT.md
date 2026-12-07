# Scraper integration report (Phase 3): 7 Dec 2026, 00:30 IST

Goal: every price shown is read live from the store at request time; empty results always say why.

## 1. What changed
| Store | Before | Now | Source |
|---|---|---|---|
| **Apple** | apple.com configurators for 2 models **merged with a hard-coded catalogue** (`AUTHENTIC_IPHONE_CATALOG`); invented fallback prices (₹79,900 / ₹1,64,900) and fake ratings (4.8–4.9, "350 reviews"); storage missing | Live only: lineup from `apple.com/in/shop/buy-iphone` (6 models today), every colour × storage with its price from each model page's `productSelectionData`; no ratings invented; stock reported as *unknown* (the page doesn't say) | `scrapers/official_stores.py::scrape_apple` |
| **vivo** | Hard-coded `AUTHENTIC_VIVO_CATALOG`; 0 results for current phones | Live vivo e-store `shop.vivo.com/in/products/phone` (embedded product list: name, selling price, MRP, stock, product id) | `scrape_vivo` |
| **OPPO** | Hard-coded `AUTHENTIC_OPPO_CATALOG` + gsmarena images; 0 for Reno 14, unrelated items for iPhone | Live: product codes from `oppo.com/in/smartphones/` → OPPO's own price service (per variant: name, `nowPrice`, MRP, stock, product URL) | `scrape_oppo` |
| **Mi (Xiaomi)** | 0 results; its only unit test failed (expected a catalogue that did not exist) | Live mi.com search API `in-go.buy.mi.com/in/v2/search/result` (name, "from" price, market price, on-sale flag, variants, product link) | `scrape_mi` |
| Samsung | Invented prices for unpriced models (fixed in step 37) | Real catalogue prices only | `samsung_scraper.py` |
| Amazon / Flipkart / JioMart / Croma / Reliance | Live | Unchanged (Reliance through its browser profile, step 32) | – |

- The retired catalogue scrapers moved to `legacy/retired_hardcoded_catalogues/` (nothing imports them).
- The dashboard no longer hides Apple / OPPO / vivo (`HIDDEN_STORES` is empty), so all **10** PRD stores are searched and shown.

## 2. Store status model
The registry and API (`/api/brands/<store>/status` → `result_status`, `result_reason`, `checked_at`) report:

| Status | Meaning (shown on the store chip, full text on hover) |
|---|---|
| SUCCESS | Live prices found (exact matches) |
| RELATED_ONLY | No exact match; closest related products shown, labelled "Related (not exact)" |
| NO_MATCH | Store reachable, but it does not sell a matching product right now ("0 · not sold") |
| BLOCKED_BY_STORE | The store refused automated access (HTTP 401/403, captcha) |
| STORE_NOT_REACHABLE | Timeout / connection failure |
| RATE_LIMITED | HTTP 429 |
| TEMPORARY_ERROR | 5xx or other transient errors |
| PARSE_ERROR | The store page changed and could not be read |
| NOT_SUPPORTED | Store/feature not supported |

Official-store scrapers raise `StoreError(status, message)`; other errors are classified by `classify_error()`. Tests: `test_official_stores.StatusModelTests`.

## 3. Price provenance
Every product returned by `/api/brands/<store>/products` carries:
- `_source_brand` (platform), `title`, `url`, `price` / `price_num`, `_currency` = INR;
- `in_stock` / `availability` (true / false / unknown, never assumed);
- `_checked_at` (extraction timestamp);
- `_source_type` (`live_store_data` for official-store APIs and pages, `live_store_search` for marketplace searches);
- `_source_url` (the endpoint or page the price came from);
- `_match` (exact / related).

Official-store items also have `price_note` (e.g. Mi "from ₹16,499 (variants …)").

## 4. Product matching
- **Normalization:**
  - "i phone 17" → "iphone 17";
  - glued model numbers are split the same way in searches and titles ("Reno16" ↔ "reno 16"; "Reno16c" stays a different model);
  - storage must match when both sides state it;
  - variant words (Pro / Max / Ultra / Plus / Lite / FE / mini …) must match;
  - new ≠ refurbished ("Certified Re-Newed").
- **Bug fixed this phase:** "oppo reno16" returned NO_MATCH on OPPO's own store because titles like "OPPO Reno16 5G" were not split like the search. Backend (`product_query.matches_query` / `related_score`) and frontend (`searchService`) now use the same split.

## 5. Live acceptance (all 10 platforms, 7 Dec 2026, from the running app)
Full output: `logs/acceptance_10_platforms.txt`.

| Query | Amazon | Flipkart | JioMart | Croma | Reliance | Samsung | Apple | vivo | OPPO | Mi |
|---|---|---|---|---|---|---|---|---|---|---|
| vivo t4 lite (PRD example) | ✅ ₹16,849 | ✅ ₹14,999 | ✅ ₹19,499 | ✅ ₹10,999 | NO_MATCH | NO_MATCH | NO_MATCH | **NO_MATCH** (vivo's e-store doesn't sell the T4 Lite) | NO_MATCH | NO_MATCH |
| redmi note 14 | RELATED_ONLY | ✅ ₹14,989 | ✅ ₹20,999 | RELATED_ONLY | NO_MATCH | NO_MATCH | NO_MATCH | NO_MATCH | NO_MATCH | ✅ **₹16,499** |
| iphone 17 | ✅ ₹94,900 | ✅ ₹92,100 | ✅ ₹99,900 | ✅ ₹94,990 | ✅ ₹99,900 | NO_MATCH | ✅ **₹99,900** | NO_MATCH | NO_MATCH | RELATED_ONLY |
| oppo reno16 | RELATED_ONLY | NO_MATCH | NO_MATCH | ✅ ₹65,999 | NO_MATCH | NO_MATCH | NO_MATCH | NO_MATCH | ✅ **₹65,999** | NO_MATCH |

(₹ = cheapest exact, in-stock-or-unknown listing.)

## 6. Price verification against the store's own product page (browser, 00:25)
| Store | Product | Scraped | On the product page |
|---|---|---|---|
| vivo | X500 Pro 12GB+256GB Eternal Black | ₹1,49,999 | found · shop.vivo.com/in/product/10383 |
| OPPO | Reno16 5G Starry White 8+128GB | ₹65,999 | found · oppo.com/in/product/reno16-5g.P.P1110156 (same as Croma's ₹65,999) |
| Mi | Redmi Note 14 5G | ₹16,499 | found · mi.com/in/product/redmi-note-14-5g/ |
| Apple | iPhone 17 (Mist Blue, 256 GB) | ₹99,900 | found · apple.com/in/shop/buy-iphone/iphone-17 |

## 7. Tests
- `test_official_stores.py`: parsers on **recorded** store responses (`tests_data/official_stores/*.gz`, captured 6 Dec 2026). These are recorded-data tests, not proof the stores are up today.
  - vivo X500 Pro Max price; T4 Lite → [] (NO_MATCH);
  - OPPO K14 `nowPrice` ₹28,999 vs MRP ₹47,999;
  - Mi Redmi Note 14 ₹16,499;
  - Apple iPhone 16 ₹89,900 only, stock unknown, storage in titles;
  - status classification and HTTP mapping.
- Live check: `LiveStoreTests` (run with `SALEFOX_LIVE_TESTS=1`).
- The old failing `test_xiaomi_adapter_uses_existing_catalog_without_network` was replaced by `test_xiaomi_adapter_runs_live_store_parser` (recorded response through the registry, checks provenance fields).
- Full suite: **167 run, 166 pass, 1 skipped (live)**: the first fully green run.

## 8. Limitations (honest)
- **Apple:** apple.com's buy pages show no stock flag in this data, so availability is "unknown".
- **Mi:** search returns one row per model with a "from" price; per-variant prices are on the product page (not read yet).
- **vivo e-store:** sells about 16 phones; T-series / some Y-series are marketplace-only, so NO_MATCH is correct for them.
- **Reliance:** search depends on the Reliance checkout browser profile staying open and logged in.
- **Bank offers:** not read for the 5 brand stores yet (B3); listed prices only.
- **Brand-store endpoints are undocumented public site APIs:** a site redesign shows up as PARSE_ERROR (and on the Store Health page), never as a made-up price.
