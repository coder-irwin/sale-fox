# Delivery report — Scalefox (Sale-Fox), 9 Dec 2026

## Delivered
- **Search & compare on 10 stores:** parallel search, one card per product, relevance ranking, compare on all stores
  (colours, storage, lowest price), bank offers with conditions, GST invoice availability per store.
- **Ordering on 5 stores** (Amazon, Flipkart, JioMart, Croma, Reliance Digital): cart checks, delivery address, GST,
  payment step for COD / UPI QR / net banking / cards, approval pause with the store's total before every final click.
- **Bulk:** units per order, rotating profiles, pause / resume / cancel, rehearsal mode, idempotent and restart-safe;
  UPI orders continue automatically once paid.
- **After the order:** order log with events, tracking from each store's My Orders, cancel from the dashboard
  (Flipkart, Amazon, JioMart, Croma), CSV export.
- **Price alerts and store health** on schedules; security (token, cookie, Host / Origin, CORS, rate limits).
- **Evidence:** 43-min recording of every flow on the real stores (local, contains personal data), evidence
  screenshots, 259 + 11 automated tests, CI on the published repo.
- **Documentation:** HLD, LLD, design, API (generated), store integrations, database (generated), development guide,
  test plan / results, known issues, project status.

## Verified with real orders (8–9 Dec)
10 COD orders (Amazon 3, Flipkart 4, JioMart 3) placed, tracked and cancelled; 1 real UPI payment (Croma) confirmed and
cancelled with refund. Every other payment method reached its final step on every store.

## Completion
Worst case ~60%, realistic ~80%, best case ~95% — see [PROJECT_STATUS.md](PROJECT_STATUS.md).

## Open
Real card / net-banking payment, paid detection while watching, a real Reliance order, Reliance and Amazon GST, more
accounts, hosting — see [DEVELOPMENT_ROADMAP.md](DEVELOPMENT_ROADMAP.md) and [KNOWN_ISSUES.md](KNOWN_ISSUES.md).
