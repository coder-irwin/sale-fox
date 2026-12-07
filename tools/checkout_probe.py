"""Live checkout probe: start a real checkout run (COD, qty 1) and watch it step by step.
SAFETY: never calls /approve-final. When the run pauses at the final step it presses /stop.
Usage: checkout_probe.py <store> <product_url> <product_name> [account] [max_seconds]"""
import base64, json, os, sys, time, urllib.request, urllib.error
import sys as _sys, os as _os; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _auth import token_headers  # API token (security.py)
store, url, name = sys.argv[1], sys.argv[2], sys.argv[3]
account = int(sys.argv[4]) if len(sys.argv) > 4 else 1
max_s = int(sys.argv[5]) if len(sys.argv) > 5 else 300
API = f"http://127.0.0.1:5077/api/automation/{store}"
def call(method, path, body=None):
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers=token_headers())
    try:
        with urllib.request.urlopen(req, timeout=30) as r: return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
code, body = call("POST", "/start", {"account": account, "product_name": name, "product_url": url, "payment_method": "cod", "quantity": 1, **({"gst_number": os.environ["PROBE_GST"]} if os.environ.get("PROBE_GST") else {})})
print("START", code, body); sys.stdout.flush()
if code != 202: sys.exit(1)
t0, seen, shot_n, last_status, last_shot = time.time(), 0, 0, None, 0
def shot(tag):
    global shot_n
    st = call("GET", "/status")[1]
    img = st.get("screenshot") or ""
    if img.startswith("data:image/png;base64,"):
        shot_n += 1
        path = f"screenshots/checkout_{store}_{shot_n:02d}_{tag}.png"
        open(path, "wb").write(base64.b64decode(img.split(",", 1)[1])); print(f"   [screenshot] {path}  url={str(st.get('current_url') or '')[:90]}")
outcome = "timeout"
while time.time() - t0 < max_s:
    time.sleep(2)
    _, st = call("GET", "/status")
    logs = st.get("logs") or []
    for line in logs[seen:]: print("  ", line[:220])
    seen = len(logs)
    status = st.get("status")
    if status != last_status:
        print(f"== {round(time.time()-t0)}s status={status} step={st.get('current_step')} progress={st.get('progress')}")
        shot(status); last_status = status; last_shot = time.time()
    elif time.time() - last_shot > 20:
        shot("progress"); last_shot = time.time()
    if st.get("final_pending"):
        print("== FINAL STEP REACHED (not approved):", st["final_pending"]); shot("final"); outcome = "final_step"; break
    if status == "awaiting_otp":
        print("== OTP REQUIRED: login needs the code sent to", st.get("otp_target")); shot("otp"); outcome = "otp"; break
    if status in ("completed", "error", "cancelled") or (status == "awaiting_confirmation" and not st.get("final_pending")):
        print("== ENDED:", status, st.get("error") or (st.get("notification") or {}).get("reason")); shot("end"); outcome = status; break
print("OUTCOME:", outcome)
if outcome == "timeout" or (outcome == "final_step" and not os.environ.get("PROBE_KEEP_FINAL")):
    print("STOP ->", call("POST", "/stop", {}))
