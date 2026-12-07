"""For a product, show what each store returns and how product_identity reads every title (why it matched or not)."""
import sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, ".")
import product_identity as pi
from scraper_registry import run_scraper
target_title, target_store, stores = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
t = pi.parse(target_title, target_store)
q = pi.search_query(t)
print(f"TARGET model={t['model']!r} brand={t['brand']} codes={t['codes']} -> query {q!r}")
def run(slug):
    try:
        return slug, run_scraper(slug, {"query": q, "pages": 1, "min_price": None, "max_price": None, "pincode": "110058"}, lambda *a: None)
    except Exception as e:
        return slug, str(e)
with ThreadPoolExecutor(6) as ex:
    for slug, res in ex.map(run, stores):
        print(f"\n== {slug}: " + (res if isinstance(res, str) else f"{len(res)} products"))
        if isinstance(res, str): continue
        for p in res[:8]:
            i = pi.parse(p.get("title", ""), slug)
            ok = "MATCH" if pi.same_model(i, t) else "     "
            print(f"  {ok} [{p.get('_match')}] model={i['model']!r:30} codes={i['codes']} | {p.get('title','')[:95]}")
