# Walkthrough (recorded 9 Dec 2026)

Video: `analysis/recordings/00_FULL_SHOWCASE_2026-12-09.mp4` (42:56, local only — shows personal data; blur before
sharing outside the client). Clips and every order's end state: `analysis/recordings/README.md`.

| Time | Part |
|---|---|
| 00:00 | Search → compare on all stores → real Flipkart phone order (COD) with the approval pause |
| 01:23 | Single orders: Amazon, Flipkart, JioMart (real COD; JioMart with GSTIN), Croma and Reliance (UPI QR) |
| 09:08 | Payment methods per store: UPI QR, net banking (bank page), card form — Amazon, Flipkart, JioMart, Croma, Reliance |
| 26:09 | Bulk with profile switching: Amazon, Flipkart (real 2 → 3), JioMart (real), Croma and Reliance (rehearsal) |
| 39:03 | Orders page, tracking refresh, cancel from the dashboard, price alerts, store health, settings |

To re-record a part: `tools/rec_01_user_journey.py`, `rec_single.py`, `rec_gateways.py`, `rec_bulk.py`,
`rec_after.py` (see [DEVELOPMENT_GUIDE.md](DEVELOPMENT_GUIDE.md)). Real orders only with the owner's approval of item
and total.
