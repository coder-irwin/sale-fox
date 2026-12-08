"""Bulk REHEARSAL on one store: every order runs to its final step on its profile and is stopped there (never
approved), then the batch moves to the next order / profile. Nothing is ordered.

Usage: python3 tools/bulk_rehearsal.py <store> <product_url> <product_name> <total_units> <units_per_order> <accounts e.g. 1,2> [payment]
Writes logs/bulk_rehearsal_<store>.json.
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
    total, per = int(sys.argv[4]), int(sys.argv[5])
    accounts = [int(a) for a in sys.argv[6].split(",")]
    pay = sys.argv[7] if len(sys.argv) > 7 else "cod"
    gst = sys.argv[8] if len(sys.argv) > 8 else ""
    gst_name = sys.argv[9] if len(sys.argv) > 9 else ""
    api = f"/api/automation/{store}"
    code, body = call("POST", f"{api}/bulk/start", {
        "product_url": url, "product_name": name, "total_units": total, "units_per_order": per, "accounts": accounts,
        "payment_method": pay, "confirm_bulk": True, "confirm_total_units": str(total), "pause_seconds": 1,
        "rehearsal": True, **({"gst_number": gst, "gst_business_name": gst_name} if gst else {})})
    print("start:", code, body.get("error") or f"{body.get('id')} plan={body.get('plan')}")
    rep = {"store": store, "product": name, "plan": body.get("plan"), "payment": pay}
    if code not in (200, 202):
        rep["error"] = body.get("error")
        return finish(rep)
    t0 = time.time()
    st = {}
    while time.time() - t0 < 1500:
        time.sleep(4)
        _, st = call("GET", f"{api}/bulk/status")
        if st.get("status") not in ("running", "paused"):
            break
    rep["status"], rep["message"], rep["secs"] = st.get("status"), st.get("message"), round(time.time() - t0)
    rep["orders"] = [{"order": i.get("idx"), "profile": i.get("account"), "qty": i.get("quantity"), "state": i.get("status"),
                      "detail": (i.get("detail") or "")[:160]} for i in st.get("items", [])]
    print(f"  {rep['status']} in {rep['secs']} s: {rep['message']}")
    for o in rep["orders"]:
        print(f"   order {o['order']} · profile {o['profile']} · qty {o['qty']} · {o['state']} · {o['detail']}")
    finish(rep)


def finish(rep):
    (ROOT / "logs" / f"bulk_rehearsal_{rep['store']}.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
