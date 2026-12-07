# Final delivery report: Sale-Fox, 7 Dec 2026

## 1. Summary
Sale-Fox searches 10 stores live, compares prices with every bank offer, watches prices, and buys through Flipkart and Amazon with a human approval before the final click. Orders are tracked in a dashboard. The 16-phase hardening plan is done except the items in §5.

**Tracker:** 59 tasks in MASTER_TODO.md:
- 46 COMPLETED
- 3 PARTIALLY_COMPLETED
- 8 NOT_STARTED
- 2 BLOCKED
- 0 FAILED

## 2. Delivered (verified)
| Area | Delivered | Verified by |
|---|---|---|
| Search | 10 stores in parallel; Apple / vivo / OPPO / Mi now live (hard-coded catalogues retired); status per store | live acceptance log; 4 / 4 official prices equal product pages |
| Offers | all offers + price after each + eligibility + best-price explanation (Flipkart, Amazon, Croma, JioMart, Reliance); GST invoice check | live comparison (screenshots 04–05) |
| Purchasing | COD; UPI / Net Banking to the payment boundary; card-check stop; one-time approval nonce; price-jump block | 6 real COD orders placed & cancelled (6 Dec); live boundary runs (nothing paid) |
| Bulk | persistent state machine, idempotency, reconciliation, pause / resume / cancel, restart recovery, review | 12 tests + live pause / stop / cancel (0 orders) |
| Price alerts | SQLite history, thresholds, dedupe, notification history, email | 23 tests + live check (no false alert) |
| Orders | amounts, events, masking + audited reveal, sort / page / date filter, detail, tracking, cancel | tests + live UI (101 rows) |
| Database | SQLite WAL, migrations v1–v2, legacy import, backup | migration counts (DATABASE_MIGRATION.md) |
| Security | token + cookie, login mode, Host / Origin / CORS, rate limits, error masking, secret handling | 18 tests + live checks + Docker validation |
| QA | 197 automated tests (0 failing) + 9 dashboard E2E; QA reports | TEST_RESULTS.md, REGRESSION_REPORT.md |
| Evidence | 12 screenshots + 3 recordings | `evidence/README.md` |
| Deployment | host run script; Docker image + compose (non-root, read-only) validated | DEPLOYMENT_GUIDE.md |
| Docs | HLD, LLD, architecture, 8 ADRs, API, DB, security, purchasing, bulk, alerts, orders, QA, deployment, roadmap, known issues | `docs/` |
| Repo | README, CONTRIBUTING, SECURITY, CODE_OF_CONDUCT, CHANGELOG, CI (tests, E2E, lint, build, Docker smoke, secrets guard); sanitized publish script | `tools/publish_github.py` |

**Third-party cost:** none. No paid API, proxy, CAPTCHA or AI service; stores' own sites only.

## 3. Test status (7 Dec 2026)
- Unit / API / DB / security: **197 run, 187 passed, 0 failed, 10 skipped** (the 9 E2E tests and 1 live test run separately).
- Dashboard E2E: **9 / 9**.
- The sanitized GitHub copy passes the same suite.

## 4. Real orders
- 6 Dec: 6 real COD orders placed with approval; all cancelled and the cancellation confirmed on the stores.
- **No order was placed on 7 Dec.** The Amazon F07 replacement (₹12,339) awaits the owner's explicit yes.

## 5. Not done / limits (details: KNOWN_ISSUES.md)
- **Partial:**
  - UPI (Flipkart ✅; Amazon shows no UPI for the tested order);
  - saved-card payment (stops at the card form by design);
  - alert channels (dashboard + email; WhatsApp needs a Business account).
- **Not started:**
  - offers for official stores;
  - GST check for JioMart / Reliance / Croma;
  - JioMart / Reliance UPI / card ordering and tracking;
  - 5 IDs on Amazon / JioMart / Reliance (needs client data);
  - HTTP retry backoff;
  - legacy cleanup;
  - splitting `unified_automation.py`.
- **Blocked:** Croma checkout (automated login); Flipkart Minutes map pin.

## 6. Owner actions
1. Decide on the Amazon F07 order (₹12,339).
2. Provide client inputs: delivery address, numbers, Client Co B GST mapping, Flipkart ID 4 PIN, Amazon Business, SMTP.
3. Approve the supervised live runs for JioMart / Reliance / Samsung / Croma (one cancelled COD order each).
