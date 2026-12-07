# Price-drop alert test results (Phase 7): 7 Dec 2026

## Design
- **Storage:** SQLite (`price_watches`, `products` + `price_observations` = history, `notifications` = alert history).
- **Checks:** every check re-runs the store's real scraper, finds the same listing (by product link, then exact title) and stores an observation (time, price, stock, source).
- **Alert rule:** price below the last observed price **and**:
  - no thresholds set (any drop); or
  - drop ≥ `min_drop_amount` ₹ or ≥ `min_drop_percent` %, measured from the last alerted price (or the first price), so small steps add up; or
  - target price reached (always alerts).
- **Duplicate prevention:** `notifications.dedupe_key` = watch + price + day (UNIQUE); a price that bounces back and drops to the same value the same day alerts once.
- **Channels:** dashboard (Price Alerts page, unread badge) always; email when `tools/mail.env` holds SMTP settings; the delivery result is stored per notification.
- **API:**
  - `POST /api/price-watch` (target_price, min_drop_amount, min_drop_percent);
  - `PATCH /api/price-watch/<id>` (change conditions);
  - `POST /api/price-watch/check`;
  - `GET /api/price-alerts`; `POST /api/price-alerts/read`.
  - Scheduler every 30 min (`PRICE_WATCH_INTERVAL_MIN`).

## Automated tests: simulated observations in an isolated test database (clearly not live prices)
`test_price_watch.py` (16, pre-existing, now on SQLite) + `test_price_alerts_db.py` (7): **23 / 23 pass**.

| # | Required test | Result |
|---|---|---|
| 1 | Create a price watch | ✅ add validates store / link / price, dedupes the same product |
| 2 | Record a baseline price | ✅ first observation stored at creation (`watch_added`) |
| 3 | Simulated lower observation (test DB) | ✅ drop creates an alert with old / new price, % and source |
| 4 | Verify the alert | ✅ amount threshold accumulates; % threshold; target overrides thresholds; same / higher price → no alert |
| 5 | Notification history | ✅ newest first, read flags, `mark_alerts_read` |
| 6 | Duplicate prevention | ✅ bounce-and-repeat drop → 1 notification |
| 7 | Live monitoring | see below |
| – | Store blocked / product missing | ✅ error recorded, **no price change** (pre-existing tests) |
| – | Conditions via API | ✅ PATCH sets / clears thresholds; invalid → 400; unknown → 404 |

## Live (real store, 7 Dec 08:48)
- Watch added: Flipkart Samsung Galaxy F07 at ₹11,999, minimum drop ₹200.
- `POST /api/price-watch/check` re-scraped Flipkart: price **₹11,999** (unchanged).
  - History: 08:48 ₹11,999 (added), 08:49 ₹11,999 (live check).
  - `last_error` none.
  - **0 alerts**: correct, nothing dropped.
- **No price drop was simulated against a live product.** A live alert will appear only when the store's price really falls by ≥ ₹200; the scheduler keeps checking every 30 min.
