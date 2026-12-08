"""One recorded video per store showing its payment gateways from the same order window (owner's brief, 9 Dec 2026):
UPI -> approve -> the store's QR shown large here (not paid); Net Banking -> bank chosen -> approve -> the bank's page
(no login); Card -> 'card check' -> the store's card form (nothing typed). Nothing is paid; unpaid QR / bank steps can
leave 'payment pending' entries on the store that lapse.

Usage: rec_gateways.py <video name> <Store label> <search query> <title regex> <profile> <bank> [variants, default upi,nb,card]
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import record_ui as R  # noqa: E402

name, store, query, title_re, profile, bank = sys.argv[1:7]
variants = (sys.argv[7] if len(sys.argv) > 7 else "upi,nb,card").split(",")
key = R.STORE_KEYS[store]
ui = R.UI()
rec = None


def settle(timeout=60):
    ui.stop_run(key)
    end = time.time() + timeout
    while time.time() < end:
        if ui.store_status(key).get("status") in ("idle", "cancelled", "error", "completed"):
            return
        time.sleep(1.5)


try:
    ui.home()
    rec = R.Recorder(name).start()
    ui.caption(f"{store} · payment gateways · search '{query}'")
    ui.search(query)
    ui.all_listings()
    ui.order_listing(store, title_re)
    ui.choose_profile(int(profile))
    for v in variants:
        if v == "upi":
            ui.caption(f"{store} · UPI: approve → the store's own QR appears here (not paid)")
            ui.choose_payment("UPI")
            ui.start_checkout(key)
            ui.approve_step(key, "Approve & show UPI QR")
            ui.wait_run_end(key, 240)
            ui.scroll(".upi-pay-panel")
            ui.pause(15)
        elif v == "nb":
            ui.caption(f"{store} · Net Banking: {bank} → approve → the bank's own page (no login)")
            ui.choose_payment("Net Banking")
            ui.choose_bank(bank)
            ui.start_checkout(key)
            ui.approve_step(key, "Approve & open the payment page")
            ui.wait_run_end(key, 240)
            ui.pause(14)
        elif v == "card":
            ui.caption(f"{store} · Card: card check → the store's card form (nothing typed)")
            ui.choose_payment("Credit / Debit Cards")
            ui.start_checkout(key)
            st = ui.wait_run_end(key, 300, accept=("cancelled", "error", "completed"))
            ui.caption(f"{store} · {(st.get('notification') or {}).get('status') or st.get('error') or st.get('status')}")
            ui.pause(8)
        st = ui.store_status(key)
        print(f"{v}: status={st.get('status')} | {(st.get('notification') or {}).get('reason', st.get('error'))} | upi={ {k: x for k, x in (st.get('upi') or {}).items() if k != 'qr'} }")
        settle()
        ui.pause(2)
finally:
    if rec:
        print("video:", rec.stop())
    ui.quit()
