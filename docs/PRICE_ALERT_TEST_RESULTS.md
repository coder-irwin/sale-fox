# Price-drop alert test results — 9 Dec 2026

Code: `price_watch.py`, tables `price_watches` / `notifications`, routes `/api/price-watch*`, `/api/price-alerts*`,
UI `WishlistPage.jsx`. Scheduler: every `PRICE_WATCH_INTERVAL_MIN` (30) minutes; 0 disables it.

Automated: `test_price_watch.py` (16) and `test_price_alerts_db.py` (7) — **all OK**. Covered: add validates and
dedupes; only the watched listing is checked (other listings / search pages refused; exact title as fallback when
the link changes); blocked store records an error, not a price; drop measured from the last check; target price,
₹ amount and % thresholds; no duplicate alert for the same drop the same day; history stored with every check;
read flags; e-mail only when SMTP is configured; one check at a time; isolated database in tests.

Live: the dashboard banner showed a real drop on 9 Dec ("Samsung Galaxy F07 (Green, 64 GB) on Flipkart is now
₹11,499 (was ₹11,999)"); dashboard E2E `test_08_price_alerts_page` passes.
