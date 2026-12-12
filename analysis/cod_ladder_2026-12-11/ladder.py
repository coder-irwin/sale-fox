"""Amazon COD quantity ladder, 11 Dec 2026: single-order REHEARSALS (stop at the final step, nothing is ordered).
Usage: python ladder.py <profile> <qty>[,<qty>...]   -> one JSON line per run in results.jsonl"""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "rehearsal_2026-12-10"))
os.environ["MATRIX_TAG"] = "_cod_ladder"
import run_matrix as rm
rm.OUT = __import__("pathlib").Path(__file__).resolve().parent
rm.PRODUCTS["amazon"] = ("AI+ Pulse 2 4G (Black, 4GB RAM, 128GB)", "https://www.amazon.in/dp/B0HJ5WN4RG")
rm.EXTRA["cod"] = {"confirm_auto_place": True}  # the dashboard's "several units" tick; the final-step stop still applies
acc = int(sys.argv[1])
for q in [int(x) for x in sys.argv[2].split(",")]:
    for attempt in range(2):
        rm.wait_idle("amazon", 120); rm.time.sleep(6)  # let the previous run's state clear
        rec = rm.single("amazon", "cod", acc, quantity=q, rehearsal=True)
        if (rec.get("seconds") or 99) > 10:  # a 2-second "result" is the previous run's leftover status
            break
    ok = rec.get("result") == "FINAL STEP"
    line = {"profile": acc, "qty": q, "cod_ok": ok, "result": rec.get("result"), "final": rec.get("final_label"),
            "total": rec.get("final_total"), "error": (rec.get("error") or "")[:160], "secs": rec.get("seconds")}
    with open(rm.OUT / "results.jsonl", "a") as fh:
        fh.write(json.dumps({**rec, "summary": line}, ensure_ascii=False) + "\n")
    print(json.dumps(line, ensure_ascii=False), flush=True)
