# Documentation index

## Current (updated 9 Dec 2026, grounded in the code)
| Document | Contents |
|---|---|
| [PROJECT_STATUS.md](PROJECT_STATUS.md) | What is proven end to end, what is verified to the pay step, what is not; completion range |
| [HLD.md](HLD.md) | Purpose, context, components, key flows, safety design, deployment, store coverage |
| [LLD.md](LLD.md) | Engine states, request validation, pipelines, payment systems, approval guard, bulk, payment watcher, tracking, cancel, data model, frontend |
| [DESIGN.md](DESIGN.md) | UI screens and states, safety mechanisms and where they live, accounts |
| [API_DOCUMENTATION.md](API_DOCUMENTATION.md) | All 50 endpoints (table generated from the code by `tools/gen_api_doc.py`), request / response fields, external integrations |
| [STORE_INTEGRATIONS.md](STORE_INTEGRATIONS.md) | Per store: cart, GST, payment methods and final steps, order IDs, tracking, cancel |
| [DATABASE_DESIGN.md](DATABASE_DESIGN.md) | All tables (generated from `db.py`), relationships, idempotency |
| [DEVELOPMENT_GUIDE.md](DEVELOPMENT_GUIDE.md) | Layout, run, settings, tests, live checks without ordering, recording, publishing, adding a store |
| [KNOWN_ISSUES.md](KNOWN_ISSUES.md) | Open and fixed store quirks and limits |
| [SECURITY_REVIEW.md](SECURITY_REVIEW.md), [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) | Security model, deployment steps |

## Dated reports (history; may describe an older state)
ARCHITECTURE.md, ARCHITECTURE_DECISIONS.md, BUG_REPORT.md, BULK_PURCHASING_DESIGN.md, BULK_PURCHASING_TEST_RESULTS.md,
DATABASE_MIGRATION.md, DEMO_SCRIPT.md, DEVELOPMENT_LOG.md, DEVELOPMENT_ROADMAP.md, E2E_VERIFICATION_REPORT.md,
FINAL_DELIVERY_REPORT.md, FRONTEND_TEST_RESULTS.md, INITIAL_BASELINE.md, ORDER_MANAGEMENT.md, PIPELINE_ANALYSIS.md,
PLATFORM_FLOWS.md, PRICE_ALERT_TEST_RESULTS.md, PRODUCTION_READINESS.md, PURCHASING_WORKFLOW.md, REGRESSION_REPORT.md,
SCRAPER_INTEGRATION_REPORT.md, TEST_PLAN.md, TEST_RESULTS.md, VERIFIED_STATUS.md, WALKTHROUGH_SCRIPT.md, `archive/`.
Where they differ from the current documents above, the current documents and the code win.
