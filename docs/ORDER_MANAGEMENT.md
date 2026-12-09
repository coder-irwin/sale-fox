# Order management (updated 9 Dec 2026)

Code: `automation/order_log.py`, `db.py` (`orders`, `order_events`), `order_tracking.py`, `order_cancel.py`, UI
`OrdersPage.jsx`, routes `/api/orders*`.

## Order log
- Every checkout run is one row: store, profile, login ID (masked in the UI), GSTIN, delivery address (masked), product,
  quantity, payment method, store order ID, status, status title, details, card last 4, bulk batch, unit price, total
  (the store's own total read at the approval pause).
- Statuses: Confirmed, Awaiting confirmation, Awaiting UPI payment, Awaiting bank login, Not placed, Stopped, Failed,
  Cancelled, Cancellation requested, COD not available, Card check passed.
- Every change is an `order_events` row (`GET /api/orders/<id>/events`). `?reveal=1` shows personal data in full and is
  written to the audit log.
- Order numbers are read from visible page text or the success URL: Flipkart `OD…`, Amazon `123-1234567-1234567`,
  Croma `SOA…` / `EC…`, JioMart `JM…` / 17 digits + letter; an "Order ID:" label fallback for other stores.

## Tracking
Every 3 h and on "Refresh tracking": each profile's My Orders (Amazon, Flipkart, JioMart, Croma, Reliance) → stage
(Placed, Shipped, Out for delivery, Delivered, Cancelled, Refunded, Returned, Payment pending, Payment failed) + the
store's status line. A cancellation by the store or seller updates the row.

## Cancel from the dashboard
"Cancel order → Confirm cancel on <store>" for Confirmed rows on Flipkart, Amazon, JioMart, Croma. The store's own flow
runs in the order's profile; the row says Cancelled only when the store page does; one automatic retry. Reliance:
cancel on the store (link on the row).

## Return (delivered orders)
`order_returns.py`, `POST /api/orders/return`: shown on the Orders page as **Return order** once the row or the
latest tracking says Delivered. It opens the order's page in that profile's store window on the second screen; the
person chooses item, reason and pickup (no delivered order existed on 9 Dec to record and automate the steps).

## Export
`GET /api/orders/export.csv` (formula-safe cells).
