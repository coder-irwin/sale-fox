# Regression report: full suite after each phase (7 Dec 2026)

| After phase | Tests run | Pass | Fail | Skip | Notes |
|---|---|---|---|---|---|
| Baseline (Phase 1) | 140 | 139 | 1 | 0 | Xiaomi catalogue test (pre-existing) |
| 2 Security | 158 | 157 | 1 | 0 | +18 security tests; same pre-existing failure |
| 3 Data integrity | 167 | 166 | 0 | 1 | Xiaomi test replaced; first fully green; 1 live skip |
| 4–5 Comparison / purchasing | 167 | 166 | 0 | 1 | 2 expectations updated for intended changes (Net Banking in method list; UPI ID optional) |
| 6 + 9 DB / bulk | 179 | 178 | 0 | 1 | order-log tests isolated per DB; 1 expectation updated (clicked-unconfirmed → requires_review) |
| 7–8 Alerts / orders | 188 | 187 | 0 | 1 | +PII / events tests; security test patch target updated |
| 10–11 QA | 197 (+9 E2E) | 187 + 9 | 0 | 10 (9 E2E run separately) | E2E 9 / 9 |

**Every expectation change above was an intended behaviour change, recorded in CHANGELOG.md.**

Two tests were **rewritten** because the behaviour they tested was removed on purpose:
- `test_xiaomi_adapter_uses_existing_catalog_without_network`: expected an offline catalogue (none existed). Now `test_xiaomi_adapter_runs_live_store_parser` (recorded Mi response, provenance checked).
- `test_order_log_batch_column_and_old_header_kept`: checked CSV rotation on a header change. Orders now live in SQLite, so it checks that the legacy CSV is imported and kept.

No other test was deleted or relaxed. Live re-checks after each phase are listed in DEVELOPMENT_LOG.md.
