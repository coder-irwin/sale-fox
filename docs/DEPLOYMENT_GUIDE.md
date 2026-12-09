# Deployment guide (updated 9 Dec 2026)

## Option A: full system on the operator's Mac (recommended; needed for checkout)
**Requirements:** macOS, Python 3.12+ (developed on 3.14), Node 20+, Google Chrome; a second screen is optional
(visible store windows for bank login / OTP open at `AUTOMATION_WINDOW_POSITION`).
```bash
cd "ecommerce-gateway/sale-fox-backend-main"
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cd ../sale-fox-frontend-main && npm ci && npm run build && cd -
cp ../.env.example .env           # optional; the app loads sale-fox-backend-main/.env (never commit it)
"../../tools/run_app.sh"          # starts on http://127.0.0.1:5077 (background headless browsers)
```

**One-time setup:**
1. **Store accounts.** Copy `accounts.json` (see `automation/accounts.py` docstring): store → profile number → email / label / GSTIN.
2. **Sign in each store profile once.** Dashboard → Order with bot → pick profile → "Launch Browser Profile". Profiles live in `~/.sale-fox/chrome-profiles/<store>/account_N`.
3. **OTP mailboxes.** `python ../../tools/open_mailbox.py <email>` opens the mailbox profile so you can sign in once.
4. **Email alerts (optional).** Fill `tools/mail.env` (SMTP host / user / app password).
5. **API token.** Created automatically in `~/.sale-fox/api_token` (0600). Tools read it; rotate with `.venv/bin/python security.py rotate`.

**Operation:**
- **Backup:** `.venv/bin/python db.py backup` → `data/backups/salefox-<time>.sqlite3`. Schedule it daily, e.g. with a `launchd` / `cron` entry.
- **Upgrade:** stop the app → backup → replace code → `.venv/bin/python db.py migrate` → start.
- **Logs:** `logs/backend.log` + console output; rehearsal / evidence screenshots in `analysis/evidence/<date>/` (never published).
- **Restart:** first check that no checkout or bulk job is running (`/api/automation/<store>/status`, `bulk_jobs` with
  status running / paused); `tools/run_app.sh` rebuilds the UI and restarts Flask.
- **run_app.sh defaults:** background (headless) store browsers, visible windows on the second screen only for bank
  login / OTP / manual login, OTP and login waits 900 s, all 5 ordering stores enabled.

## Option B: Docker (API, dashboard, search, comparison, price alerts)
```bash
cd ecommerce-gateway
docker compose up -d --build
docker compose exec salefox cat /home/salefox/.sale-fox/api_token   # sign in at http://127.0.0.1:5077/login
```

**Defaults:**
- login required (`SALEFOX_REQUIRE_LOGIN=1`);
- published on 127.0.0.1 only; host port via `SALEFOX_HOST_PORT` (then add it to `SALEFOX_ALLOWED_HOSTS`);
- runs as non-root (uid 10001) with a read-only root filesystem, all capabilities dropped and `no-new-privileges`;
- data in volume `salefox-data` (`/data`), token in volume `salefox-secrets`;
- waitress WSGI server; healthcheck on `/health`.

**Not in the container:** checkout automation, order tracking and browser-profile scrapers (Reliance / JioMart / Croma offers, Reliance search fallback). They need the operator's signed-in Chrome profiles, so they run with Option A. Order tracking is disabled in the image (`ORDER_TRACKING_INTERVAL_HOURS=0`).

**Validated 7 Dec 2026** (image 784 MB):
- health: healthy;
- page without login → 302 /login;
- API without token 401, unknown Host 421;
- login → dashboard 200;
- live Flipkart search inside the container returned the F07 at ₹11,999 (same as the host);
- DB schema v2 created in the volume;
- root filesystem read-only.

## Remote access
**Quick share (used 9 Dec 2026 for the client):** stop the app (nothing running), then `./tools/share_tunnel.sh`.
It starts a Cloudflare quick tunnel (`https://<words>.trycloudflare.com`, new on every start; `logs/tunnel.log`) and
the app with `SALEFOX_REQUIRE_LOGIN=1` and that host / origin allowed. Everyone, this Mac included, signs in at
`/login` with the API token (share it privately). Checked: no sign-in → `/login`; API 401; wrong token 401; signed
in → dashboard and API 200. Stop: Ctrl+C, `./tools/run_app.sh`, then rotate the token (`security.py rotate`).
The tunnel runs over http2 (QUIC dropped repeatedly on this network). Limits: whoever signs in can approve real orders; bank / card pages open on this Mac's second screen (UPI QR and
COD work remotely); the Mac must stay awake and online.

**Permanent hosting:**
- put it behind a TLS reverse proxy (Caddy / nginx) with `SALEFOX_REQUIRE_LOGIN=1`;
- add the public host to `SALEFOX_ALLOWED_HOSTS` and the origin to `SALEFOX_ALLOWED_ORIGINS`;
- never expose port 5077 directly.
