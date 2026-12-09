"""Live scrapers for the brands' own online stores: vivo, OPPO and Mi (Xiaomi) India.

Replaces the former hard-coded catalogues (AUTHENTIC_VIVO_CATALOG / AUTHENTIC_OPPO_CATALOG), which returned
invented or stale prices. Every product here comes from the store's own live data at request time; nothing is
cached into code. Sources (verified 6 Dec 2026):

  vivo  https://shop.vivo.com/in/products/phone      server-rendered page; embedded `productList` entries
        (skuName, proPrice = selling price, salePrice = MRP, stock, spuId -> /in/product/<spuId>).
        Plain HTTP GET, same request a browser makes.
  OPPO  https://www.oppo.com/in/smartphones/         product codes (P1xxxxxx) from the page, then the store's own
        price endpoint POST opsg-gateway-in.oppo.com/v2/api/rest/mall/product/page/list/price
        (per SKU: skuName, nowPrice = selling price, originalPrice = MRP, hasStock, productDetailUrl).
  Mi    https://in-go.buy.mi.com/in/v2/search/result  the mi.com search API used by mi.com/in/search
        (name, price_min_num = "from" price, market price, is_sale, item_link, variants).

Each scraper raises StoreError(status, message) for failures so the registry can show WHY a store has no
prices (blocked / not reachable / parse error), and returns [] when the store is reachable but sells nothing
matching (NO_MATCH).
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

import requests

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/142.0.0.0 Safari/537.36")
TIMEOUT = 20


class StoreError(RuntimeError):
    def __init__(self, status: str, message: str):
        super().__init__(message)
        self.status = status


def _session(referer: str) -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "en-IN,en;q=0.9", "Referer": referer})
    return s


def _get(s: requests.Session, url: str, **kw) -> requests.Response:
    # 9 Dec 2026: apple.com answered slowly once ("Read timed out"); one retry before giving up.
    for attempt in range(2):
        try:
            r = s.get(url, timeout=TIMEOUT, **kw)
            break
        except requests.Timeout as exc:
            if attempt == 1:
                raise StoreError("STORE_NOT_REACHABLE", f"{url} timed out") from exc
        except requests.RequestException as exc:
            if attempt == 1:
                raise StoreError("STORE_NOT_REACHABLE", f"{url} not reachable: {exc.__class__.__name__}") from exc
        time.sleep(1.5)
    _check(r)
    return r


def _check(r: requests.Response) -> None:
    if r.status_code in (401, 403):
        raise StoreError("BLOCKED_BY_STORE", f"The store refused the request (HTTP {r.status_code}).")
    if r.status_code == 429:
        raise StoreError("RATE_LIMITED", "The store asked us to slow down (HTTP 429).")
    if r.status_code >= 500:
        raise StoreError("TEMPORARY_ERROR", f"The store had an error (HTTP {r.status_code}).")
    if r.status_code != 200:
        raise StoreError("TEMPORARY_ERROR", f"Unexpected HTTP {r.status_code}.")


def _inr(n: float) -> str:
    return f"₹{int(round(n)):,}"


def _product(store: str, title: str, price: float, mrp: float, in_stock: Optional[bool], url: str,
             source_url: str, image: str = "", specs: Optional[List[str]] = None, note: str = "") -> Dict[str, Any]:
    mrp = max(mrp or 0, price)
    discount = f"{round((mrp - price) / mrp * 100)}% OFF" if mrp > price > 0 else ""
    return {
        "title": re.sub(r"\s+", " ", title).strip(),
        "brand": {"vivo": "vivo", "oppo": "OPPO", "xiaomi": "Xiaomi", "apple": "Apple"}[store],
        "price": _inr(price), "price_num": float(price),
        "mrp": _inr(mrp), "mrp_num": float(mrp), "discount": discount,
        "in_stock": in_stock, "availability": "In Stock" if in_stock else ("Out of Stock" if in_stock is False else "Unknown"),
        "url": url, "image_url": image, "specs": specs or [],
        "seller": {"vivo": "vivo India Official Store", "oppo": "OPPO India Official Store", "xiaomi": "Mi India Official Store",
                   "apple": "Apple Store India (apple.com/in)"}[store],
        "source_type": "live_store_data", "source_url": source_url,
        "scraped_at": datetime.now().isoformat(timespec="seconds"), "price_note": note,
    }


def _query_tokens(query: str) -> List[str]:
    return [t for t in re.split(r"[^a-z0-9+]+", (query or "").lower()) if t and t not in ("5g", "4g", "phone", "mobile", "vivo", "oppo", "xiaomi", "mi")]


def _loosely_matches(query: str, title: str) -> bool:
    """Cheap pre-filter (the registry's relevance gate does the exact/related decision)."""
    tokens = [t for t in _query_tokens(query) if t != "iphone"]
    if not tokens:
        return True
    low = title.lower()
    hay = re.sub(r"\s+", "", low)
    numbered = [t for t in tokens if any(c.isdigit() for c in t)]
    if numbered:  # model numbers must appear ("iphone 17" never returns iPhone 16)
        return all(re.search(rf"(?<!\d){re.escape(t)}(?!\d)", low) or t in hay for t in numbered)
    return any(t in hay or t in low for t in tokens)


# ---------------------------------------------------------------------------
# vivo
# ---------------------------------------------------------------------------

VIVO_LIST = "https://shop.vivo.com/in/products/phone"


def scrape_vivo(query: str) -> List[Dict[str, Any]]:
    s = _session("https://shop.vivo.com/in/")
    html = _get(s, VIVO_LIST).text
    blocks = html.split("{shortName:")[1:]
    if not blocks:
        raise StoreError("PARSE_ERROR", "vivo store page has no product list (layout changed?).")
    out, seen = [], set()
    for block in blocks:
        block = block[:3000]
        name = re.search(r'skuName:"([^"]+)"', block)
        pro = re.search(r"\bproPrice:([\d.]+)", block)
        sale = re.search(r"\bsalePrice:([\d.]+)", block)
        spu = re.search(r"\bspuId:(\d+)", block)
        stock = re.search(r"\bstock:(\d+)", block)
        if not (name and pro and spu):
            continue  # entry without a literal price (cannot be verified) is skipped, never guessed
        title = name.group(1).replace("\\t", " ").replace("\t", " ")
        key = (title, pro.group(1))
        if key in seen:
            continue
        seen.add(key)
        if not _loosely_matches(query, title):
            continue
        price, mrp = float(pro.group(1)), float(sale.group(1)) if sale else float(pro.group(1))
        out.append(_product("vivo", f"vivo {title}" if not title.lower().startswith("vivo") else title, price, mrp,
                            (int(stock.group(1)) > 0) if stock else None,
                            f"https://shop.vivo.com/in/product/{spu.group(1)}", VIVO_LIST))
    return out


# ---------------------------------------------------------------------------
# OPPO
# ---------------------------------------------------------------------------

OPPO_LIST = "https://www.oppo.com/in/smartphones/"
OPPO_PRICE = "https://opsg-gateway-in.oppo.com/v2/api/rest/mall/product/page/list/price"


def scrape_oppo(query: str) -> List[Dict[str, Any]]:
    s = _session("https://www.oppo.com/")
    codes = sorted(set(re.findall(r"\bP1\d{6}\b", _get(s, OPPO_LIST).text)))
    if not codes:
        raise StoreError("PARSE_ERROR", "OPPO smartphones page has no product codes (layout changed?).")
    try:
        r = s.post(OPPO_PRICE, json={"productCodes": codes, "storeViewCode": "in", "countryCode": "IN",
                                     "deviceType": 4, "needPre": True},
                   headers={"Origin": "https://www.oppo.com", "Content-Type": "application/json"}, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise StoreError("STORE_NOT_REACHABLE", f"OPPO price service not reachable: {exc.__class__.__name__}") from exc
    _check(r)
    try:
        data = r.json().get("data")
    except ValueError as exc:
        raise StoreError("PARSE_ERROR", "OPPO price service returned non-JSON.") from exc
    if data is None:
        raise StoreError("PARSE_ERROR", "OPPO price service returned no data.")
    out = []
    for p in data:
        url = p.get("productDetailUrl") or ""
        for sku in p.get("skuList") or [{}]:
            title = sku.get("skuName") or p.get("productName") or ""
            price = sku.get("nowPrice") or sku.get("salePrice") or p.get("salePrice")
            if not title or not price or not _loosely_matches(query, title):
                continue
            mrp = max(float(sku.get("originalPrice") or 0), float(sku.get("salePrice") or 0), float(price))
            in_stock = (not sku.get("outStock")) if "outStock" in sku else sku.get("hasStock", p.get("hasStock"))
            out.append(_product("oppo", title, float(price), mrp, bool(in_stock) if in_stock is not None else None,
                                url, OPPO_PRICE, sku.get("primeImageUrl") or p.get("primeImageUrl") or ""))
    return out


# ---------------------------------------------------------------------------
# Mi (Xiaomi)
# ---------------------------------------------------------------------------

MI_SEARCH = "https://in-go.buy.mi.com/in/v2/search/result"


def scrape_mi(query: str) -> List[Dict[str, Any]]:
    s = _session("https://www.mi.com/in/search/")
    s.headers["Origin"] = "https://www.mi.com"
    r = _get(s, MI_SEARCH, params={"word": query, "type": 2, "page_index": 0, "page_size": 48, "v2_page_index": 0,
                                   "v2_page_size": 48, "from": "pc", "com_list": "true"})
    try:
        provider = (r.json().get("data") or {}).get("data_provider") or {}
    except ValueError as exc:
        raise StoreError("PARSE_ERROR", "Mi search returned non-JSON.") from exc
    items = ((provider.get("data") or {}).get("product_list")) or []
    out = []
    for item in items:
        p = item.get("product") or {}
        name, price = p.get("name") or "", p.get("price_min_num") or 0
        if not name or not price:
            continue
        variants = [v.strip() for v in (p.get("comb_sec_spec") or "").split("|") if v.strip()]
        ranged = p.get("price_max_num") and p.get("price_max_num") != p.get("price_min_num")
        out.append(_product("xiaomi", name, float(price), float(p.get("market_price_min_num") or price),
                            bool(p.get("is_sale")), p.get("item_link") or "https://www.mi.com/in/", MI_SEARCH,
                            p.get("image") or "", variants,
                            note=f"from ₹{int(price):,} (variants {', '.join(variants)})" if ranged or len(variants) > 1 else ""))
    return out


# ---------------------------------------------------------------------------
# Apple: apple.com/in/shop (replaces the hard-coded AUTHENTIC_IPHONE_CATALOG, fixed prices and fake ratings)
# The lineup comes from /in/shop/buy-iphone; each model page embeds productSelectionData with every
# colour x storage part number and its price (amountBeforeTradeIn). Verified 6 Dec 2026: iPhone 16 ₹89,900,
# iPhone 17e 256 GB ₹79,900, iPhone 18 Pro Max 256 GB ₹1,79,900. Apple's page has no stock flag here, so
# availability is reported as unknown (never assumed).
# ---------------------------------------------------------------------------

APPLE_LINEUP = "https://www.apple.com/in/shop/buy-iphone"


def _apple_model(family: str) -> str:
    m = re.match(r"iphone(\d+)?(e)?(promax|pro|plus|air|duo|mini)?$", family or "")
    if not m:
        return "iPhone"
    num, e, kind = m.groups()
    words = ["iPhone"] + ([num + (e or "")] if num else [])
    words += {"promax": ["Pro", "Max"], "pro": ["Pro"], "plus": ["Plus"], "air": ["Air"], "duo": ["Duo"], "mini": ["mini"]}.get(kind, [])
    return " ".join(words)


def scrape_apple(query: str) -> List[Dict[str, Any]]:
    s = _session("https://www.apple.com/in/")
    slugs = sorted(set(re.findall(r"/in/shop/buy-iphone/(iphone-[a-z0-9-]+)", _get(s, APPLE_LINEUP).text)))
    if not slugs:
        raise StoreError("PARSE_ERROR", "apple.com/in lineup page has no iPhone links (layout changed?).")
    out = []
    for slug in slugs:
        page_url = f"https://www.apple.com/in/shop/buy-iphone/{slug}"
        m = re.search(r"productSelectionData\s*:\s*(\{.*)", _get(s, page_url).text)
        if not m:
            continue
        try:
            psd, _ = json.JSONDecoder().raw_decode(m.group(1))
        except ValueError:
            continue
        dv = psd.get("displayValues") or {}
        prices, colours = dv.get("prices") or {}, dv.get("dimensionColor") or {}
        seen = set()
        for p in psd.get("products") or []:
            price = (prices.get(p.get("fullPrice")) or {}).get("amountBeforeTradeIn")
            if not price:
                continue  # no price on apple.com for this part: skipped, never guessed
            model = _apple_model(p.get("familyType"))
            cap = (p.get("dimensionCapacity") or "").upper().replace("GB", " GB").replace("TB", " TB").strip()
            colour_raw = colours.get(p.get("dimensionColor"))
            colour = re.sub(r"<[^>]+>", "", colour_raw.get("value", "") if isinstance(colour_raw, dict) else str(colour_raw or p.get("dimensionColor") or "")).strip()
            title = f"Apple {model} ({', '.join(x for x in (colour, cap) if x)})"
            if title in seen or not _loosely_matches(query, f"iphone {model} {cap}"):
                continue
            seen.add(title)
            out.append(_product("apple", title, float(price), float(price), None, page_url, page_url,
                                specs=[x for x in (cap, colour, p.get("partNumber")) if x]))
    return out


SCRAPERS = {"vivo": scrape_vivo, "oppo": scrape_oppo, "xiaomi": scrape_mi, "apple": scrape_apple}


if __name__ == "__main__":
    import sys
    store, q = sys.argv[1], " ".join(sys.argv[2:])
    res = SCRAPERS[store](q)
    print(json.dumps(res[:5], indent=1, ensure_ascii=False), f"\n{len(res)} products")
