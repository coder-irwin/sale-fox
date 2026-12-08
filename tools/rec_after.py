"""Recorded after-order flows: Dashboard, Orders page (placed-only filter, order detail + events), tracking refresh,
CANCELLING the given real orders from the dashboard (owner: cancel them right after the recording), Price Alerts,
Store Health, Settings.

Usage: rec_after.py <video name> <order id to cancel> [<order id> ...]   (Flipkart / Amazon orders only)
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import record_ui as R  # noqa: E402

name, cancel_ids = sys.argv[1], sys.argv[2:]
ui = R.UI()
rec = None


def nav(label):
    ui.js("""const el = [...document.querySelectorAll('a,button,li,div,span')].find(x => x.childElementCount === 0 &&
             x.offsetParent && x.textContent.trim() === arguments[0]); el && el.click();""", label)
    time.sleep(2.5)


def order_row(oid):
    return R.api("/api/orders?limit=500").get("orders", [])


def find(oid):
    return next((o for o in R.api("/api/orders").get("orders", []) if o.get("order_id") == oid), {})


try:
    ui.home()
    rec = R.Recorder(name).start()
    ui.caption("Dashboard overview")
    nav("Dashboard")
    ui.pause(5)
    ui.caption("Orders: every run with store, profile, GSTIN, amount, status and live tracking")
    nav("Orders")
    ui.wait("return document.querySelectorAll('.orders-table tbody tr').length > 0", 30)
    ui.pause(4)
    ui.js("[...document.querySelectorAll('.orders-toggle')].find(l => /Placed orders only/.test(l.innerText))?.querySelector('input')?.click()")
    ui.caption("Filter: placed orders only")
    ui.pause(4)
    ui.js("document.querySelector('.orders-link')?.click()")
    ui.caption("Order detail with its event history")
    ui.pause(6)
    ui.js("[...document.querySelectorAll('.orders-detail .orders-btn')].find(b => b.innerText.trim() === 'Close')?.click()")
    ui.caption("Refresh tracking: reads each order's status from the store's own My Orders page")
    ui.click_text("Refresh tracking", ".orders-btn")
    ui.pause(25)
    for oid in cancel_ids:
        row = find(oid)
        ui.caption(f"Cancel from the dashboard: {row.get('store', '')} order {oid}")
        btn = ui.js("""const tr = [...document.querySelectorAll('.orders-table tbody tr')].find(r => r.innerText.includes(arguments[0]));
                       return tr ? [...tr.querySelectorAll('button')].find(b => b.innerText.trim() === 'Cancel order') : null;""", oid)
        if btn is None:
            print(f"CANCEL {oid}: no 'Cancel order' button (status {row.get('status')})")
            continue
        ui.scroll(btn)
        ui.pause(1.5)
        btn.click()
        ui.pause(1.5)
        ui.click_text(f"Confirm cancel on {row.get('store')}", ".orders-btn")
        end = time.time() + 240
        while time.time() < end:
            row = find(oid)
            state = (row.get("cancel_state") or {}).get("state")
            if row.get("status") in ("Cancelled", "Cancellation requested") or state in ("error", "done"):
                break
            time.sleep(4)
        ui.js("[...document.querySelectorAll('.orders-btn')].find(b => b.innerText.trim() === 'Refresh')?.click()")
        ui.pause(3)
        print(f"CANCEL {oid}: status={row.get('status')} | {row.get('status_title')} | cancel_state={row.get('cancel_state')}")
        ui.caption(f"{row.get('store')} {oid}: {row.get('status')}")
        ui.pause(4)
    ui.caption("Price Alerts: ♡ any product, re-checked every 30 min")
    nav("Price Alerts")
    ui.pause(6)
    ui.caption("Store Health: a real search + product page on the 5 ordering stores (every 6 h)")
    nav("Store Health")
    ui.pause(6)
    ui.caption("Settings")
    nav("Settings")
    ui.pause(6)
finally:
    if rec:
        print("video:", rec.stop())
    ui.quit()
