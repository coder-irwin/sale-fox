"""Live product details read from the store's own product page (or product API).

Search-result pages don't show delivery dates, real bank offers or order limits, so when a user opens
a product we fetch THAT product's page and extract what the store actually shows. Every field is
either a real value from the page or None ("Not available"). Nothing is estimated or invented.

Supported (verified 6 Dec 2026 on real pages, see tests_data/):
  Amazon   - offers (Cashback / No Cost EMI / Bank / Partner), delivery dates, colour, specs, seller,
             max quantity when the page has a quantity dropdown
  Flipkart - bank offers (bankOfferGrid), "Delivery by ...", seller, colour
  JioMart  - colour, specs, max quantity per order (moq), availability (catalog product API)
  Croma    - product page is rendered by JavaScript: offers / delivery / quantity not available
"""

from __future__ import annotations

import json
import re
import subprocess
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import List, Any, Dict, Optional
from urllib.parse import urlparse

from bs4 import BeautifulSoup

BACKEND_ROOT = Path(__file__).resolve().parent
CACHE_SECONDS = 600
_cache: Dict[str, Dict[str, Any]] = {}
_cache_lock = threading.Lock()

FIELDS = ["model", "colour", "specs", "price", "mrp", "bank_offers", "other_offers", "delivery", "max_quantity",
          "in_stock", "seller"]


def _clean(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _empty() -> Dict[str, Any]:
    return {field: None for field in FIELDS}


# ---------------------------------------------------------------------------
# Extractors (pure functions over real page content: unit-tested on saved pages)
# ---------------------------------------------------------------------------

def extract_amazon(html: str) -> Dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    out = _empty()
    bank, other = [], []
    for card in soup.select(".offers-items"):
        kind = _clean(card.select_one(".offers-items-title").get_text(" ") if card.select_one(".offers-items-title") else "")
        text = _clean(card.select_one(".offers-items-content").get_text(" ") if card.select_one(".offers-items-content") else "")
        if not text:
            continue
        entry = {"type": kind or "Offer", "text": text}
        (bank if re.search(r"bank|cashback|emi|card", f"{kind} {text}", re.I) else other).append(entry)
    out["bank_offers"] = bank or None
    out["other_offers"] = other or None

    delivery = [_clean(x.get("data-csa-c-delivery-time")) for x in soup.select("[data-csa-c-delivery-time]")]
    delivery = [d for d in dict.fromkeys(delivery) if d]
    if delivery:
        out["delivery"] = {"standard": delivery[0], "fastest": delivery[1] if len(delivery) > 1 else None}

    for row in soup.select("table tr"):
        cells = [_clean(c.get_text(" ")) for c in row.find_all(["th", "td"])]
        if len(cells) >= 2:
            key = cells[0].lower()
            if key in ("colour", "color") and not out["colour"]:
                out["colour"] = cells[1]
            if key in ("model name", "item model number") and not out["model"]:
                out["model"] = cells[1]
    specs = []
    for row in soup.select("#productOverview_feature_div tr"):
        cells = [_clean(c.get_text(" ")) for c in row.find_all("td")]
        if len(cells) >= 2 and cells[0] and cells[1]:
            specs.append(f"{cells[0]}: {cells[1]}")
    out["specs"] = specs or None

    options = [int(o.get("value")) for o in soup.select("select#quantity option, select[name='quantity'] option")
               if str(o.get("value", "")).isdigit()]
    out["max_quantity"] = max(options) if options else None

    seller = soup.select_one("#sellerProfileTriggerId") or soup.select_one(
        "#tabular-buybox .tabular-buybox-text[tabular-attribute-name='Sold by']")
    out["seller"] = _clean(seller.get_text(" ")) if seller else None
    price = soup.select_one(".a-price .a-offscreen")
    out["price"] = _clean(price.get_text()) if price else None
    availability = soup.select_one("#availability")
    if availability:
        text = _clean(availability.get_text(" ")).lower()
        out["in_stock"] = not re.search(r"unavailable|out of stock", text)
    return out


def _json_array_after(html: str, key: str) -> Optional[list]:
    i = html.find(f'"{key}"')
    if i < 0:
        return None
    start = html.find("[", i)
    depth = 0
    for k in range(start, len(html)):
        if html[k] == "[":
            depth += 1
        elif html[k] == "]":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(html[start:k + 1])
                except ValueError:
                    return None
    return None


def _objects_with_key(html: str, key: str, limit: int = 120) -> List[Dict[str, Any]]:
    """Every JSON object in the page data that has `key` (Flipkart keeps bank, EMI and exchange offers in separate
    widgets; 'View all' only shows what is already in the page data)."""
    found, i = [], 0
    needle = f'"{key}"'
    while len(found) < limit:
        i = html.find(needle, i + 1)
        if i < 0:
            break
        depth, j = 0, i
        while j > 0:  # back to the '{' that opens the object holding the key
            c = html[j]
            if c == "}":
                depth += 1
            elif c == "{":
                if depth == 0:
                    break
                depth -= 1
            j -= 1
        depth = 0
        for k in range(j, min(len(html), j + 30000)):
            if html[k] == "{":
                depth += 1
            elif html[k] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        found.append(json.loads(html[j:k + 1]))
                    except ValueError:
                        pass
                    break
    return found


def extract_flipkart(html: str) -> Dict[str, Any]:
    out = _empty()
    offers, seen = [], set()
    grid = list(_json_array_after(html, "bankOfferGrid") or [])
    # all other offer widgets (No Cost EMI per bank, EMI + extra discount, ...) carry the same fields
    grid += [{"value": o} for o in _objects_with_key(html, "offerTitle") if o.get("offerType") != "EXCHANGE"]
    exchange = [o for o in _objects_with_key(html, "offerTitle") if o.get("offerType") == "EXCHANGE"]
    for item in grid:
        value = (item or {}).get("value") or {}
        title = _clean(value.get("offerTitle"))
        sub = ""
        try:
            sub = _clean(value["offerSubTitleRC"]["value"]["contentList"][0]["contentValue"])
        except (KeyError, IndexError, TypeError):
            pass
        amount = _clean(value.get("discountedPriceText"))
        details = []
        try:
            sheet = value["offerSubTitleRC"]["action"]["params"]["offerBottomsheetDetails"]["value"]
            details = [_clean(d.get("contentValue")) for d in sheet.get("staticData", []) if d.get("contentValue")]
        except (KeyError, TypeError):
            pass
        emi = "/m" in amount or "emi" in sub.lower()
        sub_plain = re.sub(r"\s*•\s*cashback\b", "", sub, flags=re.I)
        key = (title, sub_plain, amount)
        if title and key not in seen:
            seen.add(key)
            if emi:
                extra = re.search(r"\+\s*₹\s*([\d,]+)\s*off", sub)
                offers.append({"type": "EMI offer", "bank": title, "card": sub_plain.split("•")[0].strip() + " (EMI)",
                               "discount": f"₹{extra.group(1)}" if extra else "",
                               "text": f"{sub} · {amount}" + (f" ({', '.join(details[:2])})" if details else "")})
            else:
                offers.append({"type": "Bank offer", "bank": title, "card": sub, "discount": amount,
                               "text": "; ".join(details) or f"{amount} {sub}".strip()})
    out["bank_offers"] = offers or None
    if exchange:
        out["other_offers"] = [{"type": "Exchange", "text": f"{_clean(o.get('offerTitle'))}: {_clean(o.get('discountedPriceText'))}"}
                               for o in exchange[:1]]

    soup = BeautifulSoup(html, "html.parser")
    text = _clean(soup.get_text(" "))
    # Specification block is plain "Label Value Label Value ..." text: read each value up to the next label.
    specs = _flipkart_specs(text)
    if specs:
        out["specs"] = [f"{k}: {v}" for k, v in specs.items()]
        out["model"] = " ".join(x for x in (specs.get("Model Name"), specs.get("Model Number")) if x) or None
        out["colour"] = specs.get("Color") or specs.get("Colour")
    m = re.search(r"Delivery by ([A-Za-z]+, \d{1,2} [A-Za-z]{3})", text)
    if m:
        out["delivery"] = {"standard": m.group(1), "fastest": None}
    m = re.search(r"Seller:?\s*([A-Za-z0-9][A-Za-z0-9 &._-]{1,60}?)\s+(?:See other seller|\d(?:\.\d)?\s*★|$)", text)
    if m:
        out["seller"] = m.group(1).strip()
    m = re.search(r'"offers":\{"price":(\d+)', html)
    if m:
        out["price"] = f"₹{int(m.group(1)):,}"
    if '"availability":"https:\\u002f\\u002fschema.org\\u002fInStock"' in html or "schema.org/InStock" in html:
        out["in_stock"] = True
    elif re.search(r"currently unavailable|sold out", text, re.I):
        out["in_stock"] = False
    return out


_FLIPKART_LABELS = [
    "Model Number", "Model Name", "Color", "Colour", "Browse Type", "SIM Type", "Hybrid Sim Slot", "Touchscreen",
    "OTG Compatible", "Quick Charging", "Display Size", "Resolution", "Resolution Type", "GPU", "Display Type",
    "Operating System", "Processor Brand", "Processor Type", "Processor Core", "Primary Clock Speed",
    "Internal Storage", "RAM", "Expandable Storage", "Supported Memory Card Type", "Primary Camera Available",
    "Primary Camera", "Secondary Camera", "Battery Capacity", "Network Type", "Supported Networks", "Bluetooth Support",
    "Wi-Fi", "Width", "Height", "Depth", "Weight", "Warranty Summary", "Sales Package", "Type", "Screen Size",
    "Panel Type", "Refresh Rate", "Response Time", "Brightness", "Processor Name", "SSD Capacity", "Graphic Processor",
]


def _flipkart_specs(text: str) -> Dict[str, str]:
    """Pairs from the specification block, e.g. 'Model Number V2509 Model Name T4 Lite 5G Color ...'."""
    start = text.find("Model Number")
    if start < 0:
        start = text.find("Specifications")
    if start < 0:
        return {}
    block = text[start:start + 4000]
    labels = "|".join(re.escape(label) for label in sorted(_FLIPKART_LABELS, key=len, reverse=True))
    specs: Dict[str, str] = {}
    for m in re.finditer(rf"\b({labels})\b\s+(.+?)(?=\s+\b(?:{labels})\b|$)", block):
        label, value = m.group(1), m.group(2).strip()
        if label not in specs and 0 < len(value) <= 80:
            specs[label] = value
    return specs


def extract_jiomart(product: Dict[str, Any]) -> Dict[str, Any]:
    out = _empty()
    attrs = product.get("attributes") or {}
    out["model"] = _clean(product.get("name")) or None
    out["colour"] = _clean(attrs.get("colour") or attrs.get("color")) or None
    specs = []
    for group in product.get("grouped_attributes") or []:
        for detail in group.get("details") or []:
            key, value = _clean(detail.get("key")), _clean(detail.get("value"))
            line = f"{key}: {value}"
            if key and value and key.lower() not in ("size",) and line not in specs:
                specs.append(line)
    out["specs"] = specs[:15] or None
    moq = product.get("moq") or {}
    out["max_quantity"] = int(moq["maximum"]) if str(moq.get("maximum", "")).isdigit() else None
    if "is_available" in attrs:
        out["in_stock"] = bool(attrs.get("is_available"))
    out["seller"] = "JioMart"
    return out


# ---------------------------------------------------------------------------
# Fetchers (live)
# ---------------------------------------------------------------------------

def _fetch_amazon(url: str) -> str:
    import amazon_scraper as amazon  # loaded from scrapers/brand_scrapers/amazon via sys.path
    amazon.ensure_amazon_cookies()
    cmd = [amazon.CURL_BIN, "-s", "--compressed", "-b", str(amazon.COOKIE_FILE), "-c", str(amazon.COOKIE_FILE),
           "-H", "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
           "-H", "Accept-Language: en-US,en;q=0.9", url]
    return subprocess.check_output(cmd, timeout=20).decode("utf-8", errors="ignore")


def _fetch_flipkart(url: str) -> str:
    import flipkart_scraper as flipkart
    request = urllib.request.Request(url, headers=flipkart.FlipkartScraper()._get_headers())
    with urllib.request.urlopen(request, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def _fetch_jiomart(url: str) -> Dict[str, Any]:
    import jiomart_scraper as jiomart
    slug = urlparse(url).path.rstrip("/").split("/")[-1]
    session = jiomart.JioMartScraper().session
    resp = session.get(f"https://www.jiomart.com/api/service/application/catalog/v1.0/products/{slug}/", timeout=15)
    resp.raise_for_status()
    return resp.json()


def _ensure_paths() -> None:
    import sys
    for store in ("amazon", "flipkart", "jiomart"):
        path = str(BACKEND_ROOT / "scrapers" / "brand_scrapers" / store)
        if path not in sys.path:
            sys.path.insert(0, path)


STORE_HOSTS = {"amazon": "amazon.in", "flipkart": "flipkart.com", "jiomart": "jiomart.com", "croma": "croma.com",
               "reliance": "reliancedigital.in"}


def get_details(store: str, url: str) -> Dict[str, Any]:
    """Fetch and extract live details for one product. Raises ValueError for bad input."""
    store = str(store or "").strip().lower()
    if store not in STORE_HOSTS:
        raise ValueError(f"Unknown store '{store}'.")
    host = (urlparse(str(url or "")).hostname or "").lower()
    if not (host == STORE_HOSTS[store] or host.endswith("." + STORE_HOSTS[store])):
        raise ValueError(f"The link must be a {store} product page.")

    key = f"{store}|{url}"
    with _cache_lock:
        hit = _cache.get(key)
        if hit and time.time() - hit["_at"] < CACHE_SECONDS:
            return {k: v for k, v in hit.items() if k != "_at"}

    _ensure_paths()
    result = {"store": store, "url": url, "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
              "source": "live product page", "fields": _empty(), "note": None, "error": None}
    try:
        if store == "amazon":
            html = _fetch_amazon(url)
            result["fields"] = extract_amazon(html)
            m = re.search(r"[^<>]{0,80}(?:GST input tax credit|Get GST invoice)[^<>]{0,60}", html)
            result["gst_text"] = _clean(m.group(0)) if m else None
        elif store == "flipkart":
            page = _fetch_flipkart(url)
            result["fields"] = extract_flipkart(page)
            if not result["fields"].get("delivery") and "Location not set" in page:
                # Flipkart shows the delivery date only after a delivery location is chosen (8 Dec 2026)
                result["note"] = "Flipkart shows the delivery date only after a delivery location is chosen."
        elif store == "jiomart":
            result["fields"] = extract_jiomart(_fetch_jiomart(url))
            result["source"] = "JioMart product API"
            result["note"] = "JioMart does not expose delivery dates or bank offers through this API."
        elif store == "croma":
            result["note"] = "Croma loads offers, delivery and quantity with JavaScript; not available yet."
        elif store == "reliance":
            result["note"] = "Reliance Digital blocks automated access (HTTP 403)."
    except Exception as exc:  # network / layout problems are reported, never papered over
        result["error"] = f"Could not read the product page: {exc}"
    result["missing"] = [f for f, v in result["fields"].items() if v in (None, [], "")]
    with _cache_lock:
        _cache[key] = {**result, "_at": time.time()}
    return result
