# Issues seen during the live demo — 9 Dec 2026, 12:48–12:57 (from logs/backend.log)

Nothing was changed or restarted during the demo. **Status after the demo (13:40): all fixed and verified** — see the end.

| # | Time | Store | What happened | Cause | Severity | Fix after the demo |
|---|---|---|---|---|---|---|
| 1 | 12:53, 12:54 | Amazon | Bulk B-db2027 (10 units, 1 per order, profiles 1,2): order 3 (profile 1 again) failed twice with "Place your order button was not found"; batch stopped, orders 4–10 not placed | On the repeat order of the same item on the same account, Amazon's checkout switched the payment to the saved card: the final button reads "Pay with credit card **0009" (₹132), not "Place your order". Nothing was paid | High (confusing failure) | Detect that COD did not stick and report "Amazon switched this repeat order to card; use another profile or units per order"; verify the selected payment before the final step |
| 2 | same | Amazon | The approval guard's final-button list has no "Pay with credit card / debit card" wording | `review_guard.FINAL_RE` covers "pay with net banking / upi", not card | High (safety gap; the bot did not click it because it looks only for "Place your order") | add "pay with (credit\|debit) card" to `FINAL_RE` + test |
| 3 | 12:48–12:49 | Amazon | Bulk B-d76ea8 (8 units, 4 per order) failed on order 1: "COD not available" (after "payment options were not detected yet") | Amazon offers no COD for 4 units of this item (quantity / value limit) | Medium (store limit) | show "COD not offered for this quantity; try fewer units per order" in the order window |
| 4 | 12:50 | Amazon | 10 orders planned on 2 profiles → several repeat COD orders per account (the window warned) | Amazon silently refuses / changes repeat identical COD orders | Medium | block (not only warn) more than one COD order per Amazon profile per bulk unless units per order is used |
| 5 | every minute | Dashboard | `GET /api/price-alerts` → 401 | a dashboard tab without a valid session (opened before a token change, or on another host name such as localhost vs 127.0.0.1) keeps polling | Low (price-drop banner missing in that tab) | reload the dashboard tab; make the UI stop polling and show "session expired" on 401 |
| 6 | ~12:5x | Apple (search) | Apple product page timed out (`ConnectionError / Read timed out`) | apple.com slow from this network | Low | shown as "Store error" chip; retry |

Real orders placed during the demo (approved in the window): Amazon **404-0000000-0000004** (profile 1, ₹134) and
**404-0000000-0000003** (profile 2, ₹134), "5 Pin Mini USB Cable (35 CM)", COD. Cancel after the demo if they were
test orders.

## Status after the demo (9 Dec, 13:10–13:40)
| # | Fix | Verified |
|---|---|---|
| 1 | Amazon COD switched to the saved card → stops with "Amazon switched this order from Cash on Delivery to the saved card …" (never clicked) | unit test |
| 2 | "Pay with (credit / debit) card" is a final step in the guard | unit test |
| 3 | "COD not available … for N units in one order; try fewer units per order" | live (JioMart 3 and 2 units) |
| 4 | Real Amazon COD bulk with 2+ orders on one profile refused at start; rehearsal allowed; window explains | unit test + UI warning |
| 5 | Dashboard stops polling on 401 and shows "Session expired — Reload" | build + E2E 11/11 |
| 6 | Apple / official stores: one retry on a timeout | unit test |

Found while checking quantities ("is the quantity really increasing on the store?"):
| 7 | JioMart: + clicked but read too early → "no quantity control"; new stepper with waits | live 1↔3, rehearsal 2 units |
| 8 | JioMart approval bar showed ₹199 for 2 units (price summary refreshes later) → waits for "To pay" | live ₹398 for 2, ₹597 for 3 |
| 9 | JioMart cart clean-up left a 3-unit line → waits for each "−" | live: "Cleaned 3 … verified empty" |
| 10 | Croma cart has no quantity control → clear "1 unit per order" message + window warning | live (2 products) |

Quantities verified on the stores' carts: Amazon 2 and 4, Flipkart 2 and 10, JioMart 1–3, Reliance 2. Tests: 266 + 11 UI.
Remote access for the client: `tools/share_tunnel.sh` (sign-in mode).
