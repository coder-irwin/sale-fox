"""Dashboard users (11 Dec 2026): one admin (the owner) and client users with a username + password.

Passwords are stored only as salted PBKDF2-SHA256 hashes. The API token (security.py) still signs the admin in.
Clients see and use only their own store accounts (accounts.json "owner") and their own orders (orders.owner).
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from typing import Any, Dict, List, Optional

import db

USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,31}$")
ITERATIONS = 200_000


def _hash(password: str, salt: Optional[str] = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), ITERATIONS).hex()
    return f"pbkdf2${ITERATIONS}${salt}${digest}"


def _check(password: str, stored: str) -> bool:
    try:
        _, iterations, salt, digest = stored.split("$")
        again = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iterations)).hex()
    except ValueError:
        return False
    return hmac.compare_digest(again, digest)


def _valid_password(password: str) -> None:
    if len(password or "") < 8:
        raise ValueError("The password must have at least 8 characters.")


def create(username: str, password: str, role: str = "client") -> Dict[str, Any]:
    username = str(username or "").strip().lower()
    if not USERNAME_RE.match(username) or username == "admin":
        raise ValueError("Username: 3-32 lowercase letters, digits, '.', '_' or '-' (and not 'admin').")
    if role not in ("admin", "client"):
        raise ValueError("Role must be admin or client.")
    _valid_password(password)
    with db.transaction() as conn:
        if conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
            raise ValueError(f"User '{username}' already exists.")
        conn.execute("INSERT INTO users (username, role, pw_hash, created_at) VALUES (?, ?, ?, ?)",
                     (username, role, _hash(password), db.now()))
    db.audit("user_created", username, role, actor="admin")
    return {"username": username, "role": role}


def get(username: str) -> Optional[Dict[str, Any]]:
    with db.connection() as conn:
        row = conn.execute("SELECT username, role, created_at, disabled FROM users WHERE username = ?",
                           (str(username or "").lower(),)).fetchone()
    return dict(row) if row else None


def verify(username: str, password: str) -> Optional[Dict[str, Any]]:
    with db.connection() as conn:
        row = conn.execute("SELECT username, role, pw_hash, disabled FROM users WHERE username = ?",
                           (str(username or "").strip().lower(),)).fetchone()
    if not row or row["disabled"] or not _check(password or "", row["pw_hash"]):
        return None
    return {"username": row["username"], "role": row["role"]}


def list_users() -> List[Dict[str, Any]]:
    with db.connection() as conn:
        return [dict(r) for r in conn.execute("SELECT username, role, created_at, disabled FROM users ORDER BY username")]


def update(username: str, password: Optional[str] = None, disabled: Optional[bool] = None) -> Dict[str, Any]:
    user = get(username)
    if not user:
        raise ValueError(f"No user '{username}'.")
    with db.transaction() as conn:
        if password is not None:
            _valid_password(password)
            conn.execute("UPDATE users SET pw_hash = ? WHERE username = ?", (_hash(password), user["username"]))
        if disabled is not None:
            conn.execute("UPDATE users SET disabled = ? WHERE username = ?", (1 if disabled else 0, user["username"]))
    db.audit("user_updated", user["username"], ("password " if password else "") + (f"disabled={disabled}" if disabled is not None else ""),
             actor="admin")
    return get(user["username"])
