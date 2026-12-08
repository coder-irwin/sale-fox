# External requirements (what needs the owner or the client)

Updated 9 Dec 2026. Everything else is built.

| # | Requirement | Why | Who | Status |
|---|---|---|---|---|
| 1 | GSTIN + registered business name per account | GST invoices on every order | Client | Pending (one client GSTIN in use for tests) |
| 2 | Amazon Business login | Amazon issues GST invoices only through Amazon Business | Client | Pending |
| 3 | Reliance account 2 (OTP typed by a person) | Reliance bulk rotation | Owner / client | Pending (Reliance blocked the number after a wrong OTP; retry) |
| 4 | More Amazon accounts (each needs its own mobile number + SMS OTP) | wider Amazon bulk rotation | Client | Pending (2 accounts set up) |
| 5 | One small real UPI payment with the app watching; one supervised card and net-banking payment | prove paid detection and the bank / OTP hand-off end to end | Owner | Pending (one real UPI payment done on Croma, not watched) |
| 6 | First bulk products and quantities | tune per-store limits | Client | Pending |
| 7 | SMTP settings (`tools/mail.env`) | e-mail alerts | Owner | Pending |
| 8 | Hosting decision (TLS reverse proxy + login) | remote access | Owner | Pending |
| 9 | Accounts on Samsung / Apple / vivo stores | brand-store ordering | Client | Optional |
| 10 | Business channels for large iPhone volumes (Croma B2B, Reliance Corporate, Amazon Business) | retail sites allow 1 iPhone per order / account | Client | Optional |

Done: delivery address 110058 on every profile (8 Dec); Flipkart profile 4 PIN (8 Dec); real-order tests (9 Dec).
Retailer / payment-provider ordering APIs: not available for this use (checkout runs on each store's own website).
