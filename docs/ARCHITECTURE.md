# Architecture overview (9 Dec 2026)

Short version of [HLD.md](HLD.md); module internals in [LLD.md](LLD.md).

```
React UI (dist/, served by Flask)
   │  X-SaleFox-Token / salefox_session cookie
   ▼
Flask app.py ── security.py (token, Host/Origin, CORS, rate limit)
   ├─ search:   scraper_registry.py → scrapers/ (10 stores, parallel) → product_identity / product_query (ranking)
   ├─ compare:  compare_everywhere.py, price_breakdown.py (offers + GST, 15-min cache), product_details.py
   ├─ ordering: automation/unified_automation.py (AutomationEngine per store, pipelines)
   │              ├─ payment_systems/* (COD, UPI QR, cards, net banking per store)
   │              ├─ review_guard.py (approval before every final click)
   │              ├─ upi_watch.py (store QR in the UI, paid / failed / expired)
   │              ├─ bulk_runner.py + bulk_quantity.py (bulk plans, rotation, idempotent units)
   │              └─ chrome_session.py (one signed-in Chrome profile per store account)
   ├─ orders:   order_log.py + db.py (SQLite), order_tracking.py (My Orders), order_cancel.py (store cancel flows)
   ├─ alerts:   price_watch.py (every 30 min), store_health.py (every 6 h)
   └─ otp_mailbox.py (Flipkart login OTPs from the account's inbox)
```

Runtime: one Mac, Flask on 127.0.0.1:5077 (`tools/run_app.sh`), background headless Chrome per store profile, a
visible window on the second screen only when a person must log in or enter an OTP. Data in SQLite
(`data/salefox.sqlite3`); account IDs / GST in `accounts.json` (not committed).

Store reach (9 Dec 2026): 10 stores searched; ordering on Amazon, Flipkart, JioMart, Croma, Reliance Digital
(Samsung, Apple, vivo engines exist without accounts).
