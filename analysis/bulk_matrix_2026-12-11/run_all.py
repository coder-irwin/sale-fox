"""Bulk REHEARSAL matrix on the current code, 11 Dec 2026 evening: every store x payment method, 2 orders each,
each order stops at its final step (nothing is ordered). Results: matrix.jsonl + summary.txt (+ app evidence shots)."""
import json, os, sys, time, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "rehearsal_2026-12-10"))
os.environ["MATRIX_TAG"] = "_bulk_matrix"
import run_matrix as rm
from pathlib import Path
OUT = Path(__file__).resolve().parent
rm.OUT = OUT
P = {
    "amazon": ("SanDisk Cruzer Blade USB Flash Drive", "https://www.amazon.in/dp/B004I2N5AS"),
    "flipkart": ("Ai+ Pulse 2 (Black, 128 GB)", "https://www.flipkart.com/ai-pulse-2-black-128-gb/p/itm982c299d0417e?pid=MOBHZPMCTFX3H4NM"),
    "jiomart": rm.PRODUCTS["jiomart"], "croma": rm.PRODUCTS["croma"],
    "reliance": ("boAt Airdopes 148 Gen 2", "https://www.reliancedigital.in/product/boat-airdopes-148-gen-2-with-48-hours-playback-10-mm-drivers-4-mics-with-enx-tech-active-black-mdr6j6-9304427"),
}
rm.PRODUCTS.update(P)
RUNS = [("amazon", "cod", [1]), ("amazon", "upi", [1, 2]), ("amazon", "netbanking", [1, 2]), ("amazon", "cards", [1, 2]),
        ("flipkart", "cod", [2, 3]), ("flipkart", "upi", [2, 3]), ("flipkart", "netbanking", [2, 3]), ("flipkart", "cards", [2, 3]),
        ("jiomart", "cod", [1, 2]), ("jiomart", "upi", [1, 2]), ("jiomart", "netbanking", [1, 2]), ("jiomart", "cards", [1, 2]),
        ("croma", "cod", [2]), ("croma", "upi", [2]), ("croma", "netbanking", [2]), ("croma", "cards", [2]),
        ("reliance", "cod", [1]), ("reliance", "upi", [1]), ("reliance", "netbanking", [1]), ("reliance", "cards", [1])]
lines = []
for store, method, accs in RUNS:
    rm.wait_idle(store, 180); time.sleep(5)
    rec = rm.bulk(store, method, accs, 2, 1)
    rec["product"] = P[store][0]
    with open(OUT / "matrix.jsonl", "a") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    items = "; ".join(f"p{i['account']}:{i['status']}" for i in rec.get("items") or [])
    why = rec.get("start_answer") if rec.get("start_http") != 202 else ""
    fails = [i.get("detail") for i in rec.get("items") or [] if i.get("status") not in ("REHEARSED",) and i.get("detail")]
    line = f"{store:8} {method:10} {str(accs):7} -> {rec.get('result') or 'refused at start'} | {items} | {str(why or (fails[0] if fails else ''))[:230]}"
    lines.append(line); print(line, flush=True)
    (OUT / "summary.txt").write_text("\n".join(lines) + "\n")
print("MATRIX DONE")
