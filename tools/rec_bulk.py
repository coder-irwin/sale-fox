"""Recorded bulk purchase from the order window: total units, units per order, profiles to rotate, then either
REAL orders (owner-approved 9 Dec 2026: COD, each approved in the window only if the store's total is within the
approved amount) or a rehearsal (every order runs to its final step on its profile and is stopped there).

Usage: rec_bulk.py <video name> <Store label> <search query> <title regex> <profiles e.g. 1,2> <total units>
                   <payment label> (<approved total per order> | rehearsal)
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import record_ui as R  # noqa: E402
from selenium.webdriver.common.keys import Keys  # noqa: E402

name, store, query, title_re, profiles, total, pay_label, mode = sys.argv[1:9]
key = R.STORE_KEYS[store]
want = [int(p) for p in profiles.split(",")]
ui = R.UI()
rec = None


def set_number(label, value):
    el = ui.js("return document.querySelector(`input[aria-label='${arguments[0]}']`)", label)
    ui.scroll(el)
    time.sleep(0.4)
    el.click()
    el.send_keys(Keys.COMMAND, "a")  # macOS select-all (Ctrl+A only moves the cursor on a Mac)
    el.send_keys(Keys.BACKSPACE)
    el.send_keys(str(value))
    time.sleep(0.6)
    got = el.get_attribute("value")
    if got != str(value):
        raise RuntimeError(f"'{label}' shows {got!r}, not {value}: not starting")



def bulk_status():
    return R.api(f"/api/automation/{key}/bulk/status")


try:
    ui.home()
    rec = R.Recorder(name).start()
    ui.caption(f"{store} · bulk purchase · search '{query}'")
    ui.search(query)
    ui.all_listings()
    ui.order_listing(store, title_re)
    ui.choose_payment(pay_label)
    ui.caption(f"Bulk: {total} units · 1 per order · rotating profiles {profiles}"
               + (" · REHEARSAL (nothing is ordered)" if mode == "rehearsal" else " · real orders, each approved here"))
    set_number("Total units", total)
    set_number("Units per order", 1)
    boxes = ui.js("""return [...document.querySelectorAll('label')].filter(l => /^\\s*\\d\\s*$/.test(l.innerText) &&
                     l.querySelector('input[type=checkbox]')).map(l => [parseInt(l.innerText), l.querySelector('input')])""")
    # tick the wanted profiles first, then untick the rest (the window never lets the last ticked profile go)
    for num, box in sorted(boxes, key=lambda nb: 0 if nb[0] in want else 1):
        if (num in want) != box.is_selected():
            box.click()
            time.sleep(0.4)
    if mode == "rehearsal":
        ui.js("document.querySelector(\"input[aria-label='Rehearsal']\").click()")
    else:
        confirm = ui.js("return [...document.querySelectorAll('label')].find(l => /real (order|orders) will be placed/.test(l.innerText))"
                        "?.querySelector('input')")
        confirm.click()
        set_number("Confirm total units", total)
    ui.pause(2)
    plan = ui.js("return [...document.querySelectorAll('p')].map(p => p.innerText).find(t => t.startsWith('Plan:')) || ''")
    n_orders = int(total)  # 1 unit per order
    expect = f"Plan: {n_orders} {'order' if n_orders == 1 else 'orders'} (1 per order), rotating profiles {', '.join(str(p) for p in want)}"
    print("PLAN:", plan)
    if not plan.startswith(expect):
        raise RuntimeError(f"bulk plan on screen is {plan!r}, expected {expect!r}: not starting")
    ui.pause(2)
    ui.click_text("Start rehearsal" if mode == "rehearsal" else "Start bulk purchase", ".bulk-btn")
    approvals = 0
    end = time.time() + 1500
    while time.time() < end:
        b = bulk_status()
        if b.get("status") not in ("running", "paused", "starting"):
            break
        if mode != "rehearsal":
            st = ui.store_status(key)
            if st.get("final_pending") and approvals < int(total):
                ok = ui.approve_if_total(key, float(mode))
                approvals += 1
                if not ok:
                    R.api(f"/api/automation/{key}/bulk/stop", "POST", {})
        if b.get("status") == "paused":
            ui.caption(f"Bulk paused: {b.get('message', '')[:110]}")
        time.sleep(2)
    b = bulk_status()
    ui.js("document.querySelector('table.bulk-units')?.scrollIntoView({behavior:'smooth', block:'center'})")
    ui.caption(f"Bulk {b.get('id')}: {str(b.get('status')).upper()} · {b.get('message', '')[:120]}")
    ui.pause(10)
    print("BULK:", b.get("id"), b.get("status"), b.get("message"))
    for it in b.get("items", []):
        print(f"  order {it.get('idx')} · profile {it.get('account')} · {it.get('status')} · {it.get('order_id') or ''} · {str(it.get('detail'))[:120]}")
finally:
    if rec:
        print("video:", rec.stop())
    ui.quit()
