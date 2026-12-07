"""One product -> the same model on all 10 stores, every storage and colour, in one answer.

What a person does (observed 7 Dec 2026): take the phone they are looking at ("Galaxy S25, 128 GB, Navy"), search
its model name on each store, ignore other models (FE, Ultra, refurbished, cases), note the price of every
storage / colour, then compare. This module does exactly that:

  1. identity of the clicked listing (product_identity.parse: brand, model, storage, RAM, colour, refurbished)
  2. the search a person would type ('samsung galaxy s25') on all 10 stores in parallel
     (re-uses a store's results when the dashboard searched the same thing in the last 15 minutes)
  3. keep only listings of the SAME model (same_model), never 'related' results
  4. group per store -> storage -> colour, with price, MRP, stock, link and read time
  5. best price per storage across stores
No price is estimated: a store without the model says so (with its search status).
"""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

import product_identity as pi

STORES = ["amazon", "flipkart", "croma", "jiomart", "reliance", "samsung", "apple", "vivo", "oppo", "xiaomi"]
STORE_NAMES = {"amazon": "Amazon", "flipkart": "Flipkart", "croma": "Croma", "jiomart": "JioMart",
               "reliance": "Reliance Digital", "samsung": "Samsung", "apple": "Apple", "vivo": "vivo",
               "oppo": "OPPO", "xiaomi": "Mi (Xiaomi)"}
CACHE_SECONDS = 600
STORE_TIMEOUT = 90
_cache: Dict[str, Dict[str, Any]] = {}
_cache_lock = threading.Lock()


def _price(p: Dict[str, Any]) -> Optional[float]:
    try:
        v = float(p.get("price_num") or 0)
        return v if v > 0 else None
    except (TypeError, ValueError):
        return None


def _mrp(p: Dict[str, Any]) -> Optional[float]:
    for k in ("mrp_num", "original_price_num", "mrp"):
        try:
            v = float(str(p.get(k) or "").replace("₹", "").replace(",", "") or 0)
            if v > 0:
                return v
        except ValueError:
            continue
    return None


def listings_for(store: str, products: List[Dict[str, Any]], target: Dict[str, Any]) -> List[Dict[str, Any]]:
    out, seen = [], set()
    for p in products or []:
        # Listings the older relevance filter called "related" are kept when the identity says it is the same model
        # (e.g. Flipkart "OnePlus Nord CE5" for "oneplus nord ce 5"); identity is the stricter, model-level check.
        price = _price(p)
        if not price:
            continue
        ident = pi.parse(p.get("title") or p.get("name") or "", store)
        if not pi.same_model(ident, target):
            continue
        key = (p.get("url"), price)
        if key in seen:
            continue
        seen.add(key)
        out.append({
            "store": store, "title": p.get("title") or p.get("name"), "price": price, "mrp": _mrp(p),
            "in_stock": p.get("in_stock"), "url": p.get("url"), "storage_gb": ident["storage_gb"],
            "ram_gb": ident["ram_gb"], "colour": ident["colour"], "colour_key": ident["colour_key"],
            "checked_at": p.get("_checked_at"), "source": p.get("_source_type"),
        })
    return sorted(out, key=lambda x: (x["storage_gb"] or 0, x["price"]))


def compare(target_title: str, target_store: str, run_store: Callable[[str, str], Dict[str, Any]],
            refresh: bool = False) -> Dict[str, Any]:
    """run_store(slug, query) -> {'products': [...], 'status': 'SUCCESS'|..., 'reason': str, 'cached': bool}."""
    target = pi.parse(target_title, target_store)
    query = pi.search_query(target)
    cache_key = f"{target['model_key']}|{int(bool(target['refurbished']))}"
    if not refresh:
        with _cache_lock:
            hit = _cache.get(cache_key)
            if hit and time.time() - hit["_at"] < CACHE_SECONDS:
                return {**{k: v for k, v in hit.items() if k != "_at"}, "from_cache": True}
    started = time.time()
    results: Dict[str, Dict[str, Any]] = {}
    pool = ThreadPoolExecutor(max_workers=len(STORES))
    futures = {pool.submit(run_store, slug, query): slug for slug in STORES}
    done, pending = wait(futures, timeout=STORE_TIMEOUT)
    for fut, slug in futures.items():
        if fut in pending:
            results[slug] = {"status": "TIMEOUT", "reason": f"no answer within {STORE_TIMEOUT} s", "products": []}
            continue
        try:
            results[slug] = fut.result() or {}
        except Exception as exc:  # noqa: BLE001 - one store failing must not hide the others
            results[slug] = {"status": "ERROR", "reason": str(exc)[:200], "products": []}
    pool.shutdown(wait=False, cancel_futures=True)

    stores, variants, best = [], set(), {}
    for slug in STORES:
        r = results.get(slug, {})
        found = listings_for(slug, r.get("products") or [], target)
        status = "SUCCESS" if found else (r.get("status") or "NO_MATCH")
        if not found and status == "SUCCESS":
            status = "NO_MATCH"  # the store answered, but only with other models
        reason = r.get("reason") or ("sells this model" if found else "this exact model is not listed")
        for item in found:
            variants.add(item["storage_gb"] or 0)
            key = str(int(item["storage_gb"] or 0))
            if key not in best or item["price"] < best[key]["price"]:
                best[key] = {k: item[k] for k in ("store", "price", "colour", "url", "title")}
        stores.append({"store": slug, "name": STORE_NAMES[slug], "status": status, "reason": reason,
                       "cached": bool(r.get("cached")), "listings": found})
    answer = {
        "target": {**target, "title": target_title, "store": target_store,
                   "name": pi.display_name(target) + (" (refurbished)" if target["refurbished"] else "")},
        "query": query,
        "checked_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "seconds": round(time.time() - started, 1),
        "variants": sorted(variants),
        "best": best,
        "stores": stores,
        "stores_with_model": sum(1 for s in stores if s["listings"]),
    }
    with _cache_lock:
        _cache[cache_key] = {**answer, "_at": time.time()}
    return answer
