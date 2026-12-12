"""Seed data/store_answers.json with the store answers observed on 11 Dec 2026 (rehearsals, nothing ordered).
Usage: python seed_answers.py <path to data/store_answers.json>   (appends; skips if already seeded)"""
import json, sys, time
from pathlib import Path
AMZ_NO = ["Unavailable for this payment"]
FK_NO = ["Cash on Delivery(CoD) is not available for this order. It may not be supported for the product or selected "
         "area, or because of recent account activity."]
# (store, profile, units, total, ok, words, time, note)
SEEN = [
    ("amazon", 1, 1, 11219, True, [], "11:02", "AI+ Pulse 2 phone"),
    ("amazon", 1, 2, 22418, True, [], "11:03", ""),
    ("amazon", 1, 3, 33602, False, AMZ_NO, "11:08", "total seen on the payment page"),
    ("amazon", 1, 4, 44796, False, AMZ_NO, "11:06", "total seen in the cart"),
    ("amazon", 1, 5, 56095, False, AMZ_NO, "11:07", "total estimated from unit price"),
    ("amazon", 2, 1, 11219, False, AMZ_NO, "11:09", ""),
    ("amazon", 2, 3, 33602, False, AMZ_NO, "11:11", "total seen on the payment page"),
    ("amazon", 2, 1, 663, False, AMZ_NO, "16:30", "SanDisk pen drive never ordered on profile 2"),
    ("amazon", 1, 1, 663, True, [], "16:32", "same pen drive on profile 1 (control)"),
    ("flipkart", 2, 1, 10697, True, [], "17:07", "Ai+ Pulse 2 phone"),
    ("flipkart", 2, 4, 42661, True, [], "17:07", ""),
    ("flipkart", 2, 5, 53309, True, [], "17:08", "screenshot: COD + Place Order"),
    ("flipkart", 2, 6, 63937, True, [], "17:10", ""),
    ("flipkart", 2, 7, 74580, False, [], "17:11", "total estimated from unit price"),
    ("flipkart", 2, 8, 85230, False, [], "17:09", "total estimated from unit price"),
    ("flipkart", 2, 10, 106280, False, FK_NO, "17:09", "total + words seen on the payment page"),
    ("flipkart", 3, 1, 10697, True, [], "17:11", ""), ("flipkart", 3, 5, 53309, True, [], "17:12", ""),
    ("flipkart", 4, 1, 10697, True, [], "17:12", ""), ("flipkart", 4, 5, 53309, True, [], "17:13", ""),
    ("flipkart", 5, 1, 10697, True, [], "17:13", ""),
]
path = Path(sys.argv[1])
rows = json.loads(path.read_text()) if path.exists() else []
if any(r.get("seed") == "2026-12-11" for r in rows):
    print("already seeded"); sys.exit()
for store, acc, q, total, ok, words, hm, note in SEEN:
    at = f"2026-12-11 {hm}:00"
    rows.append({"at": at, "ts": time.mktime(time.strptime(at, "%Y-%m-%d %H:%M:%S")), "store": store, "account": acc,
                 "method": "cod", "quantity": q, "total": float(total), "ok": ok, "words": words, "rehearsal": True,
                 "seed": "2026-12-11", "note": note,
                 "product": "B004I2N5AS" if total == 663 else ("B0HJ5WN4RG" if store == "amazon" else "MOBHZPMCTFX3H4NM")})
rows.append({"at": "2026-12-11 17:09:30", "ts": time.mktime(time.strptime("2026-12-11 17:09:30", "%Y-%m-%d %H:%M:%S")),
             "store": "flipkart", "account": 2, "method": "upi", "quantity": 10, "total": 106280.0, "ok": False,
             "words": ["UPI cannot be used for payments over ₹1,00,000."], "rehearsal": True, "seed": "2026-12-11",
             "note": "seen next to COD on the same page", "product": "MOBHZPMCTFX3H4NM"})
rows.sort(key=lambda r: r["ts"])
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(json.dumps(rows, ensure_ascii=False, indent=1))
print(f"seeded {len(SEEN) + 1} answers into {path}")
