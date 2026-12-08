# Test plan (updated 9 Dec 2026)

## Levels
| Level | What | How | When |
|---|---|---|---|
| Unit / API | parsers, identity, ranking, offers, GST validation, review guard, payment watcher, bulk state machine, order log, tracking readers, cancel retry, security | `unittest` (259 tests, no store contacted) | every change |
| Dashboard E2E | real built UI + real Flask, mocked stores | `SALEFOX_E2E=1 … test_frontend_e2e` (11) | UI changes |
| CI | backend tests, frontend lint + build, Docker build, secrets guard | GitHub Actions on every publish | every publish |
| Live, no ordering | each store to its final step: single (`tools/checkout_to_pause.py`), bulk rehearsal (`tools/bulk_rehearsal.py`), card check, net-banking pause | real store pages; stopped before any final click | after store-facing changes; before demos |
| Live, health | store health (search + product page per store) | scheduler every 6 h, or "Check now" | continuous |
| Live, real orders | COD orders (cancelled after), real payments | only with the owner's approval of item + total; supervised | milestones |

## Acceptance for a store
1. Search returns the right model; compare and offers read.
2. Rehearsal reaches the final step on every profile with the right product, quantity, address, GST and total.
3. Each payment method reaches its final step (UPI QR, bank page, card form).
4. A supervised real order is placed, tracked and cancelled from the dashboard.

## Evidence
Screenshots of every rehearsal's final step (`analysis/evidence/<date>/`, local only), the order log + events, and
recordings (`analysis/recordings/`, local only).
