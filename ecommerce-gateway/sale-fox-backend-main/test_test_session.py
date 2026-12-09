"""tools/test_session.py plan builder (9 Dec 2026). Nothing is started: the API calls are not used here."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
spec = importlib.util.spec_from_file_location("test_session_tool", ROOT / "tools" / "test_session.py")
ts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ts)

SETUP = {"defaults": {"netbanking_bank": "ICICI Bank"},
         "stores": {"flipkart": {"gst_profiles": [2], "cards": [{"last4": "4321", "profiles": [1, 2]}]},
                    "amazon": {"gst_profiles": [1], "cards": [{"last4": "4321", "profiles": [1]}]},
                    "croma": {"gst_profiles": [], "cards": []}}}
CONFIG = {"flipkart": {"payment_methods": ["cod", "upi", "cards", "netbanking"],
                       "cards": [{"index": 0, "last4": "1111", "test": True}, {"index": 2, "last4": "4321", "test": False}]},
          "amazon": {"payment_methods": ["cod", "upi", "cards", "netbanking"], "cards": [{"index": 2, "last4": "4321"}]},
          "croma": {"payment_methods": ["upi", "cards", "netbanking"], "cards": [{"index": 2, "last4": "4321"}]}}


class PlanTests(unittest.TestCase):
    def test_steps_per_store(self):
        steps = ts.build_plan(SETUP, CONFIG, only={"flipkart", "amazon", "croma"})
        labels = [(s["store"], s["label"]) for s in steps]
        self.assertIn(("flipkart", "Card ••4321"), labels)
        self.assertNotIn(("flipkart", "Card ••1111"), labels)            # test cards never used for real orders
        self.assertIn(("flipkart", "GST invoice (profile 2, UPI)"), labels)
        self.assertNotIn(("amazon", "GST invoice (profile 1, UPI)"), labels)  # Amazon GST needs Amazon Business
        self.assertNotIn(("croma", "Card ••4321"), labels)              # not saved on Croma
        self.assertIn(("croma", "Net banking (ICICI Bank)"), labels)
        self.assertEqual([s["step"] for s in steps], list(range(1, len(steps) + 1)))
        card = next(s for s in steps if s["label"] == "Card ••4321" and s["store"] == "flipkart")
        self.assertEqual((card["card_index"], card["account"], card["payment_method"]), (2, 1, "cards"))

    def test_filters(self):
        steps = ts.build_plan(SETUP, CONFIG, only={"flipkart"}, methods={"netbanking"})
        self.assertEqual([s["label"] for s in steps], ["Net banking (ICICI Bank)"])

    def test_report(self):
        import tempfile, json
        out = Path(tempfile.mkdtemp()) / "r.md"
        ts.report([{"step": 1, "store": "flipkart", "method": "UPI QR", "profile": 1, "result": "Order Confirmed",
                    "detail": "OD1 | paid", "started": "10:00", "ended": "10:03"}], out)
        self.assertIn("| 1 | flipkart | UPI QR | 1 | Order Confirmed | OD1 / paid |", out.read_text())
        self.assertEqual(json.loads(out.with_suffix(".json").read_text())[0]["result"], "Order Confirmed")


if __name__ == "__main__":
    unittest.main()
