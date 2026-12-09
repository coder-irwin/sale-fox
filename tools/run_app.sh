#!/bin/bash
# Start the Sale-Fox app locally (backend API + built frontend) on http://127.0.0.1:5077
# Usage: ./tools/run_app.sh            (rebuild UI with: ./tools/run_app.sh --build)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BACKEND="$ROOT/ecommerce-gateway/sale-fox-backend-main"
FRONTEND="$ROOT/ecommerce-gateway/sale-fox-frontend-main"
PORT="${PORT:-5077}"

if [[ "${1:-}" == "--build" ]]; then
  (cd "$FRONTEND" && npm run build)
fi

if lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Port $PORT is already in use. Stop that process or run: PORT=5088 $0" >&2
  exit 1
fi

# Order emails (placed / failed / shipped / delivered / cancelled). Optional: put these in tools/mail.env
# (kept local; never committed), e.g. for Gmail use an App Password, not your normal password:
#   AUTOMATION_NOTIFICATION_EMAIL=you@example.com
#   SMTP_HOST=smtp.gmail.com
#   SMTP_PORT=587
#   SMTP_USER=you@gmail.com
#   SMTP_PASS=<16-letter app password>
if [[ -f "$ROOT/tools/mail.env" ]]; then set -a; source "$ROOT/tools/mail.env"; set +a; fi

mkdir -p "$ROOT/logs"
# Croma checkout is on since 8 Dec 2026 (live-verified to its approval step); set AUTOMATION_CHECKOUT_DISABLED=croma to switch it off.
# Client cards written by tools/apply_setup.py (label + last 4; test cards kept); else the test cards only.
CARDS_FILE="$BACKEND/dummy_cards.json"
[[ -f "$BACKEND/cards.local.json" ]] && CARDS_FILE="$BACKEND/cards.local.json"
echo "Starting on http://127.0.0.1:$PORT  (log: logs/backend.log)"
cd "$BACKEND"
AUTOMATION_CHECKOUT_DISABLED="${AUTOMATION_CHECKOUT_DISABLED-}" AUTOMATION_WINDOW_POSITION="${AUTOMATION_WINDOW_POSITION:--2520,-244}" AUTOMATION_BROWSER_MODE="${AUTOMATION_BROWSER_MODE:-background}" AUTOMATION_OTP_WAIT_S="${AUTOMATION_OTP_WAIT_S:-900}" AUTOMATION_LOGIN_WAIT_S="${AUTOMATION_LOGIN_WAIT_S:-900}" AUTOMATION_CARDS_FILE="${AUTOMATION_CARDS_FILE:-$CARDS_FILE}" PORT="$PORT" HOST=127.0.0.1 FRONTEND_DIR="$FRONTEND" exec .venv/bin/python app.py >> "$ROOT/logs/backend.log" 2>&1
