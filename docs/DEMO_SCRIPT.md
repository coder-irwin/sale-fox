# Sale-Fox demo for the client (Mon 7 Dec 2026)

Everything below was run live on 6 Dec 2026. Total time: about 15 minutes.

## Before the demo (10 min, on the Mac)
1. Start the app: `tools/run_app.sh` → open http://127.0.0.1:5077
2. Check that the stores are reachable: open the **Store Health** page. Reliance search runs inside the Reliance checkout browser profile, so that profile must stay logged in.
3. Check that the logins are still saved: run one checkout per store up to the final step and press **Stop**. For example:
   `ecommerce-gateway/sale-fox-backend-main/.venv/bin/python tools/full_pipeline_run.py "boat airdopes"`
   (about 8 min; places **no** orders).
4. Orders page → **Refresh tracking**.

## 1. Search & compare (3 min)
- Search bar: type **"i phone 17"** (with the space). This shows that flexible search works.
- Then **"samsung galaxy s25"**. Reliance shows live stock for each variant (6 Dec: 9 listed, 3 in stock). Check the other stores' results for this query in the dry run.
- Then **"boat airdopes"** as the earbuds example. Reliance's search covers phones only.
- Point out:
  - each store's own live price;
  - the **lowest price** badge;
  - "Related" tags when an exact model isn't listed.
- Reference results on 6 Dec for "boat airdopes":

  | Store | Price |
  |---|---|
  | Croma | ₹574 |
  | Amazon | ₹798 |
  | JioMart | ₹799 |
  | Flipkart | ₹899 |

## 2. Automatic COD checkout (5 min)
- Pick a Flipkart product and press **Buy with bot**:
  - **Account 2 (Client Co, GST account)**;
  - Cash on Delivery;
  - GSTIN **07QQQQQ0002Q1ZZ** (Client Co Pvt Ltd).
- The live view shows each step:
  1. Buy Now;
  2. signed-in check (with an automatic OTP from the rediffmail inbox if a login is needed);
  3. saved Delhi WORK address;
  4. GST invoice applied;
  5. COD selected;
  6. the **final pause**, which shows the button label and the total.
- The bot **never clicks Place Order by itself.** Press **Approve & place order** to order, or **Stop**.
- Example verified on 6 Dec: Samsung Galaxy F07, GST applied, COD, Place Order total ₹12,197. Stopped there, so nothing was ordered.
- Amazon: the same flow on Account 1 (80******45). It reaches "Place your order", for example ₹813 on 6 Dec.

## 3. Honest outcomes (1 min)
- **JioMart / Reliance:** the run reaches the payment page, and the row shows **"COD not available"** (orange). Those stores offer only online payment for these items.
- **Croma:** search and compare only. Croma refuses automated logins, and the app says so.

## 4. Orders, tracking, cancel (3 min)
- **Orders page:** every run appears here, including failures and stops, with the store's Order ID. Tick **Placed orders only** to hide test runs.
- **Tracking (live):** read from the store's own My Orders page every 3 h, or on **Refresh tracking**.
- **Cancel order → Confirm cancel:** the bot cancels on the store and reads the result back.
  - Shown on 6 Dec: Flipkart OD100000000000000006 → "Cancelled".
  - Amazon 404-0000000-0000002 → "Cancellation requested" at first (Amazon was preparing the shipment), then "Cancelled" once Amazon confirmed. Tracking updated the row by itself.

## Accounts
| Store | Account | Login | OTP |
|---|---|---|---|
| Flipkart 1 | 80******45 (Akaash) | saved | SMS to that phone |
| Flipkart 2 | jk***@rediffmail.com (Client Co, GST) | saved | **read automatically from the rediffmail inbox** |
| Flipkart 3–5 | gvdgzg / rgdhgsds / khhbsf @rediffmail.com (Client Co accounts, GST) | saved | **read automatically from the rediffmail inbox** |
| Amazon / JioMart / Reliance | 80******45 | saved | SMS |

## If something goes wrong live
- **"Not deliverable" / no Buy Now:** pick another colour or product. The run stops before anything is ordered.
- **Login asked unexpectedly:** the OTP goes to the phone (type it in the app), or comes automatically from the inbox for rediffmail IDs.
- **Any error:** the Orders row shows the reason, and nothing is ordered unless the final pause was approved.
