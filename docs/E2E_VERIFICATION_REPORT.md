# End-to-end verification report, 7 Dec 2026 (09:30–14:00 IST)

Scope: the running application on 127.0.0.1:5077, real stores, real accounts.
**Nothing was ordered by these tests:** checkouts stopped at the approval screen.

## Verdict
**Can be relied on for:**
- search and price comparison on all 10 stores;
- bank offers on Amazon, Flipkart, Croma, Reliance and JioMart;
- COD ordering with approval on Flipkart and Amazon;
- order tracking and price alerts.

**Known limits:** see §6.

## 1. Search: 20 queries × 10 stores (200 live store checks) + 4-query re-run
| Check | Result |
|---|---|
| Real products (phones, earbuds, laptop, TV) | every store answered with a status; exact matches correct |
| Hostile input (script tag, SQL, path traversal, 300-char, Hindi, null byte) | handled safely; no crash; honest "no match" / "blocked" |
| Input validation (empty, spaces, non-object, bad pages, min > max, unknown store) | 400 / 404 as designed |
| Same-store concurrent search | second request refused (409), no mixed results |
| **Prices vs live product pages** | **14 / 14 match** (Amazon 3, Flipkart 3, Croma, JioMart, Reliance, Samsung, Apple, OPPO, vivo, Mi) |
| Timing | 6–16 s for all 10 stores |

## 2. Offers and GST (live, one product per store)
| Store | Offers read | Matches page | GST |
|---|---|---|---|
| Amazon | 8–10 (instant, cashback, EMI) | ✅ | ✅ from product page |
| Flipkart | 3 (page showed exactly 3 today; offers rotate) | ✅ | ✅ via checkout check |
| Croma | 6 (₹4,000 Axis / SBI / ICICI + EMI + NeuCoins) | ✅ after fix | ❌ not read |
| Reliance | 3 (₹4,000 ICICI / SBI / Axis) | ✅ | ❌ not read |
| JioMart | 4 (No Cost EMI ICICI / Axis / SBI + SBI cashback) | ✅ after fix | ❌ not read |
| Apple | 0 (page shows Amex / Axis / ICICI cashback) | ❌ not read | ❌ |
| Samsung, OPPO, vivo, Mi | 0 (product pages showed no bank offers) | n/a | ❌ |

Offer maths checked: price after offer = listed − saving, caps and minimum spend applied; 0 errors.

## 3. Security: 37 hostile requests against the running app: 37 / 37 refused correctly
- auth (no / wrong token, forged cookie, token in URL);
- foreign Origin; CORS preflight; DNS rebinding (421);
- wrong / missing approval code (409); retired click route (410);
- bad checkout / bulk / cancel / watch requests (400 / 404); 3 MB body (413); 405 / 404 routes;
- 4 path-traversal variants;
- security headers; HttpOnly + SameSite=Strict cookie; no card numbers or passwords exposed;
- rate limit: checkout start → 429 after a burst.

## 4. Live purchase flow (real accounts; stopped at the final step)
| Store | Path | Result |
|---|---|---|
| Flipkart (profile 3, Galaxy F07, COD) | product → Buy Now → address → summary → COD | **paused at "Place Order" ₹12,197 in 15 s**, approval code issued; Stop → nothing ordered |
| Amazon (profile 1, Galaxy F07, COD) | product → Buy Now → checkout | **paused at "Place your order" ₹12,358 in 27 s**; Stop → nothing ordered |
| Order log | both runs | recorded "Stopped" with a clean message |

## 5. Tracking, alerts, database, logs
- **Tracking:** live refresh read Flipkart My Orders. The real order of 11:28 (Aroma NB121 earbuds, ₹329, COD, account 1) shows "Placed — delivery expected Fri Dec 11"; its amount was recorded from the store's final screen.
- **Price alerts:** F07 watch has 11 readings since morning (30-min scheduler); ₹11,999 unchanged; 0 false alerts.
- **Database:** integrity OK, no foreign-key violations, no duplicate order IDs, bulk job state clean.
- **Logs (09:30–14:00):** 9 errors, all explained (junk-query blocks, 2 test-harness runs, 1 more pipeline failure); 71 warnings (store rate limits retried, genuine empty searches).
- **Archive analysis (5–7 Dec):**
  - ~2,100 Selenium noise lines (now silenced);
  - operator Stops logged as errors (fixed);
  - Reliance blocks ended once the browser fallback was added (6 Dec 19:00).

## 6. Bugs found and fixed during this test
1. Amazon reported "not sold" when it served a challenge page (7 queries in a row). Now: fresh session + retries; otherwise **"Blocked by site"**.
2. ₹0 products and `javascript:` links from Amazon: dropped / rebuilt from the ASIN.
3. Croma offers: 1 of 6 read (wording "Instant discount Rs.4000 on …"). Fixed.
4. JioMart offers: 0 read (plain list + No Cost EMI layout). Fixed (4).
5. Operator Stop logged as an ERROR with a traceback and raw Selenium text in the order details. Fixed.
6. A dashboard tab opened before the security update got 401 every minute (635 times overnight). The dashboard now reloads itself once on 401.
7. Selenium Manager sent usage stats to a third-party site. Disabled (`SE_AVOID_STATS`).
8. A checkout started without a product link opened the store homepage and failed with a misleading message. Now it stops at once with a clear reason.
9. The Flipkart "checkout already open?" check read hidden page data (false positive). Now visible text only.
10. `lxml` missing from requirements (GitHub CI failure).
11. `/api/offers/breakdown` documented `price=`, but the code read `listed=`. Both are accepted now.

Regression tests added: `test_hardening.py` (11 tests). Suite: **205 run, 0 failed** (10 skipped by design); dashboard E2E **9 / 9**.

## 7. Still open
- GST for Croma / JioMart / Reliance;
- offers for Apple and the other brand stores;
- JioMart's "10% up to ₹10K multi-bank" offer (shown only to signed-out visitors);
- live checkout on Croma / JioMart / Reliance / Samsung;
- 100 imported legacy orders have no event history.

Evidence files:
- `logs/stress_search*.json`, `price_accuracy.json`, `page_price_check.json`;
- `offers_coverage.json`, `attack_api.json`, `checkout_to_pause_*.json`.

---

# Afternoon session: compare-everywhere, full offers, GST, checkout on 4 stores, search fix (7 Dec 2026, 14:00–15:30)

**Method:** each store was observed by hand first (screens, page structure, what a person clicks), then scripted against what was actually there.

## New: one product → every store (`compare_everywhere.py`, `product_identity.py`, dashboard "Compare on all stores")
- **Identity per listing:** brand, model, storage, RAM, colour, refurbished, manufacturer code. Real titles from all 10 stores parse to one model (e.g. S25 on 6 stores, 33 listings).
- **Results:** one card per product (59 S25 listings → 6 product cards: S25, S25 refurbished, FE, Edge, Ultra, Ultra refurbished).
- **One click** opens: every store × storage × colour; lowest price; all bank offers; GST status.

**Live coverage (exact model; "related" never used for prices):**

| Product | Stores selling it |
|---|---|
| S25 | 6 / 10 |
| iPhone 17 | 6 / 10 |
| Galaxy A56 | 5 / 10 |
| OPPO Reno 16 | 4 / 10 |
| Redmi Note 14 | 3 / 10 (Amazon sells only Pro / Pro+; Croma only Note 17) |
| Nord CE5 | Flipkart |

Flipkart has no base iPhone 16 (checked by hand on its own search, pages 1–2).

## Offers: all of them, not the top 3
- **Flipkart:** 3 → 15 offers. Bank cashbacks, HDFC "No Cost EMI + ₹2,000 off" (a real price cut), 11 No Cost EMI plans shown without fake savings.
- **Amazon:** full "See all offers" sheet (payment offers, EMI plans tab with processing fee, cashback, partner / GST). It now works even when the Amazon window is closed (profile started in the background).
- **Croma** 6, **Reliance** 3, **JioMart** 4 (incl. No Cost EMI per bank).

## GST (seen at checkout)
| Store | GST invoice |
|---|---|
| Amazon | ✅ product page (Amazon Business) |
| Flipkart | ✅ checkout check |
| JioMart | ✅ "Add GSTIN: claim GST credit up to 18%" in the cart |
| Reliance | ✅ "Get GST Invoice" on order review |
| Croma | "GST Information (Optional) · GST Number" on the shipping step (seen 7 Dec evening; not filled yet) |

## Checkout (real accounts; stopped before paying; nothing ordered)
| Store | Result |
|---|---|
| Flipkart | ✅ "Place Order" ₹12,197 |
| Amazon | ✅ "Place your order" ₹12,358 |
| Reliance | ✅ "Pay Now" ₹74,999 (approval pause, only the S25 in the order) |
| JioMart | ✅ JioOnePay, "Pay via QR Code" selected, ₹67,499 after the 10% UPI offer (stopped before Generate QR) |
| Croma | ✅ UPI "Generate QR Code" ₹95,079 (iPhone 17 256 GB + ₹89 express, [client locality] address; approval pause, then stopped; cart emptied) |

## Serious bugs found and fixed
1. **Search "ai pulse 2" listed whole catalogues** (Samsung 153, OPPO 79, Apple 54, Mi 17) as exact matches. An old "ai / pulse" special case existed in 3 places (backend filter, dashboard filter, Samsung scraper), and the Samsung fallback matched any single word inside another (the "2" in "256 GB"). All removed: now only the AI+ Pulse 2 matches.
2. **Approval guard skipped Reliance's "Pay Now"**: any URL with `/cart` was exempt and Reliance's order review is `/cart/order-review`. Now only real cart pages are exempt.
3. **Leftover cart items would have been bought** (Reliance: 2 boAt earbuds, +₹3,797; JioMart: boAt Airdopes Joy, +₹799). The cleaner logged "cart is clean" without checking. Now:
   - real clicks, plus Reliance's confirm pop-up and JioMart's quantity stepper;
   - the cart is verified empty, otherwise the run stops ("nothing was ordered").
4. **Reliance UPI reported "payment active" without doing anything.** It now opens JioOnePay, selects QR and confirms it.
5. **JioMart UPI** not recognised on JioOnePay ("Pay via QR Code"); gateway timeouts now refresh once and report clearly.
6. **Amazon challenge pages (Akamai bm-verify):**
   - searches fall back to the signed-in Amazon browser instead of failing;
   - stale profile windows are restarted;
   - the last tab is never closed;
   - raw challenge HTML no longer goes into the log.
7. **Missing product link opened the store homepage**; Flipkart "checkout open" was a false positive from hidden page data.

**Tests:** 217 run, 0 failed (11 skipped by design); dashboard E2E 10 / 10 (incl. one-card-per-product and compare-everywhere).

## Evening (7 Dec 2026): Delhi addresses, quantity limits, Croma payment
**Delivery address: [client locality] everywhere**

| Account | Status |
|---|---|
| Croma 1 | ✅ default address + header location "New Delhi 110058" |
| Amazon 1 | ✅ default address; checkout shows "Delivering to … [client locality]" |
| JioMart 1 | ✅ current address |
| Flipkart 2 / 3 / 4 | already saved (ID 4 ends in pincode 110045, to confirm) |
| Reliance 1 | open: its address form needs an email and the profile has none |

**How many phones per order (iPhone 17 256 GB)**

| Store | Max per order | How seen |
|---|---|---|
| Reliance | 1 | "Maximum quantity allowed for the product has been exceeded" |
| JioMart | 1 | "+" stays at 1 |
| Croma | 1 | no "+" on the cart row |
| Amazon | ≥ 9 | cart stepper accepted 1 → 9 |
| Flipkart | not measured | to measure during the bulk run (on hold) |

More phones = more accounts (one per order on Reliance / JioMart / Croma) or business channels (Croma B2B, Reliance Corporate Enquiries, Amazon Business).

**Croma payment, observed then built**
- `/payment` opens with an "Additional Offers" pop-up; its X is `button.paymentOffer-closeButton-hotfix`.
- The methods load in a Juspay iframe (0 × 0 until the pop-up closes, then 735 × 600 in ~3 s): Credit / Debit Cards, EMI on Cards, UPI, Netbanking. No COD.
- UPI shows "Generate QR Code"; the page shows "Payable amount: ₹95,079.00".
- Live run (account 1, UPI): reached the approval pause at "Generate QR Code", total ₹95,079, in 48 s; stopped; cart emptied.

**On hold by the owner:** the Amazon F07 order (₹12,419 at the final step, [client locality], COD) and the 3-order Flipkart bulk test (3 × ₹329 earbuds, IDs 2–4).

**Tests:** 220 run, 0 failed (11 skipped).

## 8 Dec 2026: bulk purchase, all 5 P0 stores, run to the approval step (then stopped; nothing ordered)
| Store | Bulk plan | Stopped at | Total | Time |
|---|---|---|---|---|
| Amazon | 2 × AI+ Pulse 2 in 1 order, account 1, COD | "Place your order" | ₹22,418 | 51 s |
| Flipkart | 2 orders × 1, accounts 1 + 2, COD | "Place Order" | ₹11,197 | 15 s |
| Reliance | 2 orders × 1, account 1, UPI | "Pay Now" | ₹99,900 | 36 s |
| JioMart | 2 orders × 1, account 1, UPI | "Generate QR code" | ₹74,999 | 75 s |
| Croma | 2 orders × 1, account 1, UPI | "Generate QR Code" | ₹95,079 | 66 s |

Store limits seen today: JioMart "Max limit reached" for a 2nd iPhone 17 on account 1; Amazon created no 2nd identical COD order minutes after the first (use one order with a quantity).

