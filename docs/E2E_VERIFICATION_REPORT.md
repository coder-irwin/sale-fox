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
