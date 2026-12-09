#!/usr/bin/env python3
"""Guided client test session (9 Dec 2026): every store x payment method, one small real order each.

  .venv/bin/python tools/test_session.py --plan                 # show the steps built from the loaded setup
  .venv/bin/python tools/test_session.py                        # run them, asking before each step
  .venv/bin/python tools/test_session.py --only flipkart,croma --methods upi,cards

Steps come from what the app has loaded (tools/apply_setup.py): UPI QR on every store, each card saved on the
store (by last 4), net banking with the default bank, and a GST order where a profile has a GSTIN. Products are
the cheap items already ordered on 8-9 Dec (edit PRODUCTS or pass --products file.json).

Each step starts the same checkout the dashboard uses and then waits:
  * at the final step, for a person to press "Approve" on the dashboard (this tool never approves);
  * after approval, for the payment (UPI QR / bank or card page with OTP on the second screen) and for the app's
    payment watcher to see paid, failed or expired.
The report (analysis/test_session_<time>.md + .json) lists every step with its result, order ID and total.
Cancel the test orders afterwards from the Orders page.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_order_plan import call  # noqa: E402  (API token + local API)

ROOT = Path(__file__).resolve().parents[1]
STORES = ("amazon", "flipkart", "jiomart", "croma", "reliance")
PRODUCTS = {  # cheap items ordered on 8-9 Dec 2026 (total ~₹130-220)
    "amazon": ("RODMED 5 Pin Mini USB Cable (35 CM)", "https://www.amazon.in/RODMED-Compatible-Controller-Player-Digital/dp/B0DRCKMGW5/"),
    "flipkart": ("Portronics USB Type C Cable 3 A 1 m Konnect X",
                 "https://www.flipkart.com/portronics-usb-type-c-cable-3-1-m-na-konenct-x-cfast-charging/p/itm8649f18449560?pid=ACCGWSFQZFWTCPG8"),
    "jiomart": ("Urbn 60 W Pro Cord USB Type C to Type C Power Cable, Black",
                "https://www.jiomart.com/product/urbn-60-w-pro-cord-usb-type-c-to-type-c-power-cable-black-mu6nh0-155827790"),
    "croma": ("Croma Type C to Type C 4.9 Feet (1.5M) Cable (Soft Silicone & Tangle-Free, Red)",
              "https://www.croma.com/croma-type-c-to-type-c-4-9-feet-1-5m-cable-soft-silicone-tangle-free-red-/p/323255"),
    "reliance": ("Kratos Tune Type-C Wired Earphones, White",
                 "https://www.reliancedigital.in/product/kratos-tune-type-c-wired-earphones-white-mhnfq5-9568694"),
}
TERMINAL = {"completed", "error", "cancelled", "idle"}
WATCHING = {"awaiting_upi_qr", "awaiting_bank"}


def build_plan(setup: dict, config: dict, only=None, methods=None, products=None) -> list[dict]:
    """setup = GET /api/setup/status; config = {store: GET /api/automation/<store>/config}."""
    products = products or PRODUCTS
    steps = []
    bank = (setup.get("defaults") or {}).get("netbanking_bank") or "HDFC Bank"
    for store in STORES:
        if only and store not in only:
            continue
        cfg = config.get(store) or {}
        offered = set(cfg.get("payment_methods") or [])
        name, url = products[store]
        base = {"store": store, "product_name": name, "product_url": url, "quantity": 1, "account": 1}
        info = (setup.get("stores") or {}).get(store) or {}
        if "upi" in offered:
            steps.append({**base, "payment_method": "upi", "label": "UPI QR"})
        cards = [c for c in cfg.get("cards") or [] if not c.get("test")]
        for card in cards:
            saved = next((c for c in info.get("cards") or [] if c.get("last4") == card.get("last4")), None)
            if not saved:
                continue
            for profile in (saved.get("profiles") or [1])[:1]:
                steps.append({**base, "account": profile, "payment_method": "cards", "card_index": card["index"],
                              "label": f"Card ••{card['last4']}"})
        if "netbanking" in offered:
            steps.append({**base, "payment_method": "netbanking", "bank_name": bank, "label": f"Net banking ({bank})"})
        gst_profiles = info.get("gst_profiles") or []
        if gst_profiles and store != "amazon" and "upi" in offered:
            steps.append({**base, "account": gst_profiles[0], "payment_method": "upi", "with_gst": True,
                          "label": f"GST invoice (profile {gst_profiles[0]}, UPI)"})
    if methods:
        steps = [s for s in steps if s["payment_method"] in methods or (s.get("with_gst") and "gst" in methods)]
    for i, s in enumerate(steps, 1):
        s["step"] = i
    return steps


def run_step(step: dict, wait_minutes: int = 25) -> dict:
    store = step["store"]
    body = {k: v for k, v in step.items() if k not in ("store", "label", "step", "with_gst")}
    code, resp = call("POST", f"/automation/{store}/start", body)
    result = {"step": step["step"], "store": store, "method": step["label"], "profile": step["account"],
              "started": datetime.now().strftime("%H:%M:%S")}
    if code != 202:
        return {**result, "result": "not started", "detail": resp.get("error", f"HTTP {code}")}
    seen, t0, last_state, announced = 0, time.time(), "", set()
    while time.time() - t0 < wait_minutes * 60:
        time.sleep(3)
        _, st = call("GET", f"/automation/{store}/status")
        for line in (st.get("logs") or [])[seen:]:
            print("   ", line[:180])
        seen = len(st.get("logs") or [])
        state = st.get("status")
        fp = st.get("final_pending")
        if fp and "approve" not in announced:
            announced.add("approve")
            print(f"   >>> APPROVE on the dashboard when ready: {fp.get('label')} · {fp.get('total')}")
        if state in WATCHING and state not in announced:
            announced.add(state)
            print("   >>> " + ("Scan the QR in the dashboard window and pay." if state == "awaiting_upi_qr"
                             else "Log in / enter the OTP in the bank window on the second screen."))
        if state == "awaiting_otp" and "otp" not in announced:
            announced.add("otp")
            print(f"   >>> Store login OTP needed: {st.get('otp_target')}")
        last_state = state or last_state
        if state in TERMINAL and time.time() - t0 > 6:
            note = st.get("notification") or {}
            return {**result, "result": note.get("status") or state, "detail": (note.get("reason") or st.get("error") or "")[:300],
                    "total": (st.get("final_pending") or {}).get("total") or "", "ended": datetime.now().strftime("%H:%M:%S")}
    call("POST", f"/automation/{store}/stop", {})
    return {**result, "result": "timeout (stopped)", "detail": f"last state {last_state}", "ended": datetime.now().strftime("%H:%M:%S")}


def report(results: list[dict], path: Path) -> None:
    lines = [f"# Test session — {datetime.now():%d %b %Y %H:%M}", "",
             "| # | Store | Method | Profile | Result | Detail | Time |", "|---|---|---|---|---|---|---|"]
    for r in results:
        detail = str(r.get("detail", "")).replace("|", "/").replace("\n", " ")[:160]
        lines.append(f"| {r['step']} | {r['store']} | {r['method']} | {r['profile']} | {r['result']} | {detail} | "
                     f"{r.get('started', '')}–{r.get('ended', '')} |")
    lines += ["", "Cancel the test orders from the Orders page; refunds take 5–7 working days."]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    path.with_suffix(".json").write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Guided client test session")
    ap.add_argument("--plan", action="store_true", help="only show the steps")
    ap.add_argument("--only", help="stores, e.g. flipkart,croma")
    ap.add_argument("--methods", help="upi,cards,netbanking,gst")
    ap.add_argument("--products", help="JSON file {store: [name, url]}")
    ap.add_argument("--yes", action="store_true", help="do not ask before each step (a person must still approve)")
    args = ap.parse_args(argv)
    only = set(args.only.split(",")) if args.only else None
    methods = set(args.methods.split(",")) if args.methods else None
    products = {k: tuple(v) for k, v in json.loads(Path(args.products).read_text()).items()} if args.products else None
    code, setup = call("GET", "/setup/status")
    if code != 200:
        print("The app is not reachable or too old (GET /api/setup/status):", setup)
        return 2
    config = {s: call("GET", f"/automation/{s}/config")[1] for s in STORES if not only or s in only}
    steps = build_plan(setup, config, only, methods, products)
    print(f"{len(steps)} step(s):")
    for s in steps:
        print(f"  {s['step']:>2}. {s['store']:<9} {s['label']:<32} profile {s['account']}  {s['product_name'][:40]}")
    if args.plan or not steps:
        return 0
    results = []
    for s in steps:
        if not args.yes:
            answer = input(f"\nStep {s['step']} {s['store']} · {s['label']}: Enter = run, s = skip, q = stop > ").strip().lower()
            if answer == "q":
                break
            if answer == "s":
                results.append({"step": s["step"], "store": s["store"], "method": s["label"], "profile": s["account"],
                                "result": "skipped", "detail": ""})
                continue
        results.append(run_step(s))
        print("   RESULT:", results[-1]["result"], "-", results[-1].get("detail", "")[:160])
    call("POST", "/orders/tracking/refresh", {})
    out = ROOT / "analysis" / f"test_session_{datetime.now():%Y%m%d_%H%M}.md"
    report(results, out)
    print(f"\nReport: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
