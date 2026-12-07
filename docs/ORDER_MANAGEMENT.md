# Order management (Phase 8)

**Orders page (dashboard → Orders)**: every checkout run (confirmed, waiting, not placed, failed, stopped, card check, COD not available), stored in SQLite (`orders` + `order_events`).

## Columns
| Column | Notes |
|---|---|
| Time | when the run finished |
| Platform | Amazon, Flipkart, … |
| Account | profile number (customer account reference) |
| Email ID | login ID; **masked** in the summary (`jk***@rediffmail.com`, `80******45`) |
| GST | GSTIN used on the order |
| Address | **masked** in the summary (first words + PIN) |
| Product | links to the product page |
| Qty | units in that order |
| Unit price / Total | **the store's own final payable amount** read at the approval pause (new orders); "—" for older orders: never back-filled or estimated |
| Payment | cod / upi / netbanking / cards |
| Order ID | read from the store's My Orders |
| Status | Confirmed, Cancelled, Cancellation requested, Awaiting UPI payment, Awaiting bank login, COD not available, Card check passed, Not placed, Failed, Stopped |
| Tracking (live) | stage + detail + time read from My Orders (every 3 h or "Refresh tracking") |
| Details | failure reason / store message |
| Cancel / manage | Cancel order → Confirm cancel (Flipkart, Amazon); the result is verified on the store |

## Features
- **Filter:** platform, status, "Placed orders only", free-text search, **date range** (From / To).
- **Sort:** click any column header (toggle ▲ / ▼).
- **Pagination:** 50 rows per page with Prev / Next.
- **Order detail:** click the row number to see all fields and the **event history** (`GET /api/orders/<row_id>/events`: recorded, Order ID found, cancelled…).
- **Export:** "Export to Excel (CSV)" (`/api/orders/export.csv`); spreadsheet formulas are neutralised.

## Personal-data protection
- **Summary view:** `GET /api/orders` masks login IDs, addresses and phone numbers in details.
- **Full values:** "Show personal data" → `GET /api/orders?reveal=1`, written to `audit_log` (`orders_reveal_pii`).
- **Access:** every orders route needs the API token or the dashboard session (SECURITY_REVIEW.md); exported CSV files contain personal data, so keep them on this machine.
- **Never shown:** passwords, OTPs and card numbers are not stored. Bank / UPI secrets never reach the app.

## Verified (7 Dec, live app)
- 101 rows → 3 pages;
- masked emails / phones;
- sort by Platform;
- detail panel with history;
- tests `OrdersPiiAndEventsTests` (masking, reveal, totals, events) pass.
