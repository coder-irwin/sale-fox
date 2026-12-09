# Known issues and limits (updated 9 Dec 2026)

## Open
| # | Area | Issue | Plan |
|---|---|---|---|
| O1 | Payments | The payment watcher has not yet seen a real payment while watching (the one real UPI payment, Croma, was made after the recording stopped watching) | one small real UPI payment with the app watching |
| O2 | Payments | No real card or net-banking payment yet (bank login / OTP by a person) | one supervised payment per method |
| O3 | Reliance | No real Reliance order yet; My Orders card layout and order-number shape not seen; dashboard cancel not built | first supervised order, then add `_cancel_reliance` |
| O4 | Reliance | Reliance's GST check answered "Something went wrong" (HTTP 500) for every GSTIN on 8–9 Dec; no GST invoice for some products (iPhone 17) | GST orders stop before payment; retry later |
| O5 | Amazon | GST invoices need Amazon Business | client to provide an Amazon Business login |
| O6 | Accounts | Reliance has 1 profile; Amazon 2 (bulk rotation limited there) | Reliance account 2 (OTP), more Amazon accounts (one mobile number each) |
| O8 | Cards / returns | Saved-card pickers on JioMart / Croma / Reliance and the stores' return pages not yet seen live (no saved client card, no delivered order) | client test session; first delivered order |
| O7 | Dashboard cancel | JioMart / Croma cancel buttons verified on already-cancelled orders and by hand on the stores; not yet clicked on a fresh order from the dashboard | next real order |
| O8 | Offers | Apple card cashback is in a pop-up (not read); JioMart's multi-bank offer shows only signed out; Mi lists one "from" price per model | read pop-up / signed-out page / variant prices |
| O9 | Brand stores | Samsung, Apple, vivo ordering code exists, no accounts; OPPO, Mi compare only | client accounts |
| O10 | UI (cosmetic) | Store Health reasons use older wording; some lint warnings in `SamsungBulkBotModal.jsx` / `ProductCard.jsx`; imported legacy orders have no event history | tidy-up |
| O11 | Ops | Hosting / remote access not decided; e-mail alerts need SMTP settings; no WhatsApp / SMS channel | owner decision |

## Store limits (by design; the bot reports the store's reason)
| Store | Limit |
|---|---|
| Amazon | A repeat COD order of the same item on one account is not created or is switched to the saved card (9 Dec demo), so a real COD bulk gets one order per profile (use Units per order); COD can be off for 2+ units of a cheap item; UPI / net banking create the order before payment ("Payment Failed" if abandoned); occasional JavaScript challenge → slower browser fallback |
| Flipkart | Payment methods vary per order (COD / UPI "Unavailable" for high value or some items; no net banking for some low-value orders); search may say "in stock" while out of stock for 110058; "Saved for later" does not load in the hidden browser; sellers may cancel phone orders "as per seller policy restrictions applicable to this brand" (seen with a GST invoice); "Minutes" listings ask for a location |
| JioMart | Per-customer limits ("Max limit reached"); per-order caps (3 of a cable); COD on the cart may be offered at 1 unit only (offered for 2 at 13:23, not at 13:33 on 9 Dec); two cart layouts (handled) |
| Croma | No COD; 1 unit per order (the cart has no quantity control, 9 Dec); stock per delivery location; accepts any text as GST Number (we only send valid GSTINs); choosing a net-banking bank starts payment ("Payment Pending" if abandoned; approval asked before the click) |
| Reliance | Plain HTTP blocked (search via the browser profile); no COD on low-value items; delivery to the PIN checked only after Pay Now; card check impossible (card form only after Pay Now) |
| All | One checkout per store at a time (bulk is sequential); bank login / OTP open a real window on the second screen; Docker image has no checkout / tracking |

## Fixed (recent)
9 Dec afternoon (client demo): Amazon COD switched to card on a repeat order (reported, plan refused), card "Pay with"
buttons in the guard, JioMart cart quantity + total at approval, JioMart cart clean-up of multi-unit lines, clear
Croma 1-per-order message, Apple fetch retry, expired-session banner. Details: [DEMO_ISSUES_2026-12-09](../analysis/DEMO_ISSUES_2026-12-09.md) (local).

Amazon UPI ("Scan and Pay"), Croma GST filled and verified live, Reliance [client locality] address, Flipkart profile 4 PIN,
sponsored title prefixes, offers speed (parallel + cache), Amazon net banking / COD buttons appearing late, JioMart /
Croma dashboard cancel, Flipkart cancel timing + retry, JioMart tracking of `JM…` orders, Croma cart bounce retried
once, and the 8–9 Dec live-run bugs in [BUG_REPORT.md](BUG_REPORT.md). Real orders that were "on hold" were run and
cancelled on 9 Dec.
