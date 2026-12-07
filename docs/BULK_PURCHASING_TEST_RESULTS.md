# Bulk purchasing test results: 7 Dec 2026

## Automated (fake order runs: no store contacted, nothing ordered)
`test_bulk.py` (11) + `test_bulk_state.py` (12): **23 / 23 pass**.

| Test | What it proves |
|---|---|
| plan splits / rotates | 100/10 → 10 orders; 25/10 → 10, 10, 5; accounts rotate |
| all confirmed | every unit CONFIRMED with an Order ID; idempotency keys `<job>:<n>` |
| recoverable failure before submission | retried once (attempts = 2), then confirmed |
| non-recoverable failure | not retried; batch "failed"; remaining units stay PENDING |
| unknown outcome after approval | REQUIRES_REVIEW, **never retried**; batch "requires_review" |
| rerun of the same job | confirmed unit skipped (no second order) |
| reconciliation | a unit already confirmed in the order log is marked CONFIRMED without running |
| pause → resume | waits in "paused" with no order started; completes after resume |
| cancel | all remaining units CANCELLED |
| restart recovery + review | AWAITING_APPROVAL → PENDING, APPROVED → REQUIRES_REVIEW, job paused; review "not_placed" → PENDING; review refused for non-review units |
| API | pause / resume without a job → 409; jobs list; review validation; all bulk routes need auth (401) |

## Live (real Flipkart checkout, **no approval given, nothing ordered**): 7 Dec 08:55
`logs/bulk_live_test.txt`:
1. `bulk/start` 2 units × 1 (Samsung Galaxy F07, Flipkart ID 3, COD) → 202.
2. Unit 1 reached the approval pause: **"Place Order ₹12,197"**.
3. `bulk/pause` then `/stop` on the waiting order: job **paused**, unit 1 back to **PENDING** ("not submitted, will run on resume").
4. `bulk/stop` (cancel): job **stopped**, units **CANCELLED, CANCELLED**, orders_done 0.

## Not yet run live
- A bulk run where each order is approved (real orders) needs the owner's explicit approval per order. Pending authorization; the workflow is ready.
