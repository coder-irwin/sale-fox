# Bulk purchasing test results — 9 Dec 2026

## Automated (`test_bulk.py` 11, `test_bulk_state.py` 14, plus bulk cases in `test_upi_watch.py`) — all OK
Plan splitting and profile rotation; API rules (busy, bad / unconfirmed requests, auth); stop before / during an order;
pause / resume; recoverable failures retried, non-recoverable not; an unknown outcome after approval never retried;
rerun never places a confirmed unit again; restart recovery and review; rehearsal visits every profile and orders
nothing; UPI: paid → continues by itself, not paid → FAILED and the batch pauses.

## Live, real orders (cash on delivery; all cancelled afterwards, verified on the stores)
| Store | Plan | Result |
|---|---|---|
| Flipkart | 2 units · 1 per order · profiles 2 → 3 | 2 orders confirmed (₹159 each); each approval shown in the order window |
| Amazon | profile 1, then profile 2 | 2 orders confirmed (₹206 each) |
| JioMart | profile 1, then profile 2 | 2 orders confirmed (₹199 each) |

## Live rehearsals (nothing ordered)
| Store | Plan | Final step reached |
|---|---|---|
| Amazon | profiles 1 → 2 | Place your order (₹157), both |
| Flipkart | profiles 2 → 3 | Place Order (₹159), both |
| JioMart | profiles 1 → 2 | Pay cash on delivery (₹199), both |
| Croma | profiles 1 → 2 | Generate QR Code (₹218), both |
| Reliance Digital | 2 orders on profile 1 | Pay Now (₹199), both |

Found and fixed on the way: order 2's approval bar did not appear in the UI (polling stopped 25 s after order 1) —
the UI now keeps polling while a batch runs.
