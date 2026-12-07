# Frontend (dashboard) test results: 7 Dec 2026

**Framework:** Selenium (already a dependency) + `unittest`, no new packages. Runs the **built** React app served by the real Flask app in-process on port 5099, with:
- a temp SQLite database (60 seeded orders, 1 watch);
- mocked store responses: Flipkart / Amazon / Croma 1 product each, Reliance raises "blocked (403)", the others return nothing;
- a mocked offers breakdown.

**No store is contacted and nothing is ordered.**

Run: `FRONTEND_DIR=../sale-fox-frontend-main SALEFOX_E2E=1 .venv/bin/python -m unittest test_frontend_e2e -v`

| # | Test | Checks | Result |
|---|---|---|---|
| 1 | dashboard loads | page renders; HttpOnly session cookie issued | ✅ |
| 2 | search all stores + failure states | 10 store chips; Flipkart / Amazon / Croma (1); **Reliance "Blocked by site"**; **Vivo "0 · not sold"**; ≥ 3 product cards | ✅ |
| 3 | platform selection | clicking the Croma chip shows only Croma products | ✅ |
| 4 | live comparison | comparison tab shows the offer eligibility text and "Order (COD)" | ✅ |
| 5 | purchase approval | with the engine waiting at "Place Order ₹14,999", the order window shows "Final step reached" + "Approve & place order" | ✅ |
| 6 | bulk controls | Start / Pause / Resume / Cancel present; Pause / Resume / Cancel disabled when idle | ✅ |
| 7 | orders | 60 rows → "Page 1 of 2"; emails masked (`jk***@…`, `80******45`); status filter; detail panel with History | ✅ |
| 8 | price alerts | watch listed with "Alert when" conditions; empty alert history explained | ✅ |
| 9 | unauthenticated API | `/api/orders` without session → 401 | ✅ |

**Result: 9 / 9 pass (12.6 s).**

## Issues found while writing these tests (fixed)
- The E2E database had imported the **real** legacy order CSV (100 rows) because the one-time import ran for any database path. Fixed: the legacy import now runs only for the app's own database (never a custom `SALEFOX_DB`).
- Store chips start with a status emoji, so selectors use `includes`, not `startsWith` (test fix).

## UI states reviewed (Phase 10)
| State | Where |
|---|---|
| Loading | "Scanning…" chips; "Reading offers from N store pages…" |
| Empty | "0 · not sold" chips with reason on hover; "No orders match these filters"; "No price drops yet" |
| Store unavailable / failed | "Blocked by site", "not reachable", "page changed", "Error"; comparison rows for missing stores |
| Verified live vs other | provenance per product (`_source_type`, `_checked_at`); comparison rows "read HH:MM"; GST "verified by …"; offers marked cashback / EMI / not applicable |
| Simulated | test / dummy card → "card check" note; tests use mocked data only |
| Historical | Orders, price history, tracking "checked …" timestamps |
| Approval / payment boundary | final-step panel with total, price-jump warning, UPI / Net Banking boundary note |
| Bulk | unit table with states, retries, review buttons |
