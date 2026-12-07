# Development roadmap (after 7 Dec 2026)

## Next (1–2 weeks)
1. Supervised live checkout on JioMart, Reliance, Samsung, Croma (one COD order each, cancelled), then enable Croma.
2. Amazon UPI re-check on other items / accounts; Flipkart / Amazon card flow with a real card typed by the operator (bot stops at the form).
3. Owner inputs: delivery address, Client Co B GST mapping, Flipkart ID 4 PIN, SMTP → enable email alerts.
4. Daily DB backup schedule (`db.py backup`) + log rotation.

## Soon (1 month)
5. Bank offers for official stores (Apple, Samsung, vivo, OPPO, Mi).
6. Price history chart (data already in `price_observations`).
7. Store Health uses the registry status model; per-store success rates.
8. WhatsApp / SMS alerts (needs a WhatsApp Business account).
9. Amazon Business account flow (GST invoices at scale).

## Later
10. Multi-user roles (operator / viewer) if more people use it; per-user audit.
11. Postgres if several machines must share data (only `db.py` changes).
12. Remote access behind TLS + login (DEPLOYMENT_GUIDE "Remote access").
