"""Most units in ONE order per payment method, 11 Dec 2026 evening: single-order REHEARSALS that stop at the final
step (nothing ordered / paid). Writes results.jsonl + summary.txt."""
import json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "rehearsal_2026-12-10"))
os.environ["MATRIX_TAG"] = "_per_order"
import run_matrix as rm
from pathlib import Path
OUT = Path(__file__).resolve().parent
rm.OUT = OUT
PHONE_AMZ = ("AI+ Pulse 2 4G (Black, 4GB RAM, 128GB)", "https://www.amazon.in/dp/B0HJ5WN4RG")
PHONE_FK = ("Ai+ Pulse 2 (Black, 128 GB)", "https://www.flipkart.com/ai-pulse-2-black-128-gb/p/itm982c299d0417e?pid=MOBHZPMCTFX3H4NM")
EARBUDS = ("boAt Airdopes 148 Gen 2", "https://www.reliancedigital.in/product/boat-airdopes-148-gen-2-with-48-hours-playback-10-mm-drivers-4-mics-with-enx-tech-active-black-mdr6j6-9304427")
for m in ("upi", "netbanking", "cards", "cod"):
    rm.EXTRA[m] = {**rm.EXTRA.get(m, {}), "confirm_auto_place": True}
# (store, product, profile, method, quantities to try in order; stop at the first refusal)
import os as _os
PLAN_EXTRA = [("amazon", PHONE_AMZ, 1, "upi", [8, 9]), ("reliance", EARBUDS, 1, "upi", [2, 3, 4])]
PLAN = [("amazon", PHONE_AMZ, 1, "upi", [10]), ("amazon", PHONE_AMZ, 1, "netbanking", [10]), ("amazon", PHONE_AMZ, 1, "cards", [10]),
        ("flipkart", PHONE_FK, 2, "upi", [9, 10]), ("flipkart", PHONE_FK, 2, "netbanking", [10]), ("flipkart", PHONE_FK, 2, "cards", [10]),
        ("jiomart", rm.PRODUCTS["jiomart"], 1, "upi", [3, 4]), ("jiomart", rm.PRODUCTS["jiomart"], 1, "cod", [2, 3]),
        ("reliance", EARBUDS, 1, "upi", [5, 10]), ("croma", rm.PRODUCTS["croma"], 2, "upi", [2])]
lines = []
for store, prod, acc, method, qtys in (PLAN_EXTRA if _os.environ.get('EXTRA') else PLAN):
    rm.PRODUCTS[store] = prod
    for q in qtys:
        rm.wait_idle(store, 180); time.sleep(5)
        rec = rm.single(store, method, acc, quantity=q, rehearsal=True)
        ok = rec.get("result") == "FINAL STEP" or "Card check passed" in json.dumps(rec.get("notification") or "")
        rec.update(store_=store, method_=method, qty_=q, ok_=ok)
        with open(OUT / "results.jsonl", "a") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        detail = rec.get("final_total") or (rec.get("notification") or {}).get("status") if ok else (rec.get("error") or rec.get("start_answer"))
        line = f"{store:8} p{acc} {method:10} x{q:<2} -> {'OK' if ok else 'NO'} | {str(detail)[:230]}"
        lines.append(line); print(line, flush=True)
        (OUT / ("summary_extra.txt" if _os.environ.get("EXTRA") else "summary.txt")).write_text("\n".join(lines) + "\n")
        if not ok:
            break
print("DONE")
