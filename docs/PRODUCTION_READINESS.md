# Production-readiness checklist (7 Dec 2026)
Scope: single-operator local deployment (ADR-001).

| Area | Item | Status | Evidence |
|---|---|---|---|
| Security | API auth (token / cookie), Host / Origin / CORS, rate limits | ✅ | test_security (18), live 401 / 403 / 421 |
| Security | Login-required mode redirects pages and protects the API | ✅ | test_security; Docker validation |
| Security | Secrets git-ignored; no card / OTP / password storage | ✅ | `.gitignore`, `git check-ignore` |
| Security | Personal data masked in API / UI; reveal audited | ✅ | test_orders, screenshot 10 |
| Security | Container non-root, read-only, caps dropped | ✅ | Docker validation |
| Safety | Human approval with one-time nonce; price-jump block; bot never pays | ✅ | test_review_guard, live boundary runs |
| Data | SQLite WAL + migrations + backup command | ✅ | DATABASE_MIGRATION |
| Data | Scheduled backups | ⚠️ manual | roadmap 4 |
| Reliability | Bulk idempotency, reconciliation, restart recovery | ✅ | test_bulk_state, live bulk test |
| Reliability | Production WSGI server | ✅ Docker (waitress); host uses the Flask server bound to 127.0.0.1 | – |
| Data integrity | Live prices only, status + provenance | ✅ | SCRAPER_INTEGRATION_REPORT |
| Testing | Unit / API / DB / security / E2E all green | ✅ | 197 run, 0 failed; E2E 9 / 9 |
| Testing | Live checkout on every ordering store | ⚠️ Flipkart + Amazon only | KNOWN_ISSUES 4–5 |
| Observability | Logs, request_id on errors, audit log | ✅ basic | – |
| Observability | Alerting on store breakage | ⚠️ Store Health page only | roadmap 7 |
| Docs | HLD / LLD / API / DB / deployment / security / test docs | ✅ | `docs/` |
| Ops | Deployment validated (host + Docker) | ✅ | DEPLOYMENT_GUIDE |

**Verdict:**
- **Ready** for supervised use by the operator on this Mac for search, comparison, alerts, order tracking and Flipkart / Amazon ordering with approval.
- **Not yet ready** for unattended bulk ordering on JioMart / Reliance / Samsung / Croma (needs supervised live runs), or for remote / multi-user access.
