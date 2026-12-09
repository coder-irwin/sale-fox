#!/usr/bin/env python3
"""Plug-and-play client setup (9 Dec 2026).

The client's details go into ONE local file, tools/client_setup.json (template: tools/client_setup.example.json;
never committed or published). This tool checks it and, without --check, writes them where the app reads them:

  accounts      -> ecommerce-gateway/sale-fox-backend-main/accounts.json   (login IDs, labels, GSTIN, business names)
  cards         -> ecommerce-gateway/sale-fox-backend-main/cards.local.json (label + last 4 only; the test cards are kept;
                   full card details are never written by this tool: add them to that file yourself if you want the
                   app to type a card that is not saved on the store)
  net banking   -> default bank for the order window (accounts.json "_defaults")
  email         -> tools/mail.env (SMTP for order and price-drop emails)

Usage:  .venv/bin/python tools/apply_setup.py --check      (validate + readiness grid, writes nothing)
        .venv/bin/python tools/apply_setup.py              (validate, back up, write, grid)
        .venv/bin/python tools/apply_setup.py --file other.json
Restart the app afterwards (tools/run_app.sh or tools/share_tunnel.sh) so it reads the new files.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "ecommerce-gateway" / "sale-fox-backend-main"
sys.path.insert(0, str(BACKEND / "automation"))

from accounts import EMAIL_RE, MAX_ACCOUNTS, PHONE_RE, is_valid_gst, normalize_gst  # noqa: E402

STORES = ("amazon", "flipkart", "jiomart", "croma", "reliance")
STORE_NAMES = {"amazon": "Amazon", "flipkart": "Flipkart", "jiomart": "JioMart", "croma": "Croma", "reliance": "Reliance"}
COD_STORES = {"amazon", "flipkart", "jiomart"}            # Croma: no COD; Reliance: none on low-value items
GST_AT_CHECKOUT = {"flipkart", "jiomart", "croma", "reliance"}  # Amazon: Amazon Business accounts only
SECRET_KEYS = re.compile(r"^(number|card_number|cvv|cvc|pin|otp|password|passcode|expiry)$", re.I)
DEFAULT_SETUP = ROOT / "tools" / "client_setup.json"
ACCOUNTS = BACKEND / "accounts.json"
CARDS = BACKEND / "cards.local.json"
TEST_CARDS = BACKEND / "dummy_cards.json"
MAIL = ROOT / "tools" / "mail.env"


class SetupError(ValueError):
    pass


def _secret_paths(node, path="") -> list[str]:
    found = []
    if isinstance(node, dict):
        for k, v in node.items():
            here = f"{path}.{k}" if path else k
            if SECRET_KEYS.match(str(k)) and v not in ("", None):
                found.append(here)
            found += _secret_paths(v, here)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            found += _secret_paths(v, f"{path}[{i}]")
    return found


def validate(setup: dict) -> tuple[dict, list[str], list[str]]:
    """Return (clean setup, errors, warnings). Errors block applying; warnings are shown."""
    errors, warnings = [], []
    secrets = _secret_paths(setup)
    if secrets:
        errors.append("Remove secret values from the setup file (full card numbers / CVV / PIN / OTP / passwords "
                      f"never go here): {', '.join(secrets)}. The email app password is the only exception "
                      "(email.smtp_app_password).")
    clean = {"accounts": {}, "cards": [], "netbanking": "", "upi_id": "", "email": {}}

    accounts = setup.get("accounts") or {}
    if not isinstance(accounts, dict):
        errors.append("accounts must be an object keyed by store.")
        accounts = {}
    for store, entries in accounts.items():
        if str(store).startswith("_"):
            continue
        key = str(store).strip().lower()
        if key not in STORES:
            errors.append(f"accounts: unknown store '{store}' (use {', '.join(STORES)}).")
            continue
        seen, rows = set(), []
        for i, e in enumerate(entries or []):
            where = f"accounts.{key}[{i}]"
            if not isinstance(e, dict):
                errors.append(f"{where} must be an object.")
                continue
            try:
                n = int(e.get("account", i + 1))
            except (TypeError, ValueError):
                errors.append(f"{where}: account must be a number 1-{MAX_ACCOUNTS}.")
                continue
            if not 1 <= n <= MAX_ACCOUNTS:
                errors.append(f"{where}: account must be 1-{MAX_ACCOUNTS}.")
                continue
            if n in seen:
                errors.append(f"{where}: profile {n} is listed twice.")
                continue
            seen.add(n)
            login = str(e.get("login") or e.get("email") or "").strip()
            if login and not (EMAIL_RE.match(login) or PHONE_RE.match(re.sub(r"[\s-]", "", login))):
                errors.append(f"{where}: login '{login}' must be an email or a 10-digit mobile number.")
            if not login:
                warnings.append(f"{STORE_NAMES[key]} profile {n}: no login ID (the store's browser profile must already be signed in).")
            gst = normalize_gst(e.get("gstin") or e.get("gst_number"))
            name = str(e.get("business_name") or e.get("gst_business_name") or "").strip()
            if gst and not is_valid_gst(gst):
                errors.append(f"{where}: GSTIN '{gst}' is not valid (format or check digit).")
            if gst and not name:
                warnings.append(f"{STORE_NAMES[key]} profile {n}: GSTIN without business name (Flipkart asks for it; stores check it).")
            biz = bool(e.get("amazon_business"))
            if key == "amazon" and gst and not biz:
                warnings.append(f"Amazon profile {n}: a GSTIN is set but amazon_business is false; Amazon gives GST "
                                "invoices only on Amazon Business accounts.")
            rows.append({"account": n, "label": str(e.get("label") or f"{STORE_NAMES[key]} ID {n}").strip(),
                         "email": login, "gst_number": gst, "gst_business_name": name, "amazon_business": biz})
        if rows:  # an empty list means "leave this store as it is"
            clean["accounts"][key] = sorted(rows, key=lambda r: r["account"])

    for i, c in enumerate(setup.get("cards") or []):
        where = f"cards[{i}]"
        if not isinstance(c, dict):
            errors.append(f"{where} must be an object.")
            continue
        last4 = re.sub(r"\D", "", str(c.get("last4", "")))
        if len(last4) != 4:
            errors.append(f"{where}: last4 must be the card's last 4 digits.")
            continue
        saved_on = c.get("saved_on") or {}
        if isinstance(saved_on, list):  # ["amazon", "flipkart"] = profile 1 on each
            saved_on = {s: [1] for s in saved_on}
        clean_saved = {}
        for s, profiles in saved_on.items():
            s = str(s).lower()
            if s not in STORES:
                errors.append(f"{where}: saved_on has unknown store '{s}'.")
                continue
            clean_saved[s] = sorted({int(p) for p in (profiles or [1]) if str(p).isdigit() and 1 <= int(p) <= MAX_ACCOUNTS})
        if not clean_saved:
            warnings.append(f"Card ••{last4}: saved_on is empty. The app can pay with it only where it is saved on the "
                            "store account (or with full details you add to cards.local.json yourself).")
        clean["cards"].append({"label": str(c.get("label") or f"Card {last4}")[:60], "last4": last4,
                               "bank": str(c.get("bank") or "").strip(), "brand": str(c.get("network") or "Card")[:20],
                               "emi": bool(c.get("emi")), "saved_on": clean_saved})

    bank = str((setup.get("netbanking") or {}).get("bank") or "").strip()
    if bank and not 2 <= len(bank) <= 40:
        errors.append("netbanking.bank must be a bank name such as 'HDFC Bank'.")
    clean["netbanking"] = bank
    upi = str((setup.get("upi") or {}).get("upi_id") or "").strip()
    if upi and not re.fullmatch(r"[\w.\-]{2,64}@[A-Za-z][\w]{1,32}", upi):
        errors.append("upi.upi_id must look like name@bank (or leave it empty to pay by QR).")
    clean["upi_id"] = upi

    mail = setup.get("email") or {}
    to = str(mail.get("notify_to") or "").strip()
    if to:
        if not EMAIL_RE.match(to):
            errors.append("email.notify_to must be an email address.")
        missing = [k for k in ("smtp_host", "smtp_user", "smtp_app_password") if not str(mail.get(k) or "").strip()]
        if missing:
            warnings.append(f"email: notify_to is set but {', '.join(missing)} is empty; emails will not be sent.")
        try:
            port = int(mail.get("smtp_port") or 587)
        except (TypeError, ValueError):
            errors.append("email.smtp_port must be a number (587 for Gmail).")
            port = 587
        clean["email"] = {"AUTOMATION_NOTIFICATION_EMAIL": to, "SMTP_HOST": str(mail.get("smtp_host") or "").strip(),
                          "SMTP_PORT": str(port), "SMTP_USER": str(mail.get("smtp_user") or "").strip(),
                          "SMTP_PASS": str(mail.get("smtp_app_password") or "").strip()}
    return clean, errors, warnings


def readiness(clean: dict, existing_accounts: dict) -> list[str]:
    """One line per store: what can be tested with these details."""
    lines = [f"{'Store':<9} {'Profiles':<9} {'COD':<5} {'UPI QR':<7} {'Card':<22} {'Net banking':<12} {'GST':<24}"]
    for s in STORES:
        rows = clean["accounts"].get(s) or existing_accounts.get(s) or []
        profiles = len(rows)
        cards = [c for c in clean["cards"] if s in c["saved_on"]]
        card = (", ".join(f"••{c['last4']} (p{','.join(map(str, c['saved_on'][s]))})" for c in cards)
                if cards else "needs a saved card")
        gst_rows = [r for r in rows if r.get("gst_number")]
        if s == "amazon":
            gst = "ready (Business)" if any(r.get("amazon_business") and r.get("gst_number") for r in rows) \
                else "needs Amazon Business"
        elif s == "reliance":
            gst = "store's GST check is down" if gst_rows else "needs GSTIN"
        else:
            gst = f"ready ({len(gst_rows)} profile(s))" if gst_rows else "needs GSTIN"
        nb = clean["netbanking"] or "choose in window"
        lines.append(f"{STORE_NAMES[s]:<9} {profiles:<9} {'yes' if s in COD_STORES else 'no':<5} {'yes':<7} "
                     f"{card[:22]:<22} {nb[:12]:<12} {gst:<24}")
    lines.append(f"Email alerts: {'ready' if clean['email'].get('SMTP_PASS') else 'not set'}   "
                 f"UPI: QR on every store{' + ID ' + clean['upi_id'] if clean['upi_id'] else ''}")
    return lines


def _backup(path: Path) -> None:
    if path.exists():
        shutil.copy2(path, path.with_name(path.name + f".bak-{datetime.now():%Y%m%d-%H%M%S}"))


def apply(clean: dict) -> list[str]:
    done = []
    data = json.loads(ACCOUNTS.read_text(encoding="utf-8")) if ACCOUNTS.exists() else {}
    registry = dict(data.get("_gst_registry") or {})
    for store, rows in clean["accounts"].items():
        data[store] = [{k: v for k, v in r.items() if k != "amazon_business" or store == "amazon"} for r in rows]
        for r in rows:
            if r["gst_number"] and r["gst_business_name"]:
                registry[r["gst_number"]] = r["gst_business_name"]
    if registry:
        data["_gst_registry"] = registry
    if clean["netbanking"] or clean["upi_id"]:
        data["_defaults"] = {**(data.get("_defaults") or {}), "netbanking_bank": clean["netbanking"],
                             "upi_id": clean["upi_id"]}
    _backup(ACCOUNTS)
    ACCOUNTS.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    done.append(f"accounts.json: {sum(len(v) for v in clean['accounts'].values())} profile(s) written")

    if clean["cards"]:
        current = json.loads(CARDS.read_text(encoding="utf-8")) if CARDS.exists() else \
            json.loads(TEST_CARDS.read_text(encoding="utf-8"))
        keep = [c for c in current if c.get("test") or re.sub(r"\D", "", str(c.get("number", "")))]  # test + owner's full
        by_last4 = {re.sub(r"\D", "", str(c.get("number", "")))[-4:] for c in keep}
        for c in clean["cards"]:
            if c["last4"] not in by_last4:  # a full-details card the owner added keeps priority
                keep.append(c)
        _backup(CARDS)
        CARDS.write_text(json.dumps(keep, indent=2) + "\n", encoding="utf-8")
        CARDS.chmod(0o600)
        done.append(f"cards.local.json: {len(clean['cards'])} client card(s) as label + last 4 (+ test cards)")

    if clean["email"]:
        _backup(MAIL)
        MAIL.write_text("".join(f"{k}={v}\n" for k, v in clean["email"].items()), encoding="utf-8")
        MAIL.chmod(0o600)
        done.append("tools/mail.env: email settings written")
    return done


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--file", default=str(DEFAULT_SETUP))
    ap.add_argument("--check", action="store_true", help="validate and show readiness, write nothing")
    args = ap.parse_args(argv)
    path = Path(args.file)
    if not path.exists():
        print(f"{path} not found. Copy tools/client_setup.example.json to tools/client_setup.json and fill it in.")
        return 2
    try:
        setup = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"{path.name} is not valid JSON: {exc}")
        return 2
    clean, errors, warnings = validate(setup)
    for w in warnings:
        print("warning:", w)
    for e in errors:
        print("ERROR:  ", e)
    existing = json.loads(ACCOUNTS.read_text(encoding="utf-8")) if ACCOUNTS.exists() else {}
    print()
    print("\n".join(readiness(clean, existing)))
    if errors:
        print(f"\n{len(errors)} error(s): nothing was written.")
        return 1
    if args.check:
        print("\nCheck only: nothing was written. Run without --check to apply.")
        return 0
    print()
    for line in apply(clean):
        print("written:", line)
    print("Restart the app (tools/run_app.sh or tools/share_tunnel.sh) so it reads the new settings.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
