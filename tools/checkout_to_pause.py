"""Run a REAL store checkout up to the final approval pause, then STOP. Never approves, so nothing is ordered.

Usage: python3 tools/checkout_to_pause.py <store> <account> <product_url> [payment_method]
Writes logs/checkout_to_pause_<store>.json with every status change, the final total and the stop result.
"""
import json
import os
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
    store, account, url = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    method = sys.argv[4] if len(sys.argv) > 4 else "cod"
    api = f"/api/automation/{store}"
    report = {"store": store, "account": account, "url": url, "payment": method, "events": []}
    code, body = call("POST", f"{api}/start", {"product_url": url, "product_name": (sys.argv[5] if len(sys.argv) > 5 else "stress test"), "quantity": 1,
                                               "account": account, "payment_method": method,
                                               **json.loads(os.environ.get("EXTRA", "{}"))})  # e.g. bank_name, card_form_check
    report["start"] = [code, body]
    print("start:", code, body.get("message") or body.get("error"))
    if code not in (200, 202):
        return finish(report)
    t0, last = time.time(), None
    while time.time() - t0 < 600:
        time.sleep(3)
        _, st = call("GET", f"{api}/status")
        status = st.get("status")
        if status != last:
            report["events"].append({"t": round(time.time() - t0), "status": status, "step": st.get("current_step"),
                                     "log": (st.get("logs") or [""])[-1][:200]})
            print(f"  +{round(time.time() - t0):3}s {status} | {(st.get('logs') or [''])[-1][:110]}")
            last = status
        if status == "awaiting_confirmation" and st.get("final_pending"):
            fp = st["final_pending"]
            report["pause"] = {"label": fp.get("label"), "total": fp.get("total"), "price_warning": fp.get("price_warning"),
                               "has_approval_id": bool(fp.get("approval_id")), "url": st.get("current_url"), "secs": round(time.time() - t0)}
            print("  PAUSED AT FINAL STEP:", report["pause"])
            break
        if status in ("error", "completed", "cancelled", "idle") and last is not None and time.time() - t0 > 6:
            report["ended_without_pause"] = {"status": status, "error": st.get("error"), "notification": st.get("notification")}
            print("  ENDED:", report["ended_without_pause"])
            report["page_check"] = read_page(store, account)
            print("  page:", report["page_check"].get("url", "")[:90], "| GST lines:", report["page_check"].get("gst"))
            return finish(report)
        if status in ("awaiting_upi_qr", "awaiting_bank") or (status == "awaiting_confirmation" and not st.get("final_pending")):
            report["payment_boundary"] = {"status": status, "log": (st.get("logs") or [""])[-1][:200], "secs": round(time.time() - t0)}
            print("  REACHED PAYMENT BOUNDARY:", report["payment_boundary"])
            break
    else:
        report["timeout"] = True
    report["page_check"] = read_page(store, account)
    print("  page:", report["page_check"].get("url", "")[:90])
    print("  GST lines on the page:", report["page_check"].get("gst"))
    code, body = call("POST", f"{api}/stop")
    report["stop"] = [code, body]
    time.sleep(4)
    _, st = call("GET", f"{api}/status")
    report["after_stop_status"] = st.get("status")
    print("stop:", code, "->", st.get("status"))
    finish(report)


def read_page(store, account):
    """Attach to the store profile the bot is using and read what a person sees (GST options), plus a screenshot."""
    import re
    sys.path.insert(0, str(ROOT / "ecommerce-gateway/sale-fox-backend-main/automation"))
    try:
        import chrome_session
        from selenium import webdriver
        o = webdriver.ChromeOptions()
        o.debugger_address = f"127.0.0.1:{chrome_session.debug_port({"reliance": "reliance-digital"}.get(store, store), account)}"
        d = webdriver.Chrome(options=o)
        text = d.execute_script("return document.body.innerText") or ""
        shot = ROOT / "analysis" / "observe_2026-12-07" / f"checkout_{store}_final.png"
        d.save_screenshot(str(shot))
        return {"url": d.current_url, "gst": [l.strip()[:150] for l in text.splitlines() if re.search(r"\bGST|GSTIN|tax invoice|business purchase", l, re.I)][:8],
                "screenshot": shot.name}
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)[:160]}


def finish(report):
    out = ROOT / "logs" / f"checkout_to_pause_{report['store']}.json"
    out.write_text(json.dumps(report, indent=1, ensure_ascii=False))
    print("saved", out.name)


if __name__ == "__main__":
    main()
