# Bulk purchasing design (updated 9 Dec 2026)

Code: `automation/bulk_runner.py`, `automation/bulk_quantity.py`, routes `/api/automation/<store>/bulk/*`, UI bulk
section of `SamsungBulkBotModal.jsx`.

## Model
- Request: total units, units per order (1–10), profiles to rotate, payment method, GST, optional rehearsal.
- `plan_orders(total, per_order, accounts)` → orders of `per_order` units (last one smaller), profiles rotating.
  Example: 2 units, 1 per order, profiles 2,3 → order 1 on profile 2, order 2 on profile 3.
- Real bulks need two confirmations (tick + typed total units). Rehearsals need neither and order nothing.
- Persisted in SQLite: `bulk_jobs` (request, status, message) and `bulk_items` (one per order, with an idempotency key).

## Unit state machine
`PENDING → PREPARING → AWAITING_APPROVAL → APPROVED → SUBMITTED → CONFIRMED`, plus:
- `FAILED` (error before submission; recoverable errors retried after 10 s and 30 s),
- `CANCELLED` (stopped before submission),
- `REQUIRES_REVIEW` (the final click may have happened; never retried automatically; resolved via `/bulk/review`),
- `REHEARSED` (rehearsal: stopped at the final step, evidence screenshot saved).

## Running
- Each unit runs the single-order pipeline on its profile; every final step shows the approval bar in the UI (the UI
  keeps polling while a batch is running, so order 2+ approvals appear).
- UPI units: the payment watcher decides; paid → CONFIRMED and the next unit starts; not paid → FAILED and the batch
  pauses. Net banking units pause the batch until Resume.
- Pause / Resume / Cancel at any time; after a restart, unfinished units are reconciled (PENDING if nothing was
  submitted, REQUIRES_REVIEW otherwise).

## Store limits (shown as warnings in the order window)
- Amazon: up to 10 units per order; repeating the same COD order on the same account within minutes is silently not
  created by Amazon → use units per order or another profile.
- Flipkart: 5 profiles; payment methods can be switched off per order (high value / some items).
- JioMart: per-customer limits ("Max limit reached").
- Croma: no COD; 1 iPhone per order. Reliance: 1 profile, no COD on low-value items.

## Verified (9 Dec 2026, live)
Real COD bulks: Flipkart profiles 2→3 (2 orders), Amazon 1→2, JioMart 1→2 — placed, then cancelled. Rehearsals on all
5 stores with both profiles / orders. Details: [BULK_PURCHASING_TEST_RESULTS.md](BULK_PURCHASING_TEST_RESULTS.md).
