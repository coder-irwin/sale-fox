# Known issues and limits (7 Dec 2026)

| # | Area | Issue | Impact | Workaround / plan |
|---|---|---|---|---|
| 1 | Reliance Digital | plain HTTP is blocked (403); search uses the browser profile fallback | slower search (browser) | keep the Reliance profile signed in |
| 2 | Amazon | no UPI option was offered for the tested account / order | UPI unavailable there | use COD / Net Banking; re-check other items |
| 3 | Flipkart Minutes | some items are "Minutes" (quick-commerce) and ask "Set Location" | checkout stops with a clear reason | choose the normal listing |
| 4 | Croma checkout | (fixed 8 Dec) on by default; bulk verified to 'Generate QR Code' (₹95,079); no COD on Croma | – | – |
| 5 | JioMart / Reliance / Samsung checkout | built and dry-run tested; not live-verified end to end | unknown failures possible | supervised live run per store |
| 6 | Official stores (Apple, vivo, OPPO, Mi) | compare only (no ordering, no bank offers) | listed price only | PRD phase 2 |
| 7 | Mi | one "from" price per model | variant prices on the product page | read variant prices |
| 8 | Price alerts | channels: dashboard + email (SMTP needed); no WhatsApp / SMS | – | WhatsApp Business API needs an account |
| 9 | Order amounts | unit price / total recorded only for orders placed after 7 Dec (older rows "—") | – | not back-filled on purpose |
| 10 | Store Health page | reasons use older wording than the search status model | cosmetic | reuse `STATUS_TEXT` |
| 11 | Frontend | 9 lint warnings (5 unused variables, 2 setState-in-effect, 1 hook dependency; `SamsungBulkBotModal.jsx`, `ProductCard.jsx`, `searchService.js`) | none observed; lint passes (warnings only) | clean up after the demo |
| 12 | Concurrency | one checkout per store at a time; bulk runs sequentially | throughput | by design (ADR-006) |
| 13 | Docker | no checkout / tracking in the container | – | run on the host (DEPLOYMENT_GUIDE) |
| 14 | Pending owner inputs | client delivery address & numbers, Client Co B GST mapping, Flipkart ID 4 PIN, Amazon Business, SMTP | features using them wait | owner to provide |
| 15 | Real orders | the Amazon F07 order (now ₹12,419 incl. ₹20 COD fee, [client locality]) and the 3-order Flipkart bulk test are **on hold** by the owner | – | owner decision |
| 16 | GST | Croma checkout shows "GST Information (Optional) · GST Number"; not yet filled in a live run | Croma GST shows "not confirmed" | fill the GSTIN in a supervised run |
| 17 | Offers | Apple shows card cashback in a popup; Samsung / OPPO / vivo / Mi pages showed none | listed price only | read Apple's offer popup |
| 18 | JioMart | "10% up to ₹10K multi-bank" offer appears only when signed out | one offer missing for signed-in reads | read the signed-out page as well |
| 19 | Orders | 100 imported legacy orders have no event history | detail panel history empty for them | cosmetic |
| 20 | Croma | (fixed) the profile was signed in; the "login box not found" error was a detection bug | – | – |
| 21 | Amazon | Amazon sometimes answers with a JavaScript challenge; the browser fallback is slower (≈ 30–60 s) and, under 10-store load, can return only related items | Amazon column may say "related" on a busy run | re-run the search, or open the product's comparison |
| 22 | Amazon titles | a few titles start with "Sponsored Ad -" or lack the model name | grouped under their own card | strip ad prefixes |
| 23 | Offers speed | (fixed 8 Dec) 5 stores read in parallel: 11 s, 0 s from the 15-min cache; starts when the comparison opens | – | – |
| 24 | Croma | no Cash on Delivery on Croma's payment page (Cards, EMI, UPI, Netbanking only) | COD orders on Croma are refused with a clear message | use UPI or card |
| 25 | Croma | stock is per delivery location: the Galaxy S25 128 GB Navy is out of stock for New Delhi 110058 | the bot stops with "out of stock for New Delhi 110058" | pick an in-stock colour / store |
| 26 | Reliance | every saved address needs an email; the Reliance profile has none, so the [client locality] address is not added yet | Reliance still delivers to Greater Noida 201306 | owner gives the email to use |
| 27 | Flipkart ID 4 | the [client locality] address ends in pincode 110045 instead of 110058 | possible delivery mismatch | owner confirms, then edit |
| 28 | Flipkart | payment methods depend on the order: COD and UPI are "Unavailable" for large orders (≈ ₹5.98 lakh), COD unavailable for some phones; the bot stops with the reason | – | use cards / EMI / net banking for big orders |
| 29 | Flipkart | search results say "in stock" even when the item is out of stock for 110058 (seen only in the cart) | the bot stops with "out of stock for 110058" | pick another colour |
| 30 | Flipkart | the "Saved for later" list does not load in the bot's hidden browser; items moved there by the cart-safety step stay saved in the account | – | "Move to cart" in your own browser |

| 31 | Reliance | Reliance's own GST check returns HTTP 500 ("Something went wrong") for every GSTIN (8 Dec, signed-in session) | GST orders on Reliance stop before payment | retry later; order without GST or on JioMart / Croma / Flipkart |
| 32 | Reliance | no "Get GST Invoice" for iPhone 17 (shown, then removed ~1 s after load); shown for Galaxy S25 | iPhone GST invoices not possible at Reliance | the bot stops with this reason |
| 33 | Croma | Croma accepts any text as GST Number (no check) | a wrong GSTIN would reach the invoice | only GSTINs passing format + check-character test are sent |
| 34 | All | UPI "paid" detection reads each store's own success page; verified on test pages + UI, not yet on a real store payment | first real UPI order per store should be watched | one real low-value UPI payment per store (owner) |
| 35 | Reliance | My Orders card layout and order-number shape not seen yet (no order on the account) | tracking reads Reliance cards by the "Order ID" label; first real Reliance order should be checked on the Orders page | check after the first Reliance order |
| 36 | Reliance | card check impossible (card form only after Pay Now, which records the order); bank / card steps after Pay Now not run live | first Reliance card / net-banking order should be watched | – |
| 37 | All | bank login / card OTP need a person: those runs open a real window on the second screen (not the invisible background browser) | a window appears on the LG monitor during such payments | by design |
| 38 | Croma | choosing a net-banking bank immediately opens the bank and records a 'Payment Pending' order (lapses if unpaid) | – | the bot pauses for approval before that click |
| 39 | Flipkart | sellers cancel some phone orders "as per seller policy restrictions applicable to this brand" (F07 with GST invoice, 9 Dec; AI+ Pulse 2 in Oct) | phone orders with GST may be cancelled by the seller | client to know; try another seller / no GST |
| 40 | Amazon | UPI / net banking create the order BEFORE payment; an abandoned payment leaves a "Payment Failed" order | – | the bot reports it; cancel from the dashboard |
| 41 | Amazon | net banking on profile 2: "Pay with Net Banking" appeared late | – | fixed 9 Dec: waits up to 12 s (verified) |
| 42 | Reliance / Croma | no COD for low-value items; Reliance checks the PIN code only after Pay Now | – | bot reports the store's message |
| 43 | JioMart / Croma | cancel was not in the dashboard | – | fixed 9 Dec: dashboard Cancel for both |
