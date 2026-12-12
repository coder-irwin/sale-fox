"""AI+ Pulse 2 (4GB/128GB): most phones + highest cost in ONE order, every account x payment method, 11 Dec 2026.
Single-order REHEARSALS (stop at the store's last button / card form; nothing ordered or paid). For each method the
ladder goes DOWN from the top until the store accepts, so the first OK is the cap. One screenshot per run (shots/)."""
import json, os, shutil, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "rehearsal_2026-12-10"))
os.environ["MATRIX_TAG"] = "_phone"
import run_matrix as rm
from pathlib import Path
OUT = Path(__file__).resolve().parent
rm.OUT = OUT
for m in ("upi", "netbanking", "cards", "cod"):
    rm.EXTRA[m] = {**rm.EXTRA.get(m, {}), "confirm_auto_place": True}
PH = {"amazon": ("AI+ Pulse 2 4G (Black, 4GB RAM, 128GB)", "https://www.amazon.in/dp/B0HJ5WN4RG"),
      "flipkart": ("Ai+ Pulse 2 (Black, 128 GB)", "https://www.flipkart.com/ai-pulse-2-black-128-gb/p/itm982c299d0417e?pid=MOBHZPMCTFX3H4NM")}
LADDER = {("amazon", "netbanking"): [10], ("amazon", "cards"): [10], ("amazon", "upi"): [9, 8], ("amazon", "cod"): [3, 2, 1],
          ("flipkart", "netbanking"): [10], ("flipkart", "cards"): [10], ("flipkart", "upi"): [10, 9], ("flipkart", "cod"): [7, 6, 5, 1]}
ACCOUNTS = {"amazon": [1, 2], "flipkart": [1, 2, 3, 4, 5]}
lines = []
for store in ("amazon", "flipkart"):
    rm.PRODUCTS[store] = PH[store]
    for acc in ACCOUNTS[store]:
        for method in ("netbanking", "cards", "upi", "cod"):
            for q in LADDER[(store, method)]:
                rm.wait_idle(store, 180); time.sleep(5)
                t0 = time.time()
                rec = rm.single(store, method, acc, quantity=q, rehearsal=True)
                ok = rec.get("result") == "FINAL STEP" or "Card check passed" in json.dumps(rec.get("notification") or "")
                shot = rec.get("screenshot") or ""
                kept = ""
                if shot and (OUT / shot).exists():
                    kept = f"shots/{store}_p{acc}_{method}_x{q}_{'OK' if ok else 'NO'}.png"
                    shutil.copy2(OUT / shot, OUT / kept)
                rec.update(store_=store, account_=acc, method_=method, qty_=q, ok_=ok, shot_=kept)
                with open(OUT / "results.jsonl", "a") as fh:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                what = (rec.get("final_total") or "card form") if ok else (rec.get("error") or rec.get("start_answer"))
                line = f"{store:8} p{acc} {method:10} x{q:<2} {'OK' if ok else 'NO'} | {str(what)[:200]} | {kept}"
                lines.append(line); print(line, flush=True)
                (OUT / "summary.txt").write_text("\n".join(lines) + "\n")
                if ok:
                    break
print("DONE")
