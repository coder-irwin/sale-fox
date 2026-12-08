# Purchasing workflow (updated 9 Dec 2026)

What happens between "Order with bot" and an order number. Store specifics: [STORE_INTEGRATIONS.md](STORE_INTEGRATIONS.md).

1. **Order window** (`SamsungBulkBotModal.jsx`): store limits & warnings, profile (1–5), GST (profile default or typed;
   validated), payment method (only those the store offers), bank for net banking, quantity or bulk plan.
2. **Start** (`POST /api/automation/<store>/start`): request validated (`validate_checkout_request`); one run per store.
3. **Browser profile**: the store account's signed-in Chrome (headless; visible on the second screen for net banking /
   cards / EMI).
4. **Product & cart**: product page → Buy Now / Add to Cart; the cart must hold only this product at the right quantity
   (other items removed or saved for later); delivery PIN 110058.
5. **Account**: login state checked; store OTPs can be submitted from the UI or read from the mailbox (Flipkart).
6. **Delivery & GST**: delivery address; GSTIN applied the store's way (Flipkart "Use GST Invoice", JioMart cart
   "Add GSTIN", Croma "GST Number", Reliance "Get GST Invoice"); fail-closed if it does not stick.
7. **Payment step**: the store's payment page; COD / UPI QR / card form / bank chosen.
8. **Final step reached**: the approval guard pauses before the click that places the order or starts the payment,
   showing the store's label and total ("Nothing has been submitted yet"). The person approves (one-time approval id)
   or stops.
9. **Result**:
   - COD → order number read from the store → Confirmed;
   - UPI → the store's QR shown in the UI; the payment watcher marks Confirmed when the store shows the order;
   - net banking / card → bank login / OTP by the person in the visible window; watched the same way;
   - anything else → Not placed / Failed with the store's reason.
10. **After**: order log row + events; tracking; cancel from the dashboard.

Never automated: UPI PIN, card OTP, bank login, store passwords, CAPTCHA.
