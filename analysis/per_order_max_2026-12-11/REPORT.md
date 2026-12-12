# Units per order, by store and payment method: 11 Dec 2026 (rehearsals, nothing ordered or paid)

Every run went through the real store checkout on our accounts and stopped at the store's last button (or card form).
Test items: Amazon/Flipkart = AI+ Pulse 2 phone (~₹11k); JioMart = Urbn cable ₹199; Croma = Croma cable ₹199;
Reliance = boAt Airdopes 148 (₹1,099). Limits are per ORDER; more units = more orders / more profiles.

**Verified by:** EYE = the final screenshot was opened and checked; LOG = only the app log / store text was read.

## Proven maximum per order (one order, one account)

| Store | Method | Max units seen OK | Refused at | What the store showed | Verified |
|---|---|---|---|---|---|
| Amazon (p1) | Net banking | **10** (₹1,11,995) | not reached (app max 10) | "Pay with Net Banking · HDFC Bank", Qty 10 | EYE |
| Amazon (p1) | Card | **10** (₹1,11,995) | not reached | Amazon's empty card form (nothing typed) | EYE |
| Amazon (p1) | UPI | **8** (₹89,597) | 9 (₹1,00,796) | 8: "Pay with UPI", Qty 8. 9: no UPI in Amazon's list | EYE (8) · EYE+LOG (9, list partly visible) |
| Amazon (p1) | Cash on delivery | **2** (₹22,418) | 3 (₹33,602) | 3: "Cash on Delivery/Pay on Delivery – Unavailable for this payment" | EYE (refusal) · LOG (2 OK) |
| Amazon (p2) | Cash on delivery | **0** | 1 (any item) | "Unavailable for this payment" (phone, pen drive, cable) | EYE |
| Flipkart (p2) | Net banking | **10** (₹1,06,280) | not reached | "HDFC Bank → Pay ₹1,06,280" | EYE |
| Flipkart (p2) | UPI | **9** (₹95,652) | 10 (₹1,06,280) | 9: "Scan QR and Pay ₹95,652". 10: "UPI cannot be used for payments over ₹1,00,000." | EYE |
| Flipkart (p2) | Cash on delivery | **6** (₹63,937) | 7 (~₹74.6k) | 5: COD + "Place Order" ₹53,309; 10: "Cash on Delivery(CoD) is not available for this order…" | EYE (5, 10) · LOG (6, 7) |
| Flipkart (p3, p4, p5) | Cash on delivery | **5** (₹53,309) each | higher not tried | COD + Place Order | LOG (p5 after fix: LOG) |
| Flipkart (p1) | Cash on delivery | **0** plain COD | 1 | "Pay ₹250 online as advance now, and the rest ₹10,378 on delivery." | EYE |
| Flipkart (p2) | Card | **1** (proven) | — | 10 units: card option shown by Flipkart but the APP did not open the card form (our bug, open) | EYE |
| JioMart (p1) | UPI / net banking / card | **3** | 4 | cart stays at Qty 3 (₹597); 3: "Generate QR code" ₹597 | EYE |
| JioMart (p1) | Cash on delivery | **1** | 2 | 2 units: JioMart went to online payment only (₹398, no COD) | EYE |
| Croma (p2) | UPI / net banking / card | **1** | 2 | cart has no quantity +/- control | EYE |
| Croma | Cash on delivery | — | — | Croma offers no COD | (store rule, seen at checkout 9–10 Dec) |
| Reliance (p1) | UPI / net banking | **1** (to "Pay Now") | 5 | 5: "Maximum quantity allowed for the product has been exceeded"; 2: Reliance "Something went wrong" page | EYE |
| Reliance | Card | not testable | — | card form appears only after "Pay Now" (Reliance records the order there) | — |

## Bulk (many orders) on 2 profiles per store, 1 unit each: 11 Dec 19:00–19:31

All reached the final step on each profile. EYE (saved screenshots opened): Amazon UPI/net banking (p1, p2) · Amazon COD
(p1, phone: "Pay on delivery" → "Place your order" ₹11,219 incl. ₹20 COD fee) · Flipkart COD/UPI/net banking (p2, p3)
· JioMart COD/UPI/net banking (p1, p2) · Croma UPI/net banking (p2) · Reliance UPI/net banking up to "Pay Now" (p1).
LOG only (card checks save no screenshot): Amazon card (p1, p2) · Flipkart card (p2; p3 after the tab fix)
· JioMart card (p1, p2) · Croma card (p2).

## Not proven / open
- Reliance above 1 unit: Reliance returned "Something went wrong" (try again later).
- Reliance UPI/net banking AFTER "Pay Now", and Reliance card: need a real order.
- How many separate orders one account may place per day: not testable without real orders.
- Open app fixes: Flipkart card form at 10 units; Reliance quantity message shown as a raw error instead of Reliance's words.
- Croma profile 1 needs an OTP sign-in.
