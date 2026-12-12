"""Phase 0 - account setup from the dashboard (9 Dec 2026).

A new person sets up every store account in the app itself (Setup page), no files or commands:
  * profiles per store: label, login ID (email / mobile), GSTIN + business name, Amazon Business;
  * sign in: the store profile's window opens on the second screen at the store's own sign-in page; the person types
    the password / OTP there (the app never types passwords). The app notices when the profile is signed in;
  * cards: label + last 4 + on which store profiles the card is saved (no card numbers, CVV, PIN);
  * payment defaults (net-banking bank, UPI ID) and email alerts (SMTP), with a test email.

Written files are the ones the app already reads: accounts.json, cards.local.json (0600), tools/mail.env (0600).
Every write keeps a timestamped backup. tools/apply_setup.py does the same from one JSON file.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

from accounts import EMAIL_RE, MAX_ACCOUNTS, PHONE_RE, accounts_file, is_valid_gst, normalize_gst

logger = logging.getLogger("account-setup")
BACKEND = Path(__file__).resolve().parent
PROJECT = BACKEND.parents[1]
CARDS_LOCAL = BACKEND / "cards.local.json"
TEST_CARDS = BACKEND / "dummy_cards.json"
SIGNIN_FILE = BACKEND / "data" / "signin_status.json"
_lock = threading.Lock()
_watchers: Dict[str, threading.Thread] = {}

STORES = ("amazon", "flipkart", "jiomart", "croma", "reliance")
STORE_NAMES = {"amazon": "Amazon", "flipkart": "Flipkart", "jiomart": "JioMart", "croma": "Croma",
               "reliance": "Reliance Digital"}

# What each store needs, as seen live 6-9 Dec 2026 (STORE_INTEGRATIONS.md / KNOWN_ISSUES.md).
GUIDES: Dict[str, Dict[str, Any]] = {
    "amazon": {
        "login": "Email or mobile number + Amazon password (sometimes an OTP). You type the password in the window; the app never does.",
        "login_id": "email or mobile",
        "gst": "GST invoices only on an Amazon Business account: tick 'Amazon Business' for such a profile.",
        "cards": "Save the card once in Your Account → Your Payments (or tick 'Save card' at the first card payment).",
        "cards_url": "https://www.amazon.in/cpe/yourpayments/wallet",
        "cod": "Cash on Delivery on many items (₹ fee). One COD order of the same item per account in a bulk.",
        "tips": ["Use one mobile number per Amazon account.",
                 "Keep the delivery address ([client locality]) as the default address."],
    },
    "flipkart": {
        "login": "Mobile number or email + OTP. The OTP arrives on that phone / mailbox; type it in the window (or in the app when asked).",
        "login_id": "mobile or email",
        "gst": "'Use GST invoice' at checkout with the GSTIN and the registered business name.",
        "cards": "Saved during the first card payment ('Save card'), then under Account → Saved Cards.",
        "cards_url": "https://www.flipkart.com/account/carddetails",
        "cod": "COD on most items; UPI is 'Unavailable' above about ₹1 lakh and COD is off for some phones.",
        "tips": [f"Up to {MAX_ACCOUNTS} profiles per store for bulk rotation.",
                 "Set the default address to the delivery PIN (110058)."],
    },
    "jiomart": {
        "login": "Mobile number + OTP.",
        "login_id": "mobile",
        "gst": "'Add GSTIN' in the cart; JioMart checks it against the GST register (business name, Active).",
        "cards": "Saved on JioOnePay at the first card payment ('Save card').",
        "cards_url": "",
        "cod": "COD on the cart; safest at 1 unit per order. Some items are limited per customer.",
        "tips": ["A GSTIN stays on the JioMart cart; the app removes it for orders without GST."],
    },
    "croma": {
        "login": "Mobile number + OTP.",
        "login_id": "mobile",
        "gst": "GST number at checkout.",
        "cards": "Saved in Croma's payment page (Juspay) at the first card payment ('Save card').",
        "cards_url": "",
        "cod": "No Cash on Delivery. 1 unit per order (the cart has no quantity control).",
        "tips": ["Stock is checked for the delivery PIN (110058)."],
    },
    "reliance": {
        "login": "Mobile number + OTP (Reliance limits OTPs per number per day: if blocked, try again tomorrow).",
        "login_id": "mobile",
        "gst": "Reliance's GST check failed for every GSTIN on 8-9 Dec; GST orders stop before payment until it works.",
        "cards": "The card form appears only after 'Pay Now'; tick 'Save card' at the first card payment.",
        "cards_url": "",
        "cod": "No COD on low-value items.",
        "tips": ["Each profile needs its own mobile number."],
    },
}

# Pages that need a signed-in account; signed-out profiles are sent to a URL containing the hint (order tracking).
ACCOUNT_PAGES = {"amazon": "https://www.amazon.in/gp/css/order-history",
                 "flipkart": "https://www.flipkart.com/account/orders",
                 "jiomart": "https://www.jiomart.com/profile/orders",
                 "croma": "https://www.croma.com/my-account/orders",
                 "reliance": "https://www.reliancedigital.in/c/order/tracking?orderTab=10&oldOrderTab=1"}
SIGNED_OUT_HINTS = {"amazon": ("/ap/signin", "signin"), "flipkart": ("login",), "jiomart": ("login",),
                    "croma": ("login",), "reliance": ("login",)}
# 9 Dec 2026 live: Amazon "Your Orders", JioMart "My Account", Flipkart "ORDER STATUS" / "Search Orders", Croma "MY ORDERS"
# (also run together: "My AccountMy Orders") / "No order history available".
_SIGNED_IN_TEXT = re.compile(r"(your orders|my orders|order history|order status|search orders|orders placed|"
                             r"track (your )?order|my account)", re.I)
_LOGIN_FORM_JS = """
const vis = e => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
return [...document.querySelectorAll('input')].some(e => vis(e) &&
  (e.type === 'password' || /mobile|phone|otp|username/i.test([e.name, e.id, e.placeholder,
   e.getAttribute('aria-label'), e.autocomplete].join(' '))));  // not "email": Croma's footer newsletter box
"""


# Reliance keeps signed-out visitors on its orders page (with "My Account" in its menu); the header then shows
# "Login" where a signed-in profile shows "User" (9 Dec 2026, both seen live).
_LOGIN_LINK_JS = """
const vis = e => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
return [...document.querySelectorAll('a, button, span, div, p')].some(e => vis(e) && e.children.length === 0 &&
  /^(login|log in|sign in)$/i.test((e.innerText || '').trim()));
"""
LOGIN_LINK_STORES = {"reliance"}


class SetupError(ValueError):
    pass


# ---------------------------------------------------------------- validation (shared with tools/apply_setup.py)
def validate_profiles(store: str, rows: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[str], List[str]]:
    """Clean profile rows for one store -> (rows, errors, warnings)."""
    errors, warnings, clean, seen = [], [], [], set()
    name = STORE_NAMES.get(store, store)
    if store not in STORES:
        return [], [f"Unknown store '{store}'."], []
    for i, e in enumerate(rows or []):
        if not isinstance(e, dict):
            errors.append(f"{name} row {i + 1} must be an object.")
            continue
        try:
            n = int(e.get("account", i + 1))
        except (TypeError, ValueError):
            errors.append(f"{name} row {i + 1}: profile must be a number 1-{MAX_ACCOUNTS}.")
            continue
        if not 1 <= n <= MAX_ACCOUNTS:
            errors.append(f"{name} row {i + 1}: profile must be 1-{MAX_ACCOUNTS}.")
            continue
        if n in seen:
            errors.append(f"{name}: profile {n} is listed twice.")
            continue
        seen.add(n)
        login = str(e.get("login") or e.get("email") or "").strip()
        if login and not (EMAIL_RE.match(login) or PHONE_RE.match(re.sub(r"[\s-]", "", login))):
            errors.append(f"{name} profile {n}: login '{login}' must be an email or a 10-digit mobile number.")
        gst = normalize_gst(e.get("gstin") or e.get("gst_number"))
        business = str(e.get("business_name") or e.get("gst_business_name") or "").strip()[:120]
        if gst and not is_valid_gst(gst):
            errors.append(f"{name} profile {n}: GSTIN '{gst}' is not valid (format or check digit).")
        if gst and not business:
            warnings.append(f"{name} profile {n}: add the registered business name for the GSTIN.")
        amazon_business = bool(e.get("amazon_business")) and store == "amazon"
        if store == "amazon" and gst and not amazon_business:
            warnings.append(f"Amazon profile {n}: GST invoices need an Amazon Business account.")
        row = {"account": n, "label": str(e.get("label") or f"{name} ID {n}").strip()[:60], "email": login,
               "gst_number": gst, "gst_business_name": business}
        if store == "amazon":
            row["amazon_business"] = amazon_business
        clean.append(row)
    return sorted(clean, key=lambda r: r["account"]), errors, warnings


def validate_cards(cards: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[str]]:
    errors, clean = [], []
    for i, c in enumerate(cards or []):
        if not isinstance(c, dict):
            errors.append(f"Card {i + 1} must be an object.")
            continue
        if any(str(c.get(k) or "").strip() for k in ("number", "card_number", "cvv", "cvc", "pin", "otp", "expiry")):
            errors.append(f"Card {i + 1}: only the last 4 digits are kept here; never the card number, expiry, CVV or PIN.")
            continue
        last4 = re.sub(r"\D", "", str(c.get("last4", "")))
        if len(last4) != 4:
            errors.append(f"Card {i + 1}: enter the card's last 4 digits.")
            continue
        saved_on = c.get("saved_on") or {}
        if isinstance(saved_on, list):
            saved_on = {s: [1] for s in saved_on}
        clean_saved = {}
        for s, profiles in (saved_on.items() if isinstance(saved_on, dict) else []):
            s = str(s).lower()
            if s not in STORES:
                errors.append(f"Card ••{last4}: unknown store '{s}'.")
                continue
            ps = sorted({int(p) for p in (profiles or []) if str(p).isdigit() and 1 <= int(p) <= MAX_ACCOUNTS})
            if ps:
                clean_saved[s] = ps
        clean.append({"label": str(c.get("label") or f"Card {last4}").strip()[:60], "last4": last4,
                      "bank": str(c.get("bank") or "").strip()[:40], "brand": str(c.get("network") or c.get("brand") or "Card")[:20],
                      "emi": bool(c.get("emi")), "saved_on": clean_saved})
    if len({c["last4"] for c in clean}) != len(clean):
        errors.append("Two cards have the same last 4 digits; give each card once.")
    return clean, errors


# ---------------------------------------------------------------- files
def _backup(path: Path) -> None:
    if path.exists():
        shutil.copy2(path, path.with_name(path.name + f".bak-{datetime.now():%Y%m%d-%H%M%S}"))


def _read_accounts_raw() -> Dict[str, Any]:
    path = accounts_file()
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _write_accounts_raw(data: Dict[str, Any]) -> None:
    path = accounts_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    _backup(path)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def owner_of(store: str, account: int) -> str:
    for entry in (_read_accounts_raw().get(store) or []):
        if isinstance(entry, dict) and int(entry.get("account", 0) or 0) == int(account):
            return str(entry.get("owner") or "admin").lower()
    return ""


def require_owner(store: str, account: int, user: Dict[str, Any] | None) -> None:
    """Clients may only use their own store accounts (the admin may use every account)."""
    if not user or user.get("role") == "admin":
        return
    if owner_of(store, account) != user.get("username"):
        raise PermissionError(f"{STORE_NAMES.get(store, store)} profile {account} belongs to another user.")


def save_profiles(store: str, rows: List[Dict[str, Any]], user: Dict[str, Any] | None = None) -> Dict[str, Any]:
    clean, errors, warnings = validate_profiles(store, rows)
    if errors:
        raise SetupError("; ".join(errors))
    is_admin = not user or user.get("role") == "admin"
    with _lock:
        data = _read_accounts_raw()
        existing = [e for e in (data.get(store) or []) if isinstance(e, dict)]
        owners = {int(e.get("account", 0) or 0): str(e.get("owner") or "admin").lower() for e in existing}
        if is_admin:
            for r in clean:  # the admin keeps each account's owner (changed on the Admin page)
                r["owner"] = owners.get(r["account"], "admin")
        else:
            me = user["username"]
            others = [{**e, "owner": str(e.get("owner") or "admin").lower()} for e in existing
                      if str(e.get("owner") or "admin").lower() != me]
            taken = {int(e.get("account", 0) or 0) for e in others}
            clash = [r["account"] for r in clean if r["account"] in taken]
            if clash:
                raise SetupError(f"Profile {', '.join(map(str, clash))} is already used by another user; pick a free number (1-{MAX_ACCOUNTS}).")
            for r in clean:
                r["owner"] = me
            clean = sorted(others + clean, key=lambda r: int(r.get("account", 0) or 0))
        data[store] = clean
        registry = dict(data.get("_gst_registry") or {})
        for r in clean:  # other users' rows come straight from the file and may lack these keys
            if r.get("gst_number") and r.get("gst_business_name"):
                registry[r["gst_number"]] = r["gst_business_name"]
        if registry:
            data["_gst_registry"] = registry
        _write_accounts_raw(data)
    return {"saved": len(clean), "warnings": warnings}


def cards_path() -> Path:
    return Path(os.environ.get("AUTOMATION_CARDS_FILE") or CARDS_LOCAL)


def list_cards() -> List[Dict[str, Any]]:
    path = cards_path()
    if not path.exists():
        return []
    out = []
    for c in json.loads(path.read_text(encoding="utf-8")):
        if c.get("test"):
            continue
        number = re.sub(r"\D", "", str(c.get("number", "")))
        out.append({"label": c.get("label", ""), "last4": number[-4:] if number else str(c.get("last4", ""))[-4:],
                    "bank": c.get("bank", ""), "network": c.get("brand", ""), "emi": bool(c.get("emi")),
                    "saved_on": c.get("saved_on") or {}, "full_details": bool(number)})
    return out


def save_cards(cards: List[Dict[str, Any]]) -> Dict[str, Any]:
    clean, errors = validate_cards(cards)
    if errors:
        raise SetupError("; ".join(errors))
    with _lock:
        source = cards_path() if cards_path().exists() else TEST_CARDS
        current = json.loads(source.read_text(encoding="utf-8")) if source.exists() else []
        keep = [c for c in current if c.get("test")]
        owner_full = {re.sub(r"\D", "", str(c.get("number", "")))[-4:]: c for c in current
                      if not c.get("test") and re.sub(r"\D", "", str(c.get("number", "")))}
        for c in clean:
            if c["last4"] in owner_full:  # the owner's full-details card stays; its labels / saved_on are updated
                keep.append({**owner_full[c["last4"]], **{k: v for k, v in c.items() if k != "last4"}})
            else:
                keep.append(c)
        _backup(CARDS_LOCAL)
        CARDS_LOCAL.write_text(json.dumps(keep, indent=2) + "\n", encoding="utf-8")
        CARDS_LOCAL.chmod(0o600)
        os.environ["AUTOMATION_CARDS_FILE"] = str(CARDS_LOCAL)  # live now; tools/run_app.sh picks it on restart
    return {"saved": len(clean)}


def save_defaults(netbanking_bank: str = "", upi_id: str = "") -> Dict[str, str]:
    bank = " ".join(str(netbanking_bank or "").split())[:40]
    upi = str(upi_id or "").strip()
    if upi and not re.fullmatch(r"[\w.\-]{2,64}@[A-Za-z][\w]{1,32}", upi):
        raise SetupError("The UPI ID must look like name@bank (or leave it empty to pay by QR).")
    with _lock:
        data = _read_accounts_raw()
        data["_defaults"] = {**(data.get("_defaults") or {}), "netbanking_bank": bank, "upi_id": upi}
        _write_accounts_raw(data)
    return {"netbanking_bank": bank, "upi_id": upi}


def mail_env_path() -> Path:
    return Path(os.environ.get("SALEFOX_MAIL_ENV") or PROJECT / "tools" / "mail.env")


def save_email(notify_to: str, smtp_host: str, smtp_port: Any, smtp_user: str, smtp_app_password: str = "") -> Dict[str, Any]:
    to = str(notify_to or "").strip()
    if not EMAIL_RE.match(to):
        raise SetupError("Enter the email address that should receive the alerts.")
    host, user = str(smtp_host or "").strip(), str(smtp_user or "").strip()
    if not host or not user:
        raise SetupError("Enter the SMTP server and user (for Gmail: smtp.gmail.com and the Gmail address).")
    try:
        port = int(smtp_port or 587)
    except (TypeError, ValueError):
        raise SetupError("The SMTP port must be a number (587 for Gmail).")
    password = str(smtp_app_password or "").strip() or os.environ.get("SMTP_PASS", "")  # empty = keep the current one
    if not password:
        raise SetupError("Enter the app password (Gmail: Google Account → Security → App passwords).")
    values = {"AUTOMATION_NOTIFICATION_EMAIL": to, "SMTP_HOST": host, "SMTP_PORT": str(port), "SMTP_USER": user,
              "SMTP_PASS": password}
    with _lock:
        path = mail_env_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        _backup(path)
        path.write_text("".join(f"{k}={v}\n" for k, v in values.items()), encoding="utf-8")
        path.chmod(0o600)
        os.environ.update(values)  # live now; tools/run_app.sh loads mail.env on restart
    return {"configured": True}


# ---------------------------------------------------------------- sign-in
def _signin_all() -> Dict[str, Dict[str, Any]]:
    try:
        return json.loads(SIGNIN_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _set_signin(store: str, account: int, **fields) -> None:
    with _lock:
        data = _signin_all()
        key = f"{store}:{account}"
        data[key] = {**data.get(key, {}), **fields, "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        SIGNIN_FILE.parent.mkdir(parents=True, exist_ok=True)
        SIGNIN_FILE.write_text(json.dumps(data, indent=1), encoding="utf-8")


def signin_state(store: str, account: int) -> Dict[str, Any]:
    return _signin_all().get(f"{store}:{account}", {})


def page_signed_in(store: str, url: str, text: str, login_form: bool, login_link: bool = False) -> bool:
    """Signed in = the account page stayed (no sign-in redirect), shows account content and no login form."""
    low = (url or "").lower()
    if any(h in low for h in SIGNED_OUT_HINTS[store]):
        return False
    if store in LOGIN_LINK_STORES and login_link:
        return False
    return bool(_SIGNED_IN_TEXT.search(text or "")) and not login_form


def _engine_free(store: str):
    from unified_automation import ACTIVE_RUN_STATUSES, bulk_batch_active, get_engine
    engine = get_engine(store)
    with engine.lock:
        if engine.state.get("status") in ACTIVE_RUN_STATUSES or bulk_batch_active(engine):
            raise RuntimeError(f"A {STORE_NAMES[store]} checkout is running; try again when it has finished.")
    return engine


def _read_page(driver) -> Tuple[str, str, bool, bool]:
    url = driver.current_url or ""
    try:
        text = driver.execute_script("return document.body ? document.body.innerText.slice(0, 20000) : ''") or ""
        form = bool(driver.execute_script(_LOGIN_FORM_JS))
        link = bool(driver.execute_script(_LOGIN_LINK_JS))
    except Exception:  # noqa: BLE001
        text, form, link = "", False, False
    return url, text, form, link


def check_signin(store: str, account: int) -> Dict[str, Any]:
    """Open the account page in the profile (hidden window, or the open one) and record signed in / out."""
    if store not in STORES:
        raise SetupError(f"Unknown store '{store}'.")
    engine = _engine_free(store)
    driver = engine.driver if engine.driver is not None and engine.driver_account == account else \
        engine.launch_browser(account)
    driver.get(ACCOUNT_PAGES[store])
    signed = False
    for _ in range(8):  # redirects and late rendering
        time.sleep(1)
        url, text, form, link = _read_page(driver)
        signed = page_signed_in(store, url, text, form, link)
        if signed or any(h in url.lower() for h in SIGNED_OUT_HINTS[store]):
            break
    _set_signin(store, account, signed_in=signed, checked_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    return {"store": store, "account": account, "signed_in": signed}


def open_signin(store: str, account: int, url: str = "", watch_minutes: int = 15) -> Dict[str, Any]:
    """Open the profile's window on the second screen for the person to sign in; watch until signed in."""
    if store not in STORES:
        raise SetupError(f"Unknown store '{store}'.")
    if not 1 <= int(account) <= MAX_ACCOUNTS:
        raise SetupError(f"Profile must be 1-{MAX_ACCOUNTS}.")
    engine = _engine_free(store)
    if engine.driver is not None:  # reopen visibly
        try:
            engine.driver.quit()
        except Exception:  # noqa: BLE001
            pass
        engine.driver, engine.driver_account = None, None
    engine.show_browser = True
    target = url or ACCOUNT_PAGES[store]
    driver = engine.launch_browser(int(account), initial_url=target)
    engine.log(f"Setup: {STORE_NAMES[store]} profile {account} is open on the second screen. Sign in there "
               "(password / OTP typed by you); the app notices when you are signed in.", "HANDOFF")
    _set_signin(store, int(account), watching=True, signed_in=False)
    key = f"{store}:{account}"

    def watch():
        end = time.time() + watch_minutes * 60
        try:
            while time.time() < end:
                time.sleep(3)
                try:
                    url_now, text, form, link = _read_page(driver)
                except Exception:  # noqa: BLE001  (window closed)
                    break
                if page_signed_in(store, url_now, text, form, link):
                    _set_signin(store, int(account), signed_in=True, watching=False,
                                checked_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
                    engine.log(f"Setup: {STORE_NAMES[store]} profile {account} is signed in; the session is saved.", "SUCCESS")
                    return
                if not any(h in url_now.lower() for h in SIGNED_OUT_HINTS[store]) and "order" not in url_now.lower():
                    try:  # after the sign-in the store may land on its home page: look at the account page again
                        driver.get(ACCOUNT_PAGES[store])
                    except Exception:  # noqa: BLE001
                        break
        finally:
            if signin_state(store, int(account)).get("watching"):
                _set_signin(store, int(account), watching=False)
            _watchers.pop(key, None)

    if not (url and url != ACCOUNT_PAGES[store]):  # a cards page is opened only to look; no sign-in watch
        t = threading.Thread(target=watch, daemon=True)
        _watchers[key] = t
        t.start()
    return {"status": "opened", "store": store, "account": int(account), "url": target}


# ---------------------------------------------------------------- overview
def overview(user: Dict[str, Any] | None = None) -> Dict[str, Any]:
    from accounts import load_accounts, setup_defaults
    accounts = load_accounts()
    if user and user.get("role") != "admin":  # a client sees only their own store accounts
        accounts = {s: [r for r in rows if r.get("owner") == user.get("username")] for s, rows in accounts.items()}
    cards = list_cards()
    stores = {}
    for s in STORES:
        rows = accounts.get(s, [])
        signin = {r["account"]: signin_state(s, r["account"]) for r in rows}
        stores[s] = {
            "name": STORE_NAMES[s], "guide": GUIDES[s],
            "profiles": [{**r, "signin": signin.get(r["account"], {})} for r in rows],
            "cards": [c for c in cards if s in (c.get("saved_on") or {})],
        }
    to = os.environ.get("AUTOMATION_NOTIFICATION_EMAIL", "")
    email = {"configured": bool(to and os.environ.get("SMTP_HOST") and os.environ.get("SMTP_USER") and os.environ.get("SMTP_PASS")),
             "notify_to": to, "smtp_host": os.environ.get("SMTP_HOST", ""), "smtp_port": os.environ.get("SMTP_PORT", "587"),
             "smtp_user": os.environ.get("SMTP_USER", ""), "has_password": bool(os.environ.get("SMTP_PASS"))}
    steps = {
        "accounts": sum(1 for s in STORES if stores[s]["profiles"]),
        "signed_in": sum(1 for s in STORES for p in stores[s]["profiles"] if p["signin"].get("signed_in")),
        "profiles": sum(len(stores[s]["profiles"]) for s in STORES),
        "cards": len(cards),
        "defaults": bool(setup_defaults().get("netbanking_bank")),
        "email": email["configured"],
    }
    # On a server the store windows open on its virtual screen, seen through the remote view (11 Dec 2026, AWS)
    remote_view = os.environ.get("SALEFOX_REMOTE_VIEW_URL", "").strip()
    return {"stores": stores, "cards": cards, "defaults": setup_defaults(), "email": email, "progress": steps,
            "remote_view_url": remote_view, "role": (user or {}).get("role", "admin")}
