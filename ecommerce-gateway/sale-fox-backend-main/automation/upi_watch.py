"""UPI QR hand-off: after a person approved the store's QR step ("Show QR code" / "Generate QR code" / "Pay Now"),
show the store's own QR large in our window and watch the store page until the payment is done or has failed.

Nothing here pays or clicks anything: the person scans the QR in their UPI app. The watcher only READS the store page
(the store's own success / failure page) and updates the run:
  paid    -> order log row = Confirmed (+ the store's order ID), engine status "completed"
  failed  -> "Payment not completed" with the store's wording (QR expired / payment failed / cancelled)
  timeout -> "Payment not completed within N min"
Works the same on all stores: the QR is found by shape (square image / canvas / svg, also inside payment iframes).
"""
from __future__ import annotations

import base64
import re
import threading
import time
from typing import Any, Dict, Optional, Tuple

from selenium.webdriver.common.by import By

WATCH_SECONDS = 12 * 60  # store QRs expire in ~5-10 min; after that nothing can be paid on it
BANK_WATCH_SECONDS = 15 * 60  # bank login / card OTP pages time out within ~10-15 min
POLL_SECONDS = 2.5

# Store order-success pages (Flipkart /orderresponse, Amazon /gp/buy/thankyou, JioMart / Reliance / Croma order-success
# or order-confirmation pages). A URL alone is enough; failure wording on the same page wins over it.
PAID_URL_RE = re.compile(r"thank-?you|order-?success|order-?confirm|orderresponse|order-?placed|payment-?success", re.I)
PAID_TEXT_RE = re.compile(
    r"your order (?:has been|is) (?:placed|confirmed)|order (?:placed|confirmed) successfully|placed successfully|"
    r"thank you for (?:your order|shopping)|order placed[,!.]|payment (?:successful|received|success)", re.I)
FAILED_TEXT_RE = re.compile(
    r"(payment (?:failed|unsuccessful|declined|cancell?ed|timed out|was declined)|revise your payment|transaction (?:failed|declined|cancell?ed|"
    r"timed out)|qr(?: code)? (?:has )?expired|session (?:has )?(?:expired|timed out))", re.I)
from order_log import ORDER_ID_RE, extract_order_id  # noqa: E402
UNPAID_TEXT_RE = re.compile(r"complete (?:your |the )?payment|revise (?:your )?payment|payment pending|awaiting payment|"
                            r"scan (?:the |this )?qr|pay (?:using|via|with) (?:any )?upi|retry payment", re.I)
EXPIRY_RE = re.compile(r"(?:expires?|valid)[^0-9]{0,30}(\d{1,2}:\d{2})", re.I)

_FIND_QR_JS = r"""
const out = [];
for (const e of document.querySelectorAll('img, canvas, svg, [class*="qr" i], [id*="qr" i]')) {
  const r = e.getBoundingClientRect();
  if (r.width < 90 || r.height < 90 || r.width > 720 || Math.abs(r.width - r.height) > 0.2 * r.width) continue;
  const st = getComputedStyle(e);
  if (st.visibility === 'hidden' || st.display === 'none' || Number(st.opacity) === 0) continue;
  let blurred = /blur\(/.test(st.filter);
  for (let n = e.parentElement, i = 0; n && i < 4; n = n.parentElement, i++) if (/blur\(/.test(getComputedStyle(n).filter)) blurred = true;
  const cls = typeof e.className === 'string' ? e.className : (e.className && e.className.baseVal) || '';
  const attrs = [e.getAttribute('alt'), (e.getAttribute('src') || '').slice(0, 300), cls, e.id, e.getAttribute('aria-label')].join(' ');
  if (blurred) continue;
  out.push([e, /qr/i.test(attrs) ? 1 : 0, r.width * r.height]);
}
out.sort((a, b) => (b[1] - a[1]) || (b[2] - a[2]));
const text = document.body ? document.body.innerText : '';
const scan = /scan|qr|upi/i.test(text);
return out.length && (out[0][1] || scan) ? out[0][0] : null;
"""


def capture_qr(driver) -> Optional[bytes]:
    """PNG of the store's visible (not blurred) QR, searched in the page and in its payment iframes."""
    def grab() -> Optional[bytes]:
        el = driver.execute_script(_FIND_QR_JS)
        if el is None:
            return None
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", el)
        return el.screenshot_as_png

    try:
        driver.switch_to.default_content()
        png = grab()
        if png:
            return png
        for frame in driver.find_elements(By.TAG_NAME, "iframe"):
            try:
                if not frame.is_displayed():
                    continue
                driver.switch_to.frame(frame)
                png = grab()
                driver.switch_to.default_content()
                if png:
                    return png
            except Exception:
                driver.switch_to.default_content()
    except Exception:
        try:
            driver.switch_to.default_content()
        except Exception:
            pass
    return None


def page_text(driver) -> str:
    """Visible text of the page and its iframes (payment gateways render inside iframes)."""
    parts = []
    try:
        driver.switch_to.default_content()
        parts.append(driver.find_element(By.TAG_NAME, "body").text or "")
        for frame in driver.find_elements(By.TAG_NAME, "iframe")[:6]:
            try:
                if frame.is_displayed():
                    driver.switch_to.frame(frame)
                    parts.append(driver.find_element(By.TAG_NAME, "body").text or "")
            except Exception:
                pass
            finally:
                driver.switch_to.default_content()
    except Exception:
        pass
    return "\n".join(parts)


def _page(url: str) -> str:
    return (url or "").split("?", 1)[0].split("#", 1)[0].rstrip("/")


def classify(url: str, text: str, qr_visible: bool, start_url: str = "") -> Tuple[str, str]:
    """('paid', order_id) | ('failed', store wording) | ('waiting', '').
    Success wording / an order number counts only once the page has LEFT the page the payment started on: on 8 Dec
    2026 Amazon's checkout small print ("…once your order is placed") was read as paid while nothing had happened."""
    failed = FAILED_TEXT_RE.search(text or "")
    if failed:
        return "failed", failed.group(1)
    order_id = extract_order_id(text or "")
    moved = _page(url) != _page(start_url)
    # 9 Dec 2026: Amazon's "Scan and Pay with UPI" creates the order first and shows the QR on an order/thank-you
    # page; the order then said "Payment Failed - Revise your payment". A QR on screen or wording that the payment
    # is still due is never "paid", whatever the address says.
    if qr_visible or UNPAID_TEXT_RE.search(text or ""):
        return "waiting", ""
    if PAID_URL_RE.search(url or "") or (moved and (PAID_TEXT_RE.search(text or "") or ORDER_ID_RE.search(text or ""))):
        return "paid", order_id
    return "waiting", ""


def _set(engine, **changes) -> None:
    with engine.lock:
        upi = dict(engine.state.get("upi") or {})
        upi.update(changes)
        engine.state["upi"] = upi


def stop_watch(engine) -> None:
    ev = getattr(engine, "upi_watch_stop", None)
    if ev is not None:
        ev.set()


def start_watch(engine, amount: str = "", seconds: int = WATCH_SECONDS, kind: str = "upi") -> Optional[threading.Thread]:
    """Called when a run ends at 'awaiting_upi_qr'. Returns the watcher thread (None without a live browser)."""
    driver = getattr(engine, "driver", None)
    if driver is None:
        return None
    stop_watch(engine)
    stop = threading.Event()
    engine.upi_watch_stop = stop
    started = time.time()
    with engine.lock:
        engine.state["upi"] = {"state": "waiting", "kind": kind, "since": started, "deadline": started + seconds,
                               "amount": amount, "qr": None, "qr_at": None, "expiry": "", "order_id": "",
                               "detail": "Waiting for the QR." if kind == "upi" else "Waiting for the bank payment."}
    try:
        start_url = driver.current_url or ""
    except Exception:
        start_url = ""
    thread = threading.Thread(target=_watch, args=(engine, driver, stop, started + seconds, start_url), daemon=True)
    thread.start()
    return thread


def _watch(engine, driver, stop: threading.Event, deadline: float, start_url: str = "") -> None:
    last_png = None
    while not stop.is_set() and not engine.cancel_event.is_set():
        if time.time() > deadline:
            what = "the store's QR has expired" if (engine.state.get("upi") or {}).get("kind", "upi") == "upi" \
                else "the bank page has timed out"
            _finish(engine, "expired", "", f"Payment not completed within {int((deadline - engine.state['upi']['since']) // 60)} min "
                                            f"({what}). Nothing was paid; no order was placed.")
            return
        try:
            handles = driver.window_handles
            if driver.current_window_handle not in handles or len(handles) > 1:
                driver.switch_to.window(handles[-1])  # gateways sometimes continue in a new tab
            png = capture_qr(driver) if (engine.state.get("upi") or {}).get("kind", "upi") == "upi" else None
            text = page_text(driver)
            url = driver.current_url or ""
        except Exception:
            stop.wait(POLL_SECONDS)
            continue
        if png and png != last_png:
            last_png = png
            exp = EXPIRY_RE.search(text)
            _set(engine, qr="data:image/png;base64," + base64.b64encode(png).decode(), qr_at=time.time(),
                 expiry=exp.group(1) if exp else "", detail="Scan the QR with any UPI app and pay.")
        state, info = classify(url, text, bool(png), start_url)
        if state == "paid":
            _finish(engine, "paid", info, f"Payment received. Order placed{' · Order ID ' + info if info else ''}.")
            return
        if state == "failed":
            _finish(engine, "failed", "", f"Payment not completed: the store says '{info}'. No order was placed.")
            return
        stop.wait(POLL_SECONDS)
    if not stop.is_set():  # Stop pressed in our window while waiting
        _finish(engine, "stopped", "", "Stopped watching the payment (Stop pressed). Check the store's My Orders.")


def _finish(engine, state: str, order_id: str, detail: str) -> None:
    _set(engine, state=state, order_id=order_id, detail=detail, qr=None, ended=time.time())
    engine.log(detail, "SUCCESS" if state == "paid" else "WARNING")
    status = {"paid": "completed", "stopped": "awaiting_upi_qr"}.get(state, "error")
    kind = "UPI" if (engine.state.get("upi") or {}).get("kind", "upi") == "upi" else "Bank"
    title = {"paid": f"Order confirmed ({kind} paid)", "failed": f"{kind} payment not completed",
             "expired": f"{kind} payment not completed", "stopped": f"Awaiting {kind} payment"}[state]
    with engine.lock:
        if state != "stopped":
            engine.state["status"] = status
            engine.state["upi_qr_active"] = False
        engine.state["notification"] = {"brand": engine.brand, "status": title, "reason": detail,
                                        "time": time.strftime("%H:%M:%S")}
    try:
        from order_log import update_order
        ctx = engine.run_context or {}
        if ctx.get("recorded_at"):
            changes: Dict[str, Any] = {"status": "Confirmed" if state == "paid" else "Not placed", "status_title": title,
                                       "details": detail}
            if order_id:
                changes["order_id"] = order_id
            if state != "stopped":
                update_order(ctx["recorded_at"], engine.brand, changes)
    except Exception as exc:  # the run state above is still correct; the Orders page can be fixed by hand
        engine.log(f"Could not update the order log after the UPI result: {exc}", "WARNING")
