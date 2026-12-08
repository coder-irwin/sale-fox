# Bulk rehearsal evidence — 8 Dec 2026 (5 primary stores)

Each order ran live on the store with its own browser profile, reached the store's final step, and was stopped there
by the rehearsal (never approved). Screenshots are the store's own page at that moment, checked by eye.
No order was placed: the order log has 0 confirmed rows after 19:00; Reliance "My Orders" shows no orders.

| Store | Job | Order · profile · qty | Final step (stopped) | Total | Seen by eye | Screenshot |
|---|---|---|---|---|---|---|
| Amazon | B-9df9c8 | 1 · profile 1 (Akaash) · 2 | Place your order | ₹22,418 | "Delivering to Akaash Tripathi", [client locality] 110058, qty 2, AI+ Pulse 2 Black, Pay on delivery | 192351_amazon_B-9df9c8_order1_profile1.png |
| Amazon | B-9df9c8 | 2 · profile 2 (the client) · 2 | Place your order | ₹22,418 | "Delivering to the client Singh", [client locality] 110058, items ₹22,398 = 2 × ₹11,199 | 192458_amazon_B-9df9c8_order2_profile2.png |
| Flipkart | B-d0991b | 1 · profile 1 · 1 | Show QR code (UPI) | ₹59,798 | QR still blurred (not shown / not payable); COD "Unavailable" on this account | 192519_flipkart_B-d0991b_order1_profile1.png |
| Flipkart | B-d0991b | 2 · profile 2 · 1 | Show QR code (UPI) | ₹59,798 | QR blurred; COD offered on this account | 192534_flipkart_B-d0991b_order2_profile2.png |
| Flipkart | B-d0991b | 3 · profile 3 · 1 | Show QR code (UPI) | ₹59,798 | QR blurred | 192552_flipkart_B-d0991b_order3_profile3.png |
| Flipkart | B-df67b6 | 1 · profile 4 · 2 | Place Order (COD) | ₹24,355 | selling price ₹35,996 = 2 × ₹17,998 (Galaxy F07) | 194245_flipkart_B-df67b6_order1_profile4.png |
| Flipkart | B-df67b6 | 2 · profile 5 · 2 | Place Order (COD) | ₹24,355 | same, profile 5 | 194318_flipkart_B-df67b6_order2_profile5.png |
| JioMart | B-330bdb | 1 · profile 1 · 1 | Generate QR code (UPI) | ₹74,999 | "Pay via QR Code" selected, QR not generated | 193332_jiomart_B-330bdb_order1_profile1.png |
| JioMart | B-330bdb | 2 · profile 2 (the client) · 1 | Generate QR code (UPI) | ₹74,999 | same | 193443_jiomart_B-330bdb_order2_profile2.png |
| Croma | B-a43b25 | 1 · profile 1 · 1 | Generate QR Code (UPI) | ₹95,079 | iPhone 17 256 GB Lavender, Qty 1, shipping [client locality] 110058, ₹94,990 + ₹89 express | 192813_croma_B-a43b25_order1_profile1.png |
| Croma | B-a43b25 | 2 · profile 2 (the client) · 1 | Generate QR Code (UPI) | ₹95,079 | same | 192905_croma_B-a43b25_order2_profile2.png |
| Reliance | B-c1b9f1 | 1 · profile 1 · 1 | Pay Now | ₹99,900 | "Delivering to Akaash Tripathi", the 110058 delivery address, iPhone 17 256 GB Black, Qty 1 (page busy indicator; My Orders confirms nothing placed) | 193747_reliance-digital_B-c1b9f1_order1_profile1.png |
| Reliance | B-c1b9f1 | 2 · profile 1 · 1 | Pay Now | ₹99,900 | same account again (only 1 Reliance account) | 193850_reliance-digital_B-c1b9f1_order2_profile1.png |

Limits of this evidence:
- Flipkart, Croma and JioMart payment pages do not print the account name; which profile ran each order comes from
  the run log (each order opened that profile's own browser). Amazon and Reliance pages show the name.
- A rehearsal proves everything up to the store's final button. The final click (payment / Place Order) is what the
  approval guard holds; it was not exercised here on purpose (no real orders).

Runs that stopped early (fixed, then re-run above): Flipkart UPI unavailable above ~₹1 lakh (B-392c52, correct);
JioMart checkout button briefly disabled (B-9bf655, fixed: waits for enabled); Reliance Buy Now → "Go to Cart"
(B-3537cd, B-ff14be, fixed: continues through the cart); Flipkart variant not deliverable on profile 4 (B-4e2aad,
B-afa864: now reported as such; re-run with a deliverable phone).

## Module 2 — GST invoice on JioMart / Reliance / Croma (GSTIN 07QQQQQ0002Q1ZZ, checked by eye)

| Store | Run | What the store page shows | Result | Screenshots |
|---|---|---|---|---|
| JioMart | B-c5ebb4 · profiles 1 → 2 | Cart: "Get GST Invoice ✓ · GST invoice is enabled for this order · 07QQQQQ0002Q1ZZ · Client Co Pvt Ltd" (JioMart read the name, jurisdiction DL064 and "Active" from the GST register) | both orders reached "Generate QR code" (₹74,999); nothing ordered | 200333_jiomart_gst_profile1.png, 200459_jiomart_gst_profile2.png, gst_jiomart_applied.png |
| JioMart | B-c51695 · profile 1, no GSTIN | the GSTIN left on the cart was removed ("JioMart: removed the GSTIN…") | reached "Generate QR code" | 200148_jiomart_B-c51695_order1_profile1.png |
| Croma | B-78b84d · profiles 1 → 2 | Shipping step "GST Information (Optional) · GST Number 07QQQQQ0002Q1ZZ" | both reached "Generate QR Code" (₹95,079) | 204310_croma_gst_profile1.png, 204407_croma_gst_profile2.png |
| Reliance | B-449b8b · profile 1, S25 Navy | "Get GST Invoice ✓ · 07QQQQQ0002Q1ZZ · Something went wrong", Pay Now disabled | stopped before payment (correct); nothing ordered | 202443_reliance-digital_gst-refused_profile1.png |

Findings:
- Croma does not check the GSTIN at all (a made-up one was accepted the same way), so only GSTINs passing our
  format + check-character test are sent.
- Reliance's own GST check (`/ext/raven-api/gst/validate/<GSTIN>?state=…`) answered HTTP 500 for every GSTIN on 8 Dec,
  including a public valid one (27AAPFU0939F1ZV). The bot stops before payment when Reliance does not accept it.
- Reliance shows "Get GST Invoice" for the Galaxy S25 but removes it ~1 s after load for the iPhone 17 (measured 3×):
  no GST invoice on that iPhone at Reliance. The bot reports this and stops.

## UPI QR hand-off (new 8 Dec)

After the person approves the QR step, the store's own QR is cut from the store page (also from payment iframes; blurred
placeholders skipped) and shown large in our window; the store page is watched for paid / failed / expired.
Paid → order log "Confirmed" + order ID, bulk goes on to the next order by itself; not paid → "Not placed", bulk pauses.

Verified: unit tests (page classification, watcher paid / failed / expired, bulk continue / pause), a real Chrome test
on local pages (QR inside an iframe picked, blurred decoy skipped, thank-you page = paid with order ID), and the real
built dashboard: ui_upi_qr_waiting.png, ui_upi_paid.png, ui_upi_not_paid.png.
Not yet verified on a store: one real UPI payment is needed to see each store's success page live.

## Module 3 — Order tracking on JioMart / Croma / Reliance (read live, 8 Dec)

Each store's own My Orders page, opened in the profile's signed-in browser (read only; nothing clicked but navigation):

| Store | My Orders page | Real order read | Stage shown on our Orders page | Screenshot |
|---|---|---|---|---|
| JioMart | /profile/orders (card link /profile/orders/shipment/<ID>-01) | 17679709101494874A (account 1, 9 Jan 2026) | Delivered · "Delivered, Jan 09" | track_jiomart_myorders.png, track_jiomart_order_detail.png |
| Croma | /my-account/orders | SOA122367184807 (account 1, JBL Go 4, 6 Jan 2025) | Delivered · "Order Delivered" | track_croma_myorders.png |
| Reliance | /c/order/tracking | none on the account ("You have no orders to show") | probe ID → "Not found on My Orders" (correct) | track_reliance_myorders.png |

Fixed on the way: the order-ID shapes for Croma (SOA + digits) and JioMart (17 digits + letter) were guesses (CR… / JM…)
and would not have caught a real order number; now one shared definition with the real shapes, plus an "Order ID: …"
label fallback for Reliance, whose order-number shape is not known until its first order.

## Module 4 — Cards and Net Banking on the 5 stores (8 Dec, night)

Card numbers are never typed into a real store in testing: "card check" runs stop when the store's card form is on
screen. Net banking runs are stopped at the approval pause (the click that opens the bank page is never made).

| Store | Card check (card form reached, nothing typed) | Net banking (bank chosen, paused before the pay click) |
|---|---|---|
| Amazon | ✅ "Add a new credit or debit card" form | ✅ HDFC → paused at "Pay with Net Banking" · ₹11,204.00 (after the fix below; 2 runs) |
| Flipkart | ✅ (profile 4) | ✅ HDFC / ICICI → paused at "Pay ₹12,128" |
| JioMart | ✅ JioOnePay "Add new card" → Proceed → card form | ✅ HDFC / SBI / ICICI → paused at "Pay ₹74,999" (new: net banking on JioMart) |
| Croma | ✅ Juspay "Credit / Debit Cards" form | ✅ HDFC / SBI / ICICI → paused at "Pay with Net Banking · <bank>" · ₹95,079.00 |
| Reliance | not possible by design: the card form comes only after "Pay Now", where Reliance records the order (request refused with that reason) | pauses at "Pay Now"; the JioOnePay bank step after it is the same code as JioMart (not run live past Pay Now) |

After approval, card / bank payments now open a real window on the second screen (bank login / OTP is typed by the
person), and the payment watcher reports paid / failed / timed out like UPI; bulk goes on after a paid order.

Incidents (both found and fixed tonight; nothing was paid, no order exists):
1. Croma: while inspecting Juspay's net banking screen, my probe clicked the HDFC tile; that tile itself starts the
   payment (HDFC login page opened) and Croma recorded order EC265343195137 "Payment Pending". The bank page was left
   untouched; the order lapsed unpaid and was gone from My Orders by 22:45. Fix: the bank tile is now a guarded final
   step (approval pause before the click: review_guard.confirm_final). Evidence: croma_myorders_after_nb_probe.png.
2. Amazon net banking: the bot logged "Place your order and pay was approved and clicked" without a pause, then the
   watcher reported "Payment received". In fact the coordinate click hit nothing ("Pay with Net Banking" was off its
   computed point during a re-render), so nothing was submitted (Amazon checkout page unchanged; Your Orders has no new
   order), and the watcher misread Amazon's small print "…once your order is placed". Fixes: the hard click checks the
   element at the point and otherwise uses an element click (inspected by the guard), the guard reads text-less overlay
   buttons, and "paid" needs the page to have left the checkout. The false "Confirmed" row was corrected to "Not placed".
   Evidence: amazon_nb_incident_page.png, amazon_nb_incident_orders.png.

## Amazon UPI without a UPI ID (8 Dec, 23:12)

Amazon lists UPI as "Scan and Pay with [UPI]" ("You will need to Scan the QR code on the payment page"); the bot
looked only for "UPI" / "Other UPI Apps" and wrongly reported "UPI not offered". Now it picks that QR option and the
run pauses at "Pay with UPI" · ₹11,204.00 (guarded; stopped there, nothing submitted). After approval the QR on
Amazon's payment page is shown large by the payment watcher. Screenshot: amazon_upi_scan_and_pay.png.
