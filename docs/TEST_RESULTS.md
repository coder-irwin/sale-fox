# Test results: 7 Dec 2026, 09:05 IST

## 1. Automated suite (`unittest discover`)
**197 tests run: 187 passed, 0 failed, 10 skipped** (9 dashboard E2E run separately below + 1 opt-in live store test).

| File | Tests | Result | Kind |
|---|---|---|---|
| test_accounts.py | 12 | OK | unit / API |
| test_app.py | 14 | OK | API / integration |
| test_bugfixes.py | 13 | OK | unit (recorded store data) |
| test_bulk.py | 11 | OK | bulk (fake runs) |
| test_bulk_state.py | 12 | OK | bulk state machine + API (fake runs) |
| test_dummy_cards.py | 3 | OK | local card form (headless Chrome) |
| test_frontend_e2e.py | 9 | skipped here; see §2 | E2E |
| test_official_stores.py | 9 | OK (1 live skipped) | recorded store responses |
| test_order_tracking.py | 4 | OK | unit |
| test_orders.py | 10 | OK | DB / API |
| test_otp_mailbox.py | 5 | OK | unit |
| test_price_alerts_db.py | 7 | OK | DB (simulated observations) |
| test_price_breakdown.py | 6 | OK | unit |
| test_price_check.py | 3 | OK | unit |
| test_price_watch.py | 16 | OK | DB / API (fake scraper) |
| test_product_details.py | 10 | OK | recorded pages |
| test_product_query.py | 13 | OK | unit |
| test_review_guard.py | 12 | OK | real headless Chrome on a local page |
| test_security.py | 18 | OK | API security |
| test_store_health.py | 7 | OK | unit / API |
| test_store_parsing.py | 3 | OK | recorded pages |

Log: `logs/test_unit_run.txt`. Isolation check after the run: the real database still has 101 orders and 1 watch (unchanged).

## 2. Dashboard E2E: 9 / 9 pass (12.6 s), mocked store responses
See FRONTEND_TEST_RESULTS.md; log `logs/test_e2e_run.txt`.

## 3. Live checks (real stores; nothing approved, nothing paid)
| Check | Result | Evidence |
|---|---|---|
| 10-platform search, 6 queries | all stores answered with a status (SUCCESS / RELATED_ONLY / NO_MATCH / BLOCKED) | `logs/acceptance_10_platforms.txt` |
| Official-store prices vs product pages | 4 / 4 equal (vivo, OPPO, Mi, Apple) | SCRAPER_INTEGRATION_REPORT §6 |
| Security on running app | 401 / 401 / 403 / 421 / 409 as designed; dashboard works via cookie | SECURITY_REVIEW §3 |
| Payment boundaries | Flipkart Net Banking (Pay ₹12,128), Flipkart UPI (Show QR code ₹12,128), Amazon Net Banking (Pay with Net Banking ₹854) paused; Amazon UPI "not offered" | PURCHASING_WORKFLOW §3 |
| Bulk | start → approval pause → pause + stop → PENDING → cancel → CANCELLED; 0 orders | `logs/bulk_live_test.txt` |
| Price watch | live check stored ₹11,999, 0 alerts (no drop) | PRICE_ALERT_TEST_RESULTS |
| Orders page | 101 rows, 3 pages, masked IDs, detail with history | ORDER_MANAGEMENT |
| COD (6 Dec) | 6 real orders placed with approval, all cancelled & confirmed on stores | CHANGES.md steps 31–36 |

## 4. Performance (live, this Mac)
| Operation | Time |
|---|---|
| Search all 10 stores (parallel) | 6–16 s (S25 12 s, boAt 8 s, iPhone 17 6 s, Reno16 16 s) |
| Live offers compare, 5 stores | 19.7 s (3 stores use a browser tab each, serialised) |
| `GET /api/orders` (101 rows, masked) | 11 ms average over 20 calls |
| Full unit suite | 8.8 s |
| Dashboard E2E | 12.6 s |

## 5. Not covered / remaining risk
- Real bulk orders with approval (needs owner authorization per order).
- JioMart / Reliance UPI / Net Banking (not built).
- Store layout changes: caught by Store Health + live checks, not by the recorded tests.
