"""COD quantity ladder for any store, 11 Dec 2026: single-order REHEARSALS (stop at the final step, nothing is ordered).
Usage: python ladder_store.py <store> <profile> <qty,qty> "<product name>" <url>"""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "rehearsal_2026-12-10"))
os.environ["MATRIX_TAG"] = "_cod_ladder"
import run_matrix as rm
rm.OUT = __import__("pathlib").Path(__file__).resolve().parent
store, acc, qtys, name, url = sys.argv[1], int(sys.argv[2]), [int(x) for x in sys.argv[3].split(",")], sys.argv[4], sys.argv[5]
rm.PRODUCTS[store] = (name, url)
rm.EXTRA["cod"] = {"confirm_auto_place": True}  # the dashboard's "several units" tick; the final-step stop still applies
for q in qtys:
    for attempt in range(2):
        rm.wait_idle(store, 120); rm.time.sleep(6)
        rec = rm.single(store, "cod", acc, quantity=q, rehearsal=True)
        if (rec.get("seconds") or 99) > 10:
            break
    line = {"store": store, "profile": acc, "qty": q, "cod_ok": rec.get("result") == "FINAL STEP", "result": rec.get("result"),
            "total": rec.get("final_total"), "error": (rec.get("error") or str(rec.get("start_answer") or ""))[:220], "secs": rec.get("seconds")}
    with open(rm.OUT / "results.jsonl", "a") as fh:
        fh.write(json.dumps({**rec, "summary": line}, ensure_ascii=False) + "\n")
    print(json.dumps(line, ensure_ascii=False), flush=True)
