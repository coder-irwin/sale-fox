# Design: user flows, UI and safety principles

Updated 9 Dec 2026 from the UI code (`sale-fox-frontend-main/src`) and the automation (`automation/`).

## 1. Design goals
1. **The person decides, the bot does the clicking.** Every order and every payment step stops for approval with the
   store's own total; the person can always Stop.
2. **Truthful states.** "Confirmed" only when the store shows an order; "Cancelled" only when the store says so; every
   change is in the order's event history.
3. **Fail closed.** Wrong product, quantity, address, GSTIN, or an unreadable total → stop before payment, say why.
4. **Store reality first.** Each store's quirks (payment methods per order, limits, PIN checks) are shown as
   warnings in the order window and reported in the store's own words.

## 2. Screens (React components)
| Screen | Component | Purpose |
|---|---|---|
| Search home | `App.jsx`, `BigSearchBar.jsx`, `ScraperDropdown.jsx`, `SortDropdown.jsx` | One query → 10 stores, live status chip per store |
| Results | `ModelGroupGrid.jsx` (one card per product), `ProductCard.jsx` (every listing) | Most relevant first (`services/relevance.js`); "Compare on all stores", "Order with bot", ♡ watch |
| Compare | `CompareEverywhere.jsx` | Same model on every store: storage chips, colours, lowest badge, bank offers with condition, GST column, per-store Order |
| Order window | `SamsungBulkBotModal.jsx` | Store limits & warnings, profile picker, GST, payment method (bank picker), live view, approval bar, UPI / bank payment panel, bulk controls |
| Orders | `OrdersPage.jsx` | Filters, sort, pages, masked personal data, detail + events, tracking, Cancel order, CSV |
| Price alerts | `WishlistPage.jsx` | Watches and alerts |
| Store health | `StoreHealthPage.jsx` | Last checks per store, "Check now" |

## 3. Order window states
- **Configure:** profile, GST (profile default or typed), payment method; warnings for the store; bulk plan preview
  ("Plan: N orders (K per order), rotating profiles …").
- **Running:** checkout steps (Browser profile → Product & cart → Account → Delivery & payment → Review) with the live
  view of the store page.
- **Final step reached:** "Nothing has been submitted yet" + the store's label and total. Buttons: "Approve and place
  order" / "Approve & show UPI QR" / "Approve & open the payment page", and "Stop, do not order".
- **Payment panel:** UPI — the store's QR large with amount, store timer and watch countdown; bank/card — "finish the
  payment at your bank" (window on the second screen). Ends green (paid, order ID) or red (not completed).
- **Bulk:** total units, units per order, profiles to rotate, rehearsal switch, typed confirmation for real orders,
  Pause / Resume / Cancel, per-unit table (state, order ID, detail).

## 4. Safety mechanisms (where they live)
| Risk | Mechanism | Code |
|---|---|---|
| Bot clicks a pay button | approval guard on every click path; one-time approval id | `review_guard.py` |
| Pay click without "pay" wording | explicit `confirm_final` (Croma bank tile, JioMart cart COD, Reliance Pay Now) | `review_guard.py`, store code |
| Wrong amount approved | store total read by the payment step first; "MRP Total" ignored; price-jump warning | `review_guard._TOTAL_JS`, `price_jump` |
| False "paid" | QR on screen / "complete your payment" never paid; success only after leaving the checkout page | `upi_watch.classify` |
| Click reported but missed | point must be on the target, else element click | `base_payment._click_element_hard` |
| Duplicate orders | idempotency keys; earlier order IDs rejected as "new"; Amazon repeat-COD warning | `order_log`, `bulk_runner`, `finish_flow` |
| Wrong product / qty / address / GST | cart and checkout checks before payment | pipelines in `unified_automation.py` |
| Personal data exposure | masked on the Orders page unless revealed (audited); sanitized GitHub mirror | `app.py`, `tools/publish_github.py` |

## 5. Accounts and profiles
One Chrome profile per store account (`account_1 … account_5`), signed in once by a person (no passwords stored).
`accounts.json` (not committed) holds each profile's login ID and default GSTIN + business name. Flipkart login OTPs
can be read from the account's rediffmail inbox (`otp_mailbox.py`).
