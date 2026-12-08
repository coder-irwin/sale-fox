# Scalefox walkthrough script (recording, 8–9 Dec 2026)

Before recording:
- App running: `tools/run_app.sh` → open http://127.0.0.1:5077 (reload any tab opened earlier).
- Store carts were emptied of test items on 8 Dec. Nothing below places an order: every run is stopped at the approval step.
- Use **Samsung Galaxy S25** (sold on 6 stores, offers on all 5 ordering stores). Avoid iPhone 17 on JioMart (account 1
  hit JioMart's per-customer limit) and the Flipkart S25 Silver Shadow (out of stock for 110058 on 8 Dec).

## 1. Dashboard (30 s)
Sidebar → **Dashboard**: catalogue size, saved searches, 10 marketplaces searched / 5 with ordering.

## 2. Search all 10 stores (1 min)
Type `samsung galaxy s25` → Search All 10 Stores.
- Point at the live engine bar: every store reports (results / not sold / blocked) as it answers.
- **One card per product**: the exact S25 first; FE, Edge, Ultra and refurbished are separate cards.
- Toggle "All store listings" to show every individual listing; default sort = most relevant first.

## 3. Compare on all stores (1–2 min)
On the S25 card → **Compare on all stores**.
- Every store, every colour and storage with its price; "Lowest" badge; storage chips (128 / 256 / 512 GB).
- Offers & GST load by themselves (≈ 10 s): best price with a bank offer and the exact condition
  ("only when paying with … Credit Card"); "All N offers" opens the full list.
- GST column: GST invoice availability per store with where it was seen.

## 4. Single order with approval (1–2 min)
Close the comparison → "See the listings" → a Flipkart (or Amazon) listing → **Order with bot**.
- Choose account, GST option, payment (COD on Flipkart / Amazon; UPI on JioMart / Reliance / Croma).
- **Start Checkout Flow**: the window switches to the large live view; steps run in the background.
- At the store's final button the bar shows **"Final step reached. Nothing has been submitted yet"** with the total.
- Press **Stop, do not order** for the recording (Approve would place it).

## 5. Bulk purchase (1 min)
Same window → Bulk purchase:
- Total units, units per order, accounts to rotate; store rules and warnings appear (e.g. Amazon repeat orders,
  profile not set up).
- Amazon: up to 10 units in one order on account 1. Flipkart: 5 accounts, or up to 10 units in one order
  (COD / UPI are not offered by Flipkart above a certain order value; cards then).
- Each order stops at its approval step; UPI orders pause the batch until paid and resumed.

## 6. Orders & tracking (1 min)
Header **Orders**: every run (placed, stopped, cancelled) with account, GSTIN, totals; events per order; CSV export;
tracking refreshes every 3 h.

## 7. Price alerts & Store Health (30 s)
- ♡ on a product → Price Alerts (re-checked every 30 min).
- Store Health: real test search + product-page read on the 5 ordering stores every 6 h (all OK on 8 Dec).

## What to say about limits
- 5 stores order end to end; Samsung / Apple / vivo need accounts; OPPO / Mi are compare-only.
- More accounts (Amazon 2–5, JioMart / Reliance / Croma) come from the client; iPhones are 1 per order on
  Reliance / JioMart / Croma.
- Nothing is ever paid without a person approving the final step.
