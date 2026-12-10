"""Rehearsal matrix, 10 Dec 2026: nothing is ordered.

single  = the dashboard's normal checkout; it pauses at the store's final button for approval and is then STOPPED
          (like pressing "Stop, do not order").
bulk    = the dashboard's bulk purchase with "Rehearsal" ticked: each order stops at its final step by itself.
Every run: API answers, store logs, final-step label / total, live-view screenshot at the final step.
Usage: python run_matrix.py single amazon,flipkart cod   |   python run_matrix.py bulk flipkart upi 1,2 2 1
"""
import base64
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

import os
OUT = Path(__file__).resolve().parent
TAG = os.environ.get("MATRIX_TAG", "")
API = "http://127.0.0.1:5077/api"
TOKEN = (Path.home() / ".sale-fox" / "api_token").read_text().strip()
PRODUCTS = {
    "amazon": ("RODMED 5 Pin Mini USB Cable (35 CM)", "https://www.amazon.in/RODMED-Compatible-Controller-Player-Digital/dp/B0DRCKMGW5/"),
    "flipkart": ("Portronics USB Type C Cable 3 A 1 m NA Konenct X USB to CFast Charging",
                 "https://www.flipkart.com/portronics-usb-type-c-cable-3-1-m-na-konenct-x-cfast-charging/p/itm8649f18449560?pid=ACCGWSFQZFWTCPG8"),
    "jiomart": ("Urbn 60 W Pro Cord USB Type C to Type C Power Cable, Black",
                "https://www.jiomart.com/product/urbn-60-w-pro-cord-usb-type-c-to-type-c-power-cable-black-mu6nh0-155827790"),
    "croma": ("Croma Type C to Type C 4.9 Feet (1.5M) Cable (Soft Silicone & Tangle-Free, Red)",
              "https://www.croma.com/croma-type-c-to-type-c-4-9-feet-1-5m-cable-soft-silicone-tangle-free-red-/p/323255"),
    "reliance": ("Kratos Tune Type-C Wired Earphones, White",
                 "https://www.reliancedigital.in/product/kratos-tune-type-c-wired-earphones-white-mhnfq5-9568694"),
}
EXTRA = {"netbanking": {"bank_name": "HDFC Bank"}, "cards": {"card_index": 0, "card_form_check": True}}


def call(method, path, body=None, timeout=30):
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"X-SaleFox-Token": TOKEN, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw and r.headers.get_content_type() == "application/json" else raw)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw or b"{}")
        except json.JSONDecodeError:
            return e.code, {"error": raw[:200].decode(errors="replace")}


def shot(store, name):
    code, raw = call("GET", f"/automation/{store}/screen")
    if code == 200 and isinstance(raw, (bytes, bytearray)) and raw:
        (OUT / f"shots{TAG}").mkdir(exist_ok=True)
        (OUT / f"shots{TAG}" / name).write_bytes(raw)
        return f"shots{TAG}/{name}"
    return ""


def wait_idle(store, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        _, st = call("GET", f"/automation/{store}/status")
        if st.get("status") not in ("starting", "running", "awaiting_otp", "awaiting_confirmation"):
            return st.get("status")
        time.sleep(2)
    return "still busy"


def single(store, method, account=1, quantity=1, rehearsal=False):
    name, url = PRODUCTS[store]
    body = {"product_name": name, "product_url": url, "payment_method": method, "account": account, "quantity": quantity,
            **EXTRA.get(method, {}), **({"rehearsal": True} if rehearsal else {})}
    t0 = time.time()
    code, resp = call("POST", f"/automation/{store}/start", body)
    rec = {"kind": "single", "store": store, "method": method, "account": account, "quantity": quantity,
           "start_http": code, "start_answer": resp if code != 202 else "started", "at": datetime.now().strftime("%H:%M:%S")}
    if code != 202:
        return rec
    seen, logs = 0, []
    while time.time() - t0 < 360:
        time.sleep(2)
        _, st = call("GET", f"/automation/{store}/status")
        logs += (st.get("logs") or [])[seen:]
        seen = len(st.get("logs") or [])
        fp = st.get("final_pending")
        if fp:
            rec.update(result="FINAL STEP", final_label=fp.get("label"), final_total=fp.get("total"),
                       screenshot=shot(store, f"single_{store}_{method}_p{account}.png"))
            call("POST", f"/automation/{store}/stop", {})
            break
        if st.get("status") in ("completed", "error", "cancelled", "awaiting_upi_qr", "awaiting_bank"):
            rec.update(result=st.get("status"), error=st.get("error"), notification=st.get("notification"),
                       screenshot=shot(store, f"single_{store}_{method}_p{account}_end.png"))
            if st.get("status") in ("awaiting_upi_qr", "awaiting_bank"):
                call("POST", f"/automation/{store}/stop", {})
            break
    else:
        rec["result"] = "timeout"
        call("POST", f"/automation/{store}/stop", {})
    rec["seconds"] = round(time.time() - t0)
    rec["stopped_state"] = wait_idle(store)
    rec["logs"] = [l for l in logs if any(k in l for k in ("ERROR", "WARNING", "FINAL", "Verified", "Profile", "login", "COD", "quantity", "GST", "HANDOFF", "STOP"))][-25:]
    return rec


def bulk(store, method, accounts, total, per_order):
    name, url = PRODUCTS[store]
    body = {"rehearsal": True, "product_name": name, "product_url": url, "payment_method": method, "total_units": total,
            "units_per_order": per_order, "accounts": accounts, "confirm_bulk": True, "confirm_total_units": str(total),
            "pause_seconds": 0, **EXTRA.get(method, {})}
    t0 = time.time()
    code, resp = call("POST", f"/automation/{store}/bulk/start", body)
    rec = {"kind": "bulk", "store": store, "method": method, "accounts": accounts, "total": total, "per_order": per_order,
           "start_http": code, "start_answer": resp if code != 202 else "started", "at": datetime.now().strftime("%H:%M:%S")}
    if code != 202:
        return rec
    seen, logs, shots_taken = 0, [], set()
    while time.time() - t0 < 900:
        time.sleep(2)
        _, st = call("GET", f"/automation/{store}/status")
        logs += (st.get("logs") or [])[seen:]
        seen = len(st.get("logs") or [])
        fp = st.get("final_pending")
        if fp:
            key = (st.get("account"), fp.get("label"))
            if key not in shots_taken:
                shots_taken.add(key)
                shot(store, f"bulk_{store}_{method}_p{st.get('account')}_{len(shots_taken)}.png")
        _, b = call("GET", f"/automation/{store}/bulk/status")
        if b.get("status") not in ("running", "paused", None, "idle") and b.get("id"):
            rec.update(result=b.get("status"), message=b.get("message"),
                       items=[{k: it.get(k) for k in ("idx", "account", "quantity", "status", "order_id", "detail")} for it in b.get("items", [])])
            break
    else:
        rec["result"] = "timeout"
        call("POST", f"/automation/{store}/bulk/stop", {})
    rec["seconds"] = round(time.time() - t0)
    rec["stopped_state"] = wait_idle(store)
    rec["logs"] = [l for l in logs if any(k in l for k in ("ERROR", "WARNING", "FINAL", "Verified", "Profile", "Rehearsal", "Bulk", "COD", "quantity", "Launching"))][-40:]
    return rec


def save(rec):
    with open(OUT / f"results{TAG}.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    short = {k: rec.get(k) for k in ("kind", "store", "method", "account", "accounts", "start_http", "result",
                                     "final_label", "final_total", "message", "seconds")}
    print(json.dumps(short, ensure_ascii=False))
    if rec.get("start_http") != 202:
        print("   start answer:", rec.get("start_answer"))
    for it in rec.get("items") or []:
        print("   item", it)
    if rec.get("error"):
        print("   error:", rec["error"])


if __name__ == "__main__":
    mode, stores, method = sys.argv[1], sys.argv[2].split(","), sys.argv[3]
    for s in stores:
        if mode in ("single", "single-rehearsal"):
            save(single(s, method, int(sys.argv[4]) if len(sys.argv) > 4 else 1, rehearsal=mode == "single-rehearsal"))
        else:
            accounts = [int(x) for x in sys.argv[4].split(",")]
            save(bulk(s, method, accounts, int(sys.argv[5]), int(sys.argv[6])))
