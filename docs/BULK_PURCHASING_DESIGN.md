# Bulk purchasing design (Phase 6)

PRD 3.3: "enter 100 pieces … it will purchase one by one or in sets until the quantity is completed."

## Model
- **Job** (`bulk_jobs`):
  - product, store, payment method, accounts, `total_units`, `units_per_order` (= set size, max 10 per order), pause between orders;
  - the validated request is stored (`request_json`) so a job can resume after a restart.
- **Plan:** `plan_orders(total, per_order, accounts)`. Example: 100 units / 10 per order / profiles [1, 2, 3] → 10 orders, accounts rotating 1, 2, 3, 1…; 25 / 10 → 10 + 10 + 5.
- **Unit** (`bulk_items`): one order of the plan, with an idempotency key `<job>:<idx>` and its own state.

## Unit state machine
```mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> PREPARING: run starts
    PREPARING --> AWAITING_APPROVAL: final button reached (approval pause)
    AWAITING_APPROVAL --> APPROVED: person approves (approval_id)
    APPROVED --> SUBMITTED: UPI / Net Banking handed to the person
    APPROVED --> CONFIRMED: store confirms, Order ID read
    SUBMITTED --> CONFIRMED: person reviews / tracking
    PREPARING --> FAILED: error before the final click
    FAILED --> PENDING: recoverable (window lost, timeout) & attempts ≤ 2, backoff 10 s / 30 s
    AWAITING_APPROVAL --> PENDING: job paused and the waiting order stopped (nothing submitted)
    PREPARING --> CANCELLED: job cancelled
    PENDING --> CANCELLED: job cancelled
    APPROVED --> REQUIRES_REVIEW: clicked, but confirmation not seen
    REQUIRES_REVIEW --> CONFIRMED: person: "Placed"
    REQUIRES_REVIEW --> PENDING: person: "Not placed"
```

## Guarantees
| Requirement | How |
|---|---|
| Human approval per order | every unit runs the normal checkout; its final click pauses until approved with that pause's `approval_id`. (The optional per-order price cap is the only unattended path; it is off by default and blocked by price warnings.) |
| No automatic retry when the outcome is unknown | anything after an approved / clicked final step → REQUIRES_REVIEW; the batch stops until a person marks it |
| Duplicate-order prevention | a unit in CONFIRMED / SUBMITTED / REQUIRES_REVIEW / CANCELLED is never run again; before each unit the order log is checked for a confirmed order with the same batch tag (reconciliation); `idempotency_key` UNIQUE |
| Pause / resume / cancel | `/bulk/pause` (before the next order), `/bulk/resume` (in-memory or by `job_id` after a restart), `/bulk/stop` = cancel (stops the running order, remaining units CANCELLED) |
| Restart recovery | on startup `recover_interrupted()`: running / paused jobs → paused; PREPARING / AWAITING_APPROVAL → PENDING (nothing submitted); APPROVED / SUBMITTED → REQUIRES_REVIEW |
| Progress & counters | `/bulk/status`: orders_done / units_done, current unit, per-unit list (state, attempts, Order ID, detail); dashboard table with Placed / Not placed buttons for review |
| Fail-closed | the first non-confirmed unit stops the batch ("No further orders were placed") |
| Store limits / concurrency | one checkout per store at a time (one engine per store; bulk and single runs refuse while another runs); different stores can run in parallel. Accounts are rotated only as the user chose. Store quantity caps are respected (max 10 per order); captchas or purchase limits are never bypassed. |

## API
| Route (all under `/api/automation/<store>/`, token or session required) | Purpose |
|---|---|
| POST `bulk/start` | validate every planned order (two confirmations: checkbox + typed total) → job |
| GET `bulk/status` | live job view with units |
| POST `bulk/pause`, `bulk/resume` {job_id?}, `bulk/stop` | controls |
| GET `bulk/jobs` | recent jobs for the store |
| POST `bulk/review` {job_id, index, resolution: confirmed\|not_placed, order_id?} | resolve a REQUIRES_REVIEW / SUBMITTED unit (audited) |
