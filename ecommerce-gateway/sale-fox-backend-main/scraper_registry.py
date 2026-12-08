from __future__ import annotations

import importlib.util
from datetime import datetime
import logging
import re
import sys
import threading
from pathlib import Path
from typing import Any, Callable


ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
from product_query import (  # noqa: E402
    any_product_mode, is_accessory_for_other, is_add_on_listing, is_non_phone_query, matches_query, normalize_query,
    related_score,
)

# Stores whose scrapers have phone-only filters; a phone search that finds nothing there is retried
# once without those filters, and whatever comes back is shown as "related" (never as an exact match).
WIDER_RETRY_STORES = {"amazon", "flipkart", "croma", "jiomart"}

MAX_RELATED = 10        # related (not exact) results kept per store when there is no exact match
MIN_RELATED_SCORE = 0.5  # at least half of the search words must appear in the title
DATA_DIR = Path(__file__).resolve().parent / "data"
logger = logging.getLogger("unified-scraper.registry")
SPONSORED_PREFIX = re.compile(r"^\s*(sponsored(\s+ad)?|ad)\s*[-–:|]\s*", re.I)
_load_lock = threading.RLock()
_loaded_classes: dict[str, type] = {}


SCRAPERS: dict[str, dict[str, str]] = {
    "amazon": {
        "name": "Amazon",
        "description": "Amazon India product search",
        "source": "scrapers/brand_scrapers/amazon/amazon_scraper.py",
        "class": "AmazonScraper",
    },
    "apple": {
        "name": "Apple",
        "description": "Apple Store India catalog",
        "source": "scrapers/official_stores.py",
        "class": "scrape_apple",
    },
    "croma": {
        "name": "Croma",
        "description": "Croma catalog",
        "source": "scrapers/brand_scrapers/croma/croma_scraper.py",
        "class": "CromaScraper",
    },
    "flipkart": {
        "name": "Flipkart",
        "description": "Flipkart phone catalog",
        "source": "scrapers/brand_scrapers/flipkart/flipkart_scraper.py",
        "class": "FlipkartScraper",
    },
    "jiomart": {
        "name": "JioMart",
        "description": "JioMart phone catalog",
        "source": "scrapers/brand_scrapers/jiomart/jiomart_scraper.py",
        "class": "JioMartScraper",
    },
    "oppo": {
        "name": "Oppo",
        "description": "Oppo India store",
        "source": "scrapers/official_stores.py",
        "class": "scrape_oppo",
    },
    "reliance": {
        "name": "Reliance Digital",
        "description": "Reliance Digital phone catalog",
        "source": "scrapers/brand_scrapers/reliance/reliance_scraper.py",
        "class": "RelianceScraper",
    },
    "samsung": {
        "name": "Samsung",
        "description": "Samsung India smartphone catalog",
        "source": "scrapers/brand_scrapers/samsung/samsung_scraper.py",
        "class": "SamsungScraper",
    },
    "vivo": {
        "name": "Vivo",
        "description": "Vivo India store",
        "source": "scrapers/official_stores.py",
        "class": "scrape_vivo",
    },
    "xiaomi": {
        "name": "Xiaomi",
        "description": "Xiaomi / Mi Store catalog",
        "source": "scrapers/official_stores.py",
        "class": "scrape_mi",
    },
}


def _load_class(slug: str) -> type:
    with _load_lock:
        if slug in _loaded_classes:
            return _loaded_classes[slug]

        config = SCRAPERS[slug]
        source = ROOT_DIR / config["source"]
        module_name = f"_unified_scraper_{slug}"
        source_dir = str(source.parent)
        if source_dir not in sys.path:
            sys.path.insert(0, source_dir)

        spec = importlib.util.spec_from_file_location(module_name, source)
        if spec is None or spec.loader is None:
            raise ImportError(f"Could not load scraper source: {source}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(module_name, None)
            raise

        scraper_class = getattr(module, config["class"])
        _loaded_classes[slug] = scraper_class
        return scraper_class


def _callback(progress_callback: Callable[[int, str], None], progress: int, message: str) -> None:
    progress_callback(progress, message)


def run_scraper(
    slug: str,
    payload: dict[str, Any],
    progress_callback: Callable[[int, str], None],
) -> list[dict[str, Any]]:
    if slug not in SCRAPERS:
        raise ValueError(f"Unknown scraper: {slug}")

    scraper_class = _load_class(slug)
    query = normalize_query(payload["query"])  # "i phone 17" -> "iphone 17" (same rules as the UI)
    pages = payload["pages"]
    pincode = payload["pincode"]
    minimum = payload["min_price"]
    maximum = payload["max_price"]
    in_stock_only = bool(payload.get("in_stock_only", False))
    data_dir = str(DATA_DIR / slug)
    Path(data_dir).mkdir(parents=True, exist_ok=True)
    _callback(progress_callback, 20, f"Loading {SCRAPERS[slug]['name']} engine")

    def _scrape():
        if slug == "amazon":
            scraper = scraper_class(driver=None, config={"domain": "https://www.amazon.in"})
            try:
                return scraper.scrape_search_results(
                    query=query, max_pages=pages, min_price=minimum, max_price=maximum, in_stock_only=in_stock_only,
                    prime_only=bool(payload.get("prime_only", False)), min_rating=payload.get("min_rating"),
                    progress_callback=lambda event: _callback(progress_callback, 40, event.get("message", event.get("stage", "Scraping Amazon"))),
                    deep_scan=bool(payload.get("deep_scan", True)), use_turbo=True)
            except RuntimeError as exc:
                if "blocked" not in str(exc).lower():
                    raise
                # Amazon answers the fast path with a JavaScript challenge (Akamai bm-verify); a real browser passes it.
                # Search the way a person does: in the signed-in Amazon browser profile.
                _callback(progress_callback, 50, "Amazon asked for a browser check; searching in the Amazon browser")
                return _amazon_browser_search(scraper_class, query, pages, minimum, maximum, in_stock_only)
        elif slug in ("apple", "oppo", "vivo", "xiaomi"):
            # Live official-store data only (scrapers/official_stores.py); hard-coded catalogues retired 6 Dec 2026
            _callback(progress_callback, 40, f"Reading {SCRAPERS[slug]['name']} official store")
            results = scraper_class(query)
        elif slug == "croma":
            scraper = scraper_class(data_dir=data_dir)
            # Unified API persistence (app.py) saves results; stop the engine writing the same files itself
            # (otherwise background price checks would overwrite the Croma catalog).
            scraper._save_results = lambda _products: None
            results = scraper.scrape(
                query=query,
                pages=pages,
                pincode=pincode,
                in_stock_only=in_stock_only,
                progress_callback=lambda _status, progress, message: _callback(progress_callback, progress, message),
            )
        elif slug == "flipkart":
            scraper = scraper_class()
            results = scraper.scrape_catalog(
                query=query,
                pages=pages,
                min_price=minimum,
                max_price=maximum,
                in_stock_only=in_stock_only,
            )
        elif slug == "jiomart":
            scraper = scraper_class(pincode=pincode)
            # Unified API persistence replaces these engines' legacy output locations.
            scraper.save_results = lambda _products: None
            results = scraper.scrape_catalog(
                query=query,
                pages=pages,
                in_stock_only=in_stock_only,
                min_price=minimum,
                max_price=maximum,
            )
        elif slug == "reliance":
            scraper = scraper_class(pincode=pincode, progress_cb=lambda message, progress: _callback(progress_callback, progress, message))
            scraper.save_results = lambda _products: None
            results = scraper.scrape_catalog(
                query=query,
                pages=pages,
                in_stock_only=in_stock_only,
                min_price=minimum,
                max_price=maximum,
            )
        elif slug == "samsung":
            scraper = scraper_class(data_dir=data_dir)
            results = scraper.scrape(
                query=query,
                pages=pages,
                pincode=pincode,
                in_stock_only=in_stock_only,
                progress_callback=lambda **event: _callback(
                    progress_callback,
                    event.get("progress", 40),
                    event.get("message", event.get("status", "Scraping Samsung")),
                ),
            )
        else:
            raise ValueError(f"No adapter is configured for scraper: {slug}")

        return results

    results = _scrape()
    if not isinstance(results, list):
        raise TypeError(f"{SCRAPERS[slug]['name']} scraper returned a non-list result.")
    for index, product in enumerate(results):
        if not isinstance(product, dict):
            raise TypeError(f"{SCRAPERS[slug]['name']} returned an invalid product at index {index}.")

    # Sanity gate: never show a ₹0 / negative price or a link that is not a real page.
    sane = []
    for product in results if isinstance(results, list) else []:
        if not isinstance(product, dict):
            continue
        price_value = product.get("price_num")
        try:
            if price_value is not None and float(price_value) <= 0:
                continue
        except (TypeError, ValueError):
            pass
        url = str(product.get("url") or "")
        if url and not url.lower().startswith(("http://", "https://")):  # e.g. "javascript:void(0)"
            asin = product.get("asin")
            if slug == "amazon" and asin:
                product = {**product, "url": f"https://www.amazon.in/dp/{asin}"}
            else:
                continue
        for key in ("title", "name"):  # Amazon ad cards: "Sponsored Ad - Samsung Galaxy ..." grouped under their own card
            value = product.get(key)
            if isinstance(value, str) and SPONSORED_PREFIX.match(value):
                product = {**product, key: SPONSORED_PREFIX.sub("", value), "_sponsored": True}
        sane.append(product)
    if isinstance(results, list) and len(sane) != len(results):
        logger.info("%s: dropped %d product(s) with no real price or link", SCRAPERS[slug]["name"], len(results) - len(sane))
    results = sane

    # Relevance gate: keep only products that match the search (same rules as the UI filter), so
    # the saved catalog, store counts and home grid never fill up with loosely related products.
    store_name = SCRAPERS[slug]["name"]
    relevant = [
        product for product in results
        if matches_query(
            query,
            str(product.get("title") or product.get("name") or ""),
            _text(product.get("brand")),
            _text(product.get("seller")) or store_name,
        )
        # ...and not an accessory made FOR it ("Case for boAt Airdopes 141")
        and not is_accessory_for_other(query, str(product.get("title") or product.get("name") or ""))
    ]
    match_type = "exact"
    if not relevant and slug in WIDER_RETRY_STORES and not is_non_phone_query(query):
        _callback(progress_callback, 80, f"No exact match on {store_name}; checking its wider results")
        with any_product_mode():
            wider = _scrape()
        if isinstance(wider, list):  # add to (never replace) what the normal run returned
            seen = {str(product.get("url") or product.get("title")) for product in results}
            results = results + [
                product for product in wider
                if isinstance(product, dict) and str(product.get("url") or product.get("title")) not in seen
            ]
    if not relevant and results:
        # No exact match: keep the closest real listings, clearly labelled "related" (the UI shows them
        # as "Related (not exact)" and never uses them for lowest price, comparison or alerts).
        scored = []
        for product in results:
            title = str(product.get("title") or product.get("name") or "")
            score = related_score(query, title)
            if score >= MIN_RELATED_SCORE and not is_add_on_listing(query, title):
                scored.append((score, product))
        scored.sort(key=lambda pair: -pair[0])
        relevant = [product for _score, product in scored[:MAX_RELATED]]
        match_type = "related"
    dropped = len(results) - len(relevant)
    if dropped or match_type == "related":
        logger.info("%s: kept %d %s of %d results for %r", store_name, len(relevant), match_type, len(results), query)
    checked_at = datetime.now().isoformat(timespec="seconds")
    normalized = [
        {**product, "_source_brand": slug, "_source_id": f"{slug}-{index}", "_match": match_type, "_match_query": query,
         # provenance: every price says where and when it was read; nothing here is hard-coded
         "_source_type": product.get("source_type") or "live_store_search",
         "_source_url": product.get("source_url") or product.get("url"),
         "_checked_at": product.get("scraped_at") or checked_at,
         "_currency": "INR"}
        for index, product in enumerate(relevant)
    ]
    import product_identity
    normalized = [product_identity.tag(product, slug) for product in normalized]
    _callback(
        progress_callback, 95,
        f"Saving {len(normalized)} {store_name} products"
        + (" (no exact match; closest related results)" if match_type == "related" and normalized else "")
        + (f" ({dropped} unrelated results dropped)" if dropped and match_type == "exact" else ""),
    )
    return normalized


def _amazon_browser_search(scraper_class, query, pages, minimum, maximum, in_stock_only):
    """Amazon search in the Amazon profile's own Chrome (started in the background if closed), in a new tab."""
    import sys as _sys
    _sys.path.insert(0, str(Path(__file__).resolve().parent / "automation"))
    import price_breakdown  # shares the lock that serialises use of the store profile browsers
    with price_breakdown._store_lock("amazon"):
        driver = price_breakdown.profile_tab("amazon", "amazon", 1)
        try:
            scraper = scraper_class(driver=driver, config={"domain": "https://www.amazon.in"})
            return scraper.scrape_search_results(query=query, max_pages=pages, min_price=minimum, max_price=maximum,
                                                 in_stock_only=in_stock_only, use_turbo=False)
        finally:
            price_breakdown.close_profile_tab(driver)


def _text(value: Any) -> str:
    """Brand/seller may be a string or a {'name': ...} dict depending on the store."""
    if isinstance(value, dict):
        return str(value.get("name") or "")
    return str(value or "")


# ---------------------------------------------------------------------------
# Store result status (shown in the UI so an empty store is never left unexplained)
# ---------------------------------------------------------------------------
STATUS_TEXT = {
    "SUCCESS": "Live prices found",
    "NO_MATCH": "Store reachable, but it does not sell a matching product right now",
    "RELATED_ONLY": "No exact match; closest related products shown",
    "BLOCKED_BY_STORE": "The store refused automated access",
    "STORE_NOT_REACHABLE": "The store could not be reached",
    "RATE_LIMITED": "The store asked us to slow down",
    "TEMPORARY_ERROR": "Temporary store or network error",
    "PARSE_ERROR": "The store page changed and could not be read",
    "NOT_SUPPORTED": "Not supported for this store",
}


def result_status(products: list) -> str:
    if not products:
        return "NO_MATCH"
    return "SUCCESS" if any(p.get("_match") == "exact" for p in products) else "RELATED_ONLY"


def classify_error(exc: Exception) -> str:
    status = getattr(exc, "status", None)
    if status in STATUS_TEXT:
        return status
    text = f"{exc.__class__.__name__} {exc}".lower()
    if any(k in text for k in ("403", "access denied", "blocked", "captcha", "forbidden")):
        return "BLOCKED_BY_STORE"
    if "429" in text or "too many requests" in text:
        return "RATE_LIMITED"
    if any(k in text for k in ("timeout", "timed out", "connectionerror", "name resolution", "not reachable", "max retries")):
        return "STORE_NOT_REACHABLE"
    if any(k in text for k in ("jsondecode", "keyerror", "indexerror", "parse", "layout")):
        return "PARSE_ERROR"
    return "TEMPORARY_ERROR"
