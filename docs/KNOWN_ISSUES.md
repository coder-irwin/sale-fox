# Known issues and limits (7 Dec 2026)

| # | Area | Issue | Impact | Workaround / plan |
|---|---|---|---|---|
| 1 | Reliance Digital | plain HTTP is blocked (403); search uses the browser profile fallback | slower search (browser) | keep the Reliance profile signed in |
| 2 | Amazon | no UPI option was offered for the tested account / order | UPI unavailable there | use COD / Net Banking; re-check other items |
| 3 | Flipkart Minutes | some items are "Minutes" (quick-commerce) and ask "Set Location" | checkout stops with a clear reason | choose the normal listing |
| 4 | Croma checkout | live-verified to the final step on 7 Dec (UPI 'Generate QR Code', ₹95,079); still switched off by default for demos | – | remove `croma` from `AUTOMATION_CHECKOUT_DISABLED` when wanted |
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
| 23 | Offers speed | reading all offers for 5 stores takes 60–95 s (browser pages read one at a time) | UI shows "Reading every offer…" | read stores in parallel windows |
| 24 | Croma | no Cash on Delivery on Croma's payment page (Cards, EMI, UPI, Netbanking only) | COD orders on Croma are refused with a clear message | use UPI or card |
| 25 | Croma | stock is per delivery location: the Galaxy S25 128 GB Navy is out of stock for New Delhi 110058 | the bot stops with "out of stock for New Delhi 110058" | pick an in-stock colour / store |
| 26 | Reliance | every saved address needs an email; the Reliance profile has none, so the [client locality] address is not added yet | Reliance still delivers to Greater Noida 201306 | owner gives the email to use |
| 27 | Flipkart ID 4 | the [client locality] address ends in pincode 110045 instead of 110058 | possible delivery mismatch | owner confirms, then edit |
