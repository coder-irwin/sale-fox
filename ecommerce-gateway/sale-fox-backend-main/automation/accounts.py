"""Per-store login IDs and GST numbers for the 5 browser profiles (account_1 … account_5).

Configured in a local JSON file (default: backend/accounts.json, override with
AUTOMATION_ACCOUNTS_FILE). Example:

{
  "flipkart": [
    {"account": 1, "label": "Flipkart ID 1", "email": "name@rediffmail.com", "gst_number": ""}
  ],
  "amazon": []
}

Passwords are NOT stored here: stores log in with an OTP sent to the email/phone.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List

BACKEND_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ACCOUNTS_FILE = BACKEND_ROOT / "accounts.json"
MAX_ACCOUNTS = 10  # 11 Dec 2026: 5 -> 10 (client brings more numbers; Flipkart had all 5 in use)

# Indian GSTIN: 2-digit state code, 10-char PAN, entity digit, 'Z', checksum character.
GSTIN_RE = re.compile(r"^[0-3][0-9][A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^(\+?91)?[6-9]\d{9}$")  # Indian mobile number as a login ID (OTP login)


def accounts_file() -> Path:
    return Path(os.environ.get("AUTOMATION_ACCOUNTS_FILE", str(DEFAULT_ACCOUNTS_FILE))).expanduser()


def normalize_gst(value: Any) -> str:
    return re.sub(r"\s+", "", str(value or "")).upper()


_GST_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gst_check_char(first14: str) -> str:
    """GSTIN check character (15th): weights 1,2,1,2..., each product folded as quotient+remainder base 36."""
    total = 0
    for index, char in enumerate(first14):
        value = _GST_CHARS.index(char) * (2 if index % 2 else 1)
        total += value // 36 + value % 36
    return _GST_CHARS[(36 - total % 36) % 36]


def is_valid_gst(value: str) -> bool:
    """Format (state code, PAN, entity, 'Z') AND the check character, so a mistyped GSTIN is caught."""
    gst = normalize_gst(value)
    return bool(GSTIN_RE.match(gst)) and gst_check_char(gst[:14]) == gst[14]


def load_accounts() -> Dict[str, List[Dict[str, Any]]]:
    """Read and validate the accounts file. A missing file means 'no IDs configured'."""
    path = accounts_file()
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} must contain a JSON object keyed by store.")

    result: Dict[str, List[Dict[str, Any]]] = {}
    for store, entries in data.items():
        if str(store).startswith("_"):
            continue  # allow "_comment" keys
        if not isinstance(entries, list):
            raise ValueError(f"{path.name}: '{store}' must be a list of accounts.")
        clean = []
        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                raise ValueError(f"{path.name}: {store} entry {index + 1} must be an object.")
            number = int(entry.get("account", index + 1))
            if not 1 <= number <= MAX_ACCOUNTS:
                raise ValueError(f"{path.name}: {store} account must be 1-{MAX_ACCOUNTS}, got {number}.")
            email = str(entry.get("email", "")).strip()
            if email and not (EMAIL_RE.match(email) or PHONE_RE.match(re.sub(r"[\s-]", "", email))):
                raise ValueError(f"{path.name}: {store} account {number} login must be an email or a 10-digit mobile number.")
            gst = normalize_gst(entry.get("gst_number"))
            if gst and not is_valid_gst(gst):
                raise ValueError(f"{path.name}: {store} account {number} has an invalid GST number '{gst}'.")
            clean.append({
                "account": number,
                "label": str(entry.get("label") or f"Profile {number}").strip(),
                "email": email,
                "gst_number": gst,
                # Legal business name registered with this GSTIN (Flipkart asks for it with 'Use GST Invoice').
                "gst_business_name": str(entry.get("gst_business_name", "")).strip(),
                # Dashboard user who owns this store account (11 Dec 2026); existing accounts belong to the admin.
                "owner": str(entry.get("owner") or "admin").strip().lower(),
            })
        result[str(store).strip().lower()] = clean
    return result


def account_for(store_key: str, account: int) -> Dict[str, Any]:
    """The configured ID for this store/profile, or {} if none is set."""
    for entry in load_accounts().get(store_key, []):
        if entry["account"] == account:
            return entry
    return {}


def profiles_for(store_key: str) -> List[Dict[str, Any]]:
    """Profile slots for the UI, filled with whatever is configured: 1-5 as always, more only when the store has a
    profile 6-10 set up (11 Dec 2026, MAX_ACCOUNTS 10), so the order window does not list empty slots up to 10."""
    configured = {entry["account"]: entry for entry in load_accounts().get(store_key, [])}
    shown = max([5] + list(configured))
    return [
        {
            "account": number,
            "label": configured.get(number, {}).get("label") or f"Profile {number}",
            "email": configured.get(number, {}).get("email", ""),
            "gst_number": configured.get(number, {}).get("gst_number", ""),
            "gst_business_name": configured.get(number, {}).get("gst_business_name", ""),
        }
        for number in range(1, min(shown, MAX_ACCOUNTS) + 1)
    ]


def setup_defaults() -> Dict[str, str]:
    """Order-window defaults from tools/apply_setup.py (accounts.json "_defaults"): net-banking bank, UPI ID."""
    path = accounts_file()
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    raw = data.get("_defaults") or {}
    return {k: str(raw.get(k) or "").strip()[:64] for k in ("netbanking_bank", "upi_id") if isinstance(raw, dict)}


def gst_registry() -> Dict[str, str]:
    """GSTIN -> legal business name, from accounts.json "_gst_registry" (used to fill the business name at checkout)."""
    path = accounts_file()
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    registry = data.get("_gst_registry") or {}
    clean = {}
    for gstin, name in registry.items():
        gstin = normalize_gst(gstin)
        if not is_valid_gst(gstin):
            raise ValueError(f"{path.name}: _gst_registry has an invalid GSTIN '{gstin}'.")
        clean[gstin] = str(name).strip()
    return clean
