"""Brutal live search test against the running app (http://127.0.0.1:5077). Read-only: nothing is ordered.

For each query: start all 10 store scrapes in parallel (like the dashboard), poll until done, then check every
returned product: price sane and equal to its price text, link on the store's own domain, provenance present,
exact matches really contain the query's model tokens, no duplicates. Writes logs/stress_search.json.
Usage: .venv/bin/python ../../tools/stress_search.py   (from the backend folder)
"""
import json
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:5077"
TOKEN = (Path.home() / ".sale-fox" / "api_token").read_text().strip()
STORES = ["amazon", "flipkart", "croma", "jiomart", "reliance", "samsung", "apple", "vivo", "oppo", "xiaomi"]
DOMAINS = {"amazon": "amazon.in", "flipkart": "flipkart.com", "croma": "croma.com", "jiomart": "jiomart.com",
           "reliance": "reliancedigital.in", "samsung": "samsung.com", "apple": "apple.com", "vivo": "vivo.com",
           "oppo": "oppo.com", "xiaomi": "mi.com"}
REAL = ["samsung galaxy s25", "iphone 17", "vivo t4 lite", "redmi note 14", "oppo reno 16", "boat airdopes 141",
        "hp victus laptop", "sony bravia 55 inch tv", "apple airpods pro", "samsung galaxy f07"]
EDGE = ["a", "xqzvplk unicorn phone 9999", "x" * 300, "<script>alert(1)</script>", "' OR 1=1 --",
        "सैमसंग फोन", "../../etc/passwd", "iphone\u0000 17", "   iphone   17   ", "IPHONE 17"]
STOP = {"phone", "mobile", "smartphone", "5g", "4g", "the", "with", "and", "for", "inch", "laptop", "tv", "pro"}


def call(method, path, body=None, timeout=30):
    req = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"X-SaleFox-Token": TOKEN, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except Exception:
            return e.code, {}


def scrape(store, query, deadline=150):
    t0 = time.time()
    code, body = call("POST", f"/api/brands/{store}/scrape", {"query": query})
    if code != 202:
        return {"store": store, "start_code": code, "error": body.get("error"), "secs": 0}
    while time.time() - t0 < deadline:
        time.sleep(1.5)
        _, st = call("GET", f"/api/brands/{store}/status")
        if st.get("status") in ("completed", "error", "failed"):
            break
    secs = round(time.time() - t0, 1)
    _, prods = call("GET", f"/api/brands/{store}/products")
    return {"store": store, "status": st.get("status"), "result_status": st.get("result_status"),
            "reason": st.get("result_reason") or st.get("error"), "query_echo": st.get("query"), "secs": secs,
            "products": prods.get("products", []) if isinstance(prods, dict) else []}


def tokens(q):
    q = re.sub(r"([a-z])(\d)", r"\1 \2", q.lower())
    return [t for t in re.findall(r"[a-z0-9]+", q) if t not in STOP]


def check(store, query, products):
    issues = []
    seen = set()
    for p in products:
        title, url = p.get("title", ""), p.get("url", "")
        pn = p.get("price_num")
        if pn is not None:
            if not (50 <= float(pn) <= 1_000_000):
                issues.append(f"insane price {pn} for {title[:50]}")
            digits = re.sub(r"[^\d.]", "", str(p.get("price", "")))
            if digits and abs(float(digits) - float(pn)) > 1:
                issues.append(f"price text {p.get('price')} != price_num {pn}")
        if url and DOMAINS[store] not in url:
            issues.append(f"foreign link {url[:60]}")
        if not p.get("_source_type") or not p.get("_checked_at"):
            issues.append(f"missing provenance on {title[:40]}")
        key = (title.lower(), pn)
        if key in seen:
            issues.append(f"duplicate {title[:40]}")
        seen.add(key)
        if p.get("_match") == "exact":
            t = re.sub(r"([a-z])(\d)", r"\1 \2", title.lower())
            missing = [k for k in tokens(query) if any(c.isdigit() for c in k) and k not in re.findall(r"[a-z0-9]+", t)]
            if missing:
                issues.append(f"exact match lacks {missing}: {title[:60]}")
    return issues


def run_query(q):
    with ThreadPoolExecutor(10) as ex:
        res = list(ex.map(lambda s: scrape(s, q), STORES))
    out = {"query": q[:60], "stores": {}}
    for r in res:
        prods = r.pop("products", [])
        r["count"] = len(prods)
        r["exact"] = sum(1 for p in prods if p.get("_match") == "exact")
        r["issues"] = check(r["store"], q, prods) if r.get("query_echo", "").strip() else []
        r["sample"] = [(p.get("title", "")[:70], p.get("price_num"), p.get("url")) for p in prods
                       if p.get("_match") == "exact"][:2]
        out["stores"][r["store"]] = r
    return out


def main():
    report = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "queries": []}
    # input validation on the start route itself
    report["validation"] = {
        "empty": call("POST", "/api/brands/flipkart/scrape", {"query": ""})[0],
        "spaces": call("POST", "/api/brands/flipkart/scrape", {"query": "   "})[0],
        "not_object": call("POST", "/api/brands/flipkart/scrape", ["x"])[0],
        "bad_pages": call("POST", "/api/brands/flipkart/scrape", {"query": "x", "pages": 99})[0],
        "min_gt_max": call("POST", "/api/brands/flipkart/scrape", {"query": "x", "min_price": 9, "max_price": 1})[0],
        "unknown_store": call("POST", "/api/brands/nosuch/scrape", {"query": "x"})[0],
    }
    print("validation:", report["validation"])
    for q in (sys.argv[1:] or REAL + EDGE):
        t0 = time.time()
        r = run_query(q)
        r["wall_secs"] = round(time.time() - t0, 1)
        report["queries"].append(r)
        summ = " ".join(f"{s[:4]}:{v.get('result_status') or v.get('status') or v.get('start_code')}/{v['count']}"
                        for s, v in r["stores"].items())
        bad = sum(len(v["issues"]) for v in r["stores"].values())
        print(f"[{r['wall_secs']:5.1f}s] {q[:34]!r:38} {summ}  issues={bad}")
        (ROOT / "logs" / "stress_search.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
    # concurrency: two different queries for the same store back to back
    a = call("POST", "/api/brands/flipkart/scrape", {"query": "iphone 17"})[0]
    b = call("POST", "/api/brands/flipkart/scrape", {"query": "vivo t4 lite"})[0]
    report["concurrency_same_store"] = {"first": a, "second_while_running": b}
    print("concurrency same store:", report["concurrency_same_store"])
    for _ in range(80):
        time.sleep(1.5)
        if call("GET", "/api/brands/flipkart/status")[1].get("status") != "running":
            break
    (ROOT / "logs" / "stress_search.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
