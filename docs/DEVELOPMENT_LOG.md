# Development log

Each entry: what was done, files, tests, result, next task. Resume from the last "Next".

## 6 Dec 2026, 23:30: Phase 1 (baseline) done
- Wrote `docs/INITIAL_BASELINE.md`, `CHANGELOG.md`, this log.
- Tests: 140 / 139 pass (Xiaomi). Git: 1 commit, 263 uncommitted changes, `creds.txt` not ignored; history clean of credentials.
- **Next:** Phase 2 security: token auth, CORS allowlist, Origin check, approval nonce, rate limit, `.gitignore`, `.env.example`, `test_security.py`, `docs/SECURITY_REVIEW.md`.

## 6 Dec 2026, 23:45: Phase 2 (security) done
- Files:
  - new: `security.py`, `tests_support.py`, `test_security.py`, `tools/_auth.py`, `.gitignore` (repo root), `.env.example`, `docs/SECURITY_REVIEW.md`;
  - changed: `app.py`, `automation/review_guard.py` (approval_id), `automation/unified_automation.py` (approve-final nonce, retired click route, card import), `automation/payment_systems/flipkart_payment.py` (no legacy CSV), `SamsungBulkBotModal.jsx` (sends approval_id), `vite.config.js`, `package.json`, `start_frontend.bat`, 8 test files (authed client), 5 tools.
- Tests: security 18/18; full 158 run / 157 pass (Xiaomi pre-existing). Live checks: 401 / 403 / 421 / 409 as designed; dashboard works through its cookie.
- TODO: G1–G5 → COMPLETED.
- **Next:** Phase 3, scraper data integrity: Apple (drop hard-coded catalogue), Vivo / Oppo / MI live investigation, store status model, price provenance; fix the Xiaomi test.

## 7 Dec 2026, 00:35: Phase 3 (scraper data integrity) done
- Investigated each brand store live (browser network capture): vivo shop embedded product list, OPPO price service (needs storeViewCode / countryCode / deviceType / needPre in the body), mi.com search API, apple.com productSelectionData.
- Files:
  - new: `scrapers/official_stores.py`, `test_official_stores.py`, `tests_data/official_stores/*.gz`, `docs/SCRAPER_INTEGRATION_REPORT.md`, `legacy/retired_hardcoded_catalogues/README.md`;
  - changed: `scraper_registry.py` (official-store adapters, provenance, status model), `app.py` (job result_status), `product_query.py` (glued numbers), `test_app.py`, `test_product_query.py`, frontend `scrapersConfig.js` (all 10 stores), `searchService.js` (status reason, glued numbers), `BigSearchBar.jsx` (chip reasons).
- Mistake caught and fixed: a regex edit of `scraper_registry.py` deleted the Croma / Flipkart / JioMart / Reliance branches. Restored from `backups/original/scraper_registry.py` before any run; redone line by line.
- Tests: 167 run / 166 pass / 1 skipped (live). Live acceptance on all 10 stores (4 queries) + 4 prices verified on product pages.
- TODO: A4–A9 → COMPLETED.
- **Next:** Phases 4–5: comparison engine (offer eligibility labels, effective-price explanation, failed-store display) + purchasing (revalidate COD; UPI / Net Banking to the bank boundary; `docs/PURCHASING_WORKFLOW.md`).

## 7 Dec 2026, 08:40: Phases 4–5 (comparison + purchasing) done
- Comparison:
  - `price_breakdown.parse_offer` adds `eligibility`; `best.explanation`;
  - `LivePriceComparison.jsx` shows eligibility / explanation, store link + read time, missing stores.
- Purchasing:
  - Flipkart / Amazon UPI + Net Banking to the payment boundary;
  - guard covers "Show QR code", "Pay with Net Banking / UPI";
  - validation (UPI format, bank);
  - UI bank picker + boundary note.
- Live boundary tests (all stopped at the pause, nothing paid):
  - Flipkart Net Banking "Pay ₹12,128";
  - Flipkart UPI "Show QR code" ₹12,128;
  - Amazon Net Banking "Pay with Net Banking" ₹854;
  - Amazon UPI → honest "UPI not offered".
- Tests: 167 / 166 pass / 1 skip. TODO: B4, C5, C6 → COMPLETED; C4 → PARTIALLY_COMPLETED.
- **Next:** Phases 6 + 9: SQLite (schema, migrations, import CSV / JSON) + bulk purchasing state machine (pause / resume / cancel, retries, idempotency, restart recovery).

## 7 Dec 2026, 09:00: Phases 6 + 9 (database + bulk) done
- Files:
  - new: `db.py`, `test_bulk_state.py`, `docs/DATABASE_DESIGN.md`, `docs/DATABASE_MIGRATION.md`, `docs/BULK_PURCHASING_DESIGN.md`, `docs/BULK_PURCHASING_TEST_RESULTS.md`;
  - rewritten: `automation/bulk_runner.py`, `automation/order_log.py` (storage);
  - changed: `automation/unified_automation.py` (bulk routes), `app.py` (startup recovery), `tests_support.py`, `test_orders.py`, `test_bulk.py`, `SamsungBulkBotModal.jsx` / `.css`, `.gitignore` (`*.sqlite3*`).
- Bugs met:
  - FK error (units inserted before their job): fixed;
  - a test's global Thread patch hit the approval watcher: the watcher now uses a Thread captured at import.
- Tests: 179 run / 178 pass / 1 skip. Live bulk test: pause + stop → PENDING, cancel → CANCELLED, nothing ordered.
- **Next:** Phases 7–8: price alerts on SQLite (history, thresholds, dedupe, notification history, tests); Orders dashboard (unit price / total, sort, pagination, date / status filters, detail view, PII masking).

## 7 Dec 2026, 08:55: Phases 7–8 (alerts + orders dashboard) done
- `price_watch.py` storage → SQLite (db migration v2); thresholds; dedupe; PATCH route; `WishlistPage` conditions editor.
- Orders: `review_guard` stores `final_total` → `record_order` writes unit_price / total_amount; `order_log.masked` / `order_events`; `OrdersPage` sort / paginate / date / detail / reveal.
- Tests: 188 run / 187 pass / 1 skip.
- Live:
  - Orders UI (101 rows, 3 pages, masked IDs, detail panel);
  - real price watch checked live (₹11,999 unchanged, 0 alerts).
- **Next:** Phases 10–11: frontend states review + automated frontend E2E tests (Selenium, headless) + full QA docs (TEST_PLAN, TEST_RESULTS, BUG_REPORT, REGRESSION_REPORT, FRONTEND_TEST_RESULTS).

## 7 Dec 2026, 09:10: Phases 10–11 (frontend tests + QA) done
- `test_frontend_e2e.py` 9 / 9.
- Full suite 197 / 187 pass / 10 skipped (E2E + live, run separately).
- Real DB unchanged (101 orders, 1 watch).
- Perf: search 6–16 s, 5-store compare 19.7 s, orders API 11 ms.
- Bug fixed: legacy import into a custom DB.
- **Next:** Phase 12, evidence: `evidence/screenshots/01–12` + 3 recordings (ffmpeg) from the real app with demo-safe data (PII masked), `evidence/README.md`.

## 7 Dec 2026, 10:00: Phases 12–16 done
- **Evidence** captured and reviewed (live + labelled sandbox).
- **Docs** set complete.
- **Docker** validated via compose on :5177 (healthy; 302 → /login; 401; 421; live Flipkart search ₹11,999 in container; read-only root FS).
- **Found and fixed:**
  - login mode served the page without login;
  - root .gitignore `scrapers/` matched nested folders (caught by running tests on the sanitized copy).
- **Owner instruction:** local files stay raw / real for the demo; GitHub gets a sanitized copy via `tools/publish_github.py` (private repo `coder-irwin/sale-fox`).

## 7 Dec 2026, 14:05: end-to-end verification (owner asked for a brutal test)
- Live: 240 store searches, 14 / 14 prices match product pages, offers on 5 stores, 37 / 37 security attacks refused, Flipkart + Amazon checkouts to the approval pause (stopped), tracking + alerts live.
- 11 bugs fixed (docs/E2E_VERIFICATION_REPORT.md §6).
- Suite 205 / 0 failed; E2E 9 / 9.

## 7 Dec 2026 (evening) – 8 Dec 2026: five stores to the final step
- Croma payment via the Juspay frame; Delhi delivery addresses on every profile; bulk on all 5 stores; parallel offers
  with a 15-min cache; relevance ranking; checkout live view; store warnings panel.
- Module 2 GST: JioMart (GST register check), Croma (shipping GST Number), Reliance (fail-closed; Reliance's check broken).
- Module 3 tracking: JioMart, Croma, Reliance readers; real order-number shapes.
- Module 4 payments: card check on 4 stores, net banking on all 5, `confirm_final`, payment watcher for UPI / bank / card,
  visible window only when a person must act. Two incidents found and fixed (Croma bank tile probe, Amazon missed click).
- Suite 228 → 254.

## 9 Dec 2026: recording with real orders, fixes, docs
- 43-min recording of every flow on the real stores; 10 real COD orders + 1 real UPI order placed and cancelled.
- Fixes found live: JioMart COD cart + confirm pop-up, approval total ("MRP Total"), order IDs (visible text / URL, JioMart
  JM…), Reliance Pay Now after the pause, Amazon UPI false "paid", UI polling for new runs / bulk order 2, late buttons
  (Amazon, Reliance), Flipkart cancel timing + retry; dashboard cancel for JioMart and Croma; JioMart tracking.
- Docs rewritten from the code (HLD, LLD, design, API generated, store integrations, database generated, dev guide,
  status, test reports); sanitized publish to GitHub; CI success.
- Suite 259 / 0 failed (12 skipped); dashboard E2E 11 / 11.
