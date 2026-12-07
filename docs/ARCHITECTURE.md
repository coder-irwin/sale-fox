# Architecture overview (7 Dec 2026)

## Runtime view
```
┌───────────────────────────── operator's Mac ─────────────────────────────┐
│                                                                           │
│  Browser ── http://127.0.0.1:5077 ──► Flask (waitress / dev server)       │
│                                        ├─ security.py (every request)     │
│                                        ├─ REST API  /api/*                │
│                                        ├─ dashboard (React dist)          │
│                                        ├─ threads: scrape jobs (per store)│
│                                        ├─ threads: checkout engines (1 per│
│                                        │   store, 1 run at a time)        │
│                                        ├─ threads: bulk runner            │
│                                        └─ schedulers: price watch 30 min, │
│                                            tracking 3 h, store health 6 h │
│                                                                           │
│  SQLite  data/salefox.sqlite3 (WAL)   ~/.sale-fox/api_token (0600)        │
│  Chrome profiles ~/.sale-fox/chrome-profiles/<store>/account_N            │
│  Mailbox profiles ~/.sale-fox/chrome-profiles/mailbox/<id>                │
└───────────────────────────────────────────────────────────────────────────┘
              │ HTTPS                      │ Chrome (DevTools, Selenium)
              ▼                            ▼
  store sites / official-store APIs    store checkouts & My Orders pages
```

## Layers
1. **Presentation:** React SPA. It talks only to `/api/*` on the same origin; the session cookie is set when the page loads.
2. **API:** Flask routes. Validation lives at the route; the security guard runs first.
3. **Domain services:**
   - search: registry, scrapers, product_query;
   - offers: price_breakdown, product_details;
   - purchasing: unified_automation, review_guard, payment_systems, bulk_runner;
   - monitoring: price_watch, order_tracking, store_health.
4. **Persistence:** `db.py` (SQLite) for orders, events, bulk, watches, observations, notifications and audit; JSON / CSV export files under `data/<store>/` for scraped results.
5. **Integration:**
   - store HTTP (requests / curl_cffi);
   - Selenium-driven Chrome profiles (the operator's real sign-ins);
   - SMTP.

## Concurrency model
- Each store has one checkout engine with a lock; one run at a time per store. Different stores can run at the same time.
- Scrape jobs run one thread per store; state is kept in `jobs[slug]` under `job_lock`.
- SQLite in WAL mode with short transactions; the busy timeout covers scheduler / request overlap.

## Trust boundaries
| Boundary | Control |
|---|---|
| Browser → API | token / cookie, Host / Origin, CORS, rate limit |
| API → store sites | read-only scraping; checkout only through approved runs |
| Bot → payment | stops at the bank / UPI / card step; the person pays |
| Data at rest | personal data masked in API summaries; secrets git-ignored; no card / OTP / password storage |

See ARCHITECTURE_DECISIONS.md for why things are this way.
