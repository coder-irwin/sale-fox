"""Final-step approval guard, tested with a REAL headless Chrome on a local page (no store, no network)."""
import os, sys, threading, time, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "automation"))
from selenium import webdriver  # noqa: E402
from selenium.webdriver.common.action_chains import ActionChains  # noqa: E402
from selenium.webdriver.common.by import By  # noqa: E402
import review_guard  # noqa: E402
from payment_systems.base_payment import BasePaymentSystem  # noqa: E402

PAGE = (HERE / "tests_data" / "guard_checkout.html").as_uri()


class FakeEngine:
    def __init__(self):
        self.lock = threading.Lock(); self.state = {"status": "running", "progress": 50}
        self.approval_event = threading.Event(); self.cancel_event = threading.Event()
        self.final_approved = False; self.logs = []
    def log(self, m, level="INFO"): self.logs.append((level, m))


@unittest.skipIf(os.environ.get("SKIP_BROWSER_TESTS"), "browser tests disabled")
class ReviewGuardBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        opts = webdriver.ChromeOptions(); opts.add_argument("--headless=new"); opts.add_argument("--window-size=1200,900")
        cls.driver = webdriver.Chrome(options=opts)
        review_guard.install(cls.driver)

    @classmethod
    def tearDownClass(cls):
        cls.driver.quit()

    def setUp(self):
        self.driver.get(PAGE)
        self.engine = FakeEngine()

    def clicked(self):
        return self.driver.find_element(By.ID, "log").text

    def run_in_pipeline(self, fn):
        """Run fn the way a checkout pipeline thread does (inside guarded)."""
        out = {}
        def target():
            try:
                with review_guard.guarded(self.engine):
                    fn()
                out["ok"] = True
            except Exception as exc:  # noqa: BLE001
                out["error"] = exc
        t = threading.Thread(target=target); t.start()
        return t, out

    def wait_pending(self, timeout=10):
        end = time.time() + timeout
        while time.time() < end:
            if self.engine.state.get("final_pending"):
                return self.engine.state["final_pending"]
            time.sleep(0.05)
        return None

    def test_normal_buttons_and_containers_are_not_blocked(self):
        t, out = self.run_in_pipeline(lambda: (
            self.driver.find_element(By.ID, "cont").click(),
            self.driver.find_element(By.ID, "cod").click(),
            self.driver.find_element(By.ID, "big").click()))
        t.join(10)
        self.assertTrue(out.get("ok"), out)
        self.assertEqual(self.clicked(), "continue;cod;")
        self.assertIsNone(self.engine.state.get("final_pending"))

    def check_route_pauses_then_approves(self, click):
        t, out = self.run_in_pipeline(click)
        pending = self.wait_pending()
        self.assertIsNotNone(pending, "guard did not pause")
        self.assertIn("PLACE ORDER", pending["label"].upper())
        self.assertEqual(pending["total"], "₹1,299")
        time.sleep(0.5)
        self.assertNotIn("PLACED", self.clicked())          # nothing submitted while waiting
        self.assertEqual(self.engine.state["status"], "awaiting_confirmation")
        self.engine.approval_event.set()
        t.join(10)
        self.assertTrue(out.get("ok"), out)
        self.assertIn("PLACED", self.clicked())              # approved -> the same click went through

    def test_element_click(self):
        self.check_route_pauses_then_approves(lambda: self.driver.find_element(By.ID, "place").click())

    def test_click_on_inner_span(self):
        self.check_route_pauses_then_approves(lambda: self.driver.find_element(By.ID, "placespan").click())

    def test_js_click(self):
        self.check_route_pauses_then_approves(
            lambda: self.driver.execute_script("arguments[0].click();", self.driver.find_element(By.ID, "place")))

    def test_cdp_hardware_click_used_by_payment_modules(self):
        helper = BasePaymentSystem.__new__(BasePaymentSystem)
        self.check_route_pauses_then_approves(
            lambda: helper.click_element_hard(self.driver, self.driver.find_element(By.ID, "place")))

    def test_action_chains_click(self):
        self.check_route_pauses_then_approves(
            lambda: ActionChains(self.driver).move_to_element(self.driver.find_element(By.ID, "place")).click().perform())

    def test_pay_button_and_stop_means_nothing_submitted(self):
        t, out = self.run_in_pipeline(lambda: self.driver.find_element(By.ID, "pay").click())
        pending = self.wait_pending()
        self.assertIn("Pay ₹1,299", pending["label"])
        self.engine.cancel_event.set()
        t.join(10)
        self.assertIn("Nothing was submitted", str(out.get("error")))
        self.assertNotIn("PAID", self.clicked())

    def test_after_approval_later_final_clicks_in_same_run_go_through(self):
        def two_final_clicks():
            self.driver.find_element(By.ID, "place").click()
            self.driver.find_element(By.ID, "pay").click()     # e.g. COD 'Confirm order' dialog
        t, out = self.run_in_pipeline(two_final_clicks)
        self.wait_pending(); self.engine.approval_event.set(); t.join(10)
        self.assertEqual(self.clicked(), "PLACED;PAID;")

    def test_cart_page_place_order_is_exempt(self):
        import functools, http.server, socketserver
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(HERE / "tests_data"))
        handler.log_message = lambda *a: None
        server = socketserver.TCPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.driver.get(f"http://127.0.0.1:{server.server_address[1]}/guard_checkout.html")
        self.driver.execute_script("history.pushState({}, '', '/viewcart?x=1')")  # Flipkart cart URL shape
        t, out = self.run_in_pipeline(lambda: self.driver.find_element(By.ID, "place").click())
        t.join(10)
        self.assertTrue(out.get("ok"), out)
        self.assertIn("PLACED", self.clicked())

    def test_outside_pipeline_thread_not_guarded(self):
        self.driver.find_element(By.ID, "place").click()  # e.g. the user's own /click-place-order request
        self.assertIn("PLACED", self.clicked())

    def test_price_cap_auto_approves_only_at_or_below_cap(self):
        self.engine.run_context = {"auto_approve_max_total": 1300}   # page total is ₹1,299
        t, out = self.run_in_pipeline(lambda: self.driver.find_element(By.ID, "place").click())
        t.join(10)
        self.assertTrue(out.get("ok"), out)
        self.assertIn("PLACED", self.clicked())
        self.driver.get(PAGE)
        self.engine = FakeEngine(); self.engine.run_context = {"auto_approve_max_total": 1000}   # below the total
        t, out = self.run_in_pipeline(lambda: self.driver.find_element(By.ID, "place").click())
        self.assertIsNotNone(self.wait_pending(), "over-cap total must pause for manual approval")
        self.assertNotIn("PLACED", self.clicked())
        self.engine.cancel_event.set(); t.join(10)

    def test_switch_off(self):
        os.environ["AUTOMATION_REQUIRE_FINAL_APPROVAL"] = "0"
        try:
            t, out = self.run_in_pipeline(lambda: self.driver.find_element(By.ID, "place").click())
            t.join(10)
            self.assertIn("PLACED", self.clicked())
        finally:
            os.environ.pop("AUTOMATION_REQUIRE_FINAL_APPROVAL")


if __name__ == "__main__":
    unittest.main()
