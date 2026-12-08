# MASTER TODO: PRD gap analysis (6 Dec 2026, from PROJECT_AUDIT.md)

> **Historical document** (6–7 Dec 2026). It records the state at that time and is kept for history. Current state: [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md), design: [HLD](docs/HLD.md) / [LLD](docs/LLD.md), open items: [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) and [docs/DEVELOPMENT_ROADMAP.md](docs/DEVELOPMENT_ROADMAP.md).

**Status meanings** (since Phase 1 of the master execution plan):
- COMPLETED = verified by execution.
- IN_PROGRESS.
- PARTIALLY_COMPLETED = some acceptance criteria remain.
- BLOCKED = external dependency or authorization.
- FAILED = broken / test failing.
- NOT_STARTED.

The original audit labels map as: PENDING → NOT_STARTED, BUG → FAILED, IMPROVEMENT → NOT_STARTED.
Each status change is recorded in `docs/DEVELOPMENT_LOG.md`.

**Priority:**
- P0 = blocks a correct or safe demo or release.
- P1 = PRD requirement.
- P2 = production quality.
- P3 = nice to have.

**Complexity:** S < 2 h, M ≈ half a day, L ≥ 1 day.

## A. Scraper (PRD 3.1: ten platforms, all or individual, prices + bank offers)

| ID | Module | Task | Current Status | Priority | Dependencies | Acceptance Criteria | Cx |
|---|---|---|---|---|---|---|---|
| A1 | Scraper | Search Amazon / Flipkart / JioMart / Croma by name | COMPLETED | P0 | – | "vivo t4 lite" returns priced exact results (done 6 Dec) | – |
| A2 | Scraper | Reliance Digital search (blocked by HTTP 403) | COMPLETED | P0 | Reliance browser profile logged in | Results via the browser profile; 0 results only when Reliance doesn't list the item | – |
| A3 | Scraper | Samsung store: real prices only | COMPLETED | P0 | – | S25 price = samsung.com page (₹91,499) | – |
| A4 | Scraper | **Apple: remove hard-coded catalogue, live apple.com only; fix blank storage in titles** | COMPLETED | P0 | – | Every Apple result traceable to apple.com today; iPhone 16 price = apple.com | M | ✔ live apple.com only (official_stores.scrape_apple); iPhone 17 ₹99,900 verified on page (7 Dec)
| A5 | Scraper | **Vivo store: live vivo.com/in data** (currently 0 results, hard-coded catalogue) | COMPLETED | P0 | Find vivo.com product API / page data | "vivo t4 lite" and "vivo v50" return live prices, or the UI shows "Vivo store unreachable" | L | ✔ live shop.vivo.com; X500 Pro ₹1,49,999 verified; T4 Lite = NO_MATCH (not on vivo e-store) (7 Dec)
| A6 | Scraper | **Oppo store: live oppo.com/in data** (0 results for its own phones; unrelated items for iPhone) | COMPLETED | P0 | Find oppo.com API | "oppo reno 14" live, or "unreachable" | L | ✔ live oppo.com price service; Reno16 ₹65,999 verified (= Croma) (7 Dec)
| A7 | Scraper | **MI (Xiaomi) store: live mi.com/in data** (0 results; failing unit test) | COMPLETED | P0 | Find mi.com API | "redmi note 14" live, or "unreachable"; test passes | L | ✔ live mi.com search API; Redmi Note 14 ₹16,499 verified; test replaced and passing (7 Dec)
| A8 | Scraper | Per-store failure isolation + honest status text in UI (no "layout may have changed" when the store just lacks the item) | COMPLETED | P1 | – | One store failing never blocks others; message distinguishes "not listed" / "blocked" / "error" | S | ✔ status model SUCCESS/NO_MATCH/RELATED_ONLY/BLOCKED/... shown on store chips (7 Dec)
| A9 | Scraper | Last-checked timestamp + source per result in UI | COMPLETED | P1 | – | Each card shows store + time read | S | ✔ provenance fields _source_type/_source_url/_checked_at/_currency on every product (7 Dec)
| A10 | Scraper | Retry with exponential backoff for transient HTTP errors | NOT_STARTED | P2 | – | 3 retries (1 s/2 s/4 s), logged | S |
| A11 | Scraper | Remove `legacy/` duplicate scrapers | NOT_STARTED | P3 | – | No imports from legacy; tests green | S |

## B. Comparison engine & offers (PRD 3.1 "bank offers", "compare", "lowest")

| ID | Module | Task | Current Status | Priority | Dependencies | Acceptance Criteria | Cx |
|---|---|---|---|---|---|---|---|
| B1 | Compare | Like-for-like matching (model, storage, FE/Pro/Ultra, refurbished) | COMPLETED | P0 | – | S25 ≠ S25 FE; refurbished only vs refurbished | – |
| B2 | Offers | Live bank offers + price after each offer: Amazon, Flipkart, JioMart, Reliance, Croma | COMPLETED | P0 | Profiles for Reliance/JioMart/Croma | Offer list matches each store's page | – |
| B3 | Offers | Offers for brand stores (Apple, Samsung, Vivo, Oppo, MI) | NOT_STARTED | P2 | A4–A7 | Offers shown or "not read" | M |
| B4 | Compare | Listed vs offer price shown separately; effective price only when offer conditions are verifiable (min order, card type) | COMPLETED | P1 | – | Min-order offers marked n/a; EMI never subtracted (done); card-type eligibility labelled | S | ✔ eligibility per offer + one-line explanation of the best price; missing stores listed (7 Dec)
| B5 | GST | GST invoice verified (Amazon page; Flipkart checkout check) + after-GST-credit price | COMPLETED | P1 | – | F07 ✅ / earbuds ❌ verified | – |
| B6 | GST | GST check for JioMart / Reliance / Croma | PARTIALLY_COMPLETED | P2 | – | Verified or "not available" | M | ✔ JioMart 'Add GSTIN' + Reliance 'Get GST Invoice' seen at checkout; Croma pending sign-in; auto-fill not built (7 Dec pm)

## C. Purchasing gateway (PRD 3.2: ready IDs, GST numbers, payment methods)

| ID | Module | Task | Current Status | Priority | Dependencies | Acceptance Criteria | Cx |
|---|---|---|---|---|---|---|---|
| C1 | Gateway | Platform + account + GST profile selection | COMPLETED | P0 | – | Flipkart 5 IDs, GST auto-pick for phones | – |
| C2 | Gateway | COD checkout to approval pause; order placed on approval; Order ID recorded | COMPLETED | P0 | – | 6 real orders 6 Dec | – |
| C3 | Gateway | Human approval before final click; price-jump block | COMPLETED | P0 | – | review_guard + price_jump tests | – |
| C4 | Gateway | **UPI** payment: run live to the QR / collect step and stop | COMPLETED | P1 | – | Live run reaches the UPI QR / VPA step on Flipkart + Amazon, nothing paid | M | ✔ Flipkart UPI to QR boundary verified; Amazon showed no UPI option for tested order (7 Dec) ✔ UPI to the QR / pay step live on Flipkart, JioMart (JioOnePay), Reliance; Amazon showed no UPI (7 Dec pm)
| C5 | Gateway | **Net Banking**: select bank → stop at the bank redirect | COMPLETED | P1 | Store support per platform | Flipkart / Amazon reach the bank page, nothing paid | M | ✔ Net Banking to bank boundary verified on Flipkart (₹12,128) and Amazon (₹854) (7 Dec)
| C6 | Gateway | Debit / Credit card: card check mode (stop at card form) | COMPLETED | P1 | – | Done 6 Dec | – | ✔ card check verified 6 Dec (7 Dec)
| C7 | Gateway | Real card payment via the store's **saved cards** (no raw number entry); PRD "cards through CSV" → CSV holds label + last4 only | PARTIALLY_COMPLETED | P1 | Cards saved on the store accounts by the client | Pay with saved card ends at the bank OTP, which the human enters | M |
| C8 | Gateway | JioMart / Reliance ordering (no COD) via UPI / card | COMPLETED | P2 | C4, C7 | Order reaches the payment step | M | ✔ JioMart + Reliance UPI checkout to the payment step, live (cart cleaned + verified) (7 Dec pm)
| C9 | Gateway | Croma checkout | BLOCKED | P3 | Croma allows automated login | – | – |
| C10 | Gateway | Flipkart "Minutes" items (Set Location map pin) | BLOCKED | P3 | – | Clear stop (done); optional map-pin flow | M |
| C11 | Gateway | Amazon / JioMart / Reliance: 5 IDs each + GST per ID | NOT_STARTED | P1 | **Client: IDs, numbers, GST mapping, addresses** | Accounts in accounts.json, one OTP login each | S |

## D. Bulk purchasing (PRD 3.3: quantity N, one by one or sets)

| ID | Module | Task | Current Status | Priority | Dependencies | Acceptance Criteria | Cx |
|---|---|---|---|---|---|---|---|
| D1 | Bulk | Total quantity → sequential orders across accounts | COMPLETED | P0 | – | `/bulk/start` with N=3 test plan runs to approval for each order (no auto-place) | M | ✔ sequential orders across accounts, each paused for approval; live test to pause + cancel (7 Dec)
| D2 | Bulk | "Sets of K" mode (K units per order, store limit respected) | COMPLETED | P1 | D1 | 10 = 4+4+2 with per-order max | S | ✔ units_per_order = set size (max 10/order), plan 25 = 10+10+5 (7 Dec)
| D3 | Bulk | Pause / resume / cancel | COMPLETED | P1 | D1 | Pause keeps the remaining count; resume continues | M | ✔ pause/resume/cancel API + UI; resume after restart by job_id (7 Dec)
| D4 | Bulk | Retry recoverable failures with backoff; non-recoverable stop | COMPLETED | P1 | D1 | "not deliverable" → no retry; timeout → retry ×2 | M | ✔ retry only before submission for recoverable errors (backoff 10s/30s); unknown → REQUIRES_REVIEW (7 Dec)
| D5 | Bulk | Duplicate-order prevention (idempotency key per unit, persisted) | COMPLETED | P0 | E-DB | Restart mid-batch never re-orders a placed unit | M | ✔ idempotency key per unit + order-log reconciliation; restart recovery (7 Dec)
| D6 | Bulk | Progress counters + per-order log in UI | COMPLETED | P1 | D1 | Placed / failed / remaining shown live | S | ✔ per-unit state table with counters and review buttons (7 Dec)

| D7 | Bulk | Per-store bulk verified live to the approval step (8 Dec 2026, nothing ordered) | VERIFIED COMPLETE | P0 | D1 | each P0 store pauses at its final step with the total | M | ✔ Amazon 2 units/1 order ₹22,418 (51 s) · Flipkart IDs 1+2 'Place Order' ₹11,197 (15 s) · Reliance 'Pay Now' ₹99,900 (36 s) · JioMart 'Generate QR code' ₹74,999 (75 s) · Croma 'Generate QR Code' ₹95,079 (66 s) |
| D8 | Bulk | UPI orders pause the bulk for payment (Resume = next order) instead of failing | VERIFIED COMPLETE | P0 | D1 | QR on screen → job 'paused' with message; Resume continues | S | ✔ live on JioMart + unit test (8 Dec) |
| D9 | Bulk | Multi-account bulk beyond 1 account on Amazon / JioMart / Reliance / Croma | BLOCKED BY EXTERNAL REQUIREMENT | P0 | IDs | see EXTERNAL_REQUIREMENTS.md #1–3 | – | Flipkart 5 IDs ready; others 1 ID each |

| D10 | Bulk | Walkthrough audit 8 Dec: dashboard-driven order to the approval step + Orders page row | VERIFIED COMPLETE | P0 | – | live run through the UI | S | ✔ Flipkart 'Place Order' ₹59,967, Stop, row 158 |

## E. Price-drop alerts (PRD 3.4)

| ID | Module | Task | Current Status | Priority | Dependencies | Acceptance Criteria | Cx |
|---|---|---|---|---|---|---|---|
| E1 | Alerts | Watch CRUD, scheduler, drop detection | COMPLETED | P1 | – | Live test: watch at a target above the current price → alert fires on check | S | ✔ watch CRUD + scheduler on SQLite; live check recorded ₹11,999 (no false alert) (7 Dec)
| E2 | Alerts | Price history storage + chart | COMPLETED | P2 | DB | History per watch visible | M | ✔ history in price_observations (chart: listed values in UI table) (7 Dec)
| E3 | Alerts | Thresholds (₹ / %) + notification history | COMPLETED | P1 | – | Both thresholds work | S | ✔ target / min ₹ / min % thresholds + notification history + dedupe (7 Dec)
| E4 | Alerts | Channels: dashboard ✅, email (SMTP; user enters settings), WhatsApp (needs Business API) | PARTIALLY_COMPLETED | P2 | SMTP settings | Test email received | S | ✔ dashboard ✅; email when SMTP configured; WhatsApp needs Business API (7 Dec)

## F. Order tracking dashboard (PRD 5)

| ID | Module | Task | Current Status | Priority | Dependencies | Acceptance Criteria | Cx |
|---|---|---|---|---|---|---|---|
| F1 | Orders | Excel-style table: order ID, email, GST, address, platform, status; tracking; cancel; CSV export | COMPLETED | P0 | – | Verified 6 Dec | – |
| F2 | Orders | Unit price + total amount columns (read at the final step) | COMPLETED | P1 | – | Filled for new orders | S | ✔ unit price / total from the store's final screen (new orders) (7 Dec)
| F3 | Orders | Sorting + pagination | COMPLETED | P2 | – | Sort by date / store / status; 50 per page | S | ✔ sort + pagination (50) + date filter + detail view (7 Dec)
| F4 | Orders | PII masking (phone, address) with a reveal toggle | COMPLETED | P1 | G2 | Masked by default | S | ✔ masked summary; audited reveal (7 Dec)
| F5 | Orders | Tracking for JioMart / Reliance | NOT_STARTED | P3 | C8 | – | M |

## G. Security, backend, data

| ID | Module | Task | Current Status | Priority | Dependencies | Acceptance Criteria | Cx |
|---|---|---|---|---|---|---|---|
| G1 | Security | **Restrict CORS** to the app's own origin | COMPLETED | P0 | – | Cross-origin POST to `/api/automation/*/start` rejected | S | ✔ CORS allowlist + Origin check (security.py); test_security (6 Dec)
| G2 | Security | **Access token** for automation / order / card routes (env `SALEFOX_TOKEN`, header) | COMPLETED | P0 | – | 401 without token; UI sends it | M | ✔ token + HttpOnly Strict cookie + /login mode; test_security (6 Dec)
| G3 | Security | **Repo-root .gitignore** for `creds.txt`, card files, logs, screenshots with PII | COMPLETED | P0 | – | `git status` no longer lists them | S | ✔ repo-root .gitignore; git check-ignore verified (6 Dec)
| G4 | Security | `/import-cards`: accept label + last4 only (no number / CVV) | COMPLETED | P1 | C7 | Raw numbers rejected | S | ✔ real cards keep label+last4 only; test_security (6 Dec)
| G5 | Security | Remove `npm run tunnel` or require G2 first | COMPLETED | P0 | G2 | – | S | ✔ tunnel script removed; Vite bound to 127.0.0.1 (6 Dec)
| G6 | Data | SQLite + migrations for orders, watches, price history, alerts, bulk units (CSV export kept) | COMPLETED | P2 | – | Data survives restart; migration script | L | ✔ SQLite with migrations; orders/events/bulk live in DB; watches/history next (Phase 7) (7 Dec) ✔ all stores on SQLite (orders, events, bulk, watches, observations, notifications, audit); v1–v2 migrations (7 Dec)
| G7 | Backend | Production WSGI (gunicorn / waitress), structured logs, request IDs | COMPLETED | P2 | – | – | M | ✔ waitress in Docker (SALEFOX_SERVER=waitress); request_id on errors (7 Dec)
| G8 | Backend | Split `unified_automation.py` (3k lines) into per-store modules | NOT_STARTED | P3 | – | Tests green | L |

## H. Testing, evidence, deployment, docs

| ID | Module | Task | Current Status | Priority | Dependencies | Acceptance Criteria | Cx |
|---|---|---|---|---|---|---|---|
| H1 | Tests | Backend unit/integration suite (140 tests) | COMPLETED | P0 | – | 139 / 140 (Xiaomi, see A7) | – | ✔ 197 run / 187 pass / 10 skipped (E2E + live run separately); 0 failing (7 Dec)
| H2 | Tests | Automated frontend E2E (Selenium headless: search → compare → order window → orders page) | COMPLETED | P1 | – | Runs in CI-like script, green | M | ✔ test_frontend_e2e 9/9 (Selenium headless, mocked stores) (7 Dec)
| H3 | Tests | Security tests (CORS, token, input validation) | COMPLETED | P1 | G1, G2 | – | S | ✔ test_security 18 + bulk auth tests (7 Dec)
| H4 | Tests | Performance test (10-store search time, compare time) | COMPLETED | P2 | – | Numbers recorded | S | ✔ live timings in TEST_RESULTS §4 (7 Dec)
| H5 | Evidence | `evidence/screenshots/01–12` from the running app (PII-free) | COMPLETED | P1 | Features stable | 12 files exist, reviewed | M | ✔ 12 screenshots reviewed; PII masked; sandbox frames labelled (7 Dec)
| H6 | Evidence | `evidence/recordings/*.mp4` (scripted browser walkthrough → video) | COMPLETED | P1 | H5, ffmpeg | 3 videos, readable, no PII | M | ✔ 3 MP4s (54 s / 33 s / 16 s) (7 Dec)
| H7 | Deploy | Dockerfile + compose, `.env.example`, health checks, DEPLOYMENT_GUIDE | COMPLETED | P2 | G2, G7 | `docker compose up` serves the UI + API (scraping; checkout needs Chrome profiles: documented limits) | L | ✔ image built & validated via compose (health, login redirect, 401/421, live search in container) (7 Dec)
| H8 | Docs | API_DOCUMENTATION, DATABASE_DESIGN, DEVELOPMENT_ROADMAP, TEST_PLAN / RESULTS, BUG_REPORT, FINAL_DELIVERY_REPORT; refresh HLD / LLD | COMPLETED | P1 | – | Files exist and match code | M | ✔ all docs written; HLD / LLD refreshed (old in docs/archive) (7 Dec)

## Blockers & risks

- **Client inputs (C11, F4):** login IDs for Amazon / JioMart / Reliance, GST-to-ID mapping (Client Co B), delivery address, Flipkart ID 4 PIN.
- **Live MI / Oppo / Vivo (A5–A7):** their stores may block automation. If no permitted endpoint exists, the honest outcome is "store unreachable", not a hard-coded price.
- **Real payments (C4, C5, C7):** the bot stops at the bank / UPI step; a human completes payment authentication. That is by design (no raw card or UPI PIN handling).
- **Recordings (H6):** ffmpeg is installed (`/opt/homebrew/bin/ffmpeg`): scripted headless-browser frames can be turned into MP4.
- **Store UI changes** break Selenium flows; the store-health page and the daily dry run catch them.

## Z. Walkthrough readiness audit (8 Dec 2026)
| ID | Task | Status | Evidence |
|---|---|---|---|
| Z1 | Frontend calls ↔ backend routes | VERIFIED COMPLETE | 31 calls → 58 routes, 0 missing |
| Z2 | Dashboard / store-page crash (undefined variables) | VERIFIED COMPLETE | fixed; no-undef lint on; 15 pages 0 console errors |
| Z3 | False / dead UI (Settings "MWS connected", 2 marketplaces, Login/Cart, COD label, Croma GST) | VERIFIED COMPLETE | corrected; checked in browser |
| Z4 | API ↔ database consistency | VERIFIED COMPLETE | orders 157 = 157; CSV export; events; alerts |
| Z5 | Store health false alarms | VERIFIED COMPLETE | all 5 stores ok (live 11:30) |
| Z6 | Full UI walkthrough | VERIFIED COMPLETE | search → compare → offers (11 s) → order → approval → Orders |
| Z7 | Brand-store ordering (Samsung / Apple / vivo) | BLOCKED BY EXTERNAL REQUIREMENT | accounts needed |
| Z8 | OPPO / Mi ordering | NOT IMPLEMENTED | – || Z9 | Flipkart bulk, several units per order (cart icon, Qty picker, cart Place Order, cart safety) | VERIFIED COMPLETE | 10 × S25 to "Pay ₹5,97,980" (UPI / card limits shown honestly) |
| Z10 | Stop never reported as payment; Flipkart unavailable methods | VERIFIED COMPLETE | Stop at "Show QR code" → cancelled, row "Stopped"; tests added || Z11 | Module 1: bulk rehearsal across profiles on all 5 stores (evidence by eye) | VERIFIED COMPLETE | analysis/evidence/2026-12-08/REPORT.md (13 screenshots) |
| Z12 | Reliance profile 2 (the client) | BLOCKED BY EXTERNAL REQUIREMENT | Reliance OTP lockout; retry later in normal Chrome |

