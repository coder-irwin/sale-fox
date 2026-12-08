# External requirements (what needs the owner or the client)

Updated 8 Dec 2026, 10:25. Everything else is built or in progress without waiting for these.

| # | Requirement | Why required | Who provides | Status |
|---|---|---|---|---|
| 1 | Amazon login IDs for accounts 2–5 (mobile or email; no passwords in chat) | Multi-account Amazon bulk. The client's rediffmail IDs are Flipkart IDs: Amazon says they have no account | Client | Pending |
| 2 | One sign-in per new account (password / OTP typed by the owner in the window the bot opens on the LG monitor) | The bot never types passwords | Owner | Pending (after #1) |
| 3 | Extra IDs for JioMart, Reliance, Croma, Apple | These stores allow 1 iPhone per order and per account (measured); more phones need more accounts | Client | Pending |
| 4 | Email for the Reliance address | Reliance's address form requires an email; the profile has none, so Reliance still delivers to Greater Noida | Owner | Pending |
| 5 | Flipkart ID 4 pincode: confirm 110058 (saved as 110045) | Correct delivery | Owner | Pending |
| 6 | GSTIN + registered business name per account | GST invoices (Amazon / Flipkart / JioMart / Reliance / Croma all offer a GST field at checkout); never invented | Client | Pending |
| 7 | Amazon Business login | GST invoice ordering on Amazon | Client | Pending |
| 8 | Business channels for 10+ iPhones: Croma B2B, Reliance Corporate Enquiries, Amazon Business | Retail sites limit iPhones per order / account | Client (contacts) | Pending |
| 9 | SMTP settings (`tools/mail.env`) | Order / price-drop emails | Owner | Pending |
| 10 | WhatsApp Business / SMS account | WhatsApp / SMS alerts | Client | Optional |
| 11 | Hosting decision (dashboard behind login + TLS; checkout stays on the Mac with the signed-in profiles) | Deployment | Owner | Pending |
| 12 | Retailer / payment-provider APIs | None of the 10 stores offers a public ordering API for this use; payment happens on each store's own page (UPI QR / card OTP / COD) | – | Not available: documented limitation |
