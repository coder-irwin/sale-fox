# Purchasing workflow (Phase 5): 7 Dec 2026

How an order goes from "Order with bot" to a recorded result, which payment methods work, and where the bot always stops.

## 1. Flow
```mermaid
sequenceDiagram
    participant U as Person (dashboard)
    participant API as Flask API (token / cookie)
    participant E as Store engine (Selenium, store profile)
    participant G as review_guard
    participant S as Store website
    U->>API: POST /api/automation/<store>/start {product, account, GST, payment, qty, expected_price}
    API->>API: validate_checkout_request (method per store, GSTIN checksum, UPI format, bank, card rules, price cap)
    API->>E: begin run (run_context)
    E->>S: Buy Now → login (saved session / OTP: SMS or rediffmail inbox) → address → GST → Order Summary
    E->>S: select payment method (COD / UPI / Net Banking / card form)
    E->>G: click final button ("Place Order", "Pay ₹X", "Pay with Net Banking", "Show QR code")
    G->>G: hold the click; read total; price-jump check vs expected_price
    G-->>API: final_pending {label, total, approval_id, price_warning}
    U->>API: POST /approve-final {approval_id}  (must match THIS pause)
    API->>G: approval → click goes through
    E->>S: COD: watch confirmation, read Order ID from My Orders
    E-->>API: record order (order_log) + status
    Note over U,S: UPI / Net Banking: person completes UPI PIN / bank login; the bot never sees it
```

## 2. The 10 checks the PRD-level spec asks for
| # | Check | Where |
|---|---|---|
| 1 | Prepare checkout | engine run (Buy Now / cart) |
| 2 | Product & variant | product URL from the comparison (like-for-like matching); Flipkart "not deliverable" / variant stops |
| 3 | Price & offers | live breakdown before ordering; **price-jump check** at the final step (> +15% + ₹150 over the searched price → warning, no auto-approve) |
| 4 | Quantity | validated 1–10 per order; cart quantity verified for multi-unit |
| 5 | Delivery address | saved address of the chosen account (shown in the live view; GST orders use the business address) |
| 6 | GST profile | GSTIN checksum + legal name; Flipkart applies / verifies it on the Order Summary (fail-closed) |
| 7 | Final payable amount | read from the store's final screen into `final_pending.total` |
| 8 | Pause for approval | `review_guard` holds the final click; dashboard shows button + total (+ price warning) |
| 9 | Submit only after explicit approval | `/approve-final` must echo the pause's one-time `approval_id`; stale or replayed approvals → 409. An approval covers **one** pause, never future orders. Optional per-order price cap (`auto_approve_max_total` + explicit confirmation) is the only unattended path, and it is disabled when there is a price warning. |
| 10 | Record the actual result | Order ID read from the store's My Orders; honest statuses ("Place Order clicked, confirmation not seen", "COD not available", "Awaiting UPI payment", "Awaiting bank login", "Card check passed", "Cancelled by store / seller") |

## 3. Payment methods (PRD: UPI, COD, Net Banking, Debit, Credit)
| Method | Flipkart | Amazon | JioMart / Reliance | Croma | Boundary (the bot never goes past it) |
|---|---|---|---|---|---|
| **COD** | ✅ real orders 6 Dec | ✅ real orders 6 Dec | ⛔ not offered for tested items (shown as "COD not available") | checkout off | none: approval → order placed |
| **UPI** | ✅ to boundary: "Scan QR and Pay" → pause at **Show QR code** (₹12,128, 23:57 6 Dec) | ⚠ Amazon showed **no UPI option** for the tested order → clear "UPI not offered" stop | not built | – | After approval the QR / collect request appears; the person approves with their UPI PIN in their own app |
| **Net Banking** | ✅ to boundary: HDFC Bank → pause at **Pay ₹12,128** (23:56) | ✅ to boundary: HDFC Bank → pause at **Pay with Net Banking ₹854** (08:34 7 Dec) | not built | – | After approval the store redirects to the bank; the person logs in at the bank |
| **Debit / Credit card** | ✅ card check: card form reached, nothing typed | ✅ card check: add-card form reached, nothing typed | not built | – | Real cards: label + last 4 only are stored; payment uses the card saved on the store account; the bank OTP stays with the person. Raw card numbers / CVV are never stored or typed on a real store. |

Every boundary test above was stopped at the pause; **nothing was paid or ordered**.

## 4. Security rules (see SECURITY_REVIEW.md)
- All checkout routes need the API token or the dashboard session; foreign origins are refused.
- No raw card numbers, CVVs, UPI PINs, bank passwords or OTPs are stored.
  - OTPs for rediffmail Flipkart IDs are read from the inbox only to log in and are never logged.
  - SMS OTPs are typed by the person.
- Captchas or store purchase limits are never bypassed; one account is not swapped for another to evade limits.

## 5. Revalidation (6–7 Dec)
- **COD:**
  - 6 real orders placed and cancelled (Flipkart ×4, Amazon ×2) with approval;
  - pipeline dry runs (22:32, 21:13) reach Place Order on Flipkart (₹936) and Amazon (₹813).
- **GST:** verified on F07 (IDs 2–5); boAt 141 Elite correctly refused.
- **Login / OTP:** Flipkart IDs 3–5 auto-OTP from rediffmail (6 Dec 21:04–21:06).
- **Tracking / cancel:** all 6 orders cancelled from the dashboard; seller cancellation detected by tracking.

## 6. Known limits
- Croma checkout on (8 Dec): signed-in profile, Juspay payment frame, approval at 'Generate QR Code'; Croma has no COD.
- JioMart / Reliance: no COD for tested items; UPI / Net Banking there are not built yet (C8).
- Flipkart "Minutes" items need a map pin: the run stops with that reason.
- UPI / Net Banking orders are recorded as "Awaiting UPI payment" / "Awaiting bank login" until tracking sees the order on My Orders.
