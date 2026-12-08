Hi the client, update on Scalefox (9 Dec):

We recorded the full product running live on Amazon, Flipkart, JioMart, Croma and Reliance Digital (43-min video,
plus short clips per flow):

1. Search a product on 10 stores at once -> compare it on every store (all colours / storage, lowest price, bank
   offers with their exact condition, GST invoice per store) -> order it with the bot.
2. Real orders placed by the bot with Cash on Delivery on Amazon, Flipkart and JioMart (single orders and bulk),
   then cancelled from our dashboard / the store. Every order stops for approval with the store's own total first.
3. Payments on all 5 stores: UPI (the store's QR shows in our window), Net Banking (bank page opens for you to log
   in), Cards (card form; the OTP stays with you). Nothing is ever paid by the bot.
4. Bulk buying with account switching on all 5 stores (e.g. Flipkart profile 2 -> 3, Amazon 1 -> 2, JioMart 1 -> 2).
5. GST invoice applied at checkout (JioMart checks the GSTIN with the GST register: Client Co, Active).
6. Orders page with live tracking from each store, cancellation from the dashboard, price-drop alerts, store health.

Good to know:
- Flipkart's seller cancelled our phone test order with GST invoice ("seller policy restrictions applicable to this
  brand"); it happened on this account before too. Phone orders with GST on Flipkart can be cancelled by sellers.
- Croma and Reliance offer no Cash on Delivery for low-value items (UPI / cards / net banking only).
- Amazon creates the order before a UPI / net-banking payment; if the payment is not completed it shows "Payment
  Failed" and is cancelled.

What we need from your side:
1. GSTIN + registered business name for each account that should get GST invoices.
2. Amazon Business login (Amazon gives GST invoices only through Amazon Business).
3. A second Reliance Digital account (number + OTP) and, if wanted, more Amazon accounts (each needs its own mobile
   number) for wider bulk rotation.
4. Which products / quantities you plan to buy in bulk first, so we tune the per-store limits.
5. OK for one small real UPI / card payment per store to confirm automatic "payment received" end to end.
