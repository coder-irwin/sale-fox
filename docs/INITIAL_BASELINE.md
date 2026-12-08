# Initial baseline (6 Dec 2026, 23:30 IST)

> **Historical document** (6 Dec 2026). It records the state at that time and is kept for history. Current state: [docs/PROJECT_STATUS.md](../docs/PROJECT_STATUS.md), design: [HLD](../docs/HLD.md) / [LLD](../docs/LLD.md), open items: [docs/KNOWN_ISSUES.md](../docs/KNOWN_ISSUES.md) and [docs/DEVELOPMENT_ROADMAP.md](../docs/DEVELOPMENT_ROADMAP.md).

Reconciles `PROJECT_AUDIT.md` and `MASTER_TODO.md` with the repository as it stands before the hardening work. All values below were produced by running commands at this time.

## Git state
- Repo `ecommerce-gateway/` (remote `origin` = github.com/original-developer/ecommerce-gateway, branch `main`).
- **1 commit** ("Initial commit - Ecommerce Gateway").
- Working tree: **222 modified + 41 untracked** files (all work since the initial commit is uncommitted).
- Ignore rules exist only inside `sale-fox-backend-main/.gitignore` (covers `accounts.json`, `data/orders/`) and `sale-fox-frontend-main/.gitignore`. **`creds.txt` at the repo root is untracked and not ignored.**
- History scan (`git log --all` names + diff text):
  - no credentials file, card file or order data was ever committed;
  - one public IP address appears as a "Tunnel IP Password" in `legacy/.../start_localtunnel_24_7.bat` (low risk: a public IP used by localtunnel, not a secret credential).
  - **No history rewrite is needed.**

## Application
- `tools/run_app.sh` starts the app at http://127.0.0.1:5077; `/health` returns healthy.
- Schedulers running: price watch (30 min), store health (6 h), order tracking (3 h).

## Tests
- Backend: `python -m unittest discover -p "test_*.py"`: **140 run, 139 pass, 1 fail.**
  - Failing test: `test_app.UnifiedApiTests.test_xiaomi_adapter_uses_existing_catalog_without_network`.
- Frontend: no automated tests (`tests/` = manual scratch scripts). `oxlint` reports 3 warnings in `SamsungBulkBotModal.jsx`.

## Live scraper baseline ("vivo t4 lite", PRD example, 22:58)
| Store | Result |
|---|---|
| Amazon | 3 results, ₹16,849 |
| Flipkart | 9, ₹14,999 |
| JioMart | 1, ₹19,499 |
| Croma | 5, ₹10,999 |
| Reliance | 0 (not listed by Reliance; iPhone 16 / Oppo Reno 14 return results) |
| Samsung | 0 (not a Samsung product) |
| Apple | 0 (not an Apple product; "iphone 16" returns 6, **5 of them from a hard-coded catalogue**) |
| Vivo | **0 for its own phone** (hard-coded catalogue) |
| Oppo | **0 for "oppo reno 14"** (hard-coded catalogue) |
| MI | **0 for "redmi note 14"** |

## Reconciliation of the 59 tasks
- No change from `MASTER_TODO.md` (written 30 minutes earlier from the same runs): 12 completed, 12 partial, 23 pending, 8 bugs, 4 improvements; 20 × P0.
- One correction already applied to the audit: `accounts.json` / `data/orders/` **are** git-ignored; `creds.txt` and the test-card files are not.
- From here on, `MASTER_TODO.md` statuses use: COMPLETED / IN_PROGRESS / PARTIALLY_COMPLETED / BLOCKED / FAILED / NOT_STARTED.
