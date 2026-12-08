# End-to-end verification report — 8–9 Dec 2026

Everything below ran live on the real stores from the dashboard (recorded: `analysis/recordings/`, 43 min, local only).
Real orders were placed only with the owner's approval of each item and total, and all were cancelled.

## User journey
Search "samsung galaxy f07" on 10 stores → one card per product → Compare on all stores (Flipkart ₹11,999 lowest,
Amazon ₹12,399, bank offers with conditions, GST column) → Order on Flipkart (profile 5, COD) → approval pause ₹12,197
→ approved → order confirmed (later cancelled by Flipkart's seller: "seller policy restrictions applicable to this
brand").

## Per store
| Store | Single order | UPI | Net banking | Card | Bulk | Track | Cancel |
|---|---|---|---|---|---|---|---|
| Amazon | real COD ₹157 ✅ | QR step ✅ (order created before payment → Payment Failed → cancelled) | bank page ✅ | form ✅ | real 1→2 ✅ | ✅ | dashboard ✅ |
| Flipkart | real COD ₹159 ✅ | QR ✅ | bank page ✅ | form ✅ | real 2→3 ✅ | ✅ | dashboard ✅ (2 of 4 needed a retry → automatic retry added) |
| JioMart | real COD + GSTIN ₹199 ✅ | QR ✅ | bank page ✅ | form ✅ | real 1→2 ✅ | ✅ | on JioMart ✅ (now in the dashboard) |
| Croma | UPI QR ₹218 ✅ (paid by a QR scan → confirmed) | QR ✅ | bank page ✅ | form ✅ | rehearsal 1→2 ✅ | ✅ | on Croma ✅, refund initiated (now in the dashboard) |
| Reliance | UPI QR ₹199 ✅ (first live run after Pay Now) | QR ✅ | bank page ✅ | not possible (form only after Pay Now) | rehearsal ×2 ✅ | ✅ (no orders yet) | – |

## Other flows
GST: JioMart (GST register check), Croma (shipping GST Number), Flipkart (GST invoice) ✅; Reliance blocked by its own
GST check. Orders page: filters, detail + events, tracking refresh, cancel ✅. Price alerts, store health, settings ✅.

## Defects found during the runs (all fixed and re-run)
See [BUG_REPORT.md](BUG_REPORT.md): JioMart cart COD + confirm pop-up; approval total read from "MRP Total"; order IDs
from hidden code; Reliance Pay Now lost during the pause; Amazon UPI false "paid"; approval bar missing for a new run /
bulk order 2; Amazon net banking / COD buttons appearing late; Reliance second order product page slow; Flipkart
cancel steps timing.

## Not verified end to end
Payment watcher seeing a payment while watching; a real card / net-banking payment; a real Reliance order; GST on
Reliance and Amazon. See [PROJECT_STATUS.md](PROJECT_STATUS.md).
