"""API security for Sale-Fox: authentication, Host/Origin checks, CORS allowlist, rate limits, safe errors.

Model (see docs/SECURITY_REVIEW.md):
  * One API token: env SALEFOX_API_TOKEN, else ~/.sale-fox/api_token (created 0600 on first start).
    `python security.py rotate` writes a new token (revokes the old one and every session made from it).
  * Scripts / CLI send it as header  X-SaleFox-Token: <token>.
  * The browser dashboard gets an HttpOnly, SameSite=Strict session cookie (HMAC of the token, never the
    token itself):
      - local mode (default): set automatically when the dashboard page is served from an allowed Host;
      - SALEFOX_REQUIRE_LOGIN=1 (any non-local deployment): only after POST /login with the token.
  * Every request: Host must be in the allowlist (DNS-rebinding defence). Every /api request except
    /api/health needs the header or the cookie (401 otherwise). Requests carrying an Origin that is not
    allowlisted are refused (403) even when authenticated: CORS is NOT treated as authentication.
  * Sensitive POSTs (checkout start/approve/stop, cancel, card import, GST check) are rate limited per client.
  * Unexpected exceptions return {"error": "Internal error", "request_id": ...}; details go to the log only.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
import sys
import threading
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path
from typing import Deque, Dict

logger = logging.getLogger("security")

TOKEN_FILE = Path(os.environ.get("SALEFOX_TOKEN_FILE", str(Path.home() / ".sale-fox" / "api_token")))
COOKIE = "salefox_session"
HEADER = "X-SaleFox-Token"
PUBLIC_PATHS = {"/health", "/api/health", "/login"}

SENSITIVE_LIMITS = [  # (path fragment, max requests, per seconds)
    ("/approve-final", 10, 60),
    ("/click-place-order", 10, 60),
    ("/start", 20, 60),
    ("/bulk/start", 10, 60),
    ("/orders/cancel", 10, 60),
    ("/orders/return", 10, 60),
    ("/import-cards", 5, 60),
    ("/notifications/test", 3, 60),
    ("/setup/signin", 20, 60),
    ("/offers/gst-check", 10, 60),
    ("/compare-everywhere", 30, 60),
    ("/login", 10, 300),
]
_hits: Dict[str, Deque[float]] = defaultdict(deque)
_hits_lock = threading.Lock()
_token_cache: Dict[str, str] = {}


def get_token() -> str:
    env = os.environ.get("SALEFOX_API_TOKEN", "").strip()
    if env:
        return env
    if "file" in _token_cache:
        return _token_cache["file"]
    try:
        token = TOKEN_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        token = ""
    if not token:
        token = rotate_token()
    _token_cache["file"] = token
    return token


def rotate_token() -> str:
    token = secrets.token_urlsafe(32)
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(TOKEN_FILE), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(token)
    os.chmod(TOKEN_FILE, 0o600)
    _token_cache["file"] = token
    return token


def session_value(token: str | None = None) -> str:
    return hmac.new((token or get_token()).encode(), b"salefox-session-v1", hashlib.sha256).hexdigest()


def _port() -> str:
    return os.environ.get("PORT", "5077")


def allowed_hosts() -> set[str]:
    extra = {h.strip().lower() for h in os.environ.get("SALEFOX_ALLOWED_HOSTS", "").split(",") if h.strip()}
    port = _port()
    return {f"127.0.0.1:{port}", f"localhost:{port}", "127.0.0.1", "localhost", "localhost:5173", "127.0.0.1:5173"} | extra


def allowed_origins() -> set[str]:
    extra = {o.strip().rstrip("/") for o in os.environ.get("SALEFOX_ALLOWED_ORIGINS", "").split(",") if o.strip()}
    port = _port()
    return {f"http://127.0.0.1:{port}", f"http://localhost:{port}", "http://localhost:5173", "http://127.0.0.1:5173"} | extra


ADMIN = {"username": "admin", "role": "admin"}
# Admin-only areas (11 Dec 2026): users, cards, payment defaults, email, card import, editing order rows.
ADMIN_ONLY = ("/api/admin/", "/api/setup/cards", "/api/setup/defaults", "/api/setup/email", "/api/notifications/test",
              "/import-cards", "/api/orders/update", "/api/orders/export.csv", "/api/orders/tracking/refresh")


def user_session_value(username: str, token: str | None = None) -> str:
    """Session cookie of a client user: 'u:<name>:<HMAC(token, name)>' (rotating the token signs everyone out)."""
    sig = hmac.new((token or get_token()).encode(), f"user:{username}".encode(), hashlib.sha256).hexdigest()
    return f"u:{username}:{sig}"


def current_user(req) -> dict | None:
    """{'username', 'role'} for this request, or None. The API token / its session cookie is the admin."""
    token = get_token()
    sent = req.headers.get(HEADER, "")
    if sent and hmac.compare_digest(sent, token):
        return dict(ADMIN)
    cookie = req.cookies.get(COOKIE, "")
    if not cookie:
        return None
    if hmac.compare_digest(cookie, session_value(token)):
        return dict(ADMIN)
    if cookie.startswith("u:") and cookie.count(":") == 2:
        name = cookie.split(":")[1]
        if hmac.compare_digest(cookie, user_session_value(name, token)):
            try:
                import users
                user = users.get(name)
            except Exception:  # noqa: BLE001  (database not ready)
                return None
            if user and not user["disabled"]:
                return {"username": user["username"], "role": user["role"]}
    return None


def is_authenticated(req) -> bool:
    return current_user(req) is not None


def rate_limited(path: str, client: str) -> bool:
    if os.environ.get("SALEFOX_RATE_LIMIT", "1") == "0":
        return False
    now = time.time()
    for fragment, limit, window in SENSITIVE_LIMITS:
        if path.endswith(fragment) or fragment in path:
            key = f"{client}|{fragment}"
            with _hits_lock:
                q = _hits[key]
                while q and now - q[0] > window:
                    q.popleft()
                if len(q) >= limit:
                    return True
                q.append(now)
            return False
    return False


LOGIN_PAGE = """<!doctype html><meta name=viewport content="width=device-width,initial-scale=1"><title>Scalefox · Sign in</title>
<style>body{font:15px system-ui,sans-serif;background:#f1f5f9;margin:0;display:grid;place-items:center;min-height:100vh}
form{background:#fff;padding:28px;border-radius:12px;box-shadow:0 4px 24px #0001;width:320px}h2{margin:0 0 4px}p{color:#64748b;margin:0 0 16px}
label{display:block;font-size:13px;font-weight:600;margin:10px 0 4px}input{width:100%;box-sizing:border-box;padding:9px;border:1px solid #cbd5e1;border-radius:6px}
button{margin-top:16px;width:100%;padding:10px;border:0;border-radius:6px;background:#2874f0;color:#fff;font-weight:600;cursor:pointer}
details{margin-top:14px;font-size:13px;color:#475569}</style>
<form method=post><h2>Scalefox</h2><p>Sign in to continue</p>
<label>Username</label><input name=username autocomplete=username autofocus>
<label>Password</label><input name=password type=password autocomplete=current-password>
<details><summary>Admin key instead</summary><input name=token type=password autocomplete=off placeholder="Admin key"></details>
<button>Sign in</button></form>"""


def install(app) -> None:
    from flask import g, jsonify, make_response, request, redirect
    from flask_cors import CORS

    token = get_token()  # create ~/.sale-fox/api_token at startup so local tools can authenticate at once
    logger.info("API token ready (%s; value not logged).", "env SALEFOX_API_TOKEN" if os.environ.get("SALEFOX_API_TOKEN") else TOKEN_FILE)
    del token

    CORS(app, resources={r"/api/*": {"origins": sorted(allowed_origins())}}, supports_credentials=True,
         allow_headers=["Content-Type", HEADER])

    @app.before_request
    def _guard():
        host = (request.host or "").lower()
        if host not in allowed_hosts():
            return jsonify({"error": "Host not allowed."}), 421
        path = request.path
        origin = request.headers.get("Origin")
        # 9 Dec 2026 (client over the tunnel): pages are served with Referrer-Policy: no-referrer, so the browser
        # sends the sign-in form with "Origin: null". /login needs the token anyway; accept that one case only.
        if origin == "null" and path == "/login" and request.method == "POST":
            origin = None
        if origin and origin.rstrip("/") not in allowed_origins():
            return jsonify({"error": "Cross-origin request refused."}), 403
        if request.method == "POST" and rate_limited(path, request.remote_addr or "?"):
            return jsonify({"error": "Too many requests; slow down."}), 429
        if path in PUBLIC_PATHS:
            return None
        if not path.startswith("/api/"):
            # login mode: the dashboard itself (pages and assets) needs a signed-in session too
            if (os.environ.get("SALEFOX_REQUIRE_LOGIN", "0") == "1" and request.method == "GET"
                    and not is_authenticated(request)):
                return redirect("/login")
            return None
        if request.method == "OPTIONS":
            return None
        user = current_user(request)
        if user is None:
            return jsonify({"error": "Authentication required."}), 401
        g.user = user
        if user["role"] != "admin" and any(path.startswith(p) or p in path for p in ADMIN_ONLY):
            return jsonify({"error": "Only the admin can do this."}), 403
        return None

    @app.after_request
    def _headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        # Dashboard page: hand out the session cookie in local mode (same-origin only; HttpOnly + Strict).
        if (request.method == "GET" and not request.path.startswith("/api/")
                and response.mimetype == "text/html"
                and os.environ.get("SALEFOX_REQUIRE_LOGIN", "0") != "1"
                and request.cookies.get(COOKIE) != session_value()):
            response.set_cookie(COOKIE, session_value(), httponly=True, samesite="Strict",
                                secure=request.is_secure, path="/")
        return response

    @app.route("/login", methods=["GET", "POST"])
    def _login():
        if request.method == "GET":
            return LOGIN_PAGE
        body = request.get_json(silent=True) or {}
        sent = (request.form.get("token") or body.get("token") or "").strip()
        username = (request.form.get("username") or body.get("username") or "").strip().lower()
        password = request.form.get("password") or body.get("password") or ""
        if sent:
            if not hmac.compare_digest(sent, get_token()):
                return jsonify({"error": "Wrong key."}), 401
            value = session_value()
        elif username and password:
            import users
            user = users.verify(username, password)
            if not user:
                return jsonify({"error": "Wrong username or password."}), 401
            value = user_session_value(user["username"])
        else:
            return jsonify({"error": "Enter your username and password (or the admin key)."}), 400
        resp = make_response(redirect("/"))
        resp.set_cookie(COOKIE, value, httponly=True, samesite="Strict", secure=request.is_secure, path="/")
        return resp

    @app.get("/api/me")
    def _me():
        return jsonify(g.user)

    @app.post("/api/logout")
    def _logout():
        resp = make_response(jsonify({"status": "signed out"}))
        resp.delete_cookie(COOKIE, path="/")
        return resp

    @app.errorhandler(Exception)
    def _error(exc):
        from werkzeug.exceptions import HTTPException
        if isinstance(exc, HTTPException):
            return jsonify({"error": exc.description or exc.name}), exc.code
        request_id = uuid.uuid4().hex[:12]
        logger.exception("Unhandled error %s on %s %s", request_id, request.method, request.path)
        return jsonify({"error": "Internal error.", "request_id": request_id}), 500


def auth_headers() -> dict:
    """For local scripts: headers carrying the API token."""
    return {HEADER: get_token()}


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "rotate":
        rotate_token()
        print(f"New token written to {TOKEN_FILE} (old token and all dashboard sessions revoked). Restart the app.")
    else:
        get_token()
        print(f"Token file: {TOKEN_FILE}")
