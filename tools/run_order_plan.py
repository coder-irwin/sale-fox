"""Run a list of store orders one by one through the app (the same code the dashboard uses).

Usage:  .venv/bin/python tools/run_order_plan.py tools/order_plan.json [--only flipkart,croma]

Each plan item: {"store", "product_url", "product_name", "account", "quantity", "payment_method": "cod",
                 "gst_number"?, "auto_approve_max_total"?}
- Without auto_approve_max_total the run PAUSES at Place Order; approve it on the dashboard
  (live view → "Approve & place order") within 15 min, or it stops with nothing ordered.
- With auto_approve_max_total (₹) the order is placed by itself only if the store's final total is at or
  below that cap (otherwise it pauses as above).
Every run is written to the Orders page; order tracking is refreshed at the end.
Results: logs/order_plan_<time>.json
"""
import json, sys, time, urllib.request, urllib.error
from pathlib import Path
import sys as _sys, os as _os; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _auth import token_headers  # API token (security.py)

API = "http://127.0.0.1:5077/api"
ROOT = Path(__file__).resolve().parents[1]


def call(method, path, body=None, timeout=30):
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers=token_headers())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def run_item(item):
    store = item["store"]
    body = {k: v for k, v in item.items() if k not in ("store", "note")}
    body.setdefault("payment_method", "cod")
    body.setdefault("quantity", 1)
    if body.get("auto_approve_max_total"):
        body["confirm_auto_place"] = True
    code, resp = call("POST", f"/automation/{store}/start", body)
    print(f"\n=== {store}: {item['product_name']} -> start {code} {resp.get('error', '')}")
    if code != 202:
        return {"store": store, "product": item["product_name"], "result": "not started", "error": resp.get("error")}
    seen, t0 = 0, time.time()
    while time.time() - t0 < 25 * 60:
        time.sleep(3)
        _, st = call("GET", f"/automation/{store}/status")
        for line in (st.get("logs") or [])[seen:]:
            print("   ", line[:200])
        seen = len(st.get("logs") or [])
        if st.get("final_pending"):
            fp = st["final_pending"]
            print(f"   >>> WAITING FOR APPROVAL on the dashboard: {fp.get('label')} total {fp.get('total')}")
        if st.get("status") in ("completed", "error", "cancelled") or (
                st.get("status") == "awaiting_confirmation" and not st.get("final_pending")):
            return {"store": store, "product": item["product_name"], "result": st.get("status"),
                    "error": st.get("error"), "notification": st.get("notification")}
        if st.get("status") == "awaiting_otp":
            print(f"   >>> OTP / login needed: {st.get('otp_target')}")
    return {"store": store, "product": item["product_name"], "result": "timeout"}


def main():
    plan = json.loads(Path(sys.argv[1]).read_text())
    only = set(sys.argv[sys.argv.index("--only") + 1].split(",")) if "--only" in sys.argv else None
    results = [run_item(item) for item in plan["orders"] if not only or item["store"] in only]
    call("POST", "/orders/tracking/refresh", {})
    out = ROOT / "logs" / f"order_plan_{time.strftime('%Y%m%d_%H%M%S')}.json"
    out.write_text(json.dumps(results, indent=1, ensure_ascii=False))
    print("\nRESULTS:"); [print(" ", r) for r in results]; print("saved", out)


if __name__ == "__main__":
    main()
