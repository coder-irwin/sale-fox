# Security review (Phase 2: 6 Dec 2026; updated 9 Dec 2026)

Scope: the Flask API (`sale-fox-backend-main/app.py` + per-store automation blueprints), the dashboard, local tools, secrets in the repository. Implementation: `sale-fox-backend-main/security.py`. Tests: `test_security.py` (18 tests, all pass) plus live checks against the running app.

## 1. Findings before this phase
| # | Severity | Finding |
|---|---|---|
| S1 | High | `CORS(app)` allowed **every origin**; **no authentication** on any route (start checkout, approve final step, cancel orders, import cards, read orders with personal data). Any web page open in the user's browser could drive the checkout API on 127.0.0.1. |
| S2 | High | DNS rebinding: a hostile domain resolving to 127.0.0.1 would have been "same-origin" with the API. |
| S3 | High | `creds.txt` (mailbox passwords) untracked **and not ignored** at the repo root; a `git add -A` would publish it. |
| S4 | High | `npm run tunnel` (cloudflared) + Vite dev server on `0.0.0.0` with `allowedHosts: true` would publish the dashboard and API to the internet. |
| S5 | Medium | `/approve-final` accepted any POST: a replayed or stale request could approve whatever order was waiting. `/click-place-order` clicked Place Order directly. |
| S6 | Medium | `/import-cards` kept full card numbers, CVV and a "password" column in memory. |
| S7 | Medium | Unhandled exceptions returned Flask's default error pages (paths / internals possible). |
| S8 | Low | Flipkart payment wrote a second order CSV to `~/.sale-fox/orders.csv` (duplicate personal data outside the project). |
| S9 | Low | Git history contains a public IP labelled "Tunnel IP Password" in `legacy/.../start_localtunnel_24_7.bat` (not a credential). |

## 2. Controls implemented
| Control | How | Covers |
|---|---|---|
| **API token** | `SALEFOX_API_TOKEN` env, else `~/.sale-fox/api_token` (created at startup, mode 0600). Scripts send `X-SaleFox-Token`. Compared with `hmac.compare_digest`. Never logged. | S1 |
| **Token rotation / revocation** | `python security.py rotate` writes a new token; all old tokens and dashboard sessions stop working after the app restarts. | S1 |
| **Dashboard session** | HttpOnly + `SameSite=Strict` cookie `salefox_session` = HMAC(token); the token itself never reaches the browser. Local mode: issued with the dashboard page. `SALEFOX_REQUIRE_LOGIN=1`: issued only after `POST /login` with the token (use for any non-local deployment). `/api/logout` clears it. | S1 |
| **All `/api/*` authenticated** | 401 without header or cookie (only `/health`, `/api/health`, `/login` are public). | S1 |
| **Host allowlist** | Only `127.0.0.1:<port>`, `localhost:<port>` (+ `SALEFOX_ALLOWED_HOSTS`); others → 421. | S2 |
| **Origin check** | A request carrying a non-allowlisted `Origin` is refused (403) **even with a valid token**. | S1 |
| **CORS allowlist** | `flask-cors` limited to the app's own origins + the local Vite dev origin; never `*`. CORS is not used as authentication. | S1 |
| **CSRF** | Cookie is `SameSite=Strict` (not sent on cross-site requests) + Origin check + CORS allowlist; API JSON bodies need `Content-Type: application/json`. | S1 |
| **Approval nonce (replay)** | Every final-step pause carries a one-time `approval_id`; `/approve-final` must echo it (409 otherwise). The dashboard and `full_pipeline_run.py` send the id of the pause they show. | S5 |
| **Direct-click route retired** | `/click-place-order` returns 410 (unused; skipped the nonce). | S5 |
| **Rate limits** | Per client on sensitive POSTs: approve-final 10/min, start 20/min, bulk/start 10/min, orders/cancel 10/min, import-cards 5/min, gst-check 10/min, login 10/5 min → 429. | brute force / runaway scripts |
| **Safe errors** | Unhandled exceptions → `{"error": "Internal error.", "request_id": …}`; details only in the server log. | S7 |
| **Security headers** | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`. | clickjacking |
| **Card data** | Real cards keep only label, brand, last 4 (`store_saved_only`); number, CVV, password, PIN are dropped. Only published network test numbers keep values (local test form). Real card payment uses the card saved on the store account; bank OTP stays with the human. | S6 |
| **Repo hygiene** | Repo-root `.gitignore`: `creds.txt`, `.env`, `accounts.json`, `api_token`, `mail.env`, card CSVs, order / GST / watch data, logs, screenshots, profiles. `.env.example` added (no values). | S3 |
| **No public exposure** | `npm run tunnel` removed; Vite binds `127.0.0.1` (no `allowedHosts: true`); `start_frontend.bat` uses 127.0.0.1. The Vite proxy adds the token only for this machine. | S4 |
| **Duplicate data removed** | Legacy `~/.sale-fox/orders.csv` write deleted; the old file moved to `backups/original/legacy_home_orders.csv`. | S8 |

## 3. Verification
**Automated: `test_security.py`, 18 / 18 pass.**
- no token → 401 on 7 sensitive routes;
- wrong token → 401; right token → 200;
- dashboard cookie is HttpOnly + Strict and does not contain the token;
- login mode: wrong token 401, right token sets the cookie;
- foreign Origin with a valid token → 403; own Origin OK;
- CORS preflight never allows a foreign origin or `*`;
- DNS-rebinding Host → 421;
- approve-final: no id 409, stale id 409, matching id approves;
- `/click-place-order` 410;
- rate limit returns 429;
- internal error hides details and gives a `request_id`;
- token file mode 0600;
- real card secrets never kept.

**Live, against the running app (23:30):**

| Request | Result |
|---|---|
| `/health` | 200 |
| `/api/orders` without token | 401 |
| `/api/orders` with wrong token | 401 |
| `/api/orders` with token | 200 (93 rows) |
| POST `/start` with token + `Origin: https://evil.example` | 403 |
| `Host: attacker.example` | 421 |
| `/approve-final` without approval_id | 409 |

The dashboard in Chrome receives the session cookie (HttpOnly, Strict); search (18 cards) and the Orders page (93 rows) work through it.

**Repository:**
- `git check-ignore` confirms `creds.txt`, the card CSV and the GST data are ignored; `git status` no longer lists them.
- `.env.example` and `dummy_cards.json` (public network test numbers only) are committable.

**Full backend suite after the change:** 158 run, 157 pass (the remaining failure is the pre-existing Xiaomi test, handled in Phase 3).

## 4. Secrets in history & rotation
- History (1 commit) contains **no** credentials, card data or order data. **No history rewrite needed or performed.**
- `creds.txt` was never committed, so its mailbox passwords need no rotation *for git reasons*. They have been shared in chat and read by tools on this machine, so **rotating the 5 rediffmail passwords after the demo is recommended**. The mailbox sessions stay valid until logout.
- The public IP in the legacy `.bat` is not a secret; it can be removed with the `legacy/` cleanup (A11).

## 5. Remaining risks / not done
- Single shared token (no per-user accounts / roles). Fine for one operator; multi-user needs real user accounts (P2 backlog).
- Flask development server; production should run behind gunicorn/waitress + TLS (Phase 14).
- Chrome profiles in `~/.sale-fox/chrome-profiles` hold store sessions. Anyone with this Mac account can use them; protect the macOS account (FileVault, screen lock).
- `creds.txt` still exists on disk (ignored). Recommended: move it to a password manager and delete the file.
- Personal data is still shown unmasked on the Orders page (Phase 8 adds masking).


## 4. Updates 8–9 Dec 2026 (checkout safety found in live runs)
| # | Finding | Fix | Verified |
|---|---|---|---|
| S10 | A probe with a direct browser session (no approval guard) clicked Croma's net-banking bank tile; the tile itself starts payment ("Payment Pending" order, nothing paid, lapsed) | `review_guard.confirm_final` before such clicks; operating rule: probes never click on payment pages | Croma bank tile pauses at "Pay with Net Banking · <bank>" |
| S11 | A coordinate click whose point was off the button hit nothing but was reported as clicked (Amazon) | the element under the point must be the target, else an element click that the guard inspects; guard reads text-less overlay buttons (aria-labelledby / `.a-button`) | `test_module4.HardClickTests`; Amazon net banking pauses correctly |
| S12 | Payment watcher reported "paid" on Amazon's checkout small print and on a thank-you page that still showed the QR | QR on screen / "complete / revise your payment" never paid; success only after leaving the checkout page | `test_upi_watch` (Amazon cases) |
| S13 | Approval bar showed the struck-through "MRP Total" (₹1,199) instead of the amount charged (₹199) | the payment step's own total first; "to pay" and line-start "Total" only | live JioMart run shows ₹199 |
| S14 | Order number read from hidden page code | visible text + success URL only | `OrderIdReadingTests` |
| S15 | New screen recordings and evidence screenshots show real phones / addresses / GSTINs | `.gitignore` excludes `analysis/recordings/`, evidence images and videos; `tools/publish_github.py` masks identifiers and refuses to push when any remain (it stopped a 9 Dec push over two address lines) | publish dry run + push 9 Dec; CI secrets-guard success |
| S16 | Sharing the dashboard over a tunnel publishes it to the internet; one shared token gives full access, including approving orders | only via `tools/share_tunnel.sh`: sign-in mode (`SALEFOX_REQUIRE_LOGIN=1`), tunnel host + origin allowlisted, nothing else exposed; rotate the token after sharing | live 9 Dec: no sign-in → /login, API 401, wrong token 401, signed in 200 |
| S17 | Card handling: every store needed full number + CVV in a local file and typed them; Flipkart also typed a card PIN / password if present | saved card first (last 4), CVV / OTP by the person unless the owner put the CVV in the local file; PIN / password typing removed; the client setup file refuses card numbers, CVV, PIN, OTP, passwords; cards.local.json / mail.env written 0600 and never published | `test_saved_cards` (incl. browser tests), `test_apply_setup` |

`test_security.py` 18 / 18 still pass (9 Dec).
