"""Pipeline A benchmark: exactly what the UI does per search (POST scrape for 7 stores in parallel,
poll status every 1 s, GET products), timed per store. Then product details per store, price-watch
check, store-health. Output: analysis/pipeline_a_results.json"""
import json, sys, time, threading, urllib.request, urllib.error, urllib.parse
import sys as _sys, os as _os; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _auth import token_headers  # API token (security.py)
API = "http://127.0.0.1:5077/api"
STORES = ["jiomart", "reliance", "flipkart", "amazon", "croma", "samsung", "xiaomi"]  # UI SCRAPERS_CONFIG

def call(method, path, body=None, timeout=60):
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers=token_headers())
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}"), time.time() - t
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}"), time.time() - t

def one_store(store, query, out):
    t0 = time.time()
    code, body, t_post = call("POST", f"/brands/{store}/scrape", {"query": query, "pages": 3, "pincode": "110058"})
    rec = {"store": store, "post_code": code, "post_ms": round(t_post * 1000)}
    if code != 202:
        rec.update(status="not_started", error=body.get("error")); out[store] = rec; return
    polls = 0
    while time.time() - t0 < 180:
        time.sleep(1); polls += 1
        _, st, _ = call("GET", f"/brands/{store}/status")
        if st.get("status") in ("completed", "error"):
            break
    t_done = time.time() - t0
    code, prods, t_get = call("GET", f"/brands/{store}/products")
    items = prods.get("products", [])
    rec.update(status=st.get("status"), message=(st.get("message") or "")[:120], polls=polls,
               scrape_s=round(t_done, 1), get_products_ms=round(t_get * 1000), products=len(items),
               exact=sum(1 for p in items if p.get("_match") == "exact"),
               related=sum(1 for p in items if p.get("_match") == "related"),
               payload_kb=round(len(json.dumps(prods)) / 1024, 1),
               first=(items[0].get("title") or "")[:60] if items else None,
               first_url=items[0].get("url") if items else None)
    out[store] = rec

def search(query):
    out, threads = {}, []
    t0 = time.time()
    for s in STORES:
        th = threading.Thread(target=one_store, args=(s, query, out)); th.start(); threads.append(th)
    for th in threads: th.join()
    return {"query": query, "wall_s": round(time.time() - t0, 1), "stores": out}

results = {"searches": [], "details": [], "started": time.strftime("%Y-%m-%d %H:%M:%S")}
for q in sys.argv[1:] or ["vivo t4 lite", "hp victus laptop", "one plus 13"]:
    r = search(q); results["searches"].append(r)
    print(f"\n### {q!r}  wall {r['wall_s']}s")
    for s in STORES:
        x = r["stores"][s]
        print(f"  {s:9} {x.get('status'):12} {x.get('scrape_s', '-'):>5}s  products={x.get('products', 0):>2} "
              f"(exact {x.get('exact', 0)}, related {x.get('related', 0)})  get={x.get('get_products_ms', '-')}ms "
              f"{x.get('payload_kb', '-')}KB  {(x.get('message') or x.get('error') or '')[:70]}")
    # product details for the first result of each live store
    for s in ["amazon", "flipkart", "jiomart", "croma"]:
        url = r["stores"][s].get("first_url")
        if not url: continue
        code, d, t = call("GET", "/product-details?" + urllib.parse.urlencode({"store": s, "url": url}), timeout=60)
        f = d.get("fields") or {}
        found = [k for k, v in f.items() if v not in (None, "", [], {})]
        rec = {"query": q, "store": s, "code": code, "ms": round(t * 1000), "found": found, "missing": d.get("missing"),
               "note": d.get("note"), "error": d.get("error"), "cached": d.get("cached")}
        results["details"].append(rec)
        print(f"  details {s:8} {code} {rec['ms']:>5}ms found={found} error={rec['error']} note={(rec['note'] or '')[:50]}")
    break_cache = None

import urllib.parse  # noqa: E402  (used above lazily)
code, pw, t = call("POST", "/price-watch/check", {}, timeout=300)
results["price_watch_check"] = {"code": code, "ms": round(t * 1000), "body": pw}
print(f"\nprice-watch check: {code} {round(t*1000)}ms {str(pw)[:150]}")
json.dump(results, open("analysis/pipeline_a_results.json", "w"), indent=1, ensure_ascii=False)
print("saved analysis/pipeline_a_results.json")
