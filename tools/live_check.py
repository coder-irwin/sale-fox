"""Live search check through the running app's API (same calls as the UI). Usage: live_check.py "query" ..."""
import json, sys, time, urllib.request
import sys as _sys, os as _os; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _auth import token_headers  # API token (security.py)

API = "http://127.0.0.1:5077/api"
STORES = ["amazon", "flipkart", "croma", "jiomart", "reliance"]

def call(path, body=None):
    req = urllib.request.Request(API + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers=token_headers(), method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)

for query in sys.argv[1:]:
    print(f"\n### '{query}'")
    for s in STORES:
        code, _ = call(f"/brands/{s}/scrape", {"query": query, "pages": 1})
        if code != 202:
            print(f"  {s}: could not start (HTTP {code})")
    t = time.time()
    while time.time() - t < 240:
        states = {s: call(f"/brands/{s}/status")[1] for s in STORES}
        if all(v["status"] != "running" for v in states.values()):
            break
        time.sleep(3)
    for s in STORES:
        st = states[s]
        _, prods = call(f"/brands/{s}/products")
        items = prods.get("products", []) if st["status"] == "completed" else []
        bad = [p for p in items if not (isinstance(p.get("price_num"), (int, float)) and p["price_num"] > 0) and p.get("in_stock") is not False]
        sample = f"{items[0]['price']} | {items[0]['title'][:55]}" if items else ""
        print(f"  {s:9} {st['status']:9} {len(items):3} products  {('MISSING PRICE x%d ' % len(bad)) if bad else ''}{sample or st['message'][:90]}")
    print(f"  (took {time.time()-t:.0f}s)")
