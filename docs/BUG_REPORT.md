# Bug report — found live on 8–9 Dec 2026, all fixed

(Earlier hardening bugs of 6–7 Dec are listed in `CHANGES.md`.)

| # | Store | Bug | Impact | Fix (code) |
|---|---|---|---|---|
| 1 | Croma | Net-banking bank tile starts the payment; a direct probe click created a "Payment Pending" order | unpaid order (lapsed) | `review_guard.confirm_final` before the tile |
| 2 | Amazon | Coordinate click missed the button but was reported as clicked; watcher then said "paid" | false success messages (nothing placed) | point-on-target check; guard reads overlay buttons; `upi_watch` needs a page change |
| 3 | Amazon | UPI "Scan and Pay" creates the order first; a thank-you page with a QR was read as paid | false "Confirmed" | QR on screen / "complete / revise your payment" never paid |
| 4 | JioMart | Scheduled-delivery cart has "Pay cash on delivery" (places the order) + "Confirm payment by cash on delivery?" | order not placed / unguarded click | `_jiomart_scheduled_cart`: approval first, then Proceed |
| 5 | JioMart | Approval total showed "MRP Total ₹1,199" instead of ₹199 | wrong amount approved | `review_guard._TOTAL_JS`: "to pay", line-start "Total"; payment step's total first |
| 6 | JioMart | Order number read from hidden HTML ("659000396728516z"); real one `JM…` in the URL | wrong order ID | visible text + success URL; `JM` format |
| 7 | Reliance | Pay Now click lost when the page redrew during the approval pause | payment page never opened | approve first, then fresh lookup + click (max 2) |
| 8 | Reliance | Delivery to the PIN checked only after Pay Now | unclear error | store's message reported |
| 9 | Dashboard | Polling stopped 25 s after a run; a new run / bulk order 2 never showed its approval bar | bulk stuck | stop timer per poll; keep polling while a batch runs |
| 10 | Amazon | "Place your order" / "Pay with Net Banking" appear late on profile 2 | run failed | wait up to 12 s |
| 11 | Reliance | Second order: product page buttons slow | run failed | wait up to 8 s for Buy Now / Add to Cart |
| 12 | Flipkart | Cancel steps appeared slowly ("reason form did not open"); a browser session dropped | cancel failed once | wait for each step; one automatic retry with a fresh session |
| 13 | Flipkart | No net banking for some low-value orders | unclear error | store's reason reported |
| 14 | All | Recording script mistakes (Mac select-all, profile ticks, run-start race) | wrong bulk plan attempted (stopped by the total check) | script fixes + on-screen plan verification before Start |

Tests added: `test_module4.py` (confirm_final, hard click, card check, net banking, cancel retry, order IDs),
`test_upi_watch.py` (Amazon QR / failure cases), `test_order_tracking.py` (JioMart / Croma / Reliance readers).
