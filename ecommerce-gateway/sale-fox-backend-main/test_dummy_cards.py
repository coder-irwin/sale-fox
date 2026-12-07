"""Dummy (published test) cards: loaded by the app, filled into a LOCAL card form, never usable on a real store."""
import functools, http.server, os, socketserver, sys, threading, unittest
from pathlib import Path
from unittest.mock import patch
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "automation"))
os.environ["AUTOMATION_CARDS_FILE"] = str(HERE / "dummy_cards.json")
from payment_systems.base_payment import BasePaymentSystem, load_cards  # noqa: E402


class Engine:
    imported_cards = []
    def log(self, *a): pass


class DummyCardTests(unittest.TestCase):
    def test_cards_load_and_are_marked_test(self):
        cards = load_cards()
        self.assertEqual([(c["last4"], c["brand"], c["test"]) for c in cards], [("1111", "Visa", True), ("4444", "Mastercard", True)])

    def test_test_cards_are_refused_for_real_store_checkout(self):
        import unified_automation as ua
        engine = ua.ENGINES["flipkart"]
        with patch.object(ua, "account_for", return_value={}):
            with self.assertRaises(ua.CheckoutRequestError) as ctx:
                ua.validate_checkout_request(engine, "flipkart", {
                    "product_name": "x", "payment_method": "cards", "card_index": 0, "account": 2})
        self.assertIn("dummy test card", str(ctx.exception))

    @unittest.skipIf(os.environ.get("SKIP_BROWSER_TESTS"), "browser tests disabled")
    def test_card_values_fill_a_local_card_form_without_submitting(self):
        from selenium import webdriver
        from selenium.webdriver.common.by import By
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(HERE / "tests_data"))
        handler.log_message = lambda *a: None
        server = socketserver.TCPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        opts = webdriver.ChromeOptions(); opts.add_argument("--headless=new")
        driver = webdriver.Chrome(options=opts)
        try:
            driver.get(f"http://127.0.0.1:{server.server_address[1]}/card_form.html")
            card = load_cards()[0]
            BasePaymentSystem("Local test").fill_card_inputs(driver, Engine(), card)
            values = [i.get_attribute("value") for i in driver.find_elements(By.TAG_NAME, "input")]
            self.assertEqual(values, ["4111111111111111", "TEST CARDHOLDER", "12/30", "123"])
            self.assertEqual(driver.find_element(By.ID, "log").text, "")  # filled, not submitted
        finally:
            driver.quit(); server.shutdown()


if __name__ == "__main__":
    unittest.main()
