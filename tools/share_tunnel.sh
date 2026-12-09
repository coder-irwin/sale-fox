#!/bin/bash
# Share the dashboard with someone outside this Mac through a Cloudflare quick tunnel (9 Dec 2026).
# Usage: stop the running app first (check no checkout / bulk is running), then: ./tools/share_tunnel.sh
#
# What it does:
#   1. starts `cloudflared tunnel --url http://127.0.0.1:5077` (random https://<words>.trycloudflare.com, changes on
#      every start; logs/tunnel.log);
#   2. starts the app in sign-in mode (SALEFOX_REQUIRE_LOGIN=1) with that host / origin allowed.
# Everyone (this Mac too) then signs in at /login with the API token (~/.sale-fox/api_token): share it privately.
# Stop sharing: stop this script (Ctrl+C) and restart with ./tools/run_app.sh; then rotate the token:
#   (cd ecommerce-gateway/sale-fox-backend-main && .venv/bin/python security.py rotate)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PORT="${PORT:-5077}"
if lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "The app is running on port $PORT. Stop it first (check nothing is running), then run this again." >&2
  exit 1
fi
command -v cloudflared >/dev/null || { echo "cloudflared is not installed (brew install cloudflared)." >&2; exit 1; }
mkdir -p "$ROOT/logs"
: > "$ROOT/logs/tunnel.log"
cloudflared tunnel --no-autoupdate --protocol http2 --url "http://127.0.0.1:$PORT" >> "$ROOT/logs/tunnel.log" 2>&1 &
TUNNEL_PID=$!
trap 'kill $TUNNEL_PID 2>/dev/null || true' EXIT
URL=""
for _ in $(seq 1 40); do
  URL=$(grep -oE "https://[a-z0-9-]+\.trycloudflare\.com" "$ROOT/logs/tunnel.log" | head -1 || true)
  [[ -n "$URL" ]] && break
  sleep 1
done
[[ -n "$URL" ]] || { echo "No tunnel address after 40 s; see logs/tunnel.log" >&2; exit 1; }
HOSTNAME="${URL#https://}"
echo "Sharing at: $URL  (sign in with the API token; Ctrl+C stops sharing)"
echo "$URL" > "$ROOT/logs/tunnel_url.txt"
# The app may be restarted (to load new code / setup) without losing this address: stop only the app process
# (kill the "app.py" python; check nothing is running first) and it starts again here with the same settings.
# Ctrl+C stops both the app and the tunnel.
trap 'kill $TUNNEL_PID 2>/dev/null || true; exit 0' INT TERM
while kill -0 "$TUNNEL_PID" 2>/dev/null; do
  SALEFOX_REQUIRE_LOGIN=1 SALEFOX_ALLOWED_HOSTS="$HOSTNAME" SALEFOX_ALLOWED_ORIGINS="$URL" "$ROOT/tools/run_app.sh" || true
  echo "App stopped at $(date +%H:%M:%S); starting it again on $URL in 3 s (Ctrl+C to end sharing)."
  sleep 3
done
