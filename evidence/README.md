# Evidence: captured 7 Dec 2026 from the running application

Regenerate: `ecommerce-gateway/sale-fox-backend-main/.venv/bin/python tools/capture_evidence.py` (app must be running on :5077).

## Two sources, clearly separated
| Source | What | Screens |
|---|---|---|
| **LIVE**: the real app on 127.0.0.1:5077 | real store searches and offer pages read at capture time; the real order history with personal data **masked by the app** | 01–06, 10–12 |
| **SANDBOX**: the same app code on :5098 with a temp database, demo accounts (`demo.buyerN@example.com`), one mocked Flipkart listing and simulated engine / bulk states | approval pause and bulk screens. **A red "SANDBOX" banner is on every frame. No store was contacted and no order was placed.** | 07–09 |

Real purchases need the owner's approval per order, so the purchasing / bulk screens use the sandbox. The real paused checkouts are recorded in `docs/PURCHASING_WORKFLOW.md` and `logs/`.

## Screenshots (`screenshots/`)
| File | Shows |
|---|---|
| 01-dashboard.png | dashboard home, 10-store search |
| 02-product-search.png | "samsung galaxy s25": 10 / 10 stores answered; counts per store; "not sold" reasons |
| 03-platform-selection.png | Flipkart filter applied |
| 04-price-comparison.png | live comparison: listed price, best price with an offer + eligibility, GST check, per-store read time |
| 05-bank-offers.png | the full Flipkart offer list (bank, card type, saving, price after, kind) |
| 06-product-details.png | product modal with live offers / delivery / stock |
| 07-purchasing-workflow.png | **SANDBOX**: bot paused at "Place Order ₹15,038", "Approve & place order" / "Stop" |
| 08-bulk-purchase-configuration.png | **SANDBOX**: bulk form (total units, units per order, profiles, confirmation) |
| 09-bulk-purchase-progress.png | **SANDBOX**: job running 2/5: CONFIRMED ×2, AWAITING_APPROVAL, PENDING ×2; Pause / Cancel |
| 10-order-tracking.png | Orders page: 101 real runs, masked IDs, filters, date range, "Show personal data" off |
| 11-price-drop-alerts.png | real watch (Flipkart F07 ₹11,999, alert on ≥ ₹200 drop), last checked, no drops yet |
| 12-error-handling.png | "vivo t4 lite": stores that don't sell it shown as "0 · not sold" (reasons on hover) |

## Recordings (`recordings/`, MP4 H.264, assembled from step frames)
| File | Content |
|---|---|
| complete_application_walkthrough.mp4 | search → filter → product → comparison → offers → unavailable stores → orders → alerts → (sandbox) approval → bulk |
| product_search_and_comparison.mp4 | live search and offer comparison only |
| bulk_purchase_workflow.mp4 | **SANDBOX** approval pause → bulk configuration → bulk progress |

## Privacy check
All 12 screenshots were reviewed:
- login IDs are masked (`gv***@…`, `80******45`);
- addresses / GST are hidden in the summary view;
- no passwords, OTPs, card numbers or tokens appear.
