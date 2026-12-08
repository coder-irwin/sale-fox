# Frontend (dashboard) test results — 9 Dec 2026

Run: `FRONTEND_DIR=../sale-fox-frontend-main SALEFOX_E2E=1 .venv/bin/python -m unittest test_frontend_e2e`
(real built React app in headless Chrome, real Flask app in-process, isolated temp database, mocked store responses).
**11 / 11 OK (17.7 s).**

| Test | Checks |
|---|---|
| test_01_dashboard_loads_with_session_cookie | page loads, `salefox_session` cookie set |
| test_02_search_all_stores_and_failure_states | 10 store chips, results, failure state shown for a blocked store |
| test_03_platform_selection_filters | store filter chips |
| test_04_live_comparison_panel | offers and conditions in the comparison panel |
| test_05_approval_pause_ui | "Final step reached" bar + "Approve and place order" |
| test_05b_upi_qr_panel | store QR shown large with amount and countdown → paid (order ID) → not paid states |
| test_06_bulk_controls_present | Start / Pause / Resume / Cancel bulk, disabled when idle |
| test_07_orders_filter_sort_paginate_mask_detail | Orders page: pages, masking, filters, sort, detail |
| test_08_price_alerts_page | price alerts page |
| test_09_api_refuses_without_session | API refuses without session / token |
| test_10_one_card_per_product_and_compare_everywhere | one card per product; compare on all stores |

Also: `npx oxlint` (no errors) and `npm run build` succeed; GitHub CI builds the frontend.
Live UI behaviour (order window, approval bar, QR panel, bulk table, Orders cancel) is on the 9 Dec recording.
