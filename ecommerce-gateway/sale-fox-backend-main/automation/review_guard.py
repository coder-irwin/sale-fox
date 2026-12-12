"""Final-step approval guard for checkout automation.

Every Selenium action (element.click(), JS clicks, CDP hardware mouse events, ActionChains, Enter key
on a button) goes through `driver.execute(command, params)`. While a checkout pipeline thread runs
inside `guarded(engine)`, this guard inspects each click-type command; if the target is a final
order/payment control ("Place Order", "Confirm Order", "Pay ₹…", "Verify and pay", ...), the
pipeline PAUSES with status `awaiting_confirmation` and the live view shows the final screen.

- POST /api/automation/<store>/approve-final  -> the click goes ahead and the run continues
  (COD confirm dialog, Order ID capture, order log) — every later final click in this run is allowed.
- POST /api/automation/<store>/stop           -> the run is cancelled; nothing is submitted.

Only the pipeline thread is guarded; the screen-capture thread and user-initiated requests are not.
Cart pages ("/cart", "/viewcart") are exempt: their "Place Order" button only opens checkout.
"""

from __future__ import annotations

import logging
import os
import re
import secrets
import threading
import time
from contextlib import contextmanager
from typing import Any, Optional

from selenium.webdriver.remote.command import Command

logger = logging.getLogger("ReviewGuard")

FINAL_RE = re.compile(
    r"\b(place\s+(your\s+)?order|confirm\s+(your\s+)?order|pay\s+now|pay\s*(₹|rs\.?|inr)\s*[\d,]|"
    r"complete\s+(your\s+)?(order|purchase|payment)|verify\s*(and|&)\s*pay|submit\s+order|proceed\s+to\s+pay\b|"
    r"buy\s+and\s+pay|show\s+qr\s+code|generate\s+qr\s+code|pay\s+with\s+(net\s*banking|upi|(credit\s+|debit\s+)?card))",  # Amazon: "Pay with Net Banking"  # Flipkart desktop UPI: revealing the payment QR = the pay step
    re.I,
)
ELEMENT_KEY = "element-6066-11e4-a52e-4f735466cecf"  # W3C web element reference
# Only real cart pages are exempt (their "Place Order" just opens checkout): /cart, /viewcart, JioMart /cart/bag,
# Amazon /gp/cart/view.html. Deeper pages such as Reliance's /cart/order-review ("Pay Now") are final steps.
CART_URL_RE = re.compile(r"/(viewcart|cart)(/(bag|view\.html))?/?(\?|#|$)", re.I)
MAX_LABEL_CHARS = 150          # longer text = a container, not a button
APPROVAL_TIMEOUT_S = float(os.environ.get("AUTOMATION_APPROVAL_TIMEOUT_S", "900"))

_TEXT_JS = """
var el = arguments[0];
if (!el) return '';
var b = (el.closest && el.closest("button,a,[role='button'],input[type='submit'],input[type='button']")) || el;
var parts = [b.innerText || '', b.value || '', (b.getAttribute && b.getAttribute('aria-label')) || ''].map(function (x) { return x.trim(); });
var t = parts.filter(function (x, i) { return x && parts.indexOf(x) === i; }).join(' ');
if (!t.trim()) {
  // text-less overlay inputs (Amazon: <input class="a-button-input" aria-labelledby=…> over the visible label)
  var ids = (b.getAttribute && b.getAttribute('aria-labelledby')) || '';
  t = ids.split(/\\s+/).map(function (id) { var n = id && document.getElementById(id); return n ? n.innerText : ''; }).join(' ');
  var wrap = b.closest && b.closest('.a-button, .a-button-inner');
  if (!t.trim() && wrap) t = wrap.innerText || '';
}
return t.replace(/\\s+/g, ' ');
"""
_POINT_JS = "var e = document.elementFromPoint(arguments[0], arguments[1]); " + _TEXT_JS.replace(
    "var el = arguments[0];", "var el = e;")
_ACTIVE_JS = "var e = document.activeElement; " + _TEXT_JS.replace("var el = arguments[0];", "var el = e;")
_TOTAL_JS = r"""
var t = document.body ? document.body.innerText : '';
// the final amount first: Amazon shows "Total: ₹10,035" above "Order Total: ₹10,016" (free-shipping credit, 8 Dec 2026)
// 'to pay' before a bare 'total', and the bare 'total' only at the start of a line: JioMart lists "MRP Total ₹1,199"
// (struck-through price) above "Total ₹199" (9 Dec 2026)
var labels = ['order total', 'grand total', 'total payable', 'amount payable', 'payable amount', 'to pay', 'total amount', '(?:^|\\n)\\s*total'];
for (var i = 0; i < labels.length; i++) {
  var m = t.match(new RegExp(labels[i] + '\\s*[:\\n\\s]*((₹|rs\\.?)\\s*[\\d,]+(\\.\\d+)?)', 'i'));
  if (m) return m[1];
}
return '';
"""

_local = threading.local()


def require_approval() -> bool:
    return os.environ.get("AUTOMATION_REQUIRE_FINAL_APPROVAL", "1").strip().lower() not in {"0", "false", "no", "off"}


@contextmanager
def guarded(engine):
    """Run a checkout pipeline with final-step approval (no-op when approval is switched off)."""
    previous = getattr(_local, "engine", None)
    _local.engine = engine if require_approval() else None
    engine.final_approved = False
    try:
        yield
    finally:
        _local.engine = previous


def install(driver) -> None:
    """Wrap driver.execute once. Safe to call on every launch/reuse."""
    if getattr(driver, "_review_guard_installed", False):
        return
    original = driver.execute

    def execute(command, params=None):
        engine = getattr(_local, "engine", None)
        if engine is not None and not getattr(_local, "inspecting", False) and not engine.final_approved:
            label = _final_label(driver, original, command, params or {})
            if label:
                _pause_for_approval(engine, driver, original, label)
        return original(command, params)

    driver.execute = execute
    driver._review_guard_original = original
    driver._review_guard_installed = True


def confirm_final(driver, label: str) -> None:
    """Pause for approval BEFORE a click that pays although its element carries no 'pay' wording. Seen 8 Dec 2026:
    Croma's net-banking bank tile ('HDFC') goes straight to the bank's login page and Croma records a
    'Payment Pending' order. No-op when approval is off or this run is already approved."""
    engine = getattr(_local, "engine", None)
    if engine is None or engine.final_approved:
        return
    _pause_for_approval(engine, driver, getattr(driver, "_review_guard_original", None) or driver.execute, label)


def _script(original, script: str, args: list) -> Any:
    _local.inspecting = True
    try:
        return original(Command.W3C_EXECUTE_SCRIPT, {"script": script, "args": args}).get("value")
    except Exception:
        return None
    finally:
        _local.inspecting = False


def _is_final(text: Any) -> Optional[str]:
    text = str(text or "").strip()
    if not text or len(text) > MAX_LABEL_CHARS:
        return None
    match = FINAL_RE.search(text)
    return text if match else None


def _on_cart_page(original) -> bool:
    _local.inspecting = True
    try:
        url = original(Command.GET_CURRENT_URL, {}).get("value") or ""
    except Exception:
        url = ""
    finally:
        _local.inspecting = False
    return bool(CART_URL_RE.search(url))


def _final_label(driver, original, command: str, params: dict) -> Optional[str]:
    from selenium.webdriver.remote.webelement import WebElement

    label = None
    if command == Command.CLICK_ELEMENT and params.get("id"):
        label = _is_final(_script(original, _TEXT_JS, [WebElement(driver, params["id"])]))
    elif command in (Command.W3C_EXECUTE_SCRIPT, Command.W3C_EXECUTE_SCRIPT_ASYNC, "executeScript", "executeAsyncScript"):
        script = str(params.get("script") or "")
        if re.search(r"click|submit|dispatchEvent", script, re.I):
            for arg in params.get("args") or []:
                if isinstance(arg, WebElement):
                    label = _is_final(_script(original, _TEXT_JS, [arg]))
                    if label:
                        break
            if not label and FINAL_RE.search(script):
                label = FINAL_RE.search(script).group(0)
    elif command == "executeCdpCommand":
        cmd, cdp = params.get("cmd"), params.get("params") or {}
        if cmd == "Input.dispatchMouseEvent" and cdp.get("type") == "mousePressed":
            label = _is_final(_script(original, _POINT_JS, [cdp.get("x", 0), cdp.get("y", 0)]))
        elif cmd == "Input.dispatchKeyEvent" and cdp.get("key") in ("Enter", " ") and cdp.get("type") in ("keyDown", "rawKeyDown"):
            label = _is_final(_script(original, _ACTIVE_JS, []))
    elif command == Command.W3C_ACTIONS:
        for source in params.get("actions") or []:
            steps = source.get("actions") or []
            if not any(step.get("type") == "pointerDown" for step in steps):
                continue
            for step in steps:
                origin = step.get("origin")
                if isinstance(origin, dict) and ELEMENT_KEY in origin:   # already-encoded element reference
                    origin = WebElement(driver, origin[ELEMENT_KEY])
                if isinstance(origin, WebElement):
                    label = _is_final(_script(original, _TEXT_JS, [origin]))
                elif step.get("type") == "pointerMove" and origin in (None, "viewport"):
                    label = _is_final(_script(original, _POINT_JS, [step.get("x", 0), step.get("y", 0)]))
                if label:
                    break
            if label:
                break
    elif command == Command.SEND_KEYS_TO_ELEMENT and params.get("id"):
        keys = "".join(params.get("value") or params.get("text") or "")
        if "" in keys or "" in keys:  # Enter / Return
            label = _is_final(_script(original, _TEXT_JS, [WebElement(driver, params["id"])]))
    if label and _on_cart_page(original):
        return None
    return label


def _rupees(text: str):
    digits = re.sub(r"[^\d.]", "", str(text or ""))
    try:
        return float(digits) if digits else None
    except ValueError:
        return None


def price_jump(expected_unit, quantity, total):
    """Warning text when the store's final total is far above the price seen in search
    (allowance: +15% and ₹150 for COD/platform/delivery fees). None when fine or unknown."""
    try:
        expected = float(expected_unit or 0) * max(1, int(quantity or 1))
    except (TypeError, ValueError):
        return None
    if not expected or total is None:
        return None
    if total > expected * 1.15 + 150:
        return (f"PRICE CHECK: the checkout total ₹{total:,.0f} is ₹{total - expected:,.0f} above the searched price "
                f"₹{expected:,.0f} (+{(total / expected - 1) * 100:.0f}%). The store's price at checkout differs from its listing.")
    # 10 Dec 2026: a Reliance order of 2 reached checkout as Qty 1 (₹339, not ₹678); a total far BELOW the plan is
    # just as wrong as one above it.
    if int(quantity or 1) > 1 and total < expected * 0.65:
        return (f"QUANTITY CHECK: the checkout total ₹{total:,.0f} is well below {int(quantity)} × ₹{float(expected_unit):,.0f} "
                f"(₹{expected:,.0f}); the store may have dropped units. Check the quantity before approving.")
    return None


_QTY_PATTERNS = (r"\bQty\s*:?\s*(\d{1,3})\b", r"\bQuantity\s*(?:is|:)\s*(\d{1,3})\b")


def checkout_quantities(text: str) -> set:
    """Quantities the checkout page states ("Qty: 1" Reliance, "Quantity is 1" Amazon). Pack sizes ("1 Unit") ignored."""
    found = set()
    for pattern in _QTY_PATTERNS:
        found.update(int(n) for n in re.findall(pattern, text or "", re.I))
    return found


def quantity_mismatch(text: str, quantity) -> Optional[str]:
    """Error text when the page states one quantity and it is not the one this order is for."""
    try:
        wanted = int(quantity or 1)
    except (TypeError, ValueError):
        return None
    found = checkout_quantities(text)
    if len(found) == 1 and wanted not in found:
        return (f"QUANTITY CHECK: the store's checkout shows quantity {found.pop()}, but this order is for {wanted}. "
                "Stopped before the final step; nothing was ordered.")
    return None


def _pause_for_approval(engine, driver, original, label: str) -> None:
    # The payment step's own reading of the amount to pay wins (Croma "Payable amount" incl. delivery; JioOnePay
    # "Pay ₹…"): on 8 Dec 2026 the page scan picked Croma's "Amount Payable ₹94,990" (before the ₹89 delivery).
    total = str((getattr(engine, "run_context", None) or {}).get("checkout_total_text") or "") \
        or _script(original, _TOTAL_JS, []) or ""
    _local.inspecting = True
    try:
        url = original(Command.GET_CURRENT_URL, {}).get("value") or ""
    except Exception:
        url = ""
    finally:
        _local.inspecting = False
    engine.approval_event.clear()
    context = getattr(engine, "run_context", None) or {}
    page_text = str(_script(original, "return document.body ? document.body.innerText.slice(0, 30000) : ''", []) or "")
    mismatch = quantity_mismatch(page_text, context.get("quantity") or 1)
    if mismatch:
        engine.log(mismatch, "ERROR")
        raise RuntimeError(mismatch)
    cap = context.get("auto_approve_max_total")
    total_value = _rupees(total)
    price_warning = price_jump(context.get("expected_price"), context.get("quantity") or 1, total_value)
    if total_value:
        context["final_total"] = total_value  # recorded with the order (unit price / total columns)
    try:  # 11 Dec 2026: the store accepted this method at this total (smart plan / instant checks learn from it)
        import store_answers
        method = str(context.get("payment_method") or "").lower()
        method = "cards" if method in ("card", "credit_debit") else method
        store_answers.record(str(getattr(engine, "brand", "")).lower().replace(" digital", "").replace(" ", ""),
                             context.get("account", ""), method, context.get("quantity") or 1, total_value, True, [],
                             bool(context.get("rehearsal")),
                             store_answers.product_key(context.get("product_url"), context.get("product_name")))
    except Exception:
        pass
    if price_warning:
        engine.log(price_warning, "WARNING")
    if cap and price_warning:
        engine.log("Not auto-approving: the checkout price is well above the searched price. Waiting for a person.", "WARNING")
    elif cap and total_value is not None and total_value <= float(cap):
        engine.final_approved = True
        engine.log(f"AUTO-APPROVED by the user's price cap: '{label[:40]}' total {total} <= cap ₹{float(cap):,.0f}.", "ACTION")
        return
    if cap and not price_warning:
        engine.log(f"Price cap ₹{float(cap):,.0f} set, but the page total is {total or 'unreadable'}: waiting for manual approval.", "WARNING")
    with engine.lock:
        previous_status = engine.state.get("status")
        engine.state.update({
            "status": "awaiting_confirmation",
            # approval_id: one-time value the approver must echo back (stale / replayed approvals are refused)
            "final_pending": {"label": label[:80], "total": total, "url": url, "approval_id": secrets.token_hex(8),
                              "since": time.strftime("%H:%M:%S"), "price_warning": price_warning},
            "progress": max(engine.state.get("progress", 0), 90),
        })
    engine.log(
        f"FINAL STEP REACHED: '{label[:60]}'{' · total ' + total if total else ''}. Nothing has been submitted. "
        "Check the live view, then press 'Approve & place order' (or Stop).",
        "HANDOFF",
    )
    if context.get("rehearsal") and not context.get("batch"):
        # 10 Dec 2026 (B11): a single order sent as a rehearsal used to wait for approval like a real one. It now stops
        # here by itself, like bulk rehearsals (whose own watcher stops them; that path is unchanged).
        time.sleep(2)  # the "Final step reached" bar is visible for a moment
        with engine.lock:
            engine.state["final_pending"] = None
            engine.state["notification"] = {"brand": engine.brand, "status": "Rehearsal passed",
                                            "reason": f"Reached '{label[:40]}'{' · ' + total if total else ''}; stopped there, "
                                                      "nothing was ordered.", "time": time.strftime("%H:%M:%S")}
        engine.log(f"Rehearsal: reached '{label[:40]}'{' (' + total + ')' if total else ''}; stopped there, nothing was "
                   "submitted.", "ACTION")
        from unified_automation import AutomationCancelled  # late import (avoid a cycle)
        engine.cancel_event.set()
        raise AutomationCancelled("Rehearsal finished at the final step. Nothing was submitted.")
    deadline = time.time() + APPROVAL_TIMEOUT_S
    while time.time() < deadline:
        if engine.cancel_event.is_set():
            break
        if engine.approval_event.wait(0.5):
            break
    with engine.lock:
        engine.state["final_pending"] = None
    if engine.approval_event.is_set() and not engine.cancel_event.is_set():
        engine.final_approved = True
        with engine.lock:
            engine.state["status"] = previous_status if previous_status not in (None, "awaiting_confirmation") else "running"
        engine.log("Final step approved by the user. Placing the order.", "ACTION")
        return
    from unified_automation import AutomationCancelled  # late import (avoid a cycle)

    engine.cancel_event.set()
    reason = "Stopped by the user" if time.time() < deadline else f"No approval within {int(APPROVAL_TIMEOUT_S // 60)} min"
    raise AutomationCancelled(f"{reason} at the final step ('{label[:40]}'). Nothing was submitted.")
