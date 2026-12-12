"""Bulk REHEARSAL with a chosen product, 11 Dec 2026 (stops at each final step, nothing ordered).
Usage: python bulk_check.py <store> <method> <profiles 2,3> <total> <per_order> "<name>" <url>"""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "rehearsal_2026-12-10"))
os.environ["MATRIX_TAG"] = "_cod_ladder"
import run_matrix as rm
rm.OUT = __import__("pathlib").Path(__file__).resolve().parent
store, method, accs, total, per, name, url = sys.argv[1], sys.argv[2], [int(x) for x in sys.argv[3].split(",")], int(sys.argv[4]), int(sys.argv[5]), sys.argv[6], sys.argv[7]
rm.PRODUCTS[store] = (name, url)
rm.wait_idle(store, 120); rm.time.sleep(5)
rec = rm.bulk(store, method, accs, total, per)
with open(rm.OUT / "results.jsonl", "a") as fh:
    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
print(json.dumps({k: rec.get(k) for k in ("store", "method", "result", "message", "seconds")}, ensure_ascii=False))
for it in rec.get("items") or []: print("  ", it)
if rec.get("start_http") != 202: print("  start:", rec.get("start_answer"))
