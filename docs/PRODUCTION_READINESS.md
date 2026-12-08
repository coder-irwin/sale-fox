# Production-readiness checklist (updated 9 Dec 2026)

| Area | Status | Evidence / gap |
|---|---|---|
| Final-step approval on every order and payment step | ✅ | review guard + `confirm_final`; 259 tests; live on all 5 stores |
| Truthful results (no false "Confirmed" / "Cancelled") | ✅ | payment watcher rules, order-ID reading, store-verified cancel (9 Dec fixes) |
| Real orders end to end | 🟡 | COD on Amazon / Flipkart / JioMart; UPI on Croma; card / net banking / Reliance not yet |
| Bulk with rotation, pause / resume / cancel, restart-safe | ✅ | real on 3 stores, rehearsal on 5; state machine tests |
| Tracking and cancel | ✅ / 🟡 | tracking on 5 stores; dashboard cancel on 4 (fresh JioMart / Croma cancel from the UI pending) |
| Security (token, cookie, Host / Origin, CORS, rate limits, safe errors) | ✅ | `test_security.py` 18 / 18 |
| Personal data | ✅ | masked in the UI, audit on reveal; never committed; sanitized public repo; recordings local only |
| Backups / migrations | ✅ | `db.py backup`, versioned migrations |
| Monitoring | 🟡 | store health every 6 h + alerts in the dashboard; no external alerting (SMTP not configured) |
| Deployment | 🟡 | runs on the operator's Mac; Docker for API only; remote hosting not decided |
| Accounts | 🟡 | Amazon 2, Flipkart 5, JioMart 2, Croma 2, Reliance 1 |
| GST | 🟡 | Flipkart, JioMart, Croma ✅; Reliance blocked by its own check; Amazon needs Business |
| Documentation | ✅ | HLD, LLD, design, API (generated), store integrations, database (generated), dev guide, status |
