# Retired: hard-coded catalogue scrapers (6 Dec 2026)

These scrapers served Apple / OPPO / vivo / Xiaomi results from catalogues written into the code
(`AUTHENTIC_IPHONE_CATALOG`, `AUTHENTIC_OPPO_CATALOG`, `AUTHENTIC_VIVO_CATALOG`), plus invented fallback prices
and ratings. That broke the rule "never present a hard-coded value as a live price":
- iPhone 16 was shown at ₹79,900 while apple.com said ₹89,900;
- vivo / OPPO / Mi returned 0 for their own current phones.

Replaced by `scrapers/official_stores.py`, which reads each brand's own store live (see
`docs/SCRAPER_INTEGRATION_REPORT.md`). Kept here only for history; nothing imports these files.
