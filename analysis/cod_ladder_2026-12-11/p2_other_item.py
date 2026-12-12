"""Amazon profile 2: COD rehearsal with an item it never ordered (SanDisk pen drive), 11 Dec 2026. Nothing is ordered."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "rehearsal_2026-12-10"))
os.environ["MATRIX_TAG"] = "_cod_ladder"
import run_matrix as rm
rm.OUT = __import__("pathlib").Path(__file__).resolve().parent
rm.PRODUCTS["amazon"] = ("SanDisk Cruzer Blade USB Flash Drive", "https://www.amazon.in/dp/B004I2N5AS")
rm.wait_idle("amazon", 120); rm.time.sleep(6)
rec = rm.single("amazon", "cod", int(sys.argv[1]) if len(sys.argv) > 1 else 2, quantity=1, rehearsal=True)
print(json.dumps({k: rec.get(k) for k in ("result", "final_label", "final_total", "error", "seconds")}, ensure_ascii=False))
