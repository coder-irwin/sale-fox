# Live demo script (updated 9 Dec 2026)

Before: `tools/run_app.sh`; open http://127.0.0.1:5077; check Store Health is OK; nothing running. Use a product sold
on several stores (e.g. "samsung galaxy s25" or a cheap cable for a real COD order). Every order stops at the approval
step: press **Stop, do not order** unless a real order was agreed.

1. **Search (1 min):** type the product → all 10 store chips report → one card per product, exact model first.
2. **Compare (2 min):** "Compare on all stores" → colours / storage per store, lowest marked, bank offers with the exact
   condition, GST column.
3. **Order (2 min):** "Order" on a store row → store limits & warnings → profile, GST, payment → Start → live view →
   "Final step reached" with the store's total → Stop (or Approve for an agreed real order).
4. **UPI (1 min):** payment UPI → Approve & show UPI QR → the store's QR large in the window with the countdown.
5. **Bulk (2 min):** total units, 1 per order, two profiles → rehearsal → each profile reaches its final step.
   Real Amazon COD bulk: one order per profile (Units per order = total ÷ profiles); Croma is 1 unit per order;
   JioMart COD is safest at 1 unit per order.
6. **After (1 min):** Orders page (filters, detail, events), Refresh tracking, Cancel order; Price Alerts; Store Health.

What to say about limits: nothing is paid by the bot; UPI PIN / card OTP / bank login stay with the person; some store
rules (COD per item, per-customer limits, seller cancellations) are shown as warnings.
