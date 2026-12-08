# External requirements (what needs the owner or the client)

Updated 8 Dec 2026, 11:20. Everything else is built or in progress without waiting for these.

| # | Requirement | Why required | Who provides | Status |
|---|---|---|---|---|
| 1 | Amazon accounts 2–5, created with the client's rediffmail IDs (owner's choice). Amazon's sign-up needs a **mobile number not used on another Amazon account** + the **SMS OTP** to it (not email) | Multi-account Amazon bulk | Client (4 mobile numbers) + Owner (types number, OTP) | In progress: account 2 sign-up open on the LG monitor (email + name filled) |
| 2 | One sign-in per new account (password / OTP typed by the owner in the window the bot opens on the LG monitor) | The bot never types passwords | Owner | Pending (after #1) |
| 3 | Extra IDs for JioMart, Reliance, Croma, Apple | These stores allow 1 iPhone per order and per account (measured); more phones need more accounts | Client | Pending |
| 4 | Email for the Reliance address | Reliance's address form requires an email | Owner | Done 8 Dec: [client locality] saved; the bot switches to it on order review (Buy Now kept the old address) |
| 5 | Flipkart ID 4 pincode | Correct delivery | Owner | Done 8 Dec: 110058 (the delivery address locality maps to 110058; the address text already said 110058) |
| 6 | GSTIN + registered business name per account | GST invoices (Amazon / Flipkart / JioMart / Reliance / Croma all offer a GST field at checkout); never invented | Client | Pending |
| 7 | Amazon Business login | GST invoice ordering on Amazon | Client | Pending |
| 8 | Business channels for 10+ iPhones: Croma B2B, Reliance Corporate Enquiries, Amazon Business | Retail sites limit iPhones per order / account | Client (contacts) | Pending |
| 9 | SMTP settings (`tools/mail.env`) | Order / price-drop emails | Owner | Pending |
| 10 | WhatsApp Business / SMS account | WhatsApp / SMS alerts | Client | Optional |
| 11 | Hosting decision (dashboard behind login + TLS; checkout stays on the Mac with the signed-in profiles) | Deployment | Owner | Pending |
| 12 | Retailer / payment-provider APIs | None of the 10 stores offers a public ordering API for this use; payment happens on each store's own page (UPI QR / card OTP / COD) | – | Not available: documented limitation |
| 13 | Samsung / Apple / vivo accounts with the rediffmail IDs | Bulk on brand stores | Owner (password, OTP / verification; Apple also asks a CAPTCHA, typed by a person) | Pending: one sign-up window at a time on the LG monitor |
| 14 | GitHub history rewrite (old screenshot) | Privacy | Owner | On hold until the final version |
