"""Video 1: the full user journey with a REAL order (owner-approved 9 Dec 2026: Flipkart Galaxy F07, COD, ≤ ₹12,197).
Search a phone on 10 stores -> compare it on all stores (prices, bank offers, GST) -> order it on Flipkart with the
bot -> approval pause with the store's total -> approve -> order confirmed."""
import sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
import record_ui as R

ui = R.UI()
rec = None
try:
    ui.home()
    rec = R.Recorder("01_user_journey_search_compare_real_order").start()
    ui.caption("1 · Search one phone on 10 stores at once")
    ui.pause(2)
    ui.search("samsung galaxy f07")
    ui.caption("Every store answers live · most relevant first · one card per product")
    ui.scroll(".mg-card", "start"); ui.pause(4)
    ui.caption("2 · Compare this phone on all stores")
    ui.compare_card(r"galaxy\s*f07")
    ui.pause(3)
    ui.caption("Every colour / storage on every store · lowest price marked")
    ui.scroll(".ce-table", "start"); ui.pause(4)
    ui.caption("3 · Bank offers and GST invoice per store (loaded live from each store)")
    ui.js("const b = [...document.querySelectorAll('.ce-action')].find(b => /Show all bank offers/.test(b.innerText)); b && b.click()")
    ui.wait("return !/Reading every offer|reading…/.test(document.querySelector('.ce-modal')?.innerText || '')", 120)
    ui.pause(4)
    ui.caption("4 · Order it on Flipkart with the bot")
    order_btn = ui.js("""return [...document.querySelectorAll('.ce-table tr')].filter(r => /flipkart/i.test(r.innerText))
                           .map(r => r.querySelector('.ce-order')).find(Boolean) || null""")
    ui.scroll(order_btn); ui.pause(1.5); order_btn.click()
    ui.wait("return document.body.innerText.includes('Start Checkout Flow')", 30)
    ui.caption("Store limits & warnings · profile · GST · payment")
    ui.pause(4)
    ui.choose_profile(5)
    ui.choose_payment("Cash on Delivery")
    ui.caption("Profile 5 · Cash on Delivery · the bot runs in the background, live view on the right")
    ui.pause(2)
    ui.start_checkout()
    ok = ui.approve_if_total("flipkart", 12197)
    ui.caption("Approved: placing the order on Flipkart" if ok else "Stopped before ordering")
    st = ui.wait_run_end("flipkart", 180)
    ui.caption(f"Result: {(st.get('notification') or {}).get('status', st.get('status'))} · {(st.get('notification') or {}).get('reason', '')[:90]}")
    ui.pause(8)
    print("RESULT:", st.get("status"), (st.get("notification") or {}))
finally:
    if rec:
        print("video:", rec.stop())
    ui.quit()
