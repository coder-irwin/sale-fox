# Sale-Fox: done & verified (6 Dec 2026, 21:13)

Every ✅ below was run live today on the real stores. Each one stopped at the final "Place Order" step, so nothing was ordered unless it says so. Logs: `logs/pipeline_run_20261206_211305.json`, `logs/audit_flipkart_*.json`, `CHANGES.md` steps 20–34.

## Autonomous end-to-end run (no human input)
`tools/full_pipeline_run.py "boat airdopes"` runs search → compare → checkout → dashboard.

| Store | Search (live) | Cheapest | Checkout result |
|---|---|---|---|
| Flipkart | ✅ 53 results | ₹799 | ✅ Place Order reached, **₹936** COD |
| Amazon | ✅ 35 results | ₹798 | ✅ Place your order reached, **₹813** COD |
| JioMart | ✅ 14 results | ₹799 | 🟠 **COD not available** (store offers online payment only) |
| Reliance Digital | ✅ 23 results (10 in stock) | ₹999 | 🟠 **COD not available** (store offers online payment only) |
| Croma | ✅ 37 results | ₹574 (lowest) | ⚪ search & compare only (Croma refuses automated logins) |

## Real orders (placed with approval, tracked, cancelled from the dashboard)
| Order | Placed | Cancelled | Verified on |
|---|---|---|---|
| Flipkart OD100000000000000004 | ✅ | ✅ | Flipkart My Orders: "Cancelled" |
| Flipkart OD100000000000000006 | ✅ ₹1,653 COD | ✅ from the dashboard | Flipkart: "Cancelled Today, Dec 06" |
| Amazon 404-0000000-0000002 | ✅ ₹913 COD | ✅ requested from the dashboard, then confirmed by Amazon | Amazon Your Orders: "Cancelled" (tracking updated the row itself) |

## Accounts
| Account | Login | OTP | Delivery address | GST |
|---|---|---|---|---|
| Flipkart ID 1, 80******45 | ✅ saved | SMS | the account's saved address (not audited) | – |
| Flipkart ID 2, jk***@rediffmail.com (Client Co) | ✅ | ✅ **auto from inbox** | [client locality] | ✅ 07QQQQQ0002Q1ZZ on phone orders |
| Flipkart ID 3, gv***@rediffmail.com (Client Co) | ✅ | ✅ **auto from inbox** (live 21:04) | [client locality] | ✅ 07QQQQQ0002Q1ZZ |
| Flipkart ID 4, rg***@rediffmail.com (Client Co) | ✅ | ✅ **auto from inbox** (live 21:05) | [client locality], Delhi (address ends "110045") | ✅ 07QQQQQ0002Q1ZZ |
| Flipkart ID 5, kh***@rediffmail.com (Client Co) | ✅ | ✅ **auto from inbox** (live 21:06) | [client locality] | ✅ 07QQQQQ0002Q1ZZ |
| Amazon / JioMart / Reliance, 80******45 | ✅ saved | SMS | Greater Noida area (Amazon 201318, JioMart/Reliance 201306) | – |

The GST test on IDs 2–5 used a Samsung Galaxy F07: GST shown on the order, COD, Place Order ₹12,197. Earbuds are not GST-invoice eligible on Flipkart.

## Safety (verified)
- **Approval pause** before every final click (Place Order / Place your order / Pay). Automatic placement happens only under the user's own price cap.
- **Price check:** a checkout total more than 15% + ₹150 above the searched price blocks automatic placement. Seen live: ₹899 listed, ₹1,198 at checkout. ₹11,999 → ₹12,197 passes.
- The user's own carts are never cleared on Amazon or Flipkart.
- Honest statuses: "COD not available", "Cancellation requested", "Not placed". Nothing is called "ordered" unless the store shows it.
- The mailbox reader refuses an inbox logged into a different ID.

## Not possible / not done
- JioMart and Reliance COD: those stores don't offer it for these items (online payment only).
- Croma checkout: Croma blocks automated logins.
- Amazon GST invoice: needs an Amazon Business account.
- Flipkart ID 4's saved address reads "Delhi - 110045" at the end, while the street line says 110058. Check it on Flipkart if delivery to [client locality] matters.

Tests: 134 backend tests; 133 pass. The 1 failure needs Xiaomi data that doesn't exist, as before.
