# Test plan

## Levels and how to run
All commands run from `ecommerce-gateway/sale-fox-backend-main` with the project venv.

| Level | Kind | Command | External services |
|---|---|---|---|
| Unit / integration / API / DB | `unittest`, Flask test client, temp SQLite | `AUTOMATION_CHECKOUT_DISABLED="" .venv/bin/python -m unittest discover -p "test_*.py"` | none (mocked / recorded) |
| Scraper parsers | recorded live responses (`tests_data/`) | included above | none |
| Live store check | real stores | `SALEFOX_LIVE_TESTS=1 … -m unittest test_official_stores` | **live** (read-only) |
| Dashboard E2E | built React app + in-process Flask on :5099 + headless Chrome; temp DB; mocked store responses | `FRONTEND_DIR=../sale-fox-frontend-main SALEFOX_E2E=1 … -m unittest test_frontend_e2e` | none |
| Live workflow checks | the running app against real stores, stopped at the approval / payment boundary | `tools/full_pipeline_run.py`, `/tmp` boundary scripts (see `logs/`) | **live**, never approved |

**Labels used in results:**
- **mocked**: fake responses;
- **recorded**: real responses saved earlier;
- **live**: real store at test time.

A mocked or recorded pass is never presented as proof that a store works today.

## Coverage by category
| Category | Where |
|---|---|
| Unit | product_query, price_breakdown, price_check, otp_mailbox, accounts, store parsing, official-store parsers |
| Integration | registry → scrapers, order log ↔ SQLite, tracking, cancel, bulk runner ↔ engine |
| API | test_app, test_orders, test_bulk, test_bulk_state, test_security, test_price_alerts_db, test_product_details |
| Database | test_orders (events, masking), test_bulk_state (FK, idempotency, recovery), test_price_alerts_db (dedupe, isolation), DATABASE_MIGRATION (import counts) |
| Scraper | test_official_stores, test_store_parsing, test_bugfixes, test_product_details, live acceptance (`logs/acceptance_10_platforms.txt`) |
| Frontend / E2E | test_frontend_e2e (9) |
| Bulk workflow | test_bulk, test_bulk_state + live pause / stop / cancel (`logs/bulk_live_test.txt`) |
| Error handling | blocked store, parse error, timeouts, COD not available, store-cancelled orders, retries, internal-error masking |
| Security | test_security (18), bulk auth tests, live 401 / 403 / 421 / 409 checks |
| Regression | the full suite after every phase (REGRESSION_REPORT.md) |
| Performance | live timings (TEST_RESULTS.md §4) |

## Entry / exit criteria
- **Entry:** app builds; venv installed; tests isolated (temp DB / data); the real database is checked for unchanged counts after each run.
- **Exit:** all automated tests pass (skips only for opt-in live / E2E runs, which are run separately); P0 items COMPLETED or BLOCKED with a reason; live checks re-run on the day of a release.
