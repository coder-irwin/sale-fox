"""One recorded single order from the dashboard: search -> store listing -> 'Order with bot' -> profile + payment ->
live run -> approval pause -> approve (real COD only within the owner-approved total) -> result.

Usage: rec_single.py <video name> <Store label> <search query> <title regex> <profile> <payment label>
                     (<approved total for a real COD order> | step:<approve button text>) [bank]
  e.g. rec_single.py 02_amazon_cod Amazon "portronics konnect x type c cable" "Portronics Konnect X" 1 "Cash on Delivery" 157
       rec_single.py 03_croma_upi Croma "boat 65w type c cable" "boAt 65W" 1 "UPI" "step:Approve & show UPI QR"
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import record_ui as R  # noqa: E402

name, store, query, title_re, profile, pay_label, approve = sys.argv[1:8]
bank = sys.argv[8] if len(sys.argv) > 8 else ""
key = R.STORE_KEYS[store]
ui = R.UI()
rec = None
try:
    ui.home()
    rec = R.Recorder(name).start()
    ui.caption(f"{store} · search '{query}' on all stores")
    ui.pause(1.5)
    ui.search(query)
    ui.all_listings()
    ui.js("document.querySelector('.product-card')?.scrollIntoView({behavior:'smooth', block:'start'})")
    ui.pause(3)
    ui.caption(f"{store} listing → 'Order with bot'")
    ui.order_listing(store, title_re)
    ui.caption(f"{store}: limits & warnings · profile {profile} · {pay_label}" + (f" · {bank}" if bank else ""))
    ui.pause(3)
    ui.choose_profile(int(profile))
    ui.choose_payment(pay_label)
    if bank:
        ui.choose_bank(bank)
    ui.pause(2)
    ui.start_checkout(key)
    ui.caption(f"The bot runs {store}'s checkout in the background · live view")
    if approve.startswith("step:"):
        ui.approve_step(key, approve[5:])
        ui.caption("Approved: the store's payment step opens (nothing is paid by the bot)")
        st = ui.wait_run_end(key, 240)
        ui.pause(20 if st.get("upi") else 8)  # QR / bank page on screen for the video
        upi = st.get("upi") or {}
        ui.caption(f"{store}: {(st.get('notification') or {}).get('status', st.get('status'))}"
                   + (" · QR shown here, not paid" if upi.get("kind") == "upi" else " · bank page open, no login" if upi else ""))
        ui.pause(6)
        ui.stop_run(key)  # owner: leave it at the QR / bank page; nothing is paid
    else:
        ok = ui.approve_if_total(key, float(approve))
        ui.caption("Approved: placing the order" if ok else "Stopped before ordering")
        st = ui.wait_run_end(key, 240)
        n = st.get("notification") or {}
        ui.caption(f"Result: {n.get('status', st.get('status'))} · {str(n.get('reason', ''))[:90]}")
        ui.pause(8)
    print("RESULT:", st.get("status"), st.get("notification"), "| upi:", {k: v for k, v in (st.get("upi") or {}).items() if k != "qr"})
finally:
    if rec:
        print("video:", rec.stop())
    ui.quit()
