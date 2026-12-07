"""Store parsing regression tests on real saved HTML (captured 6 Dec 2026). No network."""

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "scrapers" / "brand_scrapers" / "flipkart"))
import flipkart_scraper as fk  # noqa: E402

DATA = HERE / "tests_data"


class FlipkartCardTests(unittest.TestCase):
    def test_non_phone_cards_are_read_with_full_title_and_real_fields(self):
        scraper = fk.FlipkartScraper()
        scraper._any_product = True
        items = scraper.parse_page_cards((DATA / "flipkart_laptop_cards.html").read_text(encoding="utf-8"), "hp victus laptop")
        self.assertEqual(len(items), 3)
        for item in items:
            self.assertIn("Laptop", item["title"])          # full title from the link's title attribute
            self.assertNotIn("...", item["title"])          # not the cut-short visible text
            self.assertGreater(item["price_num"], 0)
            self.assertEqual(item["brand"], "HP")
            self.assertEqual(item["seller"], "")            # no invented seller name
            self.assertTrue(item["url"].startswith("https://www.flipkart.com/"))

    def test_phone_mode_still_drops_non_phones(self):
        scraper = fk.FlipkartScraper()
        scraper._any_product = False
        html = (DATA / "flipkart_laptop_cards.html").read_text(encoding="utf-8")
        self.assertEqual(scraper.parse_page_cards(html, "hp victus laptop"), [])

    def test_phone_cards_unchanged(self):
        scraper = fk.FlipkartScraper()
        scraper._any_product = False
        items = scraper.parse_page_cards((DATA / "flipkart_phone_cards.html").read_text(encoding="utf-8"), "Vivo t4 lite")
        self.assertEqual(len(items), 3)
        for item in items:
            self.assertIn("vivo", item["title"].lower())
            self.assertGreater(item["price_num"], 0)
            self.assertEqual(item["seller"], "")
            self.assertTrue(item["rating"] is None or item["rating"].endswith("/5"))


if __name__ == "__main__":
    unittest.main()
