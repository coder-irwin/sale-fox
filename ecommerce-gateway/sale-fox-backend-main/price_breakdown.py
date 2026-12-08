"""Every price a buyer can actually get for one product on one store, read live from the store.

For each product page (via product_details.get_details):
  listed      the store's selling price
  offers      EVERY bank / card / cashback offer on the page, each with the price after applying it
              (offers with a minimum order the product doesn't reach are shown, but marked "not applicable")
  best        the lowest price reachable with one offer (instant discounts and cashback both count;
              cashback is labelled because it is credited later)
  gst         whether the store offers a GST invoice for this product, and how that was VERIFIED:
                Amazon   - product page text ("business pricing and GST input tax credit")
                Flipkart - only visible at checkout: verified by a checkout run that stops at the
                           Order Summary (start_gst_check); never assumed
              price_ex_gst = listed / 1.18 (input tax credit for a GST-registered buyer, 18% slab for
              phones / audio / electronics) - shown only when GST invoice is verified available
  cod_fee     Flipkart's COD handling fee seen at checkout (₹29 on 6 Dec 2026) is NOT included: it is
              read at the final step of an order.

Amazon's full offer list ("See all offers & discounts" sheet: per-bank "Save ₹50 · SBI Credit Card",
"Save ₹1,249 as cashback · Amazon Pay ICICI") is only rendered by JavaScript, so it is read in the
Amazon checkout profile's own Chrome (a separate tab), verified live 6 Dec 2026.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("price-breakdown")
BACKEND_ROOT = Path(__file__).resolve().parent
GST_RATE = 0.18
_browser_lock = threading.Lock()  # kept for helper scripts; the module itself locks per store (below)
_store_locks: Dict[str, threading.Lock] = {}
_store_locks_guard = threading.Lock()


def _store_lock(store_dir: str) -> threading.Lock:
    """One lock per store browser profile. A single global lock made the 'all offers & GST' read go store after store
    (60-95 s for 5 stores, 8 Dec 2026); each store has its own Chrome profile, so different stores can run together."""
    with _store_locks_guard:
        return _store_locks.setdefault(store_dir, threading.Lock())


_breakdown_cache: Dict[tuple, tuple] = {}
BREAKDOWN_CACHE_SECONDS = 900
_gst_lock = threading.Lock()


def _num(text: Any) -> Optional[float]:
    m = re.search(r"(\d[\d,]*(?:\.\d+)?)", str(text or ""))
    return float(m.group(1).replace(",", "")) if m else None


def parse_offer(offer: Dict[str, Any], price: Optional[float]) -> Dict[str, Any]:
    """Saving in ₹ for one offer at this price, and the price after it (None when it can't apply)."""
    discount = str(offer.get("discount") or "")
    text = str(offer.get("text") or "")
    blob = f"{discount} {offer.get('card') or ''} {text}"
    low = blob.lower()
    kind = ("emi" if re.search(r"emi interest|no cost emi", low)
            else "instant" if "instant discount" in low  # Croma: "Instant discount ... inclusive of cashback"
            else "cashback" if re.search(r"cashback|neucoins", low) else "instant")
    saving = None
    if offer.get("type") == "EMI offer" or re.search(r"₹\s*[\d,]+(?:\.\d+)?\s*/\s*m\b", text):
        # an EMI plan: "₹4,958/m" is the instalment, not a saving. Only an explicit "+ ₹2,000 off" cuts the price.
        extra = re.search(r"₹\s*(\d[\d,]*)", discount) if discount else None
        saving = float(extra.group(1).replace(",", "")) if extra else None
        kind = "emi"
        applicable = saving is not None and price is not None
        who = " ".join(x for x in (offer.get("bank"), offer.get("card")) if x).strip()
        return {
            "eligibility": f"only when paying with {who}" if who else "EMI on eligible cards",
            "bank": offer.get("bank") or None, "card": offer.get("card") or None, "type": "EMI offer", "kind": kind,
            "text": text, "saving": saving, "min_order": None, "applicable": bool(applicable),
            "price_after": round(price - saving, 2) if applicable else None,
            "note": ("No Cost EMI plus an instant discount" if saving else
                     "No Cost EMI: interest paid by the bank, not a price cut" if re.search(r"no cost emi", text, re.I) else
                     "EMI plan (interest may apply), not a price cut"),
        }
    m = re.search(r"(\d+(?:\.\d+)?)\s*%", discount or text)
    if m and price:
        saving = price * float(m.group(1)) / 100
        cap = re.search(r"up\s*to\s*(?:₹|rs\.?)\s*(\d[\d,]*)", low)
        if cap:
            saving = min(saving, float(cap.group(1).replace(",", "")))
    if saving is None:
        m = re.search(r"₹\s*(\d[\d,]*(?:\.\d+)?)", discount) or re.search(r"(?:save|get|upto|up to|flat)\s*₹\s*(\d[\d,]*(?:\.\d+)?)", low) \
            or re.search(r"₹\s*(\d[\d,]*(?:\.\d+)?)", text)
        if m:
            saving = float(m.group(1).replace(",", ""))
    minimum = re.search(r"(?:orders?|shop|purchase|spend)[^₹]{0,25}(?:above|over|of|for|min(?:imum)?)\s*(?:rs\.?|₹)\s*(\d[\d,]*)", low)
    min_order = float(minimum.group(1).replace(",", "")) if minimum else None
    applicable = kind != "emi" and saving is not None and price is not None and (min_order is None or price >= min_order)
    note = []
    if kind == "cashback":
        note.append("cashback, credited later")
    if kind == "emi":
        note.append("EMI interest saving, not a price cut")
    if re.search(r"\bup\s*to\b|\bupto\b", low) and kind != "emi":
        note.append("up to")
    if min_order and price is not None and price < min_order:
        note.append(f"needs order ≥ ₹{min_order:,.0f}")
    card = re.sub(r"\s*•\s*cashback\b", "", str(offer.get("card") or ""), flags=re.I).strip()
    who = " ".join(x for x in (offer.get("bank"), card) if x).strip()
    eligibility = []
    if who:
        eligibility.append(f"only when paying with {who}")
    if min_order:
        eligibility.append(f"order ≥ ₹{min_order:,.0f}")
    if kind == "cashback":
        eligibility.append("credited after delivery / return period")
    return {
        "eligibility": "; ".join(eligibility) or "conditions in the store's T&C",
        "bank": offer.get("bank") or None,
        "card": offer.get("card") or None,
        "type": offer.get("type") or "Offer",
        "kind": kind,
        "text": text or discount,
        "saving": round(saving, 2) if saving is not None else None,
        "min_order": min_order,
        "applicable": bool(applicable),
        "price_after": round(price - saving, 2) if applicable else None,
        "note": ", ".join(note) or None,
    }


# ---------------------------------------------------------------------------
# Amazon: full offer sheet (JavaScript) in the Amazon profile's Chrome
# ---------------------------------------------------------------------------

_AMAZON_SHEET_JS = r"""
const head = [...document.querySelectorAll('*')].find(e => e.childElementCount===0 && e.textContent.trim()==='PAYMENT OFFERS');
if (!head) return null;
let sheet = head; for (let i=0;i<8 && sheet;i++){ sheet = sheet.parentElement; if (sheet && sheet.textContent.includes('CASHBACK OFFERS')) break; }
if (!sheet) return null;
const rows = [];
for (const s of [...sheet.querySelectorAll('*')].filter(e => e.childElementCount===0 && /^(Save|Get) ₹/.test(e.textContent.trim()))) {
  let c = s; for (let i=0;i<5;i++){ c = c.parentElement; if (c.querySelector('img') || /Bank|Card|Pay/.test(c.innerText)) break; }
  const lines = c.innerText.split('\n').map(x => x.trim()).filter(x => x && x !== 'Details' && x !== 'Collected');
  const imgs = [...c.querySelectorAll('img')].map(i => (i.alt || i.src.split('/').pop()).replace(/\.svg$/,''));
  rows.push({head: s.textContent.trim(), lines, imgs});
}
return rows;
"""


def profile_tab(store_dir: str, engine_key: str, account: int = 1):
    """A new tab in the store's signed-in profile Chrome (started in the background if closed, restarted if stale).
    Use with close_profile_tab(); callers hold _browser_lock."""
    import sys
    sys.path.insert(0, str(BACKEND_ROOT / "automation"))
    import chrome_session
    from selenium import webdriver
    from unified_automation import ACTIVE_RUN_STATUSES, get_engine
    port = chrome_session.debug_port(store_dir, account)
    engine = get_engine(engine_key)

    def launch():
        if engine.state.get("status") in ACTIVE_RUN_STATUSES:
            raise RuntimeError(f"The {engine_key} browser is busy with a checkout; try again shortly.")
        # Reading pages must never open a window on the owner's screen (scripts outside the app lack the app's
        # AUTOMATION_BROWSER_MODE=background setting, which made Chrome appear visibly on 7 Dec).
        import os
        os.environ["AUTOMATION_BROWSER_MODE"] = "background"
        engine.show_browser = False
        engine.driver = None
        engine.launch_browser(account)

    if not chrome_session.devtools_alive(port):
        launch()
    options = webdriver.ChromeOptions()
    options.debugger_address = f"127.0.0.1:{port}"
    try:
        driver = webdriver.Chrome(options=options)
    except Exception as exc:  # noqa: BLE001 - stale window (e.g. no open page): restart it once
        logger.info("%s profile window not reachable (%s); restarting it", engine_key, str(exc)[:80])
        launch()
        driver = webdriver.Chrome(options=options)
    driver.switch_to.new_window("tab")
    return driver


def close_profile_tab(driver) -> None:
    """Close our tab but never the window's last one (a page-less Chrome refuses the next connection)."""
    try:
        if len(driver.window_handles) > 1:
            driver.close()
        else:
            driver.get("about:blank")
    except Exception:  # noqa: BLE001
        pass


def _amazon_emi_plans(text: str) -> List[Dict[str, Any]]:
    """'Amazon Pay ICICI Bank Credit Card / ₹20,999.67 x 3m | No Cost EMI / Total: ₹62,999 | ₹299 processing fee by bank'."""
    lines = [x.strip() for x in (text or "").split("\n") if x.strip()]
    plans = []
    for i, line in enumerate(lines):
        m = re.match(r"₹\s*([\d,]+(?:\.\d+)?)\s*x\s*(\d+)\s*m\b(.*)", line)
        if not m or i == 0:
            continue
        bank = lines[i - 1]
        total = lines[i + 1] if i + 1 < len(lines) and lines[i + 1].lower().startswith("total") else ""
        plans.append({"type": "EMI offer", "bank": bank[:60], "card": "Credit Card (EMI)", "discount": "",
                      "text": f"{line} · {total}".strip(" ·")})
    return plans


def _amazon_sheet(url: str) -> Optional[List[Dict[str, Any]]]:
    """Per-bank Amazon offers from 'See all offers & discounts' (None if it could not be read)."""
    import sys
    sys.path.insert(0, str(BACKEND_ROOT / "automation"))
    import chrome_session
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    emi_text = ""
    with _store_lock("amazon"):
        driver = profile_tab("amazon", "amazon", 1)
        driver.set_page_load_timeout(40)
        try:
            try:
                driver.get(url)
            except Exception:
                pass
            link = []
            for _ in range(20):
                time.sleep(0.5)
                link = [e for e in driver.find_elements(By.XPATH, "//*[normalize-space()='See all offers & discounts']") if e.is_displayed()]
                if link:
                    break
            if not link:
                return None
            driver.execute_script("arguments[0].click()", link[0])
            rows = None
            for _ in range(16):
                time.sleep(0.5)
                rows = driver.execute_script(_AMAZON_SHEET_JS)
                if rows:
                    break
            # second tab of the sheet: EMI plans (No Cost EMI per card, with the bank's processing fee)
            try:
                tab = [e for e in driver.find_elements(By.XPATH, "//*[normalize-space(.)='EMI plans']") if e.is_displayed()]
                if tab:
                    driver.execute_script("arguments[0].click()", tab[-1])
                    time.sleep(2)
                    emi_text = driver.execute_script(
                        "const s=[...document.querySelectorAll('*')].find(e=>e.childElementCount && /PAYMENT OFFERS/.test(e.innerText||'')"
                        " && /CASHBACK OFFERS/.test(e.innerText||'') && e.innerText.length<8000); return s ? s.innerText : ''") or ""
            except Exception:  # noqa: BLE001 - the EMI tab is optional
                emi_text = ""
        finally:
            close_profile_tab(driver)
    if not rows:
        return None
    offers, seen = [], set()
    for row in rows:
        lines = [x for x in row["lines"] if x != row["head"]]
        if any("select card at checkout" in x.lower() for x in lines):
            continue  # the sheet's tab header ("Full payment · Save ₹1,249"), not an offer
        bank = next((x for x in lines if re.search(r"card|bank|pay later|amazon pay", x, re.I) and len(x) < 60), None)
        using = re.search(r"using (.+?)(?:\.|$)", " ".join(lines))
        if not bank and using:
            bank = using.group(1).strip()[:60]
        if not bank and row["imgs"] and not re.match(r"^[A-Za-z0-9]{12,}$", row["imgs"][0]):
            bank = row["imgs"][0].replace("_", " ")
        detail = next((x for x in lines if x != bank), "")
        key = (row["head"], bank, detail)
        if key in seen:
            continue
        seen.add(key)
        offers.append({"type": "Cashback" if "cashback" in (row["head"] + detail).lower() else "Bank offer",
                       "bank": bank, "card": None, "discount": row["head"], "text": detail or row["head"]})
    offers += _amazon_emi_plans(emi_text)
    return offers



# ---------------------------------------------------------------------------
# Reliance Digital: product page in the Reliance profile's Chrome (plain requests get HTTP 403)
# Verified 6 Dec 2026 (Galaxy S25): "Bank Offers" -> "View All" lists e.g.
#   "Instant discount of ₹14,000.00 on Sbi Bank Credit Card", "10% Instant Discount on HDFC Bank Credit Card Txns",
#   "Pay with UPI & Get 10% up to Rs. 10000 Instant Discount"; the page shows "Effective Price" per offer.
# ---------------------------------------------------------------------------

def _reliance_page(url: str) -> Dict[str, Any]:
    import sys
    sys.path.insert(0, str(BACKEND_ROOT / "automation"))
    import chrome_session
    from selenium import webdriver
    port = chrome_session.debug_port("reliance-digital", 1)
    if not chrome_session.devtools_alive(port):
        raise RuntimeError("The Reliance browser profile is not open (it is started by a Reliance search or checkout).")
    with _store_lock("reliance-digital"):
        options = webdriver.ChromeOptions()
        options.debugger_address = f"127.0.0.1:{port}"
        driver = webdriver.Chrome(options=options)
        driver.set_page_load_timeout(30)
        driver.switch_to.new_window("tab")
        try:
            try:
                driver.get(url)
            except Exception:
                pass
            text = ""
            for _ in range(24):
                time.sleep(0.5)
                text = driver.execute_script("return document.body.innerText") or ""
                if "Bank Offers" in text or "Out of Stock" in text or "Add to Cart" in text:
                    break
            opened = driver.execute_script("""const all=[...document.querySelectorAll('*')].filter(e=>e.childElementCount===0&&e.offsetParent);
              const b=all.findIndex(e=>e.textContent.trim()==='Bank Offers'); if (b<0) return false;
              const v=all.slice(b).find(e=>e.textContent.trim()==='View All'); if(v){v.click(); return true} return false""")
            sheet = ""
            if opened:
                time.sleep(2.5)
                sheet = driver.execute_script("return document.body.innerText") or ""
            price = driver.execute_script(r"""try{const s=JSON.stringify(window.__INITIAL_STATE__.productDetailsPage.product_meta);
              const m=s.match(/"effective":\{"min":(\d+(?:\.\d+)?)/); return m?Number(m[1]):null}catch(e){return null}""")
        finally:
            close_profile_tab(driver)
    return {"text": text, "sheet": sheet, "price": price}


def _reliance_offers(text: str) -> List[Dict[str, Any]]:
    offers, seen = [], set()
    lines = [x.strip() for x in text.split("\n") if x.strip()]
    for line in lines:
        line = re.sub(r"\s*Read - T&C\s*$", "", line)
        if line.startswith("Save maximum") or not re.search(r"discount|cashback", line, re.I):
            continue
        m = re.match(r"Instant discount of ₹([\d,]+(?:\.\d+)?) on (.+)$", line, re.I)
        if m:
            bank, discount = m.group(2).strip(), f"₹{float(m.group(1).replace(',', '')):,.0f}"
        else:
            m = re.search(r"(\d+(?:\.\d+)?)%", line)
            if not m:
                continue
            discount = f"{m.group(1)}%"
            b = re.search(r"(?:on|with)\s+(.+?)\s*(?:Txns|Card Txns|$)", line)
            bank = "UPI" if "upi" in line.lower() else (b.group(1).strip() if b else None)
            if not re.search(r"up to", line, re.I):
                line += " (up to; cap in store T&C)"
        key = (bank, discount)
        if key in seen:
            continue
        seen.add(key)
        offers.append({"type": "Bank offer", "bank": bank, "card": None, "discount": discount, "text": line})
    return offers


# ---------------------------------------------------------------------------
# JioMart / Croma: product page text in each store's own profile Chrome (offers are rendered by JavaScript)
# Verified 6 Dec 2026 (Galaxy S25):
#   JioMart  "HDFC BANK 12% Instant Discount up to Rs.9000 on Full Swipe - Credit Card" + "Effective Price: ₹65,999"
#   Croma    "Instant discount of Rs.14000 on AXIS Bank Credit Card. Discounted price ... T&C Apply."
# ---------------------------------------------------------------------------

def _profile_page_text(store_dir: str, url: str, ready=("Offer", "offer")) -> str:
    import sys
    sys.path.insert(0, str(BACKEND_ROOT / "automation"))
    import chrome_session
    from selenium import webdriver
    port = chrome_session.debug_port(store_dir, 1)
    if not chrome_session.devtools_alive(port):
        raise RuntimeError(f"The {store_dir} browser profile is not open (it opens with a checkout run).")
    with _store_lock(store_dir):
        options = webdriver.ChromeOptions()
        options.debugger_address = f"127.0.0.1:{port}"
        driver = webdriver.Chrome(options=options)
        driver.set_page_load_timeout(30)
        driver.switch_to.new_window("tab")
        try:
            try:
                driver.get(url)
            except Exception:
                pass
            text = ""
            for _ in range(24):
                time.sleep(0.5)
                text = driver.execute_script("return document.body.innerText") or ""
                if any(w in text for w in ready) and len(text) > 2000:
                    # offers lower on the page load lazily: scroll, then wait until the text stops changing
                    last = ""
                    for _step in range(8):
                        driver.execute_script("window.scrollBy(0, 900)")
                        time.sleep(0.8)
                        text = driver.execute_script("return document.body.innerText") or text
                        if text == last:
                            break
                        last = text
                    break
            return text
        finally:
            close_profile_tab(driver)


def _jiomart_offers(text: str) -> List[Dict[str, Any]]:
    lines = [x.strip() for x in text.split("\n") if x.strip()]
    offers, seen = [], set()
    for i, line in enumerate(lines[:-1]):
        nxt = lines[i + 1]
        m = re.match(r"Effective Price:\s*₹\s*([\d,]+)", nxt)
        if not m or not re.search(r"discount|cashback|off|offer", line, re.I) or line in seen:
            continue
        seen.add(line)
        bank = re.search(r"\b(HDFC|SBI|ICICI|AXIS|IDBI|KOTAK|BOB|RBL|HSBC|IDFC|INDUSIND|YES|AU|ONE ?CARD|Reliance SBI(?: PRIME)? Card)\b", line, re.I)
        kind_card = "Debit Card" if "debit" in line.lower() else "Credit Card" if "credit" in line.lower() or "card" in line.lower() else None
        offers.append({"type": "Bank offer", "bank": (bank.group(1).upper() if bank else None), "card": kind_card,
                       "discount": "", "text": line, "effective": float(m.group(1).replace(",", ""))})
    # No Cost EMI per bank ("No Cost EMI on Icici Bank Credit Cards" + "Effective Price: ₹94,896"): the bank pays the
    # interest, so the effective cost is lower. Shown as an EMI offer (one per bank: the first = best tenure).
    emi_seen = set()
    for i, line in enumerate(lines[:-1]):
        m = re.match(r"No Cost EMI on (.+?) Bank (Credit|Debit) Cards?$", line, re.I)
        eff = re.match(r"Effective Price:\s*₹\s*([\d,]+)", lines[i + 1])
        if m and eff and m.group(1).lower() not in emi_seen:
            emi_seen.add(m.group(1).lower())
            offers.append({"type": "EMI offer", "bank": m.group(1).upper(), "card": f"{m.group(2).title()} Card (No Cost EMI)",
                           "discount": "", "text": f"{line}; effective price ₹{eff.group(1)}",
                           "effective": float(eff.group(1).replace(",", ""))})
    # Both layouts can appear on one page: offers with an "Effective Price" line and plain lines under "Bank Offers".
    known = {o["text"][:60].lower() for o in offers}
    for extra in _jiomart_plain_offers(lines):
        if extra["text"][:60].lower() not in known and not any(k[:40] in extra["text"].lower() for k in known):
            offers.append(extra)
    return offers


def _shorthand(text: str) -> str:
    """'Upto Rs.10K*off ... Min spend Rs.15K*' -> '₹10000 ... spend above ₹15000' (what parse_offer understands)."""
    t = re.sub(r"(?:Rs\.?|₹)\s*(\d+(?:\.\d+)?)\s*K\b", lambda m: f"₹{int(float(m.group(1)) * 1000)}", text, flags=re.I)
    t = re.sub(r"Rs\.?\s*(?=\d)", "₹", t, flags=re.I)
    t = re.sub(r"min(?:imum)?\.?\s*spend", "spend above", t, flags=re.I)
    return t.replace("*", " ").replace("|", " ")


def _jiomart_plain_offers(lines: List[str]) -> List[Dict[str, Any]]:
    """Offers listed as plain lines under 'Bank Offers' (no 'Effective Price' line under each)."""
    offers, seen = [], set()
    for i, line in enumerate(lines):
        if re.search(r"per month|emi available", line, re.I):
            continue
        if not re.search(r"(\d+\s*%|rs\.?\s*\d|₹\s*\d).{0,60}(cashback|off|discount)|(cashback|discount).{0,40}(\d+\s*%|rs\.?\s*\d|₹\s*\d)", line, re.I):
            continue
        near_heading = any(re.fullmatch(r"bank offers?", x, re.I) for x in lines[max(0, i - 6):i + 1])
        if not (near_heading or re.search(r"card|bank|\bcc\b", line, re.I)):
            continue
        key = line[:80].lower()
        if key in seen:
            continue
        seen.add(key)
        text = _shorthand(line)
        bank = re.search(r"\b(HDFC|SBI|ICICI|AXIS|IDBI|KOTAK|BOB|RBL|HSBC|IDFC|INDUSIND|YES|AU|ONE ?CARD|Reliance SBI(?: PRIME)? Card|multi-bank)\b", line, re.I)
        card = "Debit Card" if "debit" in line.lower() else "Credit Card" if re.search(r"credit|\bcc\b|card", line, re.I) else None
        offers.append({"type": "Bank offer", "bank": bank.group(1) if bank else None, "card": card, "discount": "", "text": text})
    return offers


def _croma_offers(text: str) -> List[Dict[str, Any]]:
    offers, seen = [], set()
    for line in (x.strip() for x in text.split("\n")):
        # "Instant discount of Rs. 4,000 on X Bank Credit Card" and "Instant discount Rs.4000 on AXIS Bank Credit Card",
        # also EMI-linked: "Instant discount Rs.5000 upto 24 months Low-cost EMI on SBI, ICICI & AXIS Bank Credit Card"
        m = re.match(r"Instant discount (?:of )?Rs\.?\s*([\d,]+)\s*(.*?)\bon (.+?(?:Credit|Debit) Card|.+?Card|.+?Bank)\b", line, re.I)
        if m:
            emi = re.search(r"(?:no|low)[- ]cost emi", m.group(2), re.I)
            who = m.group(3).strip()
            key = (m.group(1), who.lower(), m.group(2).strip().lower())
            if key not in seen:
                seen.add(key)
                bank = re.sub(r"\s*(credit|debit)\s*card$", "", who, flags=re.I).strip()
                card = ("Credit Card" if re.search(r"credit", who, re.I) else "Debit Card" if re.search(r"debit", who, re.I) else None)
                if emi:
                    card = f"{card or 'Card'} on {emi.group(0)}"
                offers.append({"type": "Bank offer", "bank": bank, "card": card,
                               "discount": f"₹{int(m.group(1).replace(',', '')):,}", "text": line[:220]})
        elif re.match(r"Get up to \d+% NeuCoins", line) and line[:60] not in seen:
            seen.add(line[:60])
            offers.append({"type": "Cashback", "bank": "Tata Neu HDFC / SBI Credit Card", "card": None, "discount": "",
                           "text": line[:220] + " (NeuCoins: cashback as points)"})
    return offers

# ---------------------------------------------------------------------------
# GST
# ---------------------------------------------------------------------------

def _gst_file() -> Path:
    return BACKEND_ROOT / "data" / "gst_checks.json"


def _gst_key(url: str) -> str:
    m = re.search(r"[?&]pid=([A-Z0-9]+)", url or "") or re.search(r"/dp/([A-Z0-9]{10})", url or "")
    return m.group(1) if m else (url or "").split("?")[0]


def gst_checks() -> Dict[str, Any]:
    try:
        return json.loads(_gst_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_gst(key: str, value: Dict[str, Any]) -> None:
    with _gst_lock:
        data = gst_checks()
        data[key] = value
        _gst_file().parent.mkdir(parents=True, exist_ok=True)
        _gst_file().write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def gst_status(store: str, url: str, page_text: str) -> Dict[str, Any]:
    if store == "amazon":
        if re.search(r"GST input tax credit|GST invoice", page_text or "", re.I):
            return {"available": True, "how": "Amazon Business account (GST invoice + business pricing)",
                    "verified": "Amazon product page", "checked_at": None}
        return {"available": None, "how": "Amazon Business", "verified": None, "checked_at": None}
    if store == "flipkart":
        hit = gst_checks().get(_gst_key(url))
        if hit:
            return hit
        return {"available": None, "how": "Flipkart shows GST invoice only at checkout",
                "verified": None, "checked_at": None, "can_check": True}
    if store == "jiomart":
        return {"available": True, "how": "add your GSTIN in the JioMart cart ('Add GSTIN: claim GST credit up to 18%')",
                "verified": "seen in the JioMart cart at checkout, 7 Dec 2026", "checked_at": "2026-12-07"}
    if store == "reliance":
        return {"available": True, "how": "'Get GST Invoice' on Reliance Digital's order review page",
                "verified": "seen at Reliance Digital checkout, 7 Dec 2026", "checked_at": "2026-12-07"}
    if store == "croma":
        return {"available": True, "how": "GST number field on Croma's checkout ('GST Information (Optional)')",
                "verified": "seen at Croma checkout (shipping step), 7 Dec 2026", "checked_at": "2026-12-07"}
    return {"available": None, "how": "not read for this store yet", "verified": None, "checked_at": None}


def start_gst_check(url: str, account: int = 2, gstin: str = "07QQQQQ0002Q1ZZ", product_name: str = "") -> Dict[str, Any]:
    """Flipkart: run the real checkout with the GSTIN up to the Order Summary / final step, then Stop.
    Nothing is ordered. Result is saved per product (pid)."""
    import sys
    sys.path.insert(0, str(BACKEND_ROOT / "automation"))
    from unified_automation import ACTIVE_RUN_STATUSES, get_engine
    import urllib.request
    engine = get_engine("flipkart")
    with engine.lock:
        if engine.state.get("status") in ACTIVE_RUN_STATUSES:
            raise RuntimeError("A Flipkart checkout is running; try the GST check when it has finished.")
    key = _gst_key(url)
    _save_gst(key, {"available": None, "how": "checking at Flipkart checkout…", "verified": None,
                    "checked_at": datetime.now().strftime("%Y-%m-%d %H:%M"), "running": True})

    def worker():
        api = "http://127.0.0.1:5077/api/automation/flipkart"
        def call(path, body=None):
            req = urllib.request.Request(api + path, data=json.dumps(body).encode() if body is not None else None,
                                         headers={"Content-Type": "application/json"}, method="POST" if body is not None else "GET")
            try:
                with urllib.request.urlopen(req, timeout=20) as r:
                    return json.loads(r.read() or b"{}")
            except urllib.error.HTTPError as e:
                return json.loads(e.read() or b"{}")
        result = {"available": None, "how": "Flipkart checkout (Order Summary)", "verified": None,
                  "checked_at": datetime.now().strftime("%Y-%m-%d %H:%M")}
        try:
            started = call("/start", {"account": account, "product_name": product_name or "GST check", "product_url": url,
                                      "payment_method": "cod", "quantity": 1, "gst_number": gstin})
            if started.get("error"):
                raise RuntimeError(started["error"])
            for _ in range(150):
                time.sleep(2)
                st = call("/status")
                logs = " ".join(st.get("logs") or [])
                if "GST invoice already set" in logs or "GST invoice applied" in logs or st.get("final_pending"):
                    result.update(available=True, verified=f"Flipkart checkout showed GSTIN {gstin} on the order")
                    break
                if st.get("status") in ("error", "cancelled", "completed"):
                    err = str(st.get("error") or "")
                    if "GST" in err:
                        result.update(available=False, verified="Flipkart checkout offered no 'Use GST Invoice' for this item")
                    else:
                        result.update(verified=None, how=f"check did not finish: {err[:140]}")
                    break
        except Exception as exc:  # noqa: BLE001
            result.update(how=f"check failed: {exc}"[:200])
        finally:
            call("/stop", {})
            _save_gst(key, result)

    threading.Thread(target=worker, daemon=True, name="gst-check").start()
    return {"status": "started", "key": key}


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def breakdown(store: str, url: str, listed: Optional[float] = None, full_amazon_offers: bool = True,
              refresh: bool = False) -> Dict[str, Any]:
    """Cached for 15 min per listing (the store page is read again on refresh=True)."""
    import time as _t
    key = (store, url, round(float(listed or 0)), full_amazon_offers)
    hit = _breakdown_cache.get(key)
    if hit and not refresh and _t.time() - hit[0] < BREAKDOWN_CACHE_SECONDS:
        return {**hit[1], "from_cache": True}
    result = _breakdown_live(store, url, listed, full_amazon_offers)
    if not result.get("error"):
        _breakdown_cache[key] = (_t.time(), result)
    return result


def _breakdown_live(store: str, url: str, listed: Optional[float] = None, full_amazon_offers: bool = True) -> Dict[str, Any]:
    import product_details
    if store == "reliance":
        try:
            page = _reliance_page(url)
            offers_r = _reliance_offers(page["sheet"] or page["text"])
            details = {"fields": {"price": page["price"], "bank_offers": offers_r, "other_offers": None},
                       "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                       "source": "live product page (Reliance browser profile)", "error": None,
                       "note": None if offers_r else "No bank offers shown on this product page."}
        except Exception as exc:  # noqa: BLE001
            details = {"fields": {}, "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "source": None,
                       "error": f"Could not read the Reliance page: {exc}"[:200], "note": None}
    elif store in ("jiomart", "croma"):
        try:
            text = _profile_page_text(store, url)
            found = _jiomart_offers(text) if store == "jiomart" else _croma_offers(text)
            details = {"fields": {"price": listed, "bank_offers": found, "other_offers": None},
                       "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                       "source": f"live product page ({store} browser profile)", "error": None,
                       "note": None if found else "No bank offers shown on this product page."}
        except Exception as exc:  # noqa: BLE001
            details = {"fields": {"price": listed}, "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                       "source": None, "error": f"Could not read the {store} page: {exc}"[:200], "note": None}
    else:
        details = product_details.get_details(store, url)
    fields = details.get("fields") or {}
    price = _num(fields.get("price")) or listed
    offers = list(fields.get("bank_offers") or [])
    source = details.get("source")
    if store == "amazon" and full_amazon_offers:
        try:
            sheet = _amazon_sheet(url)
        except Exception as exc:  # noqa: BLE001
            logger.info("Amazon offer sheet: %s", exc)
            sheet = None
        if sheet:
            offers = sheet + [o for o in offers if "emi" in (o.get("type", "") + o.get("text", "")).lower()]
            source = "live product page + 'See all offers' sheet"
    parsed = []
    for o in offers:
        entry = parse_offer(o, price)
        if o.get("effective") and price:  # the store printed the price after this offer: use it as is
            entry.update(saving=round(price - o["effective"], 2), price_after=o["effective"], applicable=True,
                         note=(entry["note"] or "") + (", " if entry["note"] else "") + "effective price shown by the store")
        parsed.append(entry)
    applicable = [o for o in parsed if o["applicable"]]
    best = min(applicable, key=lambda o: o["price_after"]) if applicable else None
    gst = gst_status(store, url, " ".join([str(details.get("gst_text") or "")] +
                                          [str(o.get("text")) for o in (fields.get("other_offers") or [])]))
    return {
        "store": store, "url": url, "fetched_at": details.get("fetched_at"), "source": source,
        "error": details.get("error"), "note": details.get("note"),
        "listed": price,
        "offers": parsed,
        "best": best and {"price": best["price_after"], "saving": best["saving"], "bank": best["bank"] or best["text"][:60],
                          "kind": best["kind"], "eligibility": best["eligibility"],
                          # the maths in one line, so nobody has to trust a number blindly
                          "explanation": f"₹{price:,.0f} listed − ₹{best['saving']:,.0f} "
                                         f"{'cashback' if best['kind'] == 'cashback' else 'instant discount'} "
                                         f"({best['eligibility']}) = ₹{best['price_after']:,.0f}"},
        "gst": {**gst, "price_ex_gst": round(price / (1 + GST_RATE), 2) if (price and gst.get("available")) else None,
                "rate_note": "18% slab (phones, audio, electronics): input tax credit for GST-registered buyers"},
        "other_offers": fields.get("other_offers"),
        "delivery": fields.get("delivery"), "seller": fields.get("seller"), "in_stock": fields.get("in_stock"),
    }
