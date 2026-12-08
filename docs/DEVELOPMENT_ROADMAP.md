# Development roadmap (after 9 Dec 2026)

## Now (needs the owner, ~30 min)
1. One small real UPI payment with the app watching → proves paid detection + bulk auto-continue.
2. Reliance account 2 (OTP) → Reliance bulk rotation.
3. A fresh test order cancelled from the dashboard on JioMart and Croma.

## Next (needs the client)
4. GSTIN + business name per account; Amazon Business login (Amazon GST).
5. More Amazon accounts (one mobile number each) for wider rotation.
6. First real bulk products and quantities → tune per-store limits.

## Then (engineering)
7. Supervised real card and net-banking payment per store (person enters OTP / bank login).
8. First real Reliance order → confirm My Orders layout and order-number shape; add Reliance dashboard cancel.
9. Retry Reliance GST when its check works again.
10. Offers gaps: Apple pop-up cashback, JioMart signed-out offer, Mi variant prices.
11. Hosting decision (TLS reverse proxy + login), SMTP alerts, optional WhatsApp / SMS.
12. Brand-store ordering (Samsung, Apple, vivo) once accounts exist.
