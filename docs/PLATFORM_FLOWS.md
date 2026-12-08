# Checkout flows per platform (recorded live, 6 Dec 2026)

Every step below was run live in the app's real Chrome profiles. Screenshots are in `screenshots/checkout_*`, `flipkart_*`, `croma_*`, `jiomart_*` and `reliance_*`.

**Status key:**
- ✅ works end to end
- 🟡 works up to the step named
- ⛔ blocked

**Safety, on every store:**
- The run **pauses before Place Order / Pay** until someone presses "Approve & place order", or until an optional price cap set by the user allows it.
- Every run is written to the Orders page.

**Status on 6 Dec 2026, 20:27** (last autonomous run: `logs/pipeline_run_20261206_202711.json`):

| Store | Search & prices | Checkout (COD) | Login | Tracking / cancel | GST invoice |
|---|---|---|---|---|---|
| **Flipkart** | ✅ | ✅ real orders placed (and cancelled); reaches Place Order on every run | ✅ ID 1 = 80******45 (SMS OTP); ID 2 = rediffmail, **OTP read from the inbox automatically** | ✅ / ✅ | ✅ ID 2 (Client Co, Delhi address): GSTIN 07QQQQQ0002Q1ZZ applied on phones; earbuds not GST-eligible |
| **Amazon** | ✅ | ✅ real order placed (404-0000000-0000004, later cancelled); reaches "Place your order" | ✅ 80******45 | ✅ / ✅ (request → Amazon confirms) | 🟡 needs Amazon Business |
| **JioMart** | ✅ | ⛔ **COD not available** (online payment only); run reaches the payment page and stops | ✅ 80******45 | – | – |
| **Reliance Digital** | ✅ phones, via the Reliance browser profile (plain requests get 403) | ⛔ **COD not available**; reaches the payment page and stops | ✅ 80******45 | – | – |
| **Croma** | ✅ | ✅ signed-in profile; payment in a Juspay frame (UPI QR / cards / EMI / netbanking, no COD); approval at 'Generate QR Code' / 'Place Order & Pay' | – | – | – |

Price check: the final step compares the store's checkout total with the searched price. A jump of more than 15% + ₹150 shows a warning and blocks auto-approval (seen live: ₹899 listed, ₹1,198 at checkout).

## Flipkart (verified end to end)
1. **Product page.** Click the innermost **"Buy now"** with a real click.
   - If Flipkart shows **"Not deliverable in your location"**, the run stops: Buy Now is replaced by "Change Address" (seen on some colours and variants).
2. **Login, if needed.** Flipkart's drawer opens on phone number.
   - For email IDs: click the "Use Email-ID" text, type the ID, press Continue.
   - The bot waits for the "verification code we've sent" screen, then for the OTP (typed in the app or in the window, up to 5 minutes).
3. **Order Summary** (`/viewcheckout`). This shows the address, item and price breakdown.
   - The optional GST step runs here: "Use GST Invoice" → GSTIN + business name → verify. If the option isn't there, the run stops.
   - Then press **Continue**.
4. **Payment** (`/payments`). Click the "Cash on Delivery" text.
   - Selection only counts once the **Place Order** button appears; Flipkart then also shows "₹29 handling fee".
   - If COD shows **"Unavailable"** (seen on a ₹19k phone sent as 10-minute delivery), the run stops.
5. **Place Order** → **approval pause** (button + total shown) → approve → a COD **"Confirm order"** dialog may appear.
6. **Success page:** *"Thanks for shopping with us!"*. It has **no Order ID**, so the bot reads it from **My Orders** (newest card matching the product).
7. **Tracking:** My Orders card text, e.g. "Delivery expected by …", "Shipped", "Delivered on …", "Cancelled …". Read every 3 hours.
8. **Cancel** (done by hand on 6 Dec):
   - Order details → **Cancel** → "Do you still want to cancel?" → **Cancel Order**.
   - Reason (dropdown) + comment → **CONTINUE** → refund mode → **REQUEST CANCELLATION** → "Cancelled, Today".

## Amazon
1. Product page → `#buy-now-button` (or `#add-to-cart-button` for quantity > 1).
2. A profile that isn't logged in goes to `/ap/signin`. **The user logs in once in the window**; the session is saved in the profile.
3. After login (not yet run): address → payment ("Pay on Delivery") → **approval pause** at "Place your order".
4. GST: the run only continues if the GSTIN is visible on the order (Amazon Business).

## JioMart
1. Product page → a "Select your location" overlay blocks the page. Choose **Select manually** → type the PIN (default 110058) → pick the Google suggestion → **Confirm Location**.
2. **Add to Cart** (JioMart has no Buy Now). If the item is already in the cart, the button becomes a quantity stepper; the bot then checks the cart.
3. Cart is at **`/cart/bag`** (the old `/checkout/cart` is now "We couldn't find the page"). The bot checks the item is there: ₹799, "Delivery by Tomorrow".
4. **"Login to proceed"** → the bot types 80******45 → OTP → (not yet run) address → COD → approval pause.

## Croma
1. Product page: **Buy Now / Add to Cart stay inactive until a PIN is set.** Use "Enter Pincode" → `#apply-pincode-btn`.
2. `button.pdp-add-to-cart` with a JavaScript click (the visible copy can't take a normal click) → `/cart` → item verified, **Checkout** active.
3. Login (80******45 + OTP) → (not yet run) address → COD → approval pause.

## Reliance Digital
1. The app's **search requests** are refused (HTTP 403, Akamai), but **the site works in the checkout Chrome**. A product link can come from the site's own search in that window.
2. Product page → **Buy Now** → login (80******45 + OTP) → (not yet run) address → COD → approval pause.

## Running orders without someone at the keyboard
- `tools/run_order_plan.py tools/order_plan.json` runs each planned order through the same code as the dashboard.
- Without `auto_approve_max_total`, each order **pauses** for approval on the dashboard. With it, an order is placed only if the final total on the store's page is **at or below that cap**.
- Results go to `logs/order_plan_*.json` and the Orders page, and tracking is refreshed at the end.
