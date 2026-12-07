"""Live offers / GST coverage per store: one real product each through /api/offers/breakdown (read-only)."""
import json, sys, time
from pathlib import Path
from urllib.parse import quote
sys.path.insert(0, str(Path(__file__).resolve().parent))
from stress_search import ROOT, call  # noqa: E402
rows = json.load(open(ROOT / "logs" / "price_accuracy.json"))
picked = {}
for r in rows:
    if r.get("url") and r["store"] not in picked:
        picked[r["store"]] = r
out = []
for store, r in picked.items():
    t0 = time.time()
    code, d = call("GET", f"/api/offers/breakdown?store={store}&url={quote(r['url'], safe='')}&listed={int(r["search_price"])}", timeout=150)
    offers = d.get("offers") or [] if isinstance(d, dict) else []
    kinds = {}
    for o in offers:
        kinds[o.get("kind") or "other"] = kinds.get(o.get("kind") or "other", 0) + 1
    cards = sorted({f"{o.get('bank')}/{o.get('card')}" for o in offers if o.get("bank")})[:6]
    gst = (d.get("gst") or {}) if isinstance(d, dict) else {}
    best = (d.get("best") or {}) if isinstance(d, dict) else {}
    row = {"store": store, "http": code, "secs": round(time.time() - t0, 1), "offers": len(offers), "kinds": kinds,
           "banks_cards": cards, "best_price": best.get("price"), "best_eligibility": best.get("eligibility"),
           "gst": {k: gst.get(k) for k in ("available", "how", "verified", "status") if k in gst},
           "note": (d.get("note") or d.get("error")) if isinstance(d, dict) else None, "source": d.get("source") if isinstance(d, dict) else None,
           "title": r["title"], "listed": r["search_price"]}
    # sanity: every offer's price_after must equal listed - saving
    bad = [o for o in offers if o.get("saving") and o.get("price_after") and abs((r["search_price"] - o["saving"]) - o["price_after"]) > 1]
    row["math_errors"] = len(bad)
    out.append(row)
    print(f"{store:9} {code} {row['secs']:5}s offers={len(offers):2} {kinds} best={row['best_price']} gst={row['gst']} math_err={len(bad)} note={str(row['note'])[:70]}")
(ROOT / "logs" / "offers_coverage.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
