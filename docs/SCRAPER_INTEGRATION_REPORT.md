# Scraper integration report — 9 Dec 2026

Code: `scraper_registry.py` (registry, parallel runs, status model), `scrapers/brand_scrapers/*`,
`scrapers/official_stores.py`, `product_query.py` (query understanding), `product_identity.py` (brand / model /
storage / colour / refurbished), UI ranking `services/relevance.js`.

## Live run (9 Dec 2026, 02:55 IST, query "samsung galaxy s25", all 10 started together from the API)
| Store | Status | Listings |
|---|---|---|
| Amazon | Live prices found | 11 |
| Flipkart | Live prices found | 10 |
| Reliance Digital | Live prices found | 9 |
| Croma | Live prices found | 4 |
| JioMart | Live prices found | 3 |
| Samsung | Live prices found | 17 |
| Apple, OPPO, vivo, Mi | Store reachable, does not sell a matching product (correct for a Samsung phone) | 0 |

Store health (scheduled, 9 Dec 02:26): Amazon, Flipkart, JioMart, Croma, Reliance all OK (test search + product page).

## Status model
Each store reports one of: live prices found, related models only, store reachable but not sold, blocked by the site,
error — shown as chips in the UI. Sponsored prefixes are stripped; results are grouped into one card per product and
ranked by relevance (exact model first).

## Known limits
Amazon occasionally serves a JavaScript challenge (slower browser fallback); Reliance blocks plain HTTP (browser
profile fallback); Flipkart search stock is not location-aware. See [KNOWN_ISSUES.md](KNOWN_ISSUES.md).
