"""What the store itself says (11 Dec 2026): read the store's own words next to a payment option and in its help
bubble, so the user sees the store's reason verbatim instead of our guess.

Seen on the real stores:
  Amazon   "Cash on Delivery/Pay on Delivery" + "Unavailable for this payment" (greyed radio, no reason given)
  Flipkart "Cash on Delivery  Unavailable (?)" -> hover: "Cash on Delivery(CoD) is not available for this order. It may
           not be supported for the product or selected area, or because of recent account activity."
           "UPI  Unavailable (?)" -> hover: "UPI cannot be used for payments over ₹1,00,000."
Read-only: it only hovers (never clicks) the help icon of the payment option row.
"""
from __future__ import annotations

import re
import time
from typing import Any, List, Optional

# Finds the payment option row whose text starts with the label and that the store marks as unavailable / disabled.
_ROW_JS = r"""
const pat = new RegExp(arguments[0], 'i');
const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
const leaves = [...document.querySelectorAll('label, span, div, p, h3, h4, strong, b')]
  .filter(e => vis(e) && pat.test((e.innerText || '').trim().slice(0, 80)) && (e.innerText || '').length < 120);
for (const leaf of leaves) {
  // a row = this option only: stop before the parent also holds another payment option ("UPI" next to
  // "Cash on Delivery  Unavailable" must not count as UPI being unavailable)
  const others = /\b(UPI|Credit|Debit|Net ?Banking|EMI|Cash on Delivery|Pay on Delivery|Wallet|Gift Card|Pay Later)\b/i;
  const otherIn = el => others.test((el.innerText || '').replace(new RegExp(arguments[0], 'gi'), ' '));
  let row = leaf;
  for (let i = 0; i < 6 && row.parentElement; i++) {
    const t = row.innerText || '';
    if (/unavailable|not available|disabled/i.test(t) || row.querySelector('input:disabled')) break;
    if ((row.parentElement.innerText || '').length > 400 || otherIn(row.parentElement)) break;
    row = row.parentElement;
  }
  if (otherIn(row)) continue;
  const t = row.innerText || '';
  if (/unavailable|not available/i.test(t) || row.querySelector('input:disabled')) {
    const notes = [...row.querySelectorAll('[title], [aria-label], [data-tooltip], [data-a-popover]')]
      .map(e => e.getAttribute('title') || e.getAttribute('aria-label') || e.getAttribute('data-tooltip') || '')
      .filter(x => x && x.length > 8);
    const icons = [...row.querySelectorAll('svg, img, i, [class*=icon], [class*=info], [class*=tooltip], [role=img]')].filter(vis);
    return {text: t, notes: notes, icons: icons.slice(-3)};
  }
}
return null;
"""

_TOTAL_RE = re.compile(r"(?:Order Total|Total Amount|Amount Payable|Payable amount|Total Payable|You Pay)\s*:?\s*₹\s?([\d,]+(?:\.\d+)?)", re.I)


def _clean(lines: List[str], label_pattern: str) -> List[str]:
    out: List[str] = []
    for line in lines:
        line = re.sub(r"\s+", " ", str(line or "")).strip()
        line = re.sub(r"\s*[?\u24d8]+$", "", line).strip()  # the help icon's "?" / "ⓘ" glued to the text
        if not line or len(line) > 300 or re.fullmatch(r"[?ⓘi]", line):
            continue
        # the option's own name ("Cash on Delivery/Pay on Delivery") is not the store's message: drop it, also when
        # it is glued to the message on one line
        rest = re.sub(label_pattern, " ", line, flags=re.I)
        if not re.sub(r"[\s/|,:\-–]+", "", rest):
            continue
        m = re.match(r"^(?:\s*(?:%s)\s*[/|,:\-–]?\s*)+" % label_pattern, line, flags=re.I)
        if m and re.match(r"[A-Z]", line[m.end():]):  # "…Pay on Delivery Unavailable for…", not "UPI cannot be…"
            line = line[m.end():].strip()
        if line not in out:
            out.append(line)
        continue
        if line not in out:
            out.append(line)
    return out


def option_unavailable(driver, label_pattern: str, hover: bool = True) -> Optional[List[str]]:
    """If the store shows the payment option (regex `label_pattern`, e.g. r"cash on delivery") as unavailable, return
    the store's own words for it (row text + help bubble), else None. Never clicks anything."""
    try:
        found = driver.execute_script(_ROW_JS, label_pattern)
    except Exception:
        return None
    if not isinstance(found, dict):
        return None
    lines = (found.get("text") or "").split("\n") + list(found.get("notes") or [])
    if hover:
        try:
            from selenium.webdriver.common.action_chains import ActionChains
            before = set((driver.execute_script("return document.body.innerText") or "").split("\n"))
            for icon in found.get("icons") or []:
                ActionChains(driver).move_to_element(icon).pause(1.2).perform()
                after = (driver.execute_script("return document.body.innerText") or "").split("\n")
                lines += [l for l in after if l.strip() and l not in before and 10 <= len(l.strip()) <= 300]
            ActionChains(driver).move_by_offset(-250, 0).perform()
        except Exception:
            pass
    return _clean(lines, label_pattern) or ["Unavailable"]


def page_total(driver) -> Optional[float]:
    """The order total the payment page shows (₹), if readable."""
    try:
        text = driver.execute_script("return document.body ? document.body.innerText : ''") or ""
    except Exception:
        return None
    m = _TOTAL_RE.search(text)
    return float(m.group(1).replace(",", "")) if m else None


def quote(store: str, words: List[str]) -> str:
    # a bare "Unavailable" adds nothing when the store also gave its reason
    words = [w for w in words if not (len(words) > 1 and w.strip().lower() == "unavailable")]
    text = " ".join(words).strip()
    return f"{store} says: “{text if text[-1:] in '.!?' else text + '.'}”"


def advance_words(driver) -> List[str]:
    """Lines where the store asks for an online advance before Cash on Delivery (Flipkart 11 Dec 2026, profile 1:
    "Pay ₹250 online as advance now, and the rest ₹10,378 on delivery.")."""
    try:
        text = driver.execute_script("return document.body ? document.body.innerText : ''") or ""
    except Exception:
        return []
    lines = [re.sub(r"\s+", " ", l).strip() for l in text.split("\n")]
    found = [l for l in lines if re.search(r"advance", l, re.I) and "₹" in l and 15 <= len(l) <= 200]
    found.sort(key=lambda l: ("rest" not in l.lower(), -len(l)))  # the one that states both amounts first
    return found[:1]


def unavailable_message(engine: Any, store: str, method_name: str, words: List[str], total: Optional[float],
                        headline: Optional[str] = None) -> str:
    """The user-facing message: the store's words + the facts of this order, no guessed cause."""
    ctx = getattr(engine, "run_context", None) or {}
    qty = int(ctx.get("quantity") or 1)
    facts = [f"profile {ctx.get('account', '?')}", f"{qty} unit{'s' if qty > 1 else ''}"]
    if total:
        facts.append(f"order total ₹{total:,.0f}")
    ctx["store_says"] = {"method": method_name, "words": words, "total": total, "at": time.strftime("%Y-%m-%d %H:%M")}
    return (f"{headline or method_name + ' not available'} ({', '.join(facts)}). {quote(store, words)} Nothing was ordered; "
            "try fewer units per order, another profile, or another payment method.")
