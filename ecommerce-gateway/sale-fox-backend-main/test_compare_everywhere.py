"""One-click compare: identity parsing, exact grouping, and the API route (fake stores, nothing contacted)."""
import unittest
from unittest.mock import patch

import tests_support

import compare_everywhere as ce
import product_identity as pi

STORE_TITLES = {
    "amazon": [("Samsung Galaxy S25 5G Smartphone with Galaxy AI (Navy, 12GB RAM, 128GB Storage), Snapdragon 8 Elite", 58849),
               ("Samsung Galaxy S25 5G (Icyblue, 12GB RAM, 256GB Storage) | Snapdragon 8 Elite for Galaxy", 64100),
               ("Spigen case for Samsung Galaxy S25", 999)],
    "flipkart": [("Samsung Galaxy S25 5G Snapdragon (Navy, 128 GB)", 59499), ("Samsung Galaxy S25 FE 5G (Navy, 128 GB)", 44999)],
    "croma": [("SAMSUNG Galaxy S25 5G (12GB RAM, 128GB, Navy)", 74999)],
    "jiomart": [("Samsung Galaxy S25 5G 128 GB, 12 GB RAM, Mint, Mobile Phone", 74999)],
    "reliance": [("Samsung Galaxy S25 5G 512 GB, 12 GB RAM, Icyblue, Mobile Phone", 104999)],
    "samsung": [("Samsung Galaxy S25 Certified Re-Newed 5G (Icyblue, 256 GB)", 58749)],
}


def fake_store(slug, query):
    products = [{"title": t, "price_num": float(p), "url": f"https://{slug}.example/{i}", "_match": "exact"}
                for i, (t, p) in enumerate(STORE_TITLES.get(slug, []))]
    return {"products": products, "status": "SUCCESS" if products else "NO_MATCH", "reason": None}


class IdentityTests(unittest.TestCase):
    def test_same_phone_written_differently_on_each_store(self):
        keys = {pi.parse(t, s)["model_key"] for s, rows in STORE_TITLES.items() for t, _ in rows
                if "FE" not in t and "Re-Newed" not in t and "case" not in t}
        self.assertEqual(keys, {"samsung|galaxy s 25"})

    def test_variants_and_refurbished_are_different_models(self):
        base = pi.parse("Samsung Galaxy S25 5G (Navy, 128 GB)")
        for other in ("Samsung Galaxy S25 FE 5G (Navy, 128 GB)", "Samsung Galaxy S25 Ultra 5G (Titanium Gray, 256 GB)",
                      "Samsung Galaxy S25 Edge 5G (Titanium Jetblack, 256 GB)", "Samsung Galaxy S25 Certified Re-Newed 5G (Icyblue, 256 GB)"):
            self.assertFalse(pi.same_model(base, pi.parse(other)), other)

    def test_storage_ram_colour(self):
        p = pi.parse("vivo X300 FE 8GB+256GB Urban Olive", "vivo")
        self.assertEqual((p["storage_gb"], p["ram_gb"], p["colour"], p["model"]), (256.0, 8.0, "Urban Olive", "x 300 fe"))
        self.assertEqual(pi.search_query(pi.parse("Redmi Note 14 5G")), "redmi note 14")
        self.assertEqual(pi.search_query(pi.parse("Apple iPhone 17 (Mist Blue, 256 GB)")), "iphone 17")

    def test_tv_model_code_matches(self):
        a = pi.parse("Sony Bravia 2M2 Series 139 cm (55 inch) 4K Ultra HD Smart LED Google TV K-55S25M2 (Black)")
        b = pi.parse("SONY Bravia 2M2 139 cm (55 inch) Ultra HD (4K) LED Smart Google TV | K-55S25M2")
        self.assertTrue(pi.same_model(a, b))


class PipelineTests(unittest.TestCase):
    def test_groups_exact_model_across_stores(self):
        d = ce.compare("Samsung Galaxy S25 5G Snapdragon (Navy, 128 GB)", "flipkart", fake_store, refresh=True)
        by = {s["store"]: s for s in d["stores"]}
        self.assertEqual(d["query"], "samsung galaxy s25")
        self.assertEqual(d["stores_with_model"], 5)  # amazon, flipkart, croma, jiomart, reliance (samsung = refurbished only)
        self.assertEqual(len(by["amazon"]["listings"]), 2)  # the case is not the phone
        self.assertEqual([l["price"] for l in by["flipkart"]["listings"]], [59499.0])  # FE left out
        self.assertEqual(by["samsung"]["status"], "NO_MATCH")
        self.assertEqual(d["variants"], [128.0, 256.0, 512.0])
        self.assertEqual(d["best"]["128"]["store"], "amazon")

    def test_store_failure_is_reported_not_hidden(self):
        def boom(slug, query):
            if slug == "reliance":
                raise RuntimeError("blocked")
            return fake_store(slug, query)
        d = ce.compare("Samsung Galaxy S25 5G Snapdragon (Navy, 128 GB)", "flipkart", boom, refresh=True)
        rel = next(s for s in d["stores"] if s["store"] == "reliance")
        self.assertEqual((rel["status"], rel["listings"]), ("ERROR", []))


class RouteTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        from app import app
        self.client = tests_support.use_authed_client(app).test_client()
        self.tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)  # "searched a moment ago"
        self.fresh_file = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.close()
        self.fresh_file.unlink(missing_ok=True)

    def test_route_runs_every_store_and_reuses_a_fresh_search(self):
        import app as appmod

        def fake_run(slug, payload, cb):
            return [dict(p, _match="exact") for p in fake_store(slug, payload["query"])["products"]]
        with appmod.job_lock:
            appmod.jobs["flipkart"].update(status="completed", query="samsung galaxy s25", result_status="SUCCESS")
        with patch.object(appmod, "run_scraper", fake_run), \
                patch.object(appmod, "_read_products", lambda slug: [dict(p, _match="exact") for p in fake_store(slug, "")["products"]]), \
                patch.object(appmod, "_data_file", lambda slug, suffix: self.fresh_file):
            r = self.client.post("/api/compare-everywhere", json={"title": "Samsung Galaxy S25 5G Snapdragon (Navy, 128 GB)",
                                                                   "store": "flipkart", "refresh": True})
        self.assertEqual(r.status_code, 200)
        d = r.get_json()
        self.assertTrue(all(s["status"] != "ERROR" for s in d["stores"]), [s["reason"] for s in d["stores"]])
        self.assertTrue(next(s for s in d["stores"] if s["store"] == "flipkart")["cached"])
        self.assertEqual(d["stores_with_model"], 5)

    def test_route_needs_title(self):
        self.assertEqual(self.client.post("/api/compare-everywhere", json={}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
