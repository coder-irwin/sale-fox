"""Live smoke test: run each target scraper through the backend registry (no file writes to data/)."""
import sys, time, json, signal
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "ecommerce-gateway" / "sale-fox-backend-main"
sys.path.insert(0, str(BACKEND))
from scraper_registry import run_scraper  # noqa: E402

stores = sys.argv[1].split(",")
query = sys.argv[2]

class Timeout(Exception): pass
def _alarm(*_): raise Timeout()
signal.signal(signal.SIGALRM, _alarm)

for store in stores:
    payload = {"query": query, "pages": 1, "pincode": "110058", "min_price": None, "max_price": None, "in_stock_only": False}
    t = time.time()
    signal.alarm(150)
    try:
        res = run_scraper(store, payload, lambda p, m: None)
        signal.alarm(0)
        print(f"\n### {store}: {len(res)} products in {time.time()-t:.0f}s")
        for p in res[:4]:
            title = str(p.get("title") or p.get("name") or "")[:60]
            price = p.get("price") or p.get("price_num")
            offers = p.get("bank_offers") or p.get("offers") or []
            print(f"   {str(price):>10} | {title} | offers={len(offers) if isinstance(offers, list) else offers} | {str(p.get('url') or p.get('product_url') or '')[:70]}")
    except Timeout:
        print(f"\n### {store}: TIMEOUT after 150s")
    except Exception as e:
        signal.alarm(0)
        print(f"\n### {store}: ERROR {type(e).__name__}: {e}")
