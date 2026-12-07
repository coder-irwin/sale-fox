"""Cross-check search prices against each store's own live product page (read-only).

Runs a search per query through the app, takes up to N exact products per store, opens each product page via
/api/product-details and compares the page price with the price shown in search. Writes logs/price_accuracy.json.
"""
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stress_search import ROOT, call, scrape  # noqa: E402

CHECKS = {  # store -> query
    "amazon": "samsung galaxy s25", "flipkart": "samsung galaxy s25", "croma": "iphone 17", "jiomart": "iphone 17",
    "reliance": "iphone 17", "samsung": "samsung galaxy s25", "apple": "iphone 17", "oppo": "oppo reno 16",
    "vivo": "vivo x300", "xiaomi": "redmi note 14",
}
PER_STORE = 3


def money(text):
    if text is None:
        return None
    m = re.search(r"[\d,]+(?:\.\d+)?", str(text).replace("₹", ""))
    return float(m.group(0).replace(",", "")) if m else None


def main():
    out = []
    for store, q in CHECKS.items():
        r = scrape(store, q)
        exact = [p for p in r.get("products", []) if p.get("_match") == "exact"][:PER_STORE]
        if not exact:
            out.append({"store": store, "query": q, "result": r.get("result_status"), "note": "no exact products to check"})
            print(f"{store:9} {q!r}: {r.get('result_status')} - nothing to check")
            continue
        for p in exact:
            t0 = time.time()
            code, d = call("GET", "/api/product-details?" + "&".join(
                f"{k}={urllib_quote(v)}" for k, v in (("store", store), ("url", p["url"]))), timeout=90)
            fields = d.get("fields") or {} if isinstance(d, dict) else {}
            page = money(fields.get("price"))
            listed = float(p["price_num"]) if p.get("price_num") is not None else None
            verdict = ("MATCH" if page is not None and listed is not None and abs(page - listed) < 1 else
                       "NO_PAGE_PRICE" if page is None else "DIFF")
            row = {"store": store, "title": p.get("title", "")[:70], "search_price": listed, "page_price": page,
                   "verdict": verdict, "http": code, "secs": round(time.time() - t0, 1), "url": p["url"],
                   "error": d.get("error") if isinstance(d, dict) else None}
            out.append(row)
            print(f"{store:9} {verdict:13} search ₹{listed} vs page ₹{page}  {row['title'][:55]}")
        (ROOT / "logs" / "price_accuracy.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))


def urllib_quote(v):
    from urllib.parse import quote
    return quote(str(v), safe="")


if __name__ == "__main__":
    main()
