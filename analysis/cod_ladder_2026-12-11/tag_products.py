"""One-time, 11 Dec 2026: tag answers recorded before product tagging existed with the item they were for
(known from the test logs: Amazon phone B0HJ5WN4RG / pen drive B004I2N5AS, Flipkart phone pid MOBHZPMCTFX3H4NM,
JioMart Urbn cable, Croma cable, Reliance boAt Airdopes 148). Usage: python tag_products.py <store_answers.json>"""
import json, shutil, sys
from pathlib import Path
path = Path(sys.argv[1]); shutil.copy2(path, path.with_suffix(".before_tagging.json"))
rows = json.loads(path.read_text())
KEYS = {"flipkart": "MOBHZPMCTFX3H4NM", "jiomart": "/product/urbn-60-w-pro-cord-usb-type-c-to-type-c-power-cable-black-mu6nh0-155827790",
        "croma": "/croma-type-c-to-type-c-4-9-feet-1-5m-cable-soft-silicone-tangle-free-red-/p/323255",
        "reliance": "/product/boat-airdopes-148-gen-2-with-48-hours-playback-10-mm-drivers-4-mics-with-enx-tech-active-black-mdr6j6-9304427"}
n = 0
for r in rows:
    if r.get("product"):
        continue
    if r["store"] == "amazon":
        pen = r.get("total") in (663.0, 649.0) or "pen drive" in (r.get("note") or "") or (not r["ok"] and not r.get("total") and r["at"] >= "2026-12-11 18:")
        r["product"] = "B004I2N5AS" if pen else "B0HJ5WN4RG"
    else:
        r["product"] = KEYS.get(r["store"], "")
    n += 1
path.write_text(json.dumps(rows, ensure_ascii=False, indent=1))
print(f"tagged {n} of {len(rows)} answers")
for r in rows[-12:]:
    print(r["at"], r["store"], "p%s" % r["account"], r["method"], "q%s" % r["quantity"], r.get("total"), "ok" if r["ok"] else "REFUSED", r["product"][:20])
