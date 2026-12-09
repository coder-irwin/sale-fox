# Test results — 9 Dec 2026, 13:40 IST

## Automated
| Suite | Command | Result |
|---|---|---|
| Backend unit / API / UI-logic | `.venv/bin/python -m unittest discover -p "test_*.py"` | **315 tests, OK** (12 skipped: live-store and browser tests that need `SALEFOX_LIVE_TESTS` / `SALEFOX_E2E`) |
| Dashboard end to end (real built UI, headless Chrome, mocked stores) | `FRONTEND_DIR=../sale-fox-frontend-main SALEFOX_E2E=1 .venv/bin/python -m unittest test_frontend_e2e` | **11 / 11 OK** in 16 s; saved-card browser tests 4 / 4 OK; Account Setup new-install run 1 / 1 OK |
| GitHub CI (published sanitized copy) | `.github/workflows/ci.yml` | **success**: backend, frontend lint + build, Docker build, secrets guard |

Tests per file (backend run): test_hardening 19, test_security 19, test_apply_setup 16, test_saved_cards 8 (+4 browser), test_order_returns 4, test_test_session 3, test_price_watch 16, test_module4 22,
test_bulk_state 14, test_app 14, test_product_query 13, test_bugfixes 13, test_review_guard 12, test_accounts 12,
test_upi_watch 11, test_orders 11, test_bulk 11, test_frontend_e2e 11 (skipped here), test_product_details 10,
test_official_stores 9, test_order_tracking 8, test_compare_everywhere 8, test_store_health 7,
test_price_alerts_db 7, test_price_breakdown 6, test_otp_mailbox 5, test_store_parsing 3, test_price_check 3,
test_dummy_cards 3.

## Live on the real stores (8–9 Dec 2026)
| Check | Result |
|---|---|
| Store health (02:26) | Amazon, Flipkart, JioMart, Croma, Reliance: OK (search + product page) |
| Real COD orders | 10 placed (Amazon 3, Flipkart 4, JioMart 3), all cancelled and verified on the stores |
| Real UPI payment | 1 (Croma, QR scanned from our window) → order confirmed → cancelled, refund initiated |
| Payment steps to the final click | UPI QR, net banking (bank page), card form on all 5 stores (card form not possible on Reliance) |
| Bulk | real COD on Amazon / Flipkart / JioMart with profile switching; rehearsals on all 5 stores |
| Rehearsal sweep after the last fixes | all 5 stores, both orders / profiles reached their final step; nothing ordered |

Recording of all of the above: `analysis/recordings/` (local only; shows personal data).
Per-flow results: [E2E_VERIFICATION_REPORT.md](E2E_VERIFICATION_REPORT.md).

## Bulk quantity on the stores (9 Dec 2026, afternoon; rehearsals, nothing ordered)
| Store | Units in one order | Result |
|---|---|---|
| Amazon | 4 (demo), 2 | quantity set and verified on the cart; COD then refused by Amazon for 4 / 2 units of cheap cables, offered for 2 phones (₹22,418) |
| Flipkart | 2, 10 | verified; totals ₹330 (2 × ₹165), ₹24,355 (2 phones) |
| JioMart | 1 ↔ 3 live; 2 via the app | verified; approval bar ₹398 for 2 (was ₹199 before the fix); 4 refused (store cap 3); COD for 2 offered once, then online only |
| Reliance | 2 | verified; ₹398 (2 × ₹199) |
| Croma | 2 | the cart has no quantity control: 1 unit per order |

## Account Setup: signed-in detection on the real stores (9 Dec 2026, read-only)
| Store | Signed-in profiles (must read signed in) | Empty browser (must read signed out) |
|---|---|---|
| Amazon | 1, 2 ✓ | ✓ (redirect to /ap/signin) |
| Flipkart | 1–5 ✓ | ✓ (/login) |
| JioMart | 1, 2 ✓ | ✓ (/auth/login) |
| Croma | 1, 2 ✓ (newsletter box ignored) | ✓ (login form) |
| Reliance | 1 ✓ (header "User") | ✓ (header "Login") |
