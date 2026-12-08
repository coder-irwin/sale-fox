"""Run a REAL bulk purchase up to the FIRST approval pause, then STOP the whole bulk job. Never approves, so nothing
is ordered. Proves the bulk path per store: plan, cart cleaning, quantity, address, payment step, approval pause.

Usage: python3 tools/bulk_to_pause.py <store> <product_url> <product_name> <total_units> <units_per_order> <accounts e.g. 1,2> [payment]
Writes logs/bulk_to_pause_<store>.json.
"""
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:5077"
TOKEN = (Path.home() / ".sale-fox" / "api_token").read_text().strip()


def call(method, path, body=None):
    r = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                               headers={"X-SaleFox-Token": TOKEN, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def main():
    store, url, name = sys.argv[1], sys.argv[2], sys.argv[3]
    total, per_order = int(sys.argv[4]), int(sys.argv[5])
    accounts = [int(a) for a in sys.argv[6].split(",")]
    method = sys.argv[7] if len(sys.argv) > 7 else "cod"
    api = f"/api/automation/{store}"
    rep = {"store": store, "url": url, "product": name, "total_units": total, "units_per_order": per_order,
           "accounts": accounts, "payment": method, "events": []}
    code, body = call("POST", f"{api}/bulk/start", {
        "product_url": url, "product_name": name, "total_units": total, "units_per_order": per_order,
        "accounts": accounts, "payment_method": method, "confirm_bulk": True, "confirm_total_units": str(total),
        "pause_seconds": 2})
    rep["start"] = [code, {k: body.get(k) for k in ("id", "error", "plan", "status")}]
    print("start:", code, body.get("error") or f"{body.get('id')} plan={body.get('plan')}")
    if code not in (200, 202):
        return finish(rep)
    t0, last = time.time(), None
    while time.time() - t0 < 600:
        time.sleep(3)
        _, st = call("GET", f"{api}/status")
        status, log = st.get("status"), (st.get("logs") or [""])[-1][:150]
        if (status, log[:40]) != last:
            rep["events"].append({"t": round(time.time() - t0), "status": status, "log": log})
            print(f"  +{round(time.time() - t0):3}s {status} | {log}")
            last = (status, log[:40])
        fp = st.get("final_pending")
        if status == "awaiting_confirmation" and fp:
            rep["pause"] = {"label": fp.get("label"), "total": fp.get("total"), "price_warning": fp.get("price_warning"),
                            "account": st.get("account"), "secs": round(time.time() - t0)}
            print("  PAUSED AT FINAL STEP:", rep["pause"])
            break
        if status in ("awaiting_upi_qr", "awaiting_bank"):
            rep["payment_boundary"] = {"status": status, "log": log, "secs": round(time.time() - t0)}
            print("  REACHED PAYMENT BOUNDARY:", rep["payment_boundary"])
            break
        _, bs = call("GET", f"{api}/bulk/status")
        if bs.get("status") not in (None, "running", "paused") and time.time() - t0 > 6:
            rep["bulk_ended"] = {"status": bs.get("status"), "message": bs.get("message"), "error": st.get("error")}
            print("  BULK ENDED WITHOUT PAUSE:", rep["bulk_ended"])
            return finish(rep)
    else:
        rep["timeout"] = True
    code, body = call("POST", f"{api}/bulk/stop")
    rep["stop"] = [code, body.get("message") or body.get("error")]
    time.sleep(6)
    _, bs = call("GET", f"{api}/bulk/status")
    _, st = call("GET", f"{api}/status")
    rep["after_stop"] = {"bulk": bs.get("status"), "engine": st.get("status"), "message": bs.get("message")}
    print("stop:", code, "->", rep["after_stop"])
    finish(rep)


def finish(rep):
    out = ROOT / "logs" / f"bulk_to_pause_{rep['store']}.json"
    out.write_text(json.dumps(rep, indent=1, ensure_ascii=False))
    print("saved", out.name)


if __name__ == "__main__":
    main()
