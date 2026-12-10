# Rehearsal test report — 10 Dec 2026 (nothing was ordered)

**Scope:** every buying flow on the 5 stores, run on the real stores through the app's own API (the same calls the
dashboard makes): single Cash on Delivery, then bulk with profile switching on every payment method, then several units
per order; plus the order window checked by eye.
**Safety:** single orders paused at the store's final button and were stopped; bulk runs used "Rehearsal" (each order
stops at its final step by itself); card runs used "card check" (stops at the card form, nothing typed).
**Data:** 35 runs, 22 bulk orders reached their final step, 20 failed or stopped — every line below comes from
`results.jsonl` (API answers + store logs), `shots/` (live view at the final step, 23 images) and
`analysis/evidence/2026-12-10/` (22 bulk evidence images). Products: the cheap cables / earphones used on 8–9 Dec.

## 1. Result matrix

Single Cash on Delivery (1 unit, profile 1):

| Store | Result | Final step · total (checked on the screenshot) |
|---|---|---|
| Amazon | ✅ | "Place your order" · ₹134 (₹127 + ₹7 COD fee), Pay on delivery |
| Flipkart | ✅ | "Place Order" · ₹159 (₹7 handling fee), Cash on Delivery |
| JioMart | ✅ | "Pay cash on delivery" · ₹199, 1 unit |
| Croma | ➖ store rule | refused before starting: no COD on Croma |
| Reliance | ➖ store rule | no COD for this item (found after 38 s; checkout shows only "Pay Now") |

Bulk, 1 unit per order, switching profiles (✅ = reached the final step on that profile):

| Store | Cash on Delivery | UPI | Net banking | Card (card check) |
|---|---|---|---|---|
| Amazon | p1 ✅ · p2 ❌ B5 | p1 ✅ · p2 ❌ B4 | p1 ✅ · p2 ❌ B4 | p1 ✅ then batch stopped ❌ B2 |
| Flipkart | p1 ✅ p2 ✅ p3 ✅ | p1 ✅ p2 ✅ | ➖ store: no net banking on a ₹159 order | p1 ✅ then batch stopped ❌ B2 |
| JioMart | ❌ B3 twice, ✅✅ after the cart was cleared by hand | ❌ B3, ✅✅ after clearing | p1 ✅ p2 ✅ | p1 ✅ then stopped ❌ B2 (1st try: raw browser errors B8) |
| Croma | ➖ store: no COD | p1 ✅ · p2 ❌ B6 | p1 ✅ · p2 ❌ B6 | ❌ browser hang (B8), then profile 1 signed out (A1) |
| Reliance | ➖ store: no COD for this item | p1 ✅ ✅ (1 profile, 2 orders) | p1 ✅ ✅ | refused up front (by design: card form only after "Pay Now") |

Several units per order:

| Store | Case | Result |
|---|---|---|
| Reliance | 4 units, 2 per order, UPI | order 1 ✅ ₹678 (2 × ₹339) · **order 2 ❌ B1: checkout shows Qty 1, ₹339 while the app logged "quantity 2"** |
| Flipkart | 4 (2/order) COD and 9 (3/order) UPI | ❌ B7: this item has only "Buy Now" (no "Add to cart"); several units go through the cart |
| Amazon | 4 (2/order) COD | ➖ store: no COD for 2 units of this cheap cable (message is clear) |
| JioMart | 4 (2/order) COD | ❌ B3 (cart clean-up) |

## 2. Bugs found (with evidence) and the proposed fix

| # | Severity | What happened (evidence) | Proposed fix (one module each) |
|---|---|---|---|
| B1 | **Critical** | Reliance bulk order 2: app logged "Verified the Reliance Digital cart quantity: 2" (18:09:41), checkout 7 s later showed **Qty: 1, Total ₹339** (`evidence/…/180948_…order2_profile1.png`). A real run would order 1 unit while reporting 2; the price check only flags totals that are too **high**. | Re-check the quantity on the checkout page itself, and stop when the final total is far from units × unit price in **either** direction (review_guard). Find why the Reliance cart quantity reverted. |
| B2 | High | Bulk card runs: order 1 reaches the card form ("CARD CHECK PASSED"), the batch then stops as "ended as 'cancelled'" — profile switching for cards is never tested (Amazon, Flipkart, JioMart). | bulk_runner: count a passed card check as a rehearsed order and continue. |
| B3 | High | JioMart's cart draws slowly: (a) clean-up looked before the cart appeared, saw it empty, reloaded, found the item, failed "Could not empty the JioMart cart" (3 runs, no removal was even tried); (b) once it took the normal-cart path on a "Pay cash on delivery" cart → "Could not find a JioMart checkout button". Same product passed as a single order 2 min earlier; cleared by hand with 10 s waits it worked at once. | One "JioMart cart ready" wait (items or empty-cart message present) used by both the clean-up and the cart-layout check. |
| B4 | High | Amazon profile 2 (UPI, net banking) stops on an extra **/offers** page ("A UPI QR code will appear on the next page", Prime savings) that profile 1 does not get → "'Place your order and pay' not found". | Recognise the Amazon offers step and continue past it (never accepting an offer). |
| B5 | Medium | Amazon profile 2 COD: Amazon shows "Cash on Delivery … **Unavailable** for this payment" (that account still has the 9 Dec demo COD order of the same cable awaiting cancellation); the app logged "Cash on Delivery selected" and failed 18 s later with "'Place your order' button was not found". | Read the "Unavailable" mark next to COD and stop at once: "Amazon offers no COD on this account for this item right now (an earlier COD order of it is still open)". |
| B6 | Medium | Croma profile 2 checkout shows **no delivery/billing address** (its saved address is not the default) ("Add Address", "Looks like there's no billing address"); the app logged "Selected a saved shipping address", clicked Proceed and waited 60 s → "did not open its payment page". | Detect the missing address and stop with that reason; Account Setup checks each profile's address. |
| B7 | Medium | Flipkart several-units-per-order fails for items without "Add to cart" (Buy-Now-only listing). | After "Buy Now", set the quantity on Flipkart's order-summary page (it has a quantity selector); or pre-check and say so before starting. |
| B8 | Medium | Raw browser errors shown to the user: "Timed out receiving message from renderer", "net::ERR_NAME_NOT_RESOLVED" (network was fine a minute later). | Translate to plain messages and retry the order once on such passing errors. |
| B9 | Medium (UX / sync) | The dashboard does not match the stores or the backend: compare panel offers "Order" only on Amazon / Flipkart and says JioMart "COD not offered", Croma "Compare only" (stale since 6 Dec); bulk text says "With UPI the batch pauses … press Resume" (it continues by itself now); "Real orders" badge with Rehearsal ticked; Units per order defaults to 10; only profile 1 ticked by default and profiles 1–5 listed on every store; **no warning** for JioMart 4/order (cap 3, COD only at 1), Flipkart 3/order on a Buy-Now-only item, COD on Reliance low-value items; Amazon advice "set Units per order to 10" contradicts Amazon refusing COD for 2+ cheap units; backend does not refuse Croma >1 per order up front (only fails at the cart). | One shared store-rules module + `/api/rules` used by both the order window and the backend, so every message appears while typing and the backend refuses the same things; then the smart planner on top. |
| B10 | Low (UX) | Order window: narrow single column in a very wide window, dummy test cards prominent, filler "Checkout review" box, long paragraphs, cramped two-line buttons (`shots/ui_*`). | Clean layout: product + payment + plan + approval; test-card / card-check tools moved under "Advanced". |
| B11 | Low | A single order sent with "rehearsal" still pauses for approval instead of stopping by itself (only bulk honours it). | Honour rehearsal on single orders too. |

## 3. Account / data issues (not code; need a person)

| # | Issue | What is needed |
|---|---|---|
| A1 | Croma profile 1 is **signed out** (since a browser hang ~12:30; Account Setup check: not signed in) | Sign in again (OTP on its mobile) via Account Setup → Croma → Sign in |
| A2 | Croma profile 2: checkout shows **no address**, although My Addresses has one ([client locality]) — it is **not the default** ("Set as default" shown) | Set it as default once on Croma (account change, by a person) |
| A3 | Amazon profile 2 refuses COD for this cable until the 9 Dec demo order's cancellation finishes | Wait / check the order; test COD on profile 2 with another item |
| A4 | Reliance has 1 profile only | Account 2 (OTP) |

## 4. Store rules confirmed today (not bugs)
Croma: no COD. Reliance: no COD for this item; payment methods appear only after "Pay Now". Flipkart: no net banking
on a ₹159 order. Amazon: no COD for 2 units of a cheap cable. Prices move: the Reliance earphones were ₹199 on 9 Dec and
₹339 today, so plans must use the live price.

## 5. Proposed fix order (after your approval; each fix isolated, with its own tests, re-run live after)
1. B1 quantity + total safety (stops wrong orders). 2. B2 bulk card checks. 3. B3 JioMart cart readiness.
4. B4 + B5 Amazon offers page and COD-unavailable. 5. B6 Croma address (+ Account Setup address check).
6. B8 friendly errors + one retry. 7. B7 Flipkart Buy-Now quantity. 8. B9 shared store rules + instant messages,
then the smart planner. 9. B10 order-window layout. 10. B11 single-order rehearsal.
Then the whole matrix above is re-run and compared row by row.

## 6. After the fixes (same day, 18:30–21:40, re-run on the live app; `results_after.jsonl`, `shots_after/`)

| Fix | Re-run result |
|---|---|
| B1 quantity / total | Reliance 2 units × 2 orders: **both ₹678** (was ₹339 on order 2); checkout quantity + total checked before approval |
| B2 card checks in bulk | Amazon, Flipkart, JioMart: **profile 1 → 2 both reach the card form** (was: stopped after order 1) |
| B3 JioMart cart | COD and UPI on profiles 1 + 2 pass **without clearing the cart by hand** |
| B4 Amazon Prime step | Profile 2 UPI, net banking, card: **all reach the final step** (declines Prime with "No Thanks", then "Next step"; never "Join") |
| B5 Amazon COD unavailable | Stops in 0 s with the real reason (was 18 s and a wrong message) |
| B6 Croma address | Clear stop message; profile 2's saved address is not the default (a person must set it) |
| B7 Flipkart several units | 2 units on profile 2 reached "Show QR code": Flipkart shows 2 × ₹599 MRP, total ₹520 (its cart price tonight) |
| B8 browser errors | Plain messages; bulk retries them once (unit-tested; no hang happened in the re-run) |
| B9/B10 rules + order window | Instant errors / warnings / smart plan; Start disabled on impossible plans; backend refuses the same; compare panel orders on every store (browser-tested) |
| B11 single rehearsal | Stops by itself at the final step (unit-tested) |

New store findings tonight (accounts, not code):
* **Amazon profiles 1 and 2: "Cash on Delivery … Unavailable for this payment"** (both accounts, this cable).
* **Flipkart profile 1: COD now needs "Pay ₹25 as advance"** (profiles 2 and 3 still plain COD).
* Likely cause: the many real COD orders placed and cancelled on these accounts in the last days. Advice for the client:
  avoid repeated COD order-and-cancel on production accounts; use rehearsals for testing.
* Flipkart's cable price differs between Buy Now (₹159) and cart (₹255 each) tonight; the price check flags such jumps.

Still blocked by accounts: Croma profile 1 signed out (OTP), Croma profile 2 address not default, Reliance 1 profile.
Tests: 331 backend + 25 browser, all passing (live folder).
