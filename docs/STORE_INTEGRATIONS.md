# Store integrations (the 5 ordering stores)

Updated 9 Dec 2026. Each step below is implemented in the named code and was run live on the store (dates in the
code comments). "Final step" = the click the approval guard holds until a person approves.

## Amazon (`run_generic_store_pipeline`, `payment_systems/amazon_payment.py`)
- Cart: only the active cart is checked out; other active items are removed (`_amazon_empty_active_cart`); "Saved for
  later" and Amazon Now carts are never touched. Up to 10 units per order.
- COD: "Cash on Delivery/Pay on Delivery" → "Use this payment method" → **final: "Place your order"** (waits up to 12 s).
  A repeat COD order of the same item on one account is not created, or Amazon switches it to the saved card ("Pay with
  credit card …", 9 Dec): the bot stops and says so; a real COD bulk is refused when a profile would get 2+ orders.
- UPI without an ID: "Scan and Pay with UPI" (QR on Amazon's payment page) → **final: "Pay with UPI"**. Amazon creates
  the order before payment; an unpaid QR ends as "Payment Failed".
- Net banking: bank in the list → **final: "Pay with Net Banking"** → bank page (person logs in).
- Cards: "Add a new credit or debit card" form; card check stops there.
- GST invoices: only with Amazon Business (not available on the consumer accounts).
- Order ID `123-1234567-1234567`; tracking from Your Orders; cancel: cancel-items page → reason → "Request cancellation".

## Flipkart (`run_flipkart_pipeline`, `payment_systems/flipkart_payment.py`)
- Cart: other items go to "Save for later"; quantity picker 1/2/3/more → typed quantity.
- COD: **final: "Place Order"** (+ Flipkart's COD confirm). COD or UPI can be "Unavailable" per order (high value,
  some phones); net banking is not offered for some low-value orders — the bot stops with the store's reason.
- UPI: UPI tile → **final: "Show QR code"** (QR shown in our window). Net banking: bank → **final: "Pay ₹…"**.
  Cards: card form.
- GST: "Use GST Invoice" with GSTIN + business name (required).
- Sellers can cancel phone orders "as per seller policy restrictions applicable to this brand" (seen with a GST invoice).
- Order ID `OD` + 18 digits; tracking from `order_details` cards; cancel: Cancel → Cancel Order → reason → CONTINUE →
  REQUEST CANCELLATION (each step waited for).

## JioMart (`run_generic_store_pipeline`, `payment_systems/jiomart_payment.py`)
- Cart GST: "Add GSTIN" → GST Number → JioMart checks the GST register (name, Active) → "GST invoice is enabled"
  (`_jiomart_gst`); a GSTIN left on the cart is removed for orders without GST.
- Two cart layouts: "Proceed to pay" → JioOnePay; or a scheduled-delivery cart with **"Pay cash on delivery"** (places
  the order from the cart: guarded by `confirm_final`, then JioMart's "Confirm payment by cash on delivery?" → Proceed)
  and "Pay online".
- JioOnePay (payments.jio.com): UPI "Pay via QR Code" → **final: "Generate QR code"**; cards "Add new card" → Proceed
  → form; net banking bank rows → **final: "Pay ₹…"**.
- Per-customer limits ("Max limit reached") are reported.
- Quantity (`bulk_quantity._jiomart_cart_quantity`): the cart's + / − stepper; each click is followed by a wait for the
  count (a spinner first) and then for "To pay" to reach units × unit price, because the approval bar reads it (9 Dec:
  it showed ₹199 for 2 before this). Store caps (3 of a cable) and COD switched off above 1 unit are reported.
- Order ID `JM…` (hex) or 17 digits + letter; tracking: My Orders shipment links → detail "Order ID"; cancel: Cancel
  Order → reason → Confirm.

## Croma (`run_croma_pipeline`, `payment_systems/croma_payment.py`)
- Delivery PIN set in the header; cart emptied and verified first; checkout needs the profile's first/last name.
- Shipping: saved address, "GST Number" (Croma does not validate it; only GSTINs passing our check are sent). A
  bounce back to the cart is retried once (not when a GSTIN was set).
- Payment in a Juspay iframe behind an offers pop-up. No COD. 1 unit per order (no quantity control in the cart).
- UPI **final: "Generate QR Code"**; cards → card form; net banking: the bank tile itself starts payment →
  **final via `confirm_final` before the tile**; an unpaid attempt shows "Payment Pending" and lapses.
- Order ID `EC` + 12 digits (online) / `SOA…`; tracking from My Orders; cancel: Track Order → Cancel Order → reason →
  Cancel Product (refund to the original method).

## Reliance Digital (`run_generic_store_pipeline`, `payment_systems/reliance_payment.py`)
- Buy Now may only fill the cart → continued through the cart; order review switches to the 110058 address.
- GST: "Get GST Invoice" → GST Number → Reliance's own check; removed for some products (e.g. iPhone 17); Reliance's
  GST check returned errors on 8–9 Dec, so GST orders stop before payment.
- **Final: "Pay Now"** (approval first, then a fresh click) → JioOnePay: UPI QR, net banking, cards. Delivery to the
  PIN is checked only after Pay Now ("currently unavailable for the selected PIN Code" is reported).
- No COD on low-value items; one account set up (second pending an OTP).
- Tracking from `/c/order/tracking` ("Order ID" blocks); dashboard cancel not built.

## Cards on all 5 stores ("both, saved first", 9 Dec 2026)
- The card is chosen by its last 4 digits: Amazon / Flipkart own saved-card pickers; JioMart, Reliance (JioOnePay) and
  Croma (Juspay frame) `select_saved_card_generic` (masked number "•••• 1234", "XXXX 1234", "ending in 1234").
- Saved card + CVV in the local file → typed; otherwise the app hands over: "Type the CVV … in the window" and waits
  up to 5 min (only the field's length is read).
- Not saved → full details from `cards.local.json` if the owner put them there, else it stops ("save the card on this
  store account once"), nothing ordered. Card PINs / passwords are never typed (Flipkart's PIN fill removed).
- Saved-card pickers on JioMart / Croma / Reliance are tested on local pages shaped like theirs; live once the client's
  card is saved there.

## Brand stores
Samsung, Apple, vivo: search/compare and checkout code exist (`run_generic_store_pipeline` / `run_apple_pipeline`),
no store accounts configured. OPPO and Mi: search/compare only.
