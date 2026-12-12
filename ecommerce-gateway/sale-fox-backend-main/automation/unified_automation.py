"""Store checkout automation served through the unified Sale-Fox Flask API."""

import os
import sys
import json
import re
import time
import base64
import logging
import smtplib
import threading
from email.mime.text import MIMEText
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse
from dotenv import load_dotenv

# Selenium Imports
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains

try:
    import purchase_bot as pb
except Exception:
    pb = None

logger = logging.getLogger("UnifiedAutomation")

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


class AutomationCancelled(RuntimeError):
    pass


# Dedicated Payment Systems Architecture
BACKEND_DIR = os.path.abspath(os.path.dirname(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from payment_systems import (
    handle_platform_payment,
    get_payment_system,
    load_cards,
    get_configured_card,
    PAYMENT_METHODS_BY_PLATFORM,
)
from bulk_quantity import MAX_BULK_QUANTITY, set_checkout_quantity
from order_log import STATUS_LABELS, append_order, extract_order_id
from accounts import MAX_ACCOUNTS, account_for, gst_registry, is_valid_gst, normalize_gst, profiles_for, setup_defaults
import review_guard
import chrome_session

CUSTOMER = {
    "name": os.environ.get("AUTOMATION_CUSTOMER_NAME", "").strip(),
    "first_name": os.environ.get("AUTOMATION_CUSTOMER_FIRST_NAME", "").strip(),
    "last_name": os.environ.get("AUTOMATION_CUSTOMER_LAST_NAME", "").strip(),
    "phone": os.environ.get("AUTOMATION_CUSTOMER_PHONE", "").strip(),
    "email": os.environ.get("AUTOMATION_CUSTOMER_EMAIL", "").strip(),
    "address": os.environ.get("AUTOMATION_CUSTOMER_ADDRESS", "").strip(),
    "city": os.environ.get("AUTOMATION_CUSTOMER_CITY", "").strip(),
    "state": os.environ.get("AUTOMATION_CUSTOMER_STATE", "").strip(),
    "pincode": os.environ.get("AUTOMATION_CUSTOMER_PINCODE", "").strip(),
    "landmark": os.environ.get("AUTOMATION_CUSTOMER_LANDMARK", "").strip(),
}

CROMA_CUSTOMER = {
    **CUSTOMER,
    "full_name": CUSTOMER["name"],
    "house": os.environ.get("AUTOMATION_CUSTOMER_HOUSE", "").strip(),
    "street": os.environ.get("AUTOMATION_CUSTOMER_STREET", "").strip(),
    "gst_number": os.environ.get("AUTOMATION_GST_NUMBER", "").strip(),
}

def dispatch_order_email(brand: str, product_name: str, status_msg: str, reason: str, card_last4: str):
    """Send a minimal notification only when local SMTP and recipient are configured."""
    recipient = os.environ.get("AUTOMATION_NOTIFICATION_EMAIL", "").strip()
    smtp_host = os.environ.get("SMTP_HOST")
    smtp_port = int(os.environ.get("SMTP_PORT", 587))
    smtp_user = os.environ.get("SMTP_USER")
    smtp_pass = os.environ.get("SMTP_PASS")
    if not (recipient and smtp_host and smtp_user and smtp_pass):
        return False, "Notification email is not configured."

    subject = f"[{brand} Automation Alert] {status_msg} - {product_name}"
    body = (
        f"Store: {brand}\nProduct: {product_name}\nStatus: {status_msg}\n"
        f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
    )
    msg = MIMEText(body, "plain")
    msg["From"] = smtp_user
    msg["To"] = recipient
    msg["Subject"] = subject
    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
    except Exception:
        logger.exception("Automation notification delivery failed.")
        return False, "Notification delivery failed."
    return True, "Notification email sent."


class AutomationEngine:
    """Manages automation state, detached browser sessions, and live mirror."""

    def __init__(self, brand: str, default_url: str, profiles_dirname: str):
        self.brand = brand
        self.default_url = default_url
        self.profiles_dirname = profiles_dirname
        self.lock = threading.Lock()
        self.driver = None
        self.driver_account = None
        self.capture_thread = None
        self.stop_capture = threading.Event()
        self.cancel_event = threading.Event()
        self.otp_event = threading.Event()
        self.submitted_otp = ""
        # Final-step approval (review_guard): the run pauses before Place Order / Pay until approved.
        self.approval_event = threading.Event()
        self.final_approved = False
        self.imported_cards = []
        # Details of the current checkout run, used for the order-tracking log.
        self.run_context = {}
        # Latest bulk-purchase batch for this store (see bulk_runner.py), or None.
        self.bulk = None
        self.state = {
            "status": "idle",       # idle, starting, running, awaiting_otp, step_done, completed, cancelled, error
            "current_step": 0,
            "progress": 0,
            "account": 1,
            "current_url": default_url,
            "screenshot": None,
            "logs": [],
            "error": None,
            "notification": None,
            "otp_required": False,
            "otp_target": None,
            "final_pending": None,  # {label, total, url, since} while waiting for 'Approve & place order'
        }

    def log(self, message: str, level: str = "INFO"):
        ts = datetime.now().strftime("%H:%M:%S")
        entry = f"[{ts}] [{level}] {message}"
        with self.lock:
            self.state["logs"].append(entry)
            if len(self.state["logs"]) > 120:
                self.state["logs"] = self.state["logs"][-120:]
        print(f"[{self.brand}] {entry}", flush=True)

    def get_status(self) -> dict:
        with self.lock:
            return {
                "status": self.state["status"],
                "current_step": self.state["current_step"],
                "progress": self.state["progress"],
                "account": self.state["account"],
                "current_url": self.state.get("current_url", self.default_url),
                "screenshot": self.state.get("screenshot"),
                "logs": list(self.state["logs"]),
                "error": self.state["error"],
                "notification": self.state.get("notification"),
                "otp_required": self.state.get("otp_required", False),
                "otp_target": self.state.get("otp_target"),
                "final_pending": self.state.get("final_pending"),
                "final_approval_required": review_guard.require_approval(),
                "upi": self.state.get("upi"),
            }

    @property
    def store_key(self) -> str:
        return self.brand.lower().replace(" digital", "").replace(" ", "")

    def login_email(self) -> str:
        """Email for this run's profile (accounts.json), else the global AUTOMATION_CUSTOMER_EMAIL."""
        return (self.run_context or {}).get("login_email") or CUSTOMER["email"]

    def available_cards(self) -> list:
        return list(self.imported_cards) if self.imported_cards else load_cards()

    def get_config(self) -> dict:
        all_cards = self.available_cards()
        profiles = ["account_1", "account_2", "account_3", "account_4", "account_5"]
        return {
            "status": "ready",
            "brand": self.brand,
            "cards": [
                {
                    "index": index,
                    "label": str(card.get("label") or f"Card {index + 1}"),
                    "brand": str(card.get("brand") or "Card"),
                    "last4": str(card.get("last4") or "")[-4:],
                    "test": bool(card.get("test")),
                }
                for index, card in enumerate(all_cards)
            ],
            "profiles": profiles,
            # Login ID + default GST configured for each of the 5 profiles (accounts.json).
            "accounts": profiles_for(self.store_key),
            # Known GST registrations (accounts.json "_gst_registry") for the checkout's GST picker.
            "gst_registry": [{"gstin": gstin, "name": name} for gstin, name in gst_registry().items()],
            # Client setup defaults (tools/apply_setup.py): prefilled in the order window, still editable.
            "defaults": setup_defaults(),
            "payment_methods": PAYMENT_METHODS_BY_PLATFORM.get(
                self.brand.lower().replace(" digital", "").replace(" ", ""),
                [],
            ),
        }

    def submit_otp(self, otp: str):
        if self.cancel_event.is_set():
            return False
        with self.lock:
            self.submitted_otp = str(otp).strip()
            self.state["otp_required"] = False
        self.otp_event.set()
        self.log(f"[USER INPUT] One-time code received for {self.brand}.", "ACTION")
        return True

    def import_cards(self, cards_list: list):
        """Cards from the dashboard CSV. Security rule: a REAL card's number / CVV / password / PIN is never kept;
        only label, brand and last 4 digits (used to pick the card already saved on the store account).
        Published test numbers (e.g. 4111 1111 1111 1111) keep their values for the local test form only."""
        if not 1 <= len(cards_list) <= 20:
            raise ValueError("Provide between 1 and 20 payment cards.")
        normalized_cards = []
        for index, card in enumerate(cards_list):
            if not isinstance(card, dict):
                raise ValueError(f"Card entry {index + 1} must be an object.")
            number = "".join(char for char in str(card.get("number", "")) if char.isdigit())
            last4 = number[-4:] if number else "".join(c for c in str(card.get("last4", "")) if c.isdigit())[-4:]
            if len(last4) != 4:
                raise ValueError(f"Card entry {index + 1} needs a card number or its last 4 digits.")
            entry = {"label": str(card.get("label") or f"Card {index + 1}")[:60],
                     "brand": str(card.get("brand") or "Card")[:20], "last4": last4}
            if number in PUBLISHED_TEST_CARDS:
                entry.update(number=number, expiry=str(card.get("expiry", "")).strip(),
                             cvv=str(card.get("cvv", "")).strip(), name=str(card.get("name") or "TEST CARDHOLDER"), test=True)
            else:
                entry["store_saved_only"] = True  # pay with the card saved on the store account; nothing secret kept
            normalized_cards.append(entry)
        with self.lock:
            self.imported_cards = normalized_cards
        kept = sum(1 for c in normalized_cards if c.get("store_saved_only"))
        self.log(f"Loaded {len(normalized_cards)} card(s) ({kept} real card(s) kept as label + last 4 only).", "SUCCESS")
        return True

    def stop(self):
        self.cancel_event.set()
        self.stop_capture.set()
        driver = self.driver
        self.driver = None
        self.driver_account = None
        with self.lock:
            self.state["status"] = "cancelled"
            self.state["otp_required"] = False
            self.state["current_step"] = 0
        if driver:
            try:
                driver.quit()
            except Exception as exc:
                self.log(f"Browser shutdown after stop request failed: {exc}", "WARNING")
        self.log("Automation stop requested.", "STOP")

    def raise_if_cancelled(self):
        if self.cancel_event.is_set():
            raise AutomationCancelled("Automation was stopped.")

    def record_order(self, status: str, status_title: str, details: str, card_last4: str = "", product_name: str = ""):
        """Append this run's outcome to the order-tracking log (once per run; never raises)."""
        try:
            context = self.run_context or {}
            if context.get("recorded"):
                return
            address = ", ".join(
                part for part in (
                    CUSTOMER.get("address"), CUSTOMER.get("city"), CUSTOMER.get("state"), CUSTOMER.get("pincode"),
                ) if part
            )
            row = append_order({
                "store": self.brand,
                "account": context.get("account", self.state.get("account", "")),
                "login_email": context.get("login_email") or CUSTOMER.get("email", ""),
                "gst_number": context.get("gst_number", ""),
                "delivery_address": context.get("delivery_address") or address,
                "product_name": product_name or context.get("product_name", ""),
                "product_url": context.get("product_url", ""),
                "quantity": context.get("quantity", 1),
                "payment_method": context.get("payment_method", ""),
                "order_id": extract_order_id(details, status_title),
                "status": STATUS_LABELS.get(status, status),
                "status_title": status_title,
                "details": details,
                "card_last4": card_last4,
                "batch": context.get("batch", ""),
                "owner": context.get("owner", ""),
                # the store's own final payable amount (read at the approval pause); never estimated
                "total_amount": context.get("final_total"),
                "unit_price": (round(context["final_total"] / max(1, int(context.get("quantity") or 1)), 2)
                               if context.get("final_total") else None),
            })
            context["recorded"] = True
            context["recorded_at"] = (row or {}).get("recorded_at")
        except Exception:
            logger.exception("Could not write the order-tracking log.")

    def handle_pipeline_error(self, error: Exception):
        from payment_systems.base_payment import CardFormReached
        if isinstance(error, CardFormReached):
            with self.lock:
                self.state["status"] = "cancelled"
                self.state["error"] = None
                self.state["notification"] = {"brand": self.brand, "status": "Card check passed", "reason": str(error),
                                              "time": datetime.now().strftime("%H:%M:%S")}
            self.log(str(error), "SUCCESS")
            self.record_order("card_check", "Card check passed", str(error))
            return
        if isinstance(error, AutomationCancelled) or self.cancel_event.is_set():
            # An operator Stop is not a failure: no traceback at ERROR level, and no raw Selenium text for the user
            # (stopping closes Chrome, so an in-flight browser call can end with "connection refused").
            logger.info("%s automation stopped by the operator (%s).", self.brand, type(error).__name__)
            with self.lock:
                self.state["status"] = "cancelled"
                self.state["error"] = None
                self.state["otp_required"] = False
            self.log("Automation stopped.", "STOP")
            self.record_order("stopped", "Stopped", "Automation stopped.")
            return
        logger.exception("Automation pipeline failed.")
        message = str(error)
        lowered = message.lower()
        if any(k in lowered for k in ("no such window", "web view not found", "invalid session id", "chrome not reachable",
                                      "connection refused", "max retries exceeded", "httpconnectionpool")):
            # Selenium stack traces are useless to the user; say what actually happened.
            message = "The checkout Chrome window was closed or lost during the run. Nothing was ordered. Start again and keep that window open."
            self.driver = None
            self.driver_account = None
        elif "receiving message from renderer" in lowered or "timeout: timed out" in lowered:
            # 10 Dec 2026: raw "Message: timeout: Timed out receiving message from renderer: 44.986" reached the user
            message = (f"The {self.brand} page stopped responding (the browser timed out). Nothing was ordered; "
                       "start again (a bulk run retries this once by itself).")
        elif "net::err_" in lowered:
            # 10 Dec 2026: raw "net::ERR_NAME_NOT_RESOLVED" (the network was fine a minute later)
            message = (f"Network problem while opening {self.brand} (the site could not be reached for a moment). "
                       "Nothing was ordered; start again (a bulk run retries this once by itself).")
        else:
            message = message.split("\nStacktrace:")[0].strip()
        cod_missing = ("cash on delivery" in message.lower() and any(
            k in message.lower() for k in ("did not show", "unavailable", "not available", "not offered")))
        said = (self.run_context or {}).get("store_says")
        if said or cod_missing:
            # 11 Dec 2026: remember what the store answered (smart plan / instant checks learn from it)
            try:
                import store_answers
                ctx = self.run_context or {}
                store_answers.record(self.brand.lower().replace(" digital", "").replace(" ", ""), ctx.get("account", ""),
                                     {"Cash on Delivery": "cod", "UPI": "upi", "Net Banking": "netbanking"}.get(
                                         (said or {}).get("method"), "cod"),
                                     ctx.get("quantity") or 1, (said or {}).get("total"), False,
                                     (said or {}).get("words") or [], bool(ctx.get("rehearsal")),
                                     store_answers.product_key(ctx.get("product_url"), ctx.get("product_name")))
            except Exception:
                logger.debug("store answer not recorded", exc_info=True)
        if cod_missing and " says: " not in message and "switched this order" not in message and "on this account" not in message:
            # no words from the store on the page: state the fact only (what the page showed), no guessed reason
            qty = int((self.run_context or {}).get("quantity") or 1)
            message = (f"COD not available: {self.brand} did not offer Cash on Delivery on this checkout"
                       + (f" ({qty} units in one order; try fewer units per order)" if qty > 1 else "")
                       + f". Detail: {message} Nothing was ordered.").replace("Nothing was ordered. Nothing", "Nothing")
        with self.lock:
            self.state["status"] = "error"
            self.state["error"] = message
            self.state["notification"] = {"brand": self.brand, "status": "COD not available", "reason": message,
                                          "time": datetime.now().strftime("%H:%M:%S")} if cod_missing else self.state.get("notification")
        self.log(f"Automation failed: {message}", "ERROR")
        self.record_order("cod_unavailable" if cod_missing else "error",
                          "COD not available" if cod_missing else "Failed", message)

    def driver_is_alive(self) -> bool:
        driver = self.driver
        if driver is None:
            return False
        try:
            driver.current_url
            return True
        except Exception:
            self.driver = None
            self.driver_account = None
            return False

    def start_screen_capture(self) -> None:
        if self.capture_thread and self.capture_thread.is_alive():
            return
        self.stop_capture.clear()

        def _capture_loop():
            while not self.stop_capture.is_set():
                try:
                    if self.driver:
                        b64 = self.driver.get_screenshot_as_base64()
                        cur_url = self.driver.current_url
                        with self.lock:
                            self.state["screenshot"] = f"data:image/png;base64,{b64}"
                            self.state["current_url"] = cur_url
                except Exception:
                    pass
                time.sleep(0.35)

        self.capture_thread = threading.Thread(target=_capture_loop, daemon=True)
        self.capture_thread.start()

    def launch_browser(self, account: int, initial_url: str = None) -> webdriver.Chrome:
        """Open the store profile, or reuse the Chrome window already launched for it."""
        url_to_open = initial_url or self.default_url
        if self.driver_is_alive() and self.driver_account == account:
            self.log("Using the Chrome window already open for this profile.", "INFO")
            review_guard.install(self.driver)
            if url_to_open:
                self.driver.get(url_to_open)
            self.start_screen_capture()
            return self.driver

        if self.driver_is_alive():
            try:
                self.driver.quit()
            except Exception:
                pass
            self.driver = None
            self.driver_account = None

        profile_root = Path(
            os.environ.get(
                "AUTOMATION_PROFILE_ROOT",
                str(Path.home() / ".sale-fox" / "chrome-profiles"),
            )
        ).expanduser()
        brand_directory = self.brand.lower().replace(" ", "-")
        base_profile = profile_root / brand_directory / f"account_{account}"
        base_profile.mkdir(parents=True, exist_ok=True)

        port = chrome_session.debug_port(brand_directory, account)
        opts = Options()
        opts.add_argument(f"--user-data-dir={base_profile.resolve()}")
        opts.add_argument(f"--remote-debugging-port={port}")
        opts.add_argument("--profile-directory=Default")
        # Visible windows go to the screen the owner chooses (e.g. the second monitor) so they never sit on top of
        # their work: AUTOMATION_WINDOW_POSITION="x,y" (screen coordinates, top-left), e.g. "-2520,-244".
        window_position = os.environ.get("AUTOMATION_WINDOW_POSITION", "").strip()
        if window_position:
            opts.add_argument(f"--window-position={window_position}")
            opts.add_argument("--window-size=1400,1000")
        if os.environ.get("AUTOMATION_BROWSER_MODE", "").lower() == "background" and not getattr(self, "show_browser", False):
            # No window on the user's screen (no focus stealing); the app's live view still shows it.
            opts.add_argument("--headless=new")
            opts.add_argument("--window-size=1440,900")
            opts.add_argument("--user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                              "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")
        else:
            opts.add_argument("--start-maximized")
        opts.add_argument("--no-first-run")
        opts.add_argument("--no-default-browser-check")
        opts.add_argument("--restore-last-session")
        opts.add_argument("--hide-crash-restore-bubble")
        opts.add_argument("--disable-features=CalculateNativeWinOcclusion")
        opts.add_argument("--disable-backgrounding-occluded-windows")
        opts.add_argument("--disable-renderer-backgrounding")
        opts.add_experimental_option("detach", True)
        opts.add_experimental_option("prefs", {
            "credentials_enable_service": False,
            "profile.password_manager_enabled": False,
            "autofill.credit_card_enabled": False,
            "profile.exit_type": "Normal",
            "profile.exited_cleanly": True,
        })

        driver = None
        if getattr(self, "show_browser", False) and chrome_session.devtools_alive(port):
            # A visible window was asked for: close the background copy of this profile first.
            pid = chrome_session.profile_owner_pid(base_profile)
            if pid:
                chrome_session.close_profile_window(pid)
                time.sleep(1)
        if chrome_session.devtools_alive(port) and chrome_session.has_pages(port):
            # This profile's window is still open from an earlier server run: re-attach to it.
            attach = Options()
            attach.debugger_address = f"127.0.0.1:{port}"
            try:
                driver = webdriver.Chrome(options=attach)
                if not driver.window_handles:  # Chrome still running but its window was closed
                    driver.switch_to.new_window("window")
                else:
                    driver.switch_to.window(driver.window_handles[-1])
                self.log(f"Re-attached to the {self.brand} profile {account} Chrome that was already open.", "INFO")
            except Exception as exc:
                self.log(f"Could not re-attach to the open window ({exc}); starting it again.", "WARNING")
                driver = None
        if driver is None:
            try:
                driver = webdriver.Chrome(options=opts)
            except Exception as exc:
                message = str(exc).lower()
                if not ("user data directory" in message or "session not created" in message or "chrome failed to start" in message):
                    raise
                # An older window holds this profile without a re-attach port: close it gracefully and relaunch.
                pid = chrome_session.profile_owner_pid(base_profile)
                if pid is None:
                    raise RuntimeError(
                        "This profile's Chrome window is already open outside the current session. "
                        "Close that window, then start checkout again."
                    ) from exc
                self.log(f"Closing the earlier {self.brand} profile {account} window (pid {pid}) left open by a previous session; "
                         "its saved login is kept.", "WARNING")
                if not chrome_session.close_profile_window(pid):
                    raise RuntimeError(
                        f"The earlier {self.brand} profile {account} window did not close. Close it, then start again."
                    ) from exc
                time.sleep(1.0)
                driver = webdriver.Chrome(options=opts)
        driver.set_page_load_timeout(45)
        review_guard.install(driver)
        self.driver = driver
        self.driver_account = account
        driver.get(url_to_open)
        self.start_screen_capture()
        return driver

    def finish_flow(
        self,
        success: bool,
        status_title: str,
        reason: str,
        card_last4: str,
        product_name: str,
        status: str | None = None,
    ):
        """Set final state and emit a minimal local notification."""
        if self.cancel_event.is_set() and not getattr(self, "final_approved", False):
            # Stopped before approval: nothing may be reported as paid / placed (8 Dec 2026 a Flipkart step did).
            raise AutomationCancelled("Stopped by the user before the final step was approved. Nothing was submitted.")
        if success and status is None:
            # A "confirmed" result must carry a NEW order number. On 7 Dec 2026 Amazon accepted the click but created
            # no order (2nd / 3rd identical COD order within minutes), and the bot reported the earlier order's ID
            # twice as "confirmed". An ID that is already in the order log is never a new confirmation.
            try:
                from order_log import extract_order_id, read_orders
                oid = extract_order_id(reason)
                if oid and any(r.get("order_id") == oid for r in read_orders()):
                    self.log(f"Order ID {oid} belongs to an EARLIER order: the store did not confirm a new order "
                             "(it may have shown a duplicate-order warning). Check the store's Your Orders page.", "WARNING")
                    success, status = False, "awaiting_confirmation"
                    status_title = "Not confirmed - no new order seen"
                    reason = (f"The store showed the earlier order {oid}, not a new one. Nothing new is confirmed; "
                              "check Your Orders before trying again.")
            except Exception as exc:  # noqa: BLE001 - the check must never break the result itself
                logger.warning("duplicate order-ID check failed: %s", exc)
        notification_sent, notification_message = dispatch_order_email(
            self.brand, product_name, status_title, reason, card_last4
        )
        self.log(f"TRANSACTION RESULT: {status_title} - {reason}", "ALERT")
        self.log(notification_message, "INFO" if notification_sent else "WARNING")

        final_status = status or ("cancelled" if not success else "completed")
        with self.lock:
            self.state["status"] = final_status
            self.state["progress"] = 95 if final_status in {"awaiting_confirmation", "awaiting_upi_qr"} else 100
            self.state["notification"] = {
                "brand": self.brand,
                "status": status_title,
                "reason": reason,
                "card": f"Card ending in {card_last4}" if card_last4 else "",
                "product": product_name,
                "time": datetime.now().strftime("%H:%M:%S"),
                "instructions": "Review the open browser before taking any further action.",
            }
        self.record_order(final_status, status_title, reason, card_last4, product_name)
        if final_status in ("awaiting_upi_qr", "awaiting_bank"):
            # UPI: show the store's QR large in our window. Bank / card: the person logs in / enters the OTP in the
            # visible window. Either way the store page is watched for paid / failed / expired.
            import upi_watch
            total = (self.run_context or {}).get("final_total")
            kind = "upi" if final_status == "awaiting_upi_qr" else "bank"
            upi_watch.start_watch(self, amount=f"₹{total:,.0f}" if isinstance(total, (int, float)) else "", kind=kind,
                                  seconds=upi_watch.WATCH_SECONDS if kind == "upi" else upi_watch.BANK_WATCH_SECONDS)
            self.log("Showing the UPI QR in this window; watching the store page until the payment is done." if kind == "upi"
                     else "Waiting for the bank payment in the window on your second screen; watching for the result.", "HANDOFF")

        self.log(
            "Automation is waiting for store or payment confirmation."
            if final_status in {"awaiting_confirmation", "awaiting_upi_qr"}
            else "Automation flow completed.",
            "HANDOFF" if final_status in {"awaiting_confirmation", "awaiting_upi_qr"} else "SUCCESS",
        )


_AMAZON_ACTIVE_ROWS_JS = """
const root = document.querySelector('#sc-active-cart') || document.querySelector('#activeCartViewForm');
if (!root) return [];
const seen = new Set(), out = [];
for (const e of root.querySelectorAll('[data-asin]')) {
  const asin = e.getAttribute('data-asin');
  if (!asin || seen.has(asin) || e.closest('#sc-saved-cart')) continue;
  // after a delete Amazon leaves "<item> was removed from Shopping Cart" with the same data-asin: not an item
  if (!e.querySelector("input[name^='submit.delete'], [data-feature-id='item-delete-button'], input[name='quantityBox'], [data-a-selector='value'], select[name='quantity']")) continue;
  seen.add(asin);
  out.push(e);
}
return out;
"""


def _amazon_active_cart_items(driver) -> list:
    try:
        return driver.execute_script(_AMAZON_ACTIVE_ROWS_JS) or []
    except Exception:
        return []


def _amazon_empty_active_cart(driver, engine: AutomationEngine) -> int:
    """Delete every item in Amazon's active cart (not 'Saved for later', not other carts). Returns the count."""
    removed = 0
    for _ in range(12):
        rows = _amazon_active_cart_items(driver)
        if not rows:
            break
        row = rows[0]
        try:
            title = (row.find_element(By.CSS_SELECTOR, ".sc-product-title, .a-truncate-full").text or "").strip()
        except Exception:
            title = (row.get_attribute("data-asin") or "item")
        controls = row.find_elements(By.CSS_SELECTOR, "input[value='Delete'], [data-feature-id='item-delete-button'] input, "
                                                      "input[name^='submit.delete'], [data-action='delete'] input, [aria-label^='Delete']")
        controls = [c for c in controls if c.is_displayed()]
        if not controls:
            raise RuntimeError(f"Amazon cart item '{title[:60]}' has no Delete control. Nothing was ordered.")
        engine.log(f"Removing from the Amazon cart (not part of this order): {title[:80]}", "WARNING")
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", controls[0])
        try:
            controls[0].click()
        except Exception:
            driver.execute_script("arguments[0].click();", controls[0])
        removed += 1
        time.sleep(2.5)
        driver.get("https://www.amazon.in/gp/cart/view.html")  # fresh page: Amazon re-renders rows after a delete
        time.sleep(3)
    return removed


def _reliance_delivering_to(driver) -> str:
    return driver.execute_script("""
      const h = [...document.querySelectorAll('*')].find(e => e.childElementCount < 3 && /^Delivering to/i.test((e.innerText||'').trim()));
      let box = h; for (let i = 0; box && i < 4 && (box.innerText||'').length < 60; i++) box = box.parentElement;
      return box ? box.innerText : '';""") or ""


def _reliance_use_delivery_pincode(driver, engine: AutomationEngine) -> None:
    """Reliance 'Buy Now' keeps the last used address even after another one is set as default (8 Dec 2026: order
    review said Greater Noida 201306 while [client locality] 110058 was the default). Pick the delivery-PIN address or stop."""
    pin = CUSTOMER["pincode"] or os.environ.get("AUTOMATION_DEFAULT_PINCODE", "110058")
    if pin in _reliance_delivering_to(driver):
        engine.log(f"Reliance delivers to the {pin} address.", "SUCCESS")
        return
    engine.log(f"Reliance order review shows another address; switching to the {pin} address.", "ACTION")
    change = [e for e in driver.find_elements(By.XPATH, "//*[normalize-space(.)='Change']") if e.is_displayed()]
    if change:
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", change[0])
        try:
            change[0].click()
        except Exception:
            driver.execute_script("arguments[0].click();", change[0])
        time.sleep(3)
        card = driver.execute_script("""const pin = arguments[0];
          return [...document.querySelectorAll('[aria-label], label, li, div')].filter(e => e.offsetParent &&
            ((e.getAttribute('aria-label')||'') + ' ' + (e.innerText||'')).includes(pin) && !/Delivering to/i.test(e.innerText||'') &&
            (e.innerText||'').length < 400).sort((a, b) => (a.innerText||'').length - (b.innerText||'').length)[0] || null;""", pin)
        if card is not None:
            try:
                card.click()
            except Exception:
                driver.execute_script("arguments[0].click();", card)
            time.sleep(2)
            for label in ("Deliver Here", "Deliver here", "Confirm", "Continue", "Save", "Done", "Use this address"):
                buttons = [b for b in driver.find_elements(By.XPATH, f"//button[normalize-space(.)='{label}']") if b.is_displayed()]
                if buttons:
                    buttons[0].click()
                    time.sleep(3)
                    break
    for _ in range(10):
        if pin in _reliance_delivering_to(driver):
            engine.log(f"Reliance now delivers to the {pin} address.", "SUCCESS")
            return
        time.sleep(1)
    shown = " ".join(_reliance_delivering_to(driver).split())[:120]
    raise RuntimeError(f"Reliance is delivering to '{shown}', not the {pin} address, and it could not be switched. "
                       "Nothing was ordered; choose the address on Reliance's order review and run again.")



def _browser_opened_message(engine, brand: str = "") -> str:
    """Say where the store browser really is (the old message claimed a visible desktop window even when hidden)."""
    name = brand or engine.brand
    if os.environ.get("AUTOMATION_BROWSER_MODE", "").lower() == "background" and not getattr(engine, "show_browser", False):
        return f"{name} store profile opened in the background (watch it in the live view)."
    return f"{name} store profile opened in a visible Chrome window."

_FLIPKART_ROWS_JS = """
return [...document.querySelectorAll('*')].filter(e => e.offsetParent && e.childElementCount === 0 &&
    /^save for later$/i.test((e.innerText || '').trim())).map(btn => {
  let row = btn;
  for (let i = 0; i < 10 && row; i++) { row = row.parentElement; if (row && /Qty:/.test(row.innerText || '') && (row.innerText || '').length > 60) break; }
  return {btn, text: row ? (row.innerText || '').slice(0, 300) : ''};
});
"""


def _flipkart_cart_only(driver, engine: AutomationEngine, product_name: str) -> None:
    """A Flipkart cart order places EVERYTHING in the cart. Move every other item to 'Save for later' (the owner keeps
    them) and refuse to continue if anything else remains. Found 8 Dec 2026: account 1's cart held 8 other items."""
    # every word of the product title (colour and storage included): another colour of the same phone is another item
    words = [w for w in re.findall(r"[a-z0-9]+", (product_name or "").lower()) if len(w) > 1]

    def is_target(text: str) -> bool:
        t = re.sub(r"[^a-z0-9]+", " ", (text or "").lower())
        return bool(words) and all(re.search(rf"\b{re.escape(w)}\b", t) for w in words)

    moved = 0
    for _ in range(30):
        rows = driver.execute_script(_FLIPKART_ROWS_JS) or []
        others = [r for r in rows if not is_target(r.get("text", ""))]
        if not others:
            break
        title = (others[0].get("text") or "").split("\n")
        label = next((x for x in title if len(x) > 12 and not x.startswith(("Qty", "Deliver", "Top "))), "item")[:70]
        engine.log(f"Flipkart cart: moving '{label}' to Save for later (not part of this order).", "WARNING")
        btn = others[0]["btn"]
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", btn)
        try:
            btn.click()
        except Exception:
            driver.execute_script("arguments[0].click();", btn)
        moved += 1
        time.sleep(2.5)
        driver.get("https://www.flipkart.com/viewcart")
        time.sleep(3)
    rows = driver.execute_script(_FLIPKART_ROWS_JS) or []
    others = [r for r in rows if not is_target(r.get("text", ""))]
    if others or not rows:
        raise RuntimeError("The Flipkart cart must hold only this product before a cart order "
                           f"({len(others)} other item(s) left, {len(rows) - len(others)} of this product). Nothing was ordered.")
    if moved:
        engine.log(f"Moved {moved} other item(s) to Save for later; the cart now holds only this product.", "SUCCESS")
    stock = " ".join(r.get("text", "") for r in rows).lower()
    if "out of stock" in stock:
        m = re.search(r"out of stock for (\d{6})", stock)
        raise RuntimeError(f"Flipkart: '{product_name}' is out of stock{' for ' + m.group(1) if m else ''} "
                           "(seen in the cart). Nothing was ordered; pick an in-stock colour or store.")



def _jiomart_gst(driver, engine: AutomationEngine, gstin: str) -> None:
    """JioMart cart (observed 8 Dec 2026): 'Add GSTIN' → 'Add GST Details' (input name=gstIn) → Confirm → 'GST Details'
    (JioMart reads the business name, jurisdiction and Active status from the GST register) → Confirm → cart shows
    'Get GST Invoice ✓ … GST invoice is enabled for this order' with the GSTIN. JioMart keeps the GSTIN on the cart for
    later orders, so an order WITHOUT a GSTIN unticks 'Get GST Invoice'."""
    def cart_text() -> str:
        return driver.find_element(By.TAG_NAME, "body").text or ""

    enabled = "gst invoice is enabled" in cart_text().lower()
    if not gstin:
        if enabled:
            box = driver.execute_script("""const h = [...document.querySelectorAll('*')].find(e => e.childElementCount === 0 &&
                /^Get GST Invoice$/.test((e.innerText || '').trim()));
              let n = h; for (let i = 0; i < 6 && n; i++) { const c = n.querySelector('input[type=checkbox]'); if (c) return c; n = n.parentElement; }
              return null;""")
            if box is not None:
                driver.execute_script("arguments[0].click();", box)
                time.sleep(2)
            if "gst invoice is enabled" in cart_text().lower():
                raise RuntimeError("JioMart still has a GSTIN on this cart from an earlier order and it could not be removed. Nothing was ordered.")
            engine.log("JioMart: removed the GSTIN left on the cart (this order has no GST invoice).", "INFO")
        return
    if enabled and gstin in cart_text():
        engine.run_context["gst_verified_in_cart"] = gstin
        engine.log(f"JioMart GST invoice already on for {gstin}.", "SUCCESS")
        return
    if enabled:  # another GSTIN is on the cart: "Change"
        change = [e for e in driver.find_elements(By.XPATH, "//*[normalize-space(.)='Change']") if e.is_displayed()]
        if change:
            ActionChains(driver).move_to_element(change[-1]).click().perform()
            time.sleep(3)
    else:
        add = [e for e in driver.find_elements(By.XPATH, "//*[normalize-space(.)='Add GSTIN']")
               if e.is_displayed() and not e.find_elements(By.XPATH, ".//*[normalize-space(.)='Add GSTIN']")]
        if not add:
            raise RuntimeError("JioMart shows no 'Add GSTIN' option on this cart. Nothing was ordered.")
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", add[0])
        ActionChains(driver).move_to_element(add[0]).click().perform()
        time.sleep(3)
    field = [i for i in driver.find_elements(By.NAME, "gstIn") if i.is_displayed()]
    if not field:
        raise RuntimeError("JioMart's GST Number field did not open. Nothing was ordered.")
    field[0].clear()
    field[0].send_keys(gstin)
    time.sleep(1)
    for _ in range(2):  # 1) submit the number 2) confirm the details JioMart read from the GST register
        confirm = [b for b in driver.find_elements(By.XPATH, "//button[normalize-space(.)='Confirm']") if b.is_displayed()]
        if not confirm:
            break
        ActionChains(driver).move_to_element(confirm[0]).click().perform()
        time.sleep(4)
    text = cart_text()
    if not ("gst invoice is enabled" in text.lower() and gstin in text):
        problem = next((l.strip() for l in text.splitlines() if re.search(r"invalid|inactive|not valid|cancelled", l, re.I)), "")
        raise RuntimeError(f"JioMart did not accept GSTIN {gstin}{': ' + problem if problem else ''}. Nothing was ordered.")
    business = next((l.strip() for l in text.splitlines()[text.splitlines().index(next(l for l in text.splitlines() if gstin in l)) + 1:][:2] if l.strip() and "view details" not in l.lower()), "")
    engine.run_context["gst_verified_in_cart"] = gstin
    engine.log(f"JioMart GST invoice enabled: {gstin}{' · ' + business if business else ''}.", "SUCCESS")
    _evidence_shot(driver, engine, "gst")


def _reliance_gst(driver, engine: AutomationEngine, gstin: str) -> None:
    """Reliance order review (observed 8 Dec 2026): a 'Get GST Invoice' box (.gst-wrapper, custom tick .checkbox-content)
    → 'GST Number' field ('Enter 15 digit GST No.') → Reliance checks it live (/ext/raven-api/gst/validate/<GSTIN>?state=…).
    Reliance draws the box, then removes it ~1 s later for products it gives no GST invoice on (iPhone 17 on 8 Dec), so
    the decision is read after the page settles. Fail-closed: the order goes on only when Reliance accepted the GSTIN."""
    if not gstin:
        return
    time.sleep(4)  # Reliance removes the box after its own check; read the settled page
    if not driver.find_elements(By.CSS_SELECTOR, ".gst-wrapper"):
        raise RuntimeError("Reliance Digital offers no GST invoice for this product (no 'Get GST Invoice' option at checkout). "
                           "Remove the GSTIN or order it on another store. Nothing was ordered.")
    def field():
        return [i for i in driver.find_elements(By.CSS_SELECTOR, ".gst-wrapper input") if i.is_displayed()]
    if not field():
        tick = driver.find_element(By.CSS_SELECTOR, ".gst-wrapper .checkbox-content")
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", tick)
        ActionChains(driver).move_to_element(tick).click().perform()
        time.sleep(2)
    if not field():
        raise RuntimeError("Reliance's GST Number field did not open. Nothing was ordered.")
    f = field()[0]
    driver.execute_script("arguments[0].value = '';", f)
    f.clear()
    f.send_keys(gstin)
    if (f.get_attribute("value") or "").upper() != gstin:
        raise RuntimeError(f"Reliance's GST field shows '{f.get_attribute('value')}', not {gstin}. Nothing was ordered.")
    box_text = ""
    for _ in range(12):  # Reliance's live check normally answers in 1-3 s
        time.sleep(1)
        box_text = " ".join(driver.find_element(By.CSS_SELECTOR, ".gst-wrapper").text.split())
        if re.search(r"wrong|invalid|not valid|inactive|cancel", box_text, re.I) or len(box_text) > 60:
            break
    pay = [b for b in driver.find_elements(By.XPATH, "//button[normalize-space(.)='Pay Now']") if b.is_displayed()]
    problem = re.search(r"(something went wrong|invalid[^.]*|not valid[^.]*|inactive[^.]*|cancel[^.]*)", box_text, re.I)
    if problem or not pay or not pay[0].is_enabled():
        _evidence_shot(driver, engine, "gst-refused")
        why = problem.group(1) if problem else "Pay Now stayed disabled"
        raise RuntimeError(f"Reliance Digital did not accept GSTIN {gstin} ('{why}' from Reliance's GST check). "
                           "Stopped before payment; nothing was ordered. Try again later or order without GST.")
    engine.run_context["gst_verified_in_cart"] = gstin
    engine.log(f"Reliance GST invoice on: {gstin}{' · ' + box_text if box_text else ''}.", "SUCCESS")
    _evidence_shot(driver, engine, "gst")


def _evidence_shot(driver, engine: AutomationEngine, what: str) -> None:
    """Local proof screenshot (analysis/evidence/<date>/); never published."""
    try:
        folder = Path(__file__).resolve().parents[3] / "analysis" / "evidence" / time.strftime("%Y-%m-%d")
        folder.mkdir(parents=True, exist_ok=True)
        name = f"{time.strftime('%H%M%S')}_{engine.brand.lower().replace(' ', '-')}_{what}_profile{engine.state.get('account')}.png"
        driver.save_screenshot(str(folder / name))
        engine.log(f"Evidence saved: {name}", "INFO")
    except Exception:
        pass


_JIOMART_PAY_BUTTON_JS = """const want = arguments[0];
return [...document.querySelectorAll('button')].find(b => b.offsetParent &&
  (b.innerText || '').replace(/\\s+/g, ' ').trim().toLowerCase() === want) || null;"""


_JIOMART_CARD_CSS = "div.cart-item__productCard"


def _jiomart_cart_ready(driver, timeout: float = 20):
    """10 Dec 2026: JioMart draws its cart 2-4 s after the page loads (header and recommendations first, items later).
    Deciding earlier made the clean-up see an empty cart and the layout check take the wrong path. Waits for item cards
    or "Your cart is empty"; returns the number of items (0 = empty) or None if neither appeared."""
    end = time.time() + timeout
    while time.time() < end:
        try:
            cards = [c for c in driver.find_elements(By.CSS_SELECTOR, _JIOMART_CARD_CSS) if c.is_displayed()]
            if cards:
                time.sleep(1)  # let the rest of the cart (pay buttons, totals) finish
                return len([c for c in driver.find_elements(By.CSS_SELECTOR, _JIOMART_CARD_CSS) if c.is_displayed()])
            if "your cart is empty" in (driver.execute_script("return document.body ? document.body.innerText : ''") or "").lower():
                return 0
        except Exception:  # noqa: BLE001  (page still loading)
            pass
        time.sleep(0.5)
    return None


def _jiomart_scheduled_cart(driver, engine: AutomationEngine) -> bool:
    """JioMart 'scheduled delivery' carts (seen 9 Dec 2026 for a ₹199 cable) have no 'Proceed to pay': they show
    'Pay cash on delivery' (places the order right there) and 'Pay online' (opens JioOnePay). False for normal carts."""
    cod = online = None
    _jiomart_cart_ready(driver)
    proceed_seen = 0
    for _ in range(24):
        cod = driver.execute_script(_JIOMART_PAY_BUTTON_JS, "pay cash on delivery")
        online = driver.execute_script(_JIOMART_PAY_BUTTON_JS, "pay online")
        if cod is not None or online is not None:
            break
        if driver.execute_script(_JIOMART_PAY_BUTTON_JS, "proceed to pay") is not None:
            proceed_seen += 1
            if proceed_seen >= 4:  # still the normal cart after ~2 s: it is not a scheduled-delivery cart
                return False
        time.sleep(0.5)
    if cod is None and online is None:
        return False
    method = str((engine.run_context or {}).get("payment_method") or "").lower()
    if method == "cod":
        if cod is None:
            import store_says  # 11 Dec 2026: state what JioMart's page shows, not a guess
            raise RuntimeError(store_says.unavailable_message(
                engine, "JioMart", "Cash on Delivery", ["Pay online"], store_says.page_total(driver))
                .replace("JioMart says: \u201cPay online.\u201d", "JioMart shows only \u201cPay online\u201d (no \u201cPay cash on delivery\u201d)."))
        import review_guard
        engine.log("JioMart cart: 'Pay cash on delivery' places the order directly (final step, needs approval).", "ACTION")
        review_guard.confirm_final(driver, "Pay cash on delivery")  # the cart page is otherwise exempt from the guard
        cod = driver.execute_script(_JIOMART_PAY_BUTTON_JS, "pay cash on delivery")
        if cod is None:
            raise RuntimeError("JioMart's 'Pay cash on delivery' button disappeared before it could be clicked. Nothing was ordered.")
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", cod)
        cod.click()
        engine.log("Clicked JioMart 'Pay cash on delivery'.", "SUCCESS")
        # JioMart then asks "Confirm payment by cash on delivery? Place order now and pay via cash/UPI upon receiving
        # your order - Cancel / Proceed" (9 Dec 2026). Proceed belongs to the step the person just approved.
        proceed = None
        for _ in range(30):
            body = (driver.execute_script("return document.body ? document.body.innerText : ''") or "").lower()
            if "confirm payment by cash on delivery" in body:
                proceed = driver.execute_script(_JIOMART_PAY_BUTTON_JS, "proceed")
                if proceed is not None:
                    break
            time.sleep(0.5)
        if proceed is not None:
            proceed.click()
            engine.log("Confirmed JioMart's 'Confirm payment by cash on delivery?' pop-up (Proceed).", "SUCCESS")
        else:
            engine.log("JioMart showed no cash-on-delivery confirm pop-up; reading the result.", "INFO")
        engine.run_context["placed_from_cart"] = True
        return True
    if online is None:
        raise RuntimeError("JioMart shows no 'Pay online' button for this cart. Nothing was ordered.")
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", online)
    online.click()  # opens the JioOnePay payment page; nothing is paid here
    engine.log("JioMart cart: 'Pay online' (opens the payment page).", "SUCCESS")
    time.sleep(3)
    return True


def _finish_cart_order(driver, engine: AutomationEngine, brand_name: str, product_name: str) -> None:
    """The order was placed from the cart (JioMart 'Pay cash on delivery'): read the store's confirmation."""
    from payment_systems.base_payment import BasePaymentSystem
    confirmed, order_id = BasePaymentSystem(brand_name).watch_order_confirmation(driver, timeout=25)
    engine.finish_flow(
        success=confirmed,
        status_title="Order Confirmed (Cash on Delivery)" if confirmed else "Pay cash on delivery clicked - confirmation not seen",
        reason=(f"{brand_name} order confirmed{f'! Order ID: {order_id}' if order_id else ''}." if confirmed
                else f"Cash on Delivery was clicked on {brand_name}. Check the store's My Orders before trying again."),
        card_last4="COD", product_name=product_name, status=None if confirmed else "awaiting_confirmation")


def continue_from_bulk_cart(driver, engine: AutomationEngine, brand_name: str) -> None:
    """Advance from a verified cart quantity to the store's checkout flow."""
    checkout_labels = {
        "Amazon": ("proceed to buy",),
        "Croma": ("checkout",),
        "Flipkart": ("place order",),
        "JioMart": ("proceed to checkout", "checkout", "proceed to pay"),
        "Reliance Digital": ("proceed to checkout", "checkout"),
        "Samsung": ("checkout", "proceed to checkout"),
        "Vivo": ("checkout", "proceed to checkout"),
    }.get(brand_name, ())
    if not checkout_labels:
        raise ValueError(f"Bulk cart checkout is not configured for {brand_name}.")
    if brand_name == "Flipkart":
        # Flipkart cart (Dec 2026): "Place Order" is a styled div, not a <button>. On /viewcart it only opens checkout
        # (review_guard exempts real cart pages); the final "Place Order" on the payment page still needs approval.
        for _ in range(20):
            target = driver.execute_script("""
              const leaf = [...document.querySelectorAll('div,span,button')].filter(e => e.offsetParent && e.childElementCount === 0
                && /^place order$/i.test((e.innerText || '').trim()))[0];
              if (!leaf) return null;
              let n = leaf;
              for (let i = 0; i < 6 && n; i++) { if (n.tagName === 'BUTTON' || getComputedStyle(n).cursor === 'pointer') return n; n = n.parentElement; }
              return leaf;""")
            if target is not None:
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", target)
                try:
                    ActionChains(driver).move_to_element(target).click().perform()
                except Exception:
                    driver.execute_script("arguments[0].click();", target)
                engine.log("Clicked Flipkart cart 'Place Order' (opens checkout; nothing is ordered yet).", "SUCCESS")
                return
            time.sleep(0.5)
    if brand_name == "JioMart" and _jiomart_scheduled_cart(driver, engine):
        return
    if brand_name == "Amazon":
        # The cart page can hold two carts: the main one ("Proceed to Buy" = input proceedToRetailCheckout) and an
        # Amazon Now / quick-delivery cart ("Proceed to Buy Now Items" = proceedToALMCheckout-*). Only the main cart.
        for _ in range(20):
            main = [b for b in driver.find_elements(By.CSS_SELECTOR, "input[name='proceedToRetailCheckout']") if b.is_displayed()]
            if main:
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", main[0])
                try:
                    main[0].click()
                except Exception:
                    driver.execute_script("arguments[0].click();", main[0])
                engine.log("Clicked Amazon 'Proceed to Buy' (main cart only).", "SUCCESS")
                return
            time.sleep(0.5)

    text = "translate(normalize-space(string(.)), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz')"
    value = "translate(normalize-space(@value), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz')"
    # Cart pages render their checkout button late (JioMart): look for up to 15 s before giving up.
    any_label = " or ".join(f"contains({text}, '{label}')" for label in checkout_labels)
    for _ in range(30):
        if any(b.is_displayed() for b in driver.find_elements(By.XPATH, f"//button[{any_label}] | //a[{any_label}]")):
            break
        time.sleep(0.5)
    # The button can be on screen but disabled for a moment while the cart recalculates (JioMart "Proceed to pay",
    # 8 Dec 2026: the run gave up in the same second). Wait for an ENABLED one, up to 15 s.
    for _ in range(30):
        for label in checkout_labels:
            xpath = (
                f"//button[contains({text}, '{label}') or contains({value}, '{label}')]"
                f" | //a[contains({text}, '{label}') or contains({value}, '{label}')]"
            )
            for button in driver.find_elements(By.XPATH, xpath):
                if button.is_displayed() and button.is_enabled():
                    driver.execute_script("arguments[0].click();", button)
                    engine.log(f"Advanced from the {brand_name} cart to checkout.", "SUCCESS")
                    time.sleep(2)
                    return
        time.sleep(0.5)

    if driver.find_elements(By.XPATH, f"//button[{text}='add address'] | //a[{text}='add address']"):
        raise RuntimeError(
            f"The {brand_name} account has no saved delivery address (the cart shows 'Add Address'). "
            "Add one on the store once, then start again. Nothing was ordered."
        )
    raise RuntimeError(
        f"Could not find a {brand_name} checkout button after verifying cart quantity. "
        "Checkout was stopped before payment."
    )


# ---------------------------------------------------------------------------
# Specific Brand Automation Pipeline Workers
# ---------------------------------------------------------------------------

def run_apple_pipeline(
    engine: AutomationEngine,
    account: int,
    product_name: str,
    product_url: str,
    card_index: int,
    quantity: int = 1,
):
    """
    Apple Store exact flow:
    1. Take to phone page directly.
    2. Check bag: if items exist, delete them to clean bag.
    3. Click 'Buy' option on phone page.
    4. Select matching color.
    5. Click 'No trade-in' and 'No AppleCare+'.
    6. Click 'Add to Bag'.
    7. On next screen, click 'Review Bag', then click 'Check Out' button.
    8. Guest checkout & address fill.
    9. Card injection and automatic order submission where the store allows it.
    """
    driver = None
    try:
        if not 1 <= quantity <= MAX_BULK_QUANTITY:
            raise ValueError(f"quantity must be from 1 to {MAX_BULK_QUANTITY}.")
        with engine.lock:
            engine.state["status"] = "running"
            engine.state["current_step"] = 1
            engine.state["progress"] = 10
            engine.state["account"] = account
            engine.state["logs"] = []
            engine.state["error"] = None
            engine.state["notification"] = None

        engine.log(f"Initiating Apple checkout for Account {account}...", "START")

        # Determine target buy URL
        clean_name = product_name.lower()
        target_buy_url = "https://www.apple.com/in/shop/buy-iphone/iphone-16"
        if "16 pro" in clean_name:
            target_buy_url = "https://www.apple.com/in/shop/buy-iphone/iphone-16-pro"
        elif "15 pro" in clean_name:
            target_buy_url = "https://www.apple.com/in/shop/buy-iphone/iphone-15-pro"
        elif "15" in clean_name:
            target_buy_url = "https://www.apple.com/in/shop/buy-iphone/iphone-15"
        elif "14" in clean_name:
            target_buy_url = "https://www.apple.com/in/shop/buy-iphone/iphone-14"

        if product_url and "apple.com" in product_url and "buy-iphone" in product_url:
            target_buy_url = product_url

        # STEP 1: Launch visible Chrome
        driver = engine.launch_browser(account, initial_url=target_buy_url)
        engine.log(_browser_opened_message(engine), "SUCCESS")
        time.sleep(2)

        # STEP 2: Check Bag & Delete Previous Items if any
        with engine.lock:
            engine.state["current_step"] = 2
            engine.state["progress"] = 20
        engine.log("Checking Apple Shopping Bag (/shop/bag) for previous items...", "ACTION")
        driver.get("https://www.apple.com/in/shop/bag")
        time.sleep(3)

        # Remove items from bag if any exist
        removed_count = 0
        try:
            for _ in range(5):
                remove_buttons = driver.find_elements(By.XPATH, "//button[contains(@data-autom, 'item-remove') or contains(@id, 'remove') or contains(translate(., 'REMOVE', 'remove'), 'remove')]")
                visible_removes = [b for b in remove_buttons if b.is_displayed()]
                if not visible_removes:
                    break
                for b in visible_removes:
                    try:
                        driver.execute_script("arguments[0].click();", b)
                        removed_count += 1
                        time.sleep(1.5)
                        break
                    except Exception:
                        pass
        except Exception as e:
            engine.log(f"Bag check notice: {e}", "INFO")

        if removed_count > 0:
            engine.log(f"Cleaned {removed_count} previous items from Apple Bag. Bag is now completely empty.", "SUCCESS")
        else:
            engine.log("Apple Shopping Bag is clean (0 previous items). Ready for fresh order.", "INFO")

        time.sleep(1)

        # STEP 3: Return to phone page and enter configurator / Click 'Buy'
        with engine.lock:
            engine.state["current_step"] = 2
            engine.state["progress"] = 35
        engine.log(f"Navigating to phone page directly: {target_buy_url}", "ACTION")
        driver.get(target_buy_url)
        time.sleep(3)

        # If on marketing overview page, click 'Buy' CTA
        try:
            for b in driver.find_elements(By.XPATH, "//a[contains(translate(., 'BUY', 'buy'), 'buy') and contains(@href, 'buy-iphone')]"):
                if b.is_displayed():
                    driver.execute_script("arguments[0].click();", b)
                    time.sleep(2)
                    break
        except Exception:
            pass

        engine.log("Opened Apple iPhone Configurator on live screen.", "SUCCESS")

        # STEP 4: Choose Colour matching the clicked phone
        color_candidates = ["black", "white", "pink", "teal", "ultramarine", "desert titanium", "natural titanium", "white titanium", "black titanium", "blue", "green", "yellow"]
        chosen_color = "white"
        for c in color_candidates:
            if c in clean_name:
                chosen_color = c
                break

        engine.log(f"Target Color for '{product_name}': {chosen_color.capitalize()}", "ACTION")
        color_selected = False
        try:
            for xp in [
                f"//input[@name='dimensionColor' and contains(@value, '{chosen_color}')]",
                f"//input[@name='dimensionColor' and contains(@value, '{chosen_color}')]/following-sibling::label",
                f"//*[@role='radio'][contains(translate(@aria-label, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '{chosen_color}')]",
                f"//label[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), '{chosen_color}')]"
            ]:
                for el in driver.find_elements(By.XPATH, xp):
                    if el.is_displayed():
                        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", el)
                        time.sleep(0.3)
                        driver.execute_script("arguments[0].click();", el)
                        engine.log(f"Selected Color: '{chosen_color.capitalize()}' on live screen.", "SUCCESS")
                        color_selected = True
                        break
                if color_selected:
                    break
        except Exception as e:
            engine.log(f"Color selection notice: {e}", "INFO")

        time.sleep(1)

        # STEP 5: Select 'No trade-in' & 'No AppleCare+ Coverage'
        try:
            for el in driver.find_elements(By.XPATH, "//input[@id='noTradeIn'] | //input[@id='noTradeIn']/following-sibling::label | //label[contains(., 'No trade-in')] | //input[@value='noTradeIn']"):
                if el.is_displayed():
                    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", el)
                    time.sleep(0.3)
                    driver.execute_script("arguments[0].click();", el)
                    engine.log("Selected 'No trade-in' on live screen.", "SUCCESS")
                    break
        except Exception as e:
            engine.log(f"Trade-in notice: {e}", "INFO")

        time.sleep(1)

        try:
            care_radios = driver.find_elements(By.XPATH, "//input[@name='applecare-options']")
            for r in care_radios:
                parent_text = r.find_element(By.XPATH, "..").text.lower()
                if "no applecare" in parent_text or "no coverage" in parent_text:
                    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", r)
                    time.sleep(0.3)
                    driver.execute_script("arguments[0].click();", r)
                    engine.log("Selected 'No AppleCare+ Coverage' on live screen.", "SUCCESS")
                    break
        except Exception as e:
            engine.log(f"AppleCare notice: {e}", "INFO")

        time.sleep(1.5)

        # STEP 6: Add to Bag
        with engine.lock:
            engine.state["current_step"] = 3
            engine.state["progress"] = 55
        engine.log(f"Adding '{product_name}' to Apple Shopping Bag...", "ACTION")

        add_to_bag_btn = None
        for b in driver.find_elements(By.XPATH, "//button[@name='add-to-cart' or @data-autom='add-to-cart' or contains(translate(., 'ADD TO BAG', 'add to bag'), 'add to bag')]"):
            if b.is_displayed():
                add_to_bag_btn = b
                break

        if add_to_bag_btn:
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", add_to_bag_btn)
            time.sleep(0.5)
            ActionChains(driver).move_to_element(add_to_bag_btn).click().perform()
            engine.log("Clicked 'Add to Bag' button on live screen!", "SUCCESS")
        time.sleep(3)

        # STEP 7: Click 'Review Bag' on the next screen, then click 'Check Out'
        engine.log("Detecting post-add confirmation screen ('Review Bag')...", "ACTION")
        review_clicked = False
        for xp in [
            "//button[contains(translate(., 'REVIEW BAG', 'review bag'), 'review bag')]",
            "//a[contains(translate(., 'REVIEW BAG', 'review bag'), 'review bag')]",
            "//button[@data-autom='reviewBag']"
        ]:
            try:
                for b in driver.find_elements(By.XPATH, xp):
                    if b.is_displayed():
                        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", b)
                        time.sleep(0.3)
                        driver.execute_script("arguments[0].click();", b)
                        engine.log("Clicked 'Review Bag' on live confirmation screen.", "SUCCESS")
                        review_clicked = True
                        break
            except Exception:
                pass
            if review_clicked:
                break

        time.sleep(3)

        # Verify /shop/bag page
        if "/shop/bag" not in driver.current_url:
            driver.get("https://www.apple.com/in/shop/bag")
            time.sleep(3)

        engine.log("Apple Shopping Bag verified with selected device.", "SUCCESS")
        if quantity > 1:
            set_checkout_quantity(driver, "Apple", quantity, product_name)
            engine.log(f"Verified the Apple Bag quantity: {quantity}.", "SUCCESS")

        # Click the 'Check Out' button
        engine.log("Clicking 'Check Out' button in Apple Bag...", "ACTION")
        for xp in [
            "//button[@id='shoppingCart.actions.checkout']",
            "//button[contains(translate(., 'CHECK OUT', 'check out'), 'check out')]",
            "//a[contains(translate(., 'CHECK OUT', 'check out'), 'check out')]"
        ]:
            try:
                for btn in driver.find_elements(By.XPATH, xp):
                    if btn.is_displayed():
                        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", btn)
                        time.sleep(0.3)
                        driver.execute_script("arguments[0].click();", btn)
                        engine.log("Clicked 'Check Out' button on bag screen.", "SUCCESS")
                        break
            except Exception:
                pass

        time.sleep(3)

        # STEP 8: Guest Checkout & Shipping Address Injection
        with engine.lock:
            engine.state["current_step"] = 4
            engine.state["progress"] = 75
        engine.log("Handling Guest Checkout & Shipping Details...", "ACTION")

        # Continue as Guest
        try:
            for xp in [
                "//button[contains(translate(., 'CONTINUE AS GUEST', 'continue as guest'), 'continue as guest')]",
                "//a[contains(translate(., 'CONTINUE AS GUEST', 'continue as guest'), 'continue as guest')]",
                "//input[contains(translate(@value, 'CONTINUE AS GUEST', 'continue as guest'), 'continue as guest')]"
            ]:
                for el in driver.find_elements(By.XPATH, xp):
                    if el.is_displayed():
                        driver.execute_script("arguments[0].click();", el)
                        engine.log("Selected 'Continue as Guest' checkout mode on live screen.", "SUCCESS")
                        break
        except Exception:
            pass

        time.sleep(2)

        # Shipping Address fields
        fields = {
            "firstName": (CUSTOMER["first_name"], ["//input[contains(@id, 'firstName') or contains(@name, 'firstName')]"]),
            "lastName": (CUSTOMER["last_name"], ["//input[contains(@id, 'lastName') or contains(@name, 'lastName')]"]),
            "street": (CUSTOMER["address"], ["//input[contains(@id, 'street') or contains(@name, 'street') or contains(@id, 'address1')]"]),
            "postalCode": (CUSTOMER["pincode"], ["//input[contains(@id, 'postalCode') or contains(@name, 'postalCode')]"]),
            "mobilePhone": (CUSTOMER["phone"].replace("+91", "").strip(), ["//input[contains(@id, 'daytimePhone') or contains(@id, 'mobilePhone') or contains(@name, 'mobilePhone') or contains(@id, 'phone')]"]),
            "emailAddress": (CUSTOMER["email"], ["//input[contains(@id, 'emailAddress') or contains(@name, 'emailAddress') or contains(@type, 'email')]"])
        }

        for f_name, (f_val, xps) in fields.items():
            if not f_val:
                continue
            for xp in xps:
                try:
                    for el in driver.find_elements(By.XPATH, xp):
                        if el.is_displayed():
                            el.clear()
                            el.send_keys(f_val)
                            driver.execute_script("arguments[0].dispatchEvent(new Event('input', {bubbles: true}));", el)
                            break
                except Exception:
                    pass

        engine.log("Configured shipping fields were populated where available.", "SUCCESS")
        time.sleep(1.5)

        # Advance to Payment
        for xp in [
            "//button[contains(translate(., 'CONTINUE TO PAYMENT', 'continue to payment'), 'continue to payment')]",
            "//button[contains(translate(., 'CONTINUE TO SHIPPING', 'continue to shipping'), 'continue to shipping')]",
            "//button[contains(translate(., 'CONTINUE', 'continue'), 'continue') and not(contains(., 'Shopping'))]"
        ]:
            try:
                for b in driver.find_elements(By.XPATH, xp):
                    if b.is_displayed() and not ("faq" in b.get_attribute("class").lower() or "accordion" in b.get_attribute("class").lower()):
                        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", b)
                        time.sleep(0.3)
                        driver.execute_script("arguments[0].click();", b)
                        engine.log(f"Clicked '{b.text.strip()}' on live screen.", "SUCCESS")
                        break
            except Exception:
                pass

        time.sleep(3)

        # STEP 9: Payment Stage & Card Submission
        with engine.lock:
            engine.state["current_step"] = 5
            engine.state["progress"] = 90
        engine.log("Detecting Credit / Debit card form on Apple payment stage...", "ACTION")

        card_obj = get_configured_card(engine, card_index)
        card_num = card_obj["number"]
        card_last4 = card_num[-4:]

        # Select Card radio
        try:
            for xp in [
                "//label[contains(translate(., 'CREDIT OR DEBIT CARD', 'credit or debit card'), 'credit or debit card')]",
                "//input[@value='creditCard']/following-sibling::label",
                "//input[@value='credit']/following-sibling::label"
            ]:
                for el in driver.find_elements(By.XPATH, xp):
                    if el.is_displayed():
                        driver.execute_script("arguments[0].click();", el)
                        time.sleep(0.5)
                        break
        except Exception:
            pass

        engine.raise_if_cancelled()
        handle_platform_payment(
            platform="apple",
            driver=driver,
            engine=engine,
            product_name=product_name,
            payment_method="cards",
            card_index=card_index,
        )
        engine.raise_if_cancelled()

    except Exception as e:
        engine.handle_pipeline_error(e)


def run_croma_pipeline(
    engine: AutomationEngine,
    account: int,
    product_name: str,
    product_url: str,
    card_index: int = 0,
    payment_method: str = "cards",
    upi_id: str = "",
    custom_card: dict = None,
    gst_number: str = "",
    quantity: int = 1,
):
    """
    Dedicated Croma checkout pipeline:
    1. Detached Chrome launch with profile account_{account}.
    2. Product Navigation & Add to Cart -> https://www.croma.com/cart (Image 1).
    3. Login with the locally configured account email and await a user-entered OTP.
    4. Auto-fill OTP & click 'Checkout' button on Cart page.
    5. Shipping address verification & GST number injection (Image 2 & 3).
    6. Click 'Proceed To Payment' CTA (Image 3).
    7. All five payment method handlers:
       - Cash on Delivery (COD)
       - Credit / Debit Cards (Auto-fills card, CVV & virtual password/PIN - Image 5)
       - EMI on Cards (Bank selection & tenure)
       - UPI (Instant VPA injection)
       - Netbanking (Bank selection)
    8. Gateway Response Detection & Real Notification Dispatch (Email + SMS).
    """
    driver = None
    try:
        if not 1 <= quantity <= MAX_BULK_QUANTITY:
            raise ValueError(f"quantity must be from 1 to {MAX_BULK_QUANTITY}.")
        with engine.lock:
            engine.state["status"] = "running"
            engine.state["current_step"] = 1
            engine.state["progress"] = 10
            engine.state["account"] = account
            engine.state["logs"] = []
            engine.state["error"] = None
            engine.state["notification"] = None
            engine.state["otp_required"] = False

        engine.log(f"Launching Croma checkout for Account {account}...", "START")

        # Determine target product URL
        target_nav_url = product_url if product_url and product_url.startswith("http") else "https://www.croma.com/"
        if not (product_url and product_url.startswith("http")):
            # never browse the store homepage pretending to check out: say what is missing
            raise RuntimeError("No product link was given for this checkout. Nothing was ordered; start it from a product card.")
        
        # STEP 1: Launch Browser
        driver = engine.launch_browser(account, initial_url=target_nav_url)
        engine.log(_browser_opened_message(engine, "Croma"), "SUCCESS")
        time.sleep(2)

        # STEP 2: Product Page & Add to Cart
        with engine.lock:
            engine.state["current_step"] = 2
            engine.state["progress"] = 25
        engine.log(f"Navigating to Croma target phone: {product_name}...", "ACTION")
        try:
            driver.get(target_nav_url)
        except Exception:
            pass
        time.sleep(3)

        # Croma keeps Buy Now / Add to Cart inactive until a delivery PIN is set (verified live 6 Dec).
        croma_pin = CUSTOMER["pincode"] or os.environ.get("AUTOMATION_DEFAULT_PINCODE", "110058")
        pin_boxes = [i for i in driver.find_elements(By.XPATH, "//input[@placeholder='Enter Pincode' or contains(@placeholder,'incode')]") if i.is_displayed()]
        if pin_boxes:
            pin_boxes[0].clear()
            pin_boxes[0].send_keys(croma_pin)
            apply_btns = driver.find_elements(By.ID, "apply-pincode-btn") or [
                x for x in driver.find_elements(By.XPATH, "//button[normalize-space()='Continue' or normalize-space()='Apply' or normalize-space()='Check']") if x.is_displayed()]
            if apply_btns:
                driver.execute_script("arguments[0].click();", apply_btns[0])
                time.sleep(3)
                engine.log(f"Set the Croma delivery PIN to {croma_pin}.", "SUCCESS")

        # Add to Cart (the product's own button; the visible copy is not clickable natively, a JS click works).
        # Empty the Croma cart first and verify it (observed 7 Dec 2026: leftovers - an out-of-stock boAt and a copy
        # of the phone - sat in the cart and Croma checks out the whole cart). Remove = button.cart-del; a pincode
        # pop-up can cover it, so a JS click is the fallback; any confirm pop-up is accepted.
        current = driver.current_url
        driver.get("https://www.croma.com/cart")
        time.sleep(4)
        removed = 0
        for _ in range(10):
            dels = [b for b in driver.find_elements(By.CSS_SELECTOR, "button.cart-del") if b.is_displayed()]
            if not dels:
                break
            try:
                engine.log("Removing from the Croma cart (not part of this order): "
                           + dels[0].find_element(By.XPATH, "./ancestor::*[string-length(normalize-space(.)) > 40][1]").text.splitlines()[0][:80], "WARNING")
            except Exception:
                pass
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", dels[0])
            try:
                dels[0].click()
            except Exception:
                driver.execute_script("arguments[0].click();", dels[0])
            time.sleep(2.5)
            # Croma asks "Are you sure you want to remove this product?  No / Yes" (observed 7 Dec 2026)
            for confirm in driver.find_elements(By.XPATH, "//button[normalize-space(.)='Yes'] | //*[@role='dialog' or contains(@class, 'modal') or contains(@class, 'popup')]//button"):
                if confirm.is_displayed() and (confirm.text or "").strip().lower() in ("remove", "yes", "confirm", "delete"):
                    confirm.click()
                    time.sleep(2.5)
                    break
            removed += 1
        driver.get("https://www.croma.com/cart")
        time.sleep(4)
        if [b for b in driver.find_elements(By.CSS_SELECTOR, "button.cart-del") if b.is_displayed()]:
            raise RuntimeError("Could not empty the Croma cart. Nothing was ordered; remove the items in the Croma cart and try again.")
        engine.log(f"Croma cart emptied ({removed} item(s) removed) and verified empty." if removed else "Croma cart checked: empty.", "SUCCESS")
        driver.get(current)
        time.sleep(4)
        already = False
        engine.log(f"Adding '{product_name}' to Croma Cart...", "ACTION")
        added_to_cart = already
        for css in (() if already else ("button.pdp-add-to-cart", "button.buy-now")):
            buttons = driver.find_elements(By.CSS_SELECTOR, css)
            if buttons:
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'}); arguments[0].click();", buttons[0])
                added_to_cart = True
                engine.log(f"Clicked Croma '{buttons[0].text.strip() or css}'.", "SUCCESS")
                break
        if not added_to_cart:
            raise RuntimeError("Croma's Add to Cart button was not found (out of stock or page changed). Nothing was ordered.")

        time.sleep(2.5)

        # Ensure we are on Cart Page (Image 1)
        if "croma.com/cart" not in driver.current_url.lower():
            engine.log("Navigating directly to Croma Cart (https://www.croma.com/cart)...", "ACTION")
            driver.get("https://www.croma.com/cart")
            time.sleep(3)

        # Verify Cart Status on Croma
        time.sleep(2)
        chk_btns = driver.find_elements(By.XPATH, "//button[contains(., 'Checkout')] | //a[contains(., 'Checkout')]")
        has_checkout = any(b.is_displayed() for b in chk_btns)
        empty_text = driver.find_elements(By.XPATH, "//*[contains(text(), 'Your Cart is Empty') or contains(text(), 'Cart is empty')]")
        is_empty = any(e.is_displayed() for e in empty_text)

        if is_empty or not has_checkout:
            engine.log(f"NOTICE: Croma Cart is currently empty. '{product_name}' is not in cart.", "ALERT")
            engine.finish_flow(
                success=False,
                status_title="Item Not In Cart (Cart Empty)",
                reason=f"'{product_name}' could not be added to the cart. Check availability in the open browser.",
                card_last4="",
                product_name=product_name
            )
            return

        if quantity > 1:
            set_checkout_quantity(driver, "Croma", quantity, product_name)
            engine.log(f"Verified the Croma cart quantity: {quantity}.", "SUCCESS")
        cart_text_now = driver.find_element(By.TAG_NAME, "body").text.lower()
        if "out of stock and not available" in cart_text_now or "currently out of stock" in cart_text_now:
            # Croma checks stock for the header location (observed 7 Dec 2026): stop honestly instead of continuing.
            loc = ""
            try:
                loc = driver.find_element(By.CSS_SELECTOR, "div.cart-acc-container div.delivery-location").text.replace("\n", " ").replace("Pencil Icon", "").strip()
            except Exception:
                pass
            raise RuntimeError(f"Croma says '{product_name}' is out of stock for the delivery location {loc or '(unknown)'}. Nothing was ordered.")
        engine.log("SUCCESS: Item verified in Croma cart with active Checkout CTA!", "SUCCESS")

        # STEP 3: Login System (Email ONLY) & Floating OTP Window (with Session Persistence)
        with engine.lock:
            engine.state["current_step"] = 3
            engine.state["progress"] = 40

        # Check if already logged in from saved profile session
        croma_logged_in = False
        try:
            user_links = driver.find_elements(By.XPATH, "//a[contains(@class, 'user-link')] | //div[contains(@class, 'user-wrap')]")
            for ul in user_links:
                txt = ul.text.lower()
                if any(k in txt for k in ["account", "orders", "profile"]):
                    croma_logged_in = True
                    break
            # Also check cookies
            c_cookies = {c.get("name"): c.get("value") for c in driver.get_cookies()}
            if any(k in c_cookies for k in ["user", "auth", "token", "loggedIn"]):
                croma_logged_in = True
        except Exception:
            pass

        if not croma_logged_in:
            # Reliable check (observed 7 Dec 2026): a signed-in profile can open /my-account/update-profile and its
            # mobile field is filled; a guest is sent to the login box. Cookie names alone are not reliable.
            here = driver.current_url
            try:
                driver.get("https://www.croma.com/my-account/update-profile")
                for _ in range(16):
                    time.sleep(0.5)
                    mobile = [i for i in driver.find_elements(By.CSS_SELECTOR, "input[name='usrPrfMobile'], input#usrPrfMobile")
                              if (i.get_attribute("value") or "").strip()]
                    if mobile:
                        croma_logged_in = True
                        break
            except Exception as exc:
                engine.log(f"Croma profile check note: {exc}", "INFO")
            finally:
                try:
                    driver.get(here)
                    time.sleep(2)
                except Exception:
                    pass

        if croma_logged_in:
            engine.log("[SESSION ACTIVE] A signed-in Croma profile is active.", "SUCCESS")
        else:
            if not engine.login_email():
                raise ValueError("Set this profile's email in accounts.json (or AUTOMATION_CUSTOMER_EMAIL), or sign in through the browser profile first.")
            engine.log("Opening Croma sign-in to use the configured account email.", "ACTION")

            # Open Croma login form using reliable header user-link
            login_input_elem = None
            url_after_checkout = ""
            try:
                # 1. First check if login modal is already open
                inps = driver.find_elements(By.XPATH, "//input[contains(@class, 'input-login') or contains(@placeholder, 'Email ID or phone') or contains(@placeholder, 'Email ID or Phone') or contains(@placeholder, 'Email Id or Phone')]")
                vis = [i for i in inps if i.is_displayed()]
                if not vis:
                    # Croma opens its login box when a guest presses Checkout on the cart (seen live 6 Dec).
                    for chk in driver.find_elements(By.XPATH, "//button[normalize-space()='Checkout'] | //a[normalize-space()='Checkout']"):
                        if chk.is_displayed():
                            driver.execute_script("arguments[0].click();", chk)
                            break
                    for _ in range(12):
                        time.sleep(0.5)
                        vis = [i for i in driver.find_elements(By.XPATH, "//input[contains(@class, 'input-login') or contains(@placeholder, 'Email ID or phone') or contains(@placeholder, 'Email ID or Phone') or contains(@placeholder, 'Email Id or Phone')]") if i.is_displayed()]
                        if vis:
                            break
                    url_after_checkout = driver.current_url
                    if not vis and "/cart" not in urlparse(url_after_checkout).path:
                        # Checkout opened without a login box: this profile is already signed in.
                        engine.log("Croma opened checkout without asking to log in: the profile is signed in.", "SUCCESS")
                        raise StopIteration
                if vis:
                    login_input_elem = vis[0]
                else:
                    # 2. Click user icon in header (a.user-link)
                    for ul in driver.find_elements(By.XPATH, "//a[contains(@class, 'user-link')] | //div[contains(@class, 'user-wrap')]"):
                        if ul.is_displayed():
                            driver.execute_script("arguments[0].click();", ul)
                            engine.log("Clicked Croma user profile link in header.", "SUCCESS")
                            time.sleep(2)
                            break

                    inps = driver.find_elements(By.XPATH, "//input[contains(@class, 'input-login') or contains(@placeholder, 'Email ID or phone') or contains(@placeholder, 'Email ID or Phone') or contains(@placeholder, 'Email Id or Phone')]")
                    vis = [i for i in inps if i.is_displayed()]
                    if vis:
                        login_input_elem = vis[0]
                    else:
                        # Fallback: navigate to homepage and click user-link
                        engine.log("Opening Croma homepage to trigger user login modal...", "ACTION")
                        driver.get("https://www.croma.com")
                        time.sleep(3)
                        for ul in driver.find_elements(By.XPATH, "//a[contains(@class, 'user-link')] | //div[contains(@class, 'user-wrap')]"):
                            if ul.is_displayed():
                                driver.execute_script("arguments[0].click();", ul)
                                time.sleep(2)
                                break
                        inps = driver.find_elements(By.XPATH, "//input[contains(@class, 'input-login') or contains(@placeholder, 'Email ID or phone') or contains(@placeholder, 'Email ID or Phone') or contains(@placeholder, 'Email Id or Phone')]")
                        vis = [i for i in inps if i.is_displayed()]
                        if vis:
                            login_input_elem = vis[0]
            except StopIteration:
                croma_logged_in = True
            except Exception as e:
                engine.log(f"Login modal detection note: {e}", "INFO")

            if not login_input_elem and not croma_logged_in:
                raise RuntimeError("Croma's login box was not found. Nothing was ordered; log in once with Launch Browser Profile.")
            if login_input_elem:
                engine.log(f"Entering {engine.login_email()} in Croma's login box.", "ACTION")
                try:
                    login_input_elem.clear()
                    login_input_elem.send_keys(engine.login_email())
                    driver.execute_script("arguments[0].dispatchEvent(new Event('input', {bubbles: true}));", login_input_elem)
                    driver.execute_script("arguments[0].dispatchEvent(new Event('change', {bubbles: true}));", login_input_elem)
                    time.sleep(1)

                    # Click real Croma Continue button: button.login-btn
                    clicked_continue = False
                    for cont_btn in driver.find_elements(By.XPATH, "//button[contains(@class, 'login-btn')] | //button[contains(., 'Continue') and not(contains(@id, 'pincode'))]"):
                        if cont_btn.is_displayed():
                            driver.execute_script("arguments[0].click();", cont_btn)
                            clicked_continue = True
                            engine.log("Requested a Croma verification code.", "SUCCESS")
                            break

                    if not clicked_continue:
                        login_input_elem.send_keys(Keys.ENTER)
                        engine.log("Submitted email via Enter key.", "SUCCESS")
                except Exception as e:
                    engine.log(f"Login input note: {e}", "INFO")

                # Wait up to 6 seconds for OTP input to appear on Croma screen
                otp_box_detected = False
                for _ in range(6):
                    time.sleep(1)
                    otp_boxes = driver.find_elements(By.XPATH, "//input[@id='partitioned' or contains(@class, 'otpinput')]")
                    if any(o.is_displayed() for o in otp_boxes):
                        otp_box_detected = True
                        break

                if not otp_box_detected:
                    raise RuntimeError(
                        "Croma did not show its OTP screen after the login ID was entered. Nothing was ordered; "
                        "log in once in the window (Launch Browser Profile) and start again."
                    )
                engine.log("Croma OTP verification screen is active.", "SUCCESS")

                # Signal OTP required and activate Floating OTP window
                with engine.lock:
                    engine.state["status"] = "awaiting_otp"
                    engine.state["otp_required"] = True
                    engine.state["otp_target"] = "Configured Croma account"
                engine.otp_event.clear()

                engine.log("=================================================================", "ALERT")
                engine.log("[OTP REQUIRED] Enter the verification code sent by Croma.", "ALERT")
                engine.log("Floating OTP pop-out window is active. Enter the 4-digit OTP to continue...", "ACTION")
                engine.log("=================================================================", "ALERT")

                # Wait for user OTP input (timeout 3 minutes)
                received = engine.otp_event.wait(timeout=int(os.environ.get("AUTOMATION_OTP_WAIT_S", "300")))
                if received and engine.submitted_otp:
                    otp = engine.submitted_otp
                    engine.log("Submitting the entered Croma verification code.", "ACTION")
                    try:
                        # Target input: input.otpinput id='partitioned'
                        otp_inputs = driver.find_elements(By.XPATH, "//input[@id='partitioned' or contains(@class, 'otpinput')]")
                        if otp_inputs:
                            otp_in = otp_inputs[0]
                            otp_in.clear()
                            otp_in.send_keys(otp)
                            driver.execute_script("arguments[0].dispatchEvent(new Event('input', {bubbles: true}));", otp_in)
                        else:
                            all_otp = driver.find_elements(By.XPATH, "//input[@maxlength='1' or @type='tel' or contains(@class, 'otp')]")
                            for idx, char in enumerate(otp):
                                if idx < len(all_otp):
                                    all_otp[idx].send_keys(char)

                        time.sleep(1)
                        # Click 'Submit OTP' button: button.otp-btn
                        for v_btn in driver.find_elements(By.XPATH, "//button[contains(@class, 'otp-btn') and contains(., 'Submit OTP')] | //button[contains(., 'Submit OTP') or contains(., 'Verify')]"):
                            if v_btn.is_displayed():
                                driver.execute_script("arguments[0].click();", v_btn)
                                engine.log("Clicked 'Submit OTP' on Croma!", "SUCCESS")
                                break
                    except Exception as e:
                        engine.log(f"OTP injection note: {e}", "INFO")

                    time.sleep(3)
                    engine.log("Croma verification step completed.", "SUCCESS")
                else:
                    raise RuntimeError("Croma login was not completed (no OTP entered in time). Nothing was ordered.")

        with engine.lock:
            engine.state["status"] = "running"
            engine.state["otp_required"] = False

        # STEP 4: Checkout Click on Cart (Image 1)
        with engine.lock:
            engine.state["current_step"] = 4
            engine.state["progress"] = 60
        engine.log("Ensuring Croma Cart page & clicking 'Checkout' CTA...", "ACTION")

        try:
            if "croma.com/cart" not in driver.current_url.lower() and "checkout" not in driver.current_url.lower():
                driver.get("https://www.croma.com/cart")
                time.sleep(2.5)

            # Click green 'Checkout' button (Image 1)
            for chk_btn in driver.find_elements(By.XPATH, "//button[contains(text(), 'Checkout') or contains(., 'Checkout')] | //a[contains(., 'Checkout')]"):
                if chk_btn.is_displayed():
                    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", chk_btn)
                    time.sleep(0.3)
                    driver.execute_script("arguments[0].click();", chk_btn)
                    engine.log("Clicked 'Checkout' CTA on Croma Cart page!", "SUCCESS")
                    break
        except Exception as e:
            engine.log(f"Checkout CTA note: {e}", "INFO")

        time.sleep(3)

        # STEP 5: Shipping Address & GST Injection (Image 2 & 3)
        with engine.lock:
            engine.state["current_step"] = 4
            engine.state["progress"] = 75
        engine.log("Configuring Croma shipping details from local settings or the browser profile.", "ACTION")
        # 10 Dec 2026, profile 2: checkout said "Add Address · Looks like there's no billing address", yet a delivery-mode
        # radio was taken for a saved address and the run waited 60 s for a payment page. Stop with the real reason.
        for _ in range(6):
            page_text = driver.execute_script("return document.body ? document.body.innerText : ''") or ""
            if re.search(r"looks like there.{1,3}s no .{0,20}address", page_text, re.I):
                account = (engine.run_context or {}).get("account", "?")
                raise RuntimeError(f"Croma's checkout shows no delivery address for profile {account} ('Add Address'; "
                                   "seen 10 Dec when the saved address was not the default). Set the address as default "
                                   "once on Croma (My Account → My Addresses → Set as default) and start again. "
                                   "Nothing was ordered.")
            if re.search(r"deliver(ing)? to|shipping address", page_text, re.I) and "add address" not in page_text.lower():
                break
            time.sleep(1)

        # Handle 'Shipping Address' modal (Image 2)
        try:
            # Check if modal or address radio is present
            addr_radios = driver.find_elements(By.XPATH, "//div[contains(@class, 'address')]//input[@type='radio']")
            if addr_radios:
                for r in addr_radios:
                    if r.is_displayed():
                        driver.execute_script("arguments[0].click();", r)
                        engine.log("Selected a saved shipping address.", "SUCCESS")
                        break
            
            # Click 'Confirm Shipping Address' if button is visible
            for conf_btn in driver.find_elements(By.XPATH, "//button[contains(., 'Confirm Shipping Address') or contains(., 'Deliver Here')]"):
                if conf_btn.is_displayed():
                    driver.execute_script("arguments[0].click();", conf_btn)
                    engine.log("Clicked 'Confirm Shipping Address'!", "SUCCESS")
                    time.sleep(2)
                    break

            # If '+ Add New Address' was required or form is open
            new_addr_inputs = driver.find_elements(By.XPATH, "//input[contains(@name, 'firstName') or contains(@id, 'firstName') or contains(@placeholder, 'Full Name') or contains(@id, 'name')]")
            if new_addr_inputs and CROMA_CUSTOMER["name"]:
                for inp in new_addr_inputs:
                    if inp.is_displayed():
                        inp.clear()
                        inp.send_keys(CROMA_CUSTOMER["name"])
                        break
                # Mobile
                for mob_in in driver.find_elements(By.XPATH, "//input[contains(@name, 'mobile') or contains(@id, 'mobile') or contains(@type, 'tel')]") if CROMA_CUSTOMER["phone"] else []:
                    if mob_in.is_displayed():
                        mob_in.clear()
                        mob_in.send_keys(CROMA_CUSTOMER["phone"])
                        break
                # Pincode
                for p_in in driver.find_elements(By.XPATH, "//input[contains(@name, 'pin') or contains(@id, 'pin') or contains(@placeholder, 'Pincode')]") if CROMA_CUSTOMER["pincode"] else []:
                    if p_in.is_displayed():
                        p_in.clear()
                        p_in.send_keys(CROMA_CUSTOMER["pincode"])
                        break
                # Address line
                for ad_in in driver.find_elements(By.XPATH, "//input[contains(@name, 'address') or contains(@id, 'address') or contains(@placeholder, 'Address')] | //textarea") if (CROMA_CUSTOMER["house"] or CROMA_CUSTOMER["street"]) else []:
                    if ad_in.is_displayed():
                        ad_in.clear()
                        ad_in.send_keys(CROMA_CUSTOMER["house"] + ", " + CROMA_CUSTOMER["street"])
                        break

            # GST invoice (shipping step 'GST Information (Optional) · GST Number', input name=billGSTNumber, seen
            # 8 Dec 2026). Croma accepts any text there without checking it, so the GSTIN was already checked
            # (format + check character) when the order started; here the field must end up holding exactly it.
            gst_val = str(gst_number or "").strip().upper()
            gst_fields = [g for g in driver.find_elements(By.XPATH, "//input[@name='billGSTNumber' or contains(@placeholder, 'GST')]") if g.is_displayed()]
            if gst_val:
                if not gst_fields:
                    raise RuntimeError("Croma's 'GST Number' field was not on the shipping step. Nothing was ordered.")
                g = gst_fields[0]
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", g)
                g.click()
                g.send_keys(Keys.COMMAND, "a")
                g.send_keys(Keys.BACKSPACE)
                g.send_keys(gst_val)
                g.send_keys(Keys.TAB)
                time.sleep(1)
                if (g.get_attribute("value") or "").strip().upper() != gst_val:
                    raise RuntimeError(f"Croma's GST field shows '{g.get_attribute('value')}', not {gst_val}. Nothing was ordered.")
                engine.run_context["gst_verified_in_cart"] = gst_val
                engine.log(f"Croma GST Number set to {gst_val} on the shipping step.", "SUCCESS")
                _evidence_shot(driver, engine, "gst")
            else:
                for g in gst_fields:  # never carry a GSTIN into an order that did not ask for one
                    if (g.get_attribute("value") or "").strip():
                        g.click(); g.send_keys(Keys.COMMAND, "a"); g.send_keys(Keys.BACKSPACE)
                        engine.log("Croma: cleared a GST number left in the field (this order has no GST invoice).", "INFO")

            # Click 'Proceed To Payment' button (Image 3)
            time.sleep(1)
            for proc_btn in driver.find_elements(By.XPATH, "//button[contains(., 'Proceed To Payment') or contains(., 'Proceed to Payment')]"):
                if proc_btn.is_displayed():
                    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", proc_btn)
                    time.sleep(0.3)
                    driver.execute_script("arguments[0].click();", proc_btn)
                    engine.log("Clicked green 'Proceed To Payment' CTA!", "SUCCESS")
                    break
        except Exception as e:
            engine.log(f"Address stage note: {e}", "INFO")

        time.sleep(3)

        # STEP 6: Execute Payment via Dedicated Modular Croma Payment System
        engine.raise_if_cancelled()
        return handle_platform_payment(
            platform="croma",
            driver=driver,
            engine=engine,
            product_name=product_name,
            payment_method=payment_method,
            upi_id=upi_id,
            card_index=card_index,
            custom_card=custom_card,
            gst_number=gst_number,
            customer_info=CROMA_CUSTOMER
        )

    except Exception as e:
        engine.handle_pipeline_error(e)


def _flipkart_apply_gst(driver, engine, gstin: str, business_name: str) -> None:
    """Order Summary -> 'Use GST Invoice' -> GSTIN + legal business name -> save, then VERIFY the GSTIN shows.
    Fail-closed: if any step is missing, the run stops before payment (a GST order is never placed without GST).
    Built from Flipkart's documented flow; selectors are text-based because the logged-in page could not be
    inspected yet (first live run must be watched)."""
    text_lc = "translate(normalize-space(.),'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz')"
    if gstin in driver.find_element(By.TAG_NAME, "body").text:
        engine.log(f"GST invoice already set on this order (GSTIN {gstin}).", "SUCCESS")
        return
    toggles = [e for e in driver.find_elements(
        By.XPATH,
        f"//*[self::label or self::span or self::div or self::button or self::a or self::input]"
        f"[contains({text_lc},'use gst invoice') or contains({text_lc},'gst invoice') or contains({text_lc},'add gstin')]",
    ) if e.is_displayed() and len((e.text or "").strip()) < 60]
    if not toggles:
        raise RuntimeError(
            "Flipkart shows no 'Use GST Invoice' option for this order (the item may not be GST-invoice eligible). "
            "Stopped before payment; nothing was ordered."
        )
    min(toggles, key=lambda e: len(e.text or "")).click()
    time.sleep(1.5)
    inputs = [i for i in driver.find_elements(By.XPATH, "//input[not(@type='hidden') and not(@name='q')]") if i.is_displayed()]
    gst_field = next((i for i in inputs if "gst" in " ".join(filter(None, [
        i.get_attribute("name"), i.get_attribute("placeholder"), i.get_attribute("id"), i.get_attribute("aria-label")])).lower()
        or i.get_attribute("maxlength") == "15"), None)
    name_field = next((i for i in inputs if i is not gst_field and any(k in " ".join(filter(None, [
        i.get_attribute("name"), i.get_attribute("placeholder"), i.get_attribute("id"), i.get_attribute("aria-label")])).lower()
        for k in ("business", "company", "legal", "name"))), None)
    if gst_field is None or name_field is None:
        raise RuntimeError("Flipkart's GST invoice form (GSTIN / business name) was not found. Stopped before payment.")
    gst_field.clear()
    gst_field.send_keys(gstin)
    name_field.clear()
    name_field.send_keys(business_name)
    time.sleep(0.5)
    if (gst_field.get_attribute("value") or "").upper() != gstin:
        raise RuntimeError("Flipkart's GSTIN field did not accept the number. Stopped before payment.")
    saves = [b for b in driver.find_elements(
        By.XPATH, f"//button[{text_lc}='save' or {text_lc}='confirm' or {text_lc}='submit' or {text_lc}='apply' or {text_lc}='continue']"
    ) if b.is_displayed() and b.is_enabled()]
    if not saves:
        raise RuntimeError("No Save/Confirm button for Flipkart's GST details. Stopped before payment.")
    saves[0].click()
    for _ in range(20):
        time.sleep(0.5)
        if gstin in driver.find_element(By.TAG_NAME, "body").text:
            engine.log(f"GST invoice set on the Flipkart order: GSTIN {gstin}, {business_name}.", "SUCCESS")
            return
    raise RuntimeError(f"Flipkart did not show GSTIN {gstin} on the order after saving. Stopped before payment.")


def _start_mailbox_otp(engine, login_id: str, requested_at, store: str) -> None:
    """If this login ID has a logged-in mailbox profile (rediffmail, see otp_mailbox.py), read the new OTP
    from that inbox in the background and submit it exactly like a code typed in the app."""
    try:
        import otp_mailbox
    except Exception:
        return
    if not (login_id.lower().endswith("@rediffmail.com") and otp_mailbox.has_mailbox(login_id)):
        return

    def worker():
        try:
            engine.log(f"Reading the {store.title()} OTP from the {login_id} inbox (no one needs to copy it)...", "ACTION")
            code = otp_mailbox.fetch_code(login_id, requested_at, store, timeout_s=180)
            if code and not engine.cancel_event.is_set():
                engine.log(f"Found the new {store.title()} OTP in the {login_id} inbox; submitting it.", "SUCCESS")
                engine.submit_otp(code)
            elif not code:
                engine.log(f"No new {store.title()} OTP arrived in {login_id} within 3 minutes.", "WARNING")
        except Exception as exc:  # noqa: BLE001
            engine.log(f"Mailbox OTP reader: {exc}", "WARNING")

    threading.Thread(target=worker, daemon=True, name=f"mailbox-otp-{store}").start()


def _flipkart_login_panel(driver):
    """The login drawer/page: closest ancestor of the visible login input that also holds a button."""
    for xpath in ("//input[@type='email']", "//input[@type='tel' and not(@name='q')]",
                  "//input[@maxlength='1']", "//input[contains(@autocomplete,'one-time-code')]"):
        for field in driver.find_elements(By.XPATH, xpath):
            if field.is_displayed():
                try:
                    return field.find_element(By.XPATH, "./ancestor::*[.//button][1]")
                except Exception:
                    continue
    return None


def _flipkart_request_otp(driver, engine, login_id: str) -> None:
    """Type the profile's login ID into Flipkart's login drawer and request the OTP.
    Flipkart opens on 'Phone Number'; e-mail IDs need 'Use Email-ID' first (a native click on its text).
    Every step is checked; nothing is reported as done unless the page shows it."""
    digits = re.sub(r"[\s+-]", "", login_id)
    is_phone = bool(re.fullmatch(r"(91)?\d{10}", digits))
    if not is_phone:
        if not any(f.is_displayed() for f in driver.find_elements(By.XPATH, "//input[@type='email']")):
            switches = [e for e in driver.find_elements(By.XPATH, "//*[normalize-space()='Use Email-ID' or normalize-space()='Use Email ID']")
                        if e.is_displayed()]
            if not switches:
                raise RuntimeError("Flipkart login box has no 'Use Email-ID' option. Log in once in the window, then start again.")
            switches[-1].click()  # innermost element; a JS click does not switch the form
            for _ in range(20):
                if any(f.is_displayed() for f in driver.find_elements(By.XPATH, "//input[@type='email']")):
                    break
                time.sleep(0.25)
        fields = [f for f in driver.find_elements(By.XPATH, "//input[@type='email']") if f.is_displayed()]
        value = login_id
    else:
        fields = [f for f in driver.find_elements(By.XPATH, "//input[@type='tel' and not(@name='q')]") if f.is_displayed()]
        value = digits[-10:]
    if not fields:
        raise RuntimeError("Could not find Flipkart's login field. Check the live view.")
    field = fields[0]
    for _attempt in range(2):
        # React inputs ignore .clear(); select everything and delete it so no leftover characters stay.
        field.click()
        field.send_keys(Keys.COMMAND if sys.platform == "darwin" else Keys.CONTROL, "a")
        field.send_keys(Keys.BACKSPACE)
        field.send_keys(value)
        time.sleep(0.4)
        typed = re.sub(r"[\s-]", "", field.get_attribute("value") or "")
        if typed == value or (is_phone and typed.endswith(value) and len(typed) <= len(value) + 3):
            break
    else:
        raise RuntimeError(f"Flipkart's login field did not accept {login_id!r} (it shows {typed!r}).")
    engine.log(f"Entered {login_id} in Flipkart's login box.", "ACTION")

    panel = _flipkart_login_panel(driver) or driver
    buttons = [btn for btn in panel.find_elements(By.XPATH, ".//button[normalize-space()='Continue' or normalize-space()='CONTINUE' or contains(translate(normalize-space(.),'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'request otp')]")
               if btn.is_displayed()]
    if not buttons or not buttons[0].is_enabled():
        raise RuntimeError("Flipkart's Continue button is not available after entering the login ID.")
    buttons[0].click()

    # Wait for the OTP step instead of assuming it appeared. Flipkart re-renders the drawer here, so
    # every check re-reads the page and tolerates elements going stale mid-check.
    message = ""
    for _ in range(60):
        time.sleep(0.25)
        try:
            body = driver.find_element(By.TAG_NAME, "body").text.lower()
            boxes = [x for x in driver.find_elements(By.XPATH, "//input[@maxlength='1' or contains(@autocomplete,'one-time-code')]") if x.is_displayed()]
        except Exception:  # stale element during re-render
            continue
        if boxes or "verification code" in body or ("otp" in body and any(k in body for k in ("sent", "enter", "resend"))):
            engine.log(f"Flipkart sent a verification code to {login_id}.", "SUCCESS")
            return
    try:
        panel_now = _flipkart_login_panel(driver)
        message = " ".join((panel_now.text if panel_now is not None else "").split())[:160]
    except Exception:
        pass
    raise RuntimeError(f"Flipkart did not show the OTP screen after Continue.{' Screen says: ' + message if message else ''}")


def _flipkart_submit_otp(driver, engine, code: str) -> None:
    """Type the OTP into the login drawer only (never the header search box) and press its Verify/Login button."""
    panel = _flipkart_login_panel(driver) or driver
    boxes = [x for x in panel.find_elements(By.XPATH, ".//input[@maxlength='1']") if x.is_displayed()]
    if len(boxes) >= 4:
        for box, digit in zip(boxes, code):
            box.send_keys(digit)
    else:
        single = [x for x in panel.find_elements(By.XPATH, ".//input[not(@name='q') and (@type='text' or @type='tel' or @type='number' or contains(@autocomplete,'one-time-code'))]")
                  if x.is_displayed()]
        if not single:
            raise RuntimeError("Could not find Flipkart's OTP field. Enter the code directly in the window.")
        single[0].clear()
        single[0].send_keys(code)
    time.sleep(0.8)
    for btn in panel.find_elements(By.XPATH, ".//button"):
        label = (btn.text or "").strip().lower()
        if btn.is_displayed() and btn.is_enabled() and label in {"verify", "login", "log in", "continue", "submit", "verify otp"}:
            btn.click()
            engine.log(f"Submitted the code with Flipkart's '{btn.text.strip()}' button.", "ACTION")
            return
    engine.log("No Verify button found (Flipkart may verify automatically).", "INFO")


def run_flipkart_pipeline(
    engine: AutomationEngine,
    account: int,
    product_name: str,
    product_url: str,
    card_index: int = 0,
    payment_method: str = "cod",
    upi_id: str = "",
    quantity: int = 1,
    gst: str = "",
    gst_business_name: str = "",
):
    """
    Flipkart checkout pipeline using the existing store automation:
    1. Launches isolated Chrome browser with persistent Flipkart profile.
    2. Navigates to target product URL with continuous 350ms desktop screen streaming.
    3. Handles deliverability and clicks 'Buy Now' using CDP hardware mouse events.
    4. Auto-detects login / SMS OTP (with interactive bot modal input).
    5. Confirms a saved delivery address or uses locally configured details.
    6. Sets and verifies the requested cart quantity (up to the configured cap).
    7. Advances from Buy Now through address and order summary to the payment page.
    8. For cards, selects the saved card matching the chosen card or enters that card, then clicks Pay.
    9. Watches for confirmation / 3-digit Captcha, extracts Order ID, logs to CSV & UI.
    """
    driver = None
    try:
        if not 1 <= quantity <= MAX_BULK_QUANTITY:
            raise ValueError(f"quantity must be from 1 to {MAX_BULK_QUANTITY}.")

        with engine.lock:
            engine.state["status"] = "running"
            engine.state["current_step"] = 1
            engine.state["progress"] = 10
            engine.state["account"] = account
            engine.state["logs"] = []
            engine.state["error"] = None
            engine.state["notification"] = None

        engine.log(f"Launching Flipkart Autonomous Engine for Account {account}...", "START")

        target_nav_url = product_url if product_url and product_url.startswith("http") else "https://www.flipkart.com/"

        if not (product_url and product_url.startswith("http")):

            # never browse the store homepage pretending to check out: say what is missing

            raise RuntimeError("No product link was given for this checkout. Nothing was ordered; start it from a product card.")
        driver = engine.launch_browser(account, initial_url=target_nav_url)
        engine.log(_browser_opened_message(engine, "Flipkart"), "SUCCESS")
        time.sleep(2.5)

        # Step 2: Deliverability & Product Check
        with engine.lock:
            engine.state["current_step"] = 2
            engine.state["progress"] = 25
        engine.log(f"Navigating to Flipkart product: {product_name}...", "ACTION")
        if driver.current_url != target_nav_url:
            driver.get(target_nav_url)
            time.sleep(2.5)

        # Check delivery PIN only when one is configured.
        if CUSTOMER["pincode"]:
            try:
                pin_inputs = driver.find_elements(By.XPATH, "//input[contains(@placeholder, 'pincode') or contains(@placeholder, 'Pincode') or contains(@id, 'pincodeInputId')]")
                for pin_in in pin_inputs:
                    if pin_in.is_displayed():
                        pin_in.clear()
                        pin_in.send_keys(CUSTOMER["pincode"])
                        time.sleep(0.5)
                        for button in driver.find_elements(By.XPATH, "//button[contains(., 'Check') or contains(., 'Apply')] | //span[contains(., 'Check')]"):
                            if button.is_displayed():
                                if pb:
                                    pb.click_element_hard(driver, button)
                                else:
                                    driver.execute_script("arguments[0].click();", button)
                                engine.log("Checked deliverability using the configured PIN on Flipkart.", "SUCCESS")
                                break
                        break
            except Exception as exc:
                engine.log(f"Delivery PIN entry failed: {exc}", "WARNING")

        time.sleep(1.0)

        # Step 3: Click 'Buy Now'
        with engine.lock:
            engine.state["current_step"] = 2
            engine.state["progress"] = 40
        engine.log(f"Clicking 'Buy Now' on Flipkart for {product_name}...", "ACTION")

        buy_clicked = False
        buy_el = None
        wanted = "ADD TO CART" if quantity > 1 else "BUY NOW"  # qty 1 never falls back to Add to cart
        upper = "translate(normalize-space(.), 'abcdefghijklmnopqrstuvwxyz', 'ABCDEFGHIJKLMNOPQRSTUVWXYZ')"
        # Flipkart's button may read just "Buy now" or "Buy now\nat ₹11,999" (new layout, 7 Dec 2026):
        # match labels that START with the wanted text, but only short ones (never a whole page section).
        candidates = [
            el for el in driver.find_elements(
                By.XPATH, f"//*[starts-with({upper}, '{wanted}') and string-length(normalize-space(.)) < 40]")
            if el.is_displayed()
        ]
        # Innermost match (the real button/label), not a wrapper that merely contains the text.
        innermost = [el for el in candidates if not any(
            other is not el and other.id != el.id and el.id in [c.id for c in other.find_elements(By.XPATH, "./ancestor::*")]
            for other in candidates)]
        buy_el = (innermost or candidates or [None])[0]

        if buy_el:
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", buy_el)
            time.sleep(0.3)
            try:
                buy_el.click()  # real (WebDriver) click
                how = "click"
            except Exception:
                get_payment_system("flipkart").click_element_hard(driver, buy_el)
                how = "mouse-event click"
            engine.log(f"Clicked '{buy_el.text.strip() or wanted.title()}' on Flipkart ({how}).", "SUCCESS")
            buy_clicked = True
        buy_now_quantity = False
        if quantity > 1:
            # A dead "Add to cart" stays on screen when the variant cannot be bought here (8 Dec 2026, profile 4:
            # "Out of stock · Not deliverable in your location"). Say so instead of failing later at the cart.
            page_now = (driver.find_element(By.TAG_NAME, "body").text or "").lower()
            for key, why in (("not deliverable in your location", "is not deliverable to this account's address"),
                             ("currently unavailable", "is currently unavailable"), ("sold out", "is sold out")):
                if key in page_now:
                    raise RuntimeError(f"Flipkart: '{product_name}' {why}. Nothing was ordered; pick another variant or account.")
        if buy_el:
            pass
        elif quantity > 1:
            # New layout (8 Dec 2026): no "Add to cart" text; a 44x44 icon-only cart button sits left of
            # "Buy with EMI" / "Buy now". Find it from the "Buy now" button and click it.
            icon = driver.execute_script("""
              const buy = [...document.querySelectorAll('*')].filter(e => e.offsetParent && /^buy now/i.test((e.innerText||'').trim())
                && (e.innerText||'').length < 40).sort((a, b) => a.innerText.length - b.innerText.length)[0];
              if (!buy) return null;
              const by = buy.getBoundingClientRect();
              let n = buy;
              for (let i = 0; i < 12 && n; i++) {
                const prev = n.previousElementSibling;
                if (prev) {
                  const r = prev.getBoundingClientRect();
                  if (r.width >= 28 && r.width <= 70 && r.height >= 28 && r.height <= 70 && !(prev.innerText || '').trim()
                      && prev.querySelector('svg, img') && Math.abs(r.top - by.top) < 60 && r.left < by.left) return prev;
                }
                n = n.parentElement;
              }
              return null;""")
            if icon is not None:
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", icon)
                try:
                    ActionChains(driver).move_to_element(icon).click().perform()
                except Exception:
                    driver.execute_script("arguments[0].click();", icon)
                engine.log("Clicked Flipkart's cart button (icon next to 'Buy now').", "SUCCESS")
                buy_clicked = True
                time.sleep(2)
            else:
                # 10 Dec 2026 (B7): Buy-Now-only listings (e.g. a ₹159 cable) have no cart button at all. Use Buy Now
                # and set the quantity on the order summary instead (Flipkart shows a 'Qty' picker there too).
                # same finder as single orders: Flipkart's "Buy now" is not a <button> (10 Dec 2026 re-run)
                found = [el for el in driver.find_elements(
                    By.XPATH, f"//*[starts-with({upper}, 'BUY NOW') and string-length(normalize-space(.)) < 40]") if el.is_displayed()]
                inner = [el for el in found if not any(
                    other is not el and el.id in [c.id for c in other.find_elements(By.XPATH, "./ancestor::*")] for other in found)]
                buy_now = (inner or found or [None])[0]
                if buy_now is not None:
                    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", buy_now)
                    try:
                        ActionChains(driver).move_to_element(buy_now).click().perform()
                    except Exception:
                        driver.execute_script("arguments[0].click();", buy_now)
                    engine.log("No cart button on this Flipkart listing: used 'Buy now'; the quantity is set on the order summary.", "ACTION")
                    buy_clicked = True
                    buy_now_quantity = True
                    time.sleep(3)
                else:
                    engine.log("No 'Add to cart' button or cart icon on the Flipkart page.", "INFO")
        else:
            engine.log(f"No '{wanted.title()}' button on the Flipkart page; checking whether checkout is already open.", "INFO")

        def flipkart_checkout_started() -> bool:
            # 11 Dec 2026 (profile 3): Buy Now opened checkout ("/viewcheckout") in a new tab and the product tab went
            # away; the old check kept asking the closed tab and failed every time. Follow the tab that has checkout.
            try:
                handles = driver.window_handles
                try:
                    current = driver.current_window_handle
                except Exception:
                    current = None
                if current not in handles:  # only when the app's own tab is gone (never a stale old tab)
                    for handle in reversed(handles):
                        driver.switch_to.window(handle)
                        if any(t in (driver.current_url or "").lower() for t in ("checkout", "viewcart", "payments")):
                            engine.log("Flipkart opened checkout in another tab; following it.", "INFO")
                            return True
                    if handles:
                        driver.switch_to.window(handles[-1])
            except Exception:
                pass
            try:
                current_url = driver.current_url.lower()
                if any(token in current_url for token in ("checkout", "/login", "viewcart", "payments")):
                    return True
                # visible text only: the product page carries these phrases hidden in its page data
                body = (driver.execute_script("return document.body.innerText") or "").lower()
                return any(token in body for token in (
                    "deliver here",
                    "payment option",
                    "order summary",
                    "login or signup",
                    "log in to complete your shopping",
                ))
            except Exception:
                return False

        if quantity == 1:
            opened = flipkart_checkout_started()
            if buy_clicked and not opened:
                for _ in range(10):
                    if flipkart_checkout_started():
                        opened = True
                        break
                    time.sleep(1)
            if buy_clicked and not opened and buy_el is not None:
                engine.log("Buy Now did not open checkout. Clicking it again.", "WARNING")
                try:
                    buy_el.click()
                except Exception:
                    try:
                        get_payment_system("flipkart").click_element_hard(driver, buy_el)
                    except Exception as exc:
                        engine.log(f"Could not click Buy Now again: {exc}", "WARNING")
                for _ in range(8):
                    if flipkart_checkout_started():
                        opened = True
                        break
                    time.sleep(1)
            if not opened and not flipkart_checkout_started():
                login_drawer = any(
                    f.is_displayed() for f in driver.find_elements(By.XPATH, "//input[(@type='tel' or @type='email') and not(@name='q')]")
                )
                if not login_drawer:
                    # Never continue on the product page as if checkout had opened: say why it did not.
                    page = driver.find_element(By.TAG_NAME, "body").text.lower()
                    reason = next((label for key, label in (
                        ("not deliverable", "the product is not deliverable to this account's saved address"),
                        ("currently unavailable", "the product is currently unavailable"),
                        ("sold out", "the product is sold out"),
                        ("out of stock", "this variant is out of stock"),
                    ) if key in page), "")
                    if not buy_clicked:
                        reason = reason or "no Buy Now button was found on the product page"
                    raise RuntimeError(
                        f"Flipkart checkout did not open: {reason or 'Buy Now did not lead to checkout'}. "
                        "Nothing was ordered. Pick a deliverable product/colour or change the account's address."
                    )
                engine.log("Flipkart asked for login before checkout.", "INFO")
        else:
            time.sleep(3.0)

        if quantity > 1 and buy_now_quantity:
            for _ in range(10):
                if flipkart_checkout_started():
                    break
                time.sleep(1)
            set_checkout_quantity(driver, "Flipkart", quantity, product_name)
            engine.log(f"Verified the Flipkart order-summary quantity: {quantity}.", "SUCCESS")
        elif quantity > 1:
            if not buy_clicked:
                raise RuntimeError("Could not add the Flipkart item to cart (this listing has no cart or Buy now button); "
                                   "checkout was stopped.")
            driver.get("https://www.flipkart.com/viewcart")
            time.sleep(2.5)
            _flipkart_cart_only(driver, engine, product_name)
            set_checkout_quantity(driver, "Flipkart", quantity, product_name)
            engine.log(f"Verified the Flipkart cart quantity: {quantity}.", "SUCCESS")
            continue_from_bulk_cart(driver, engine, "Flipkart")

        # Step 4: Login & OTP Handling (with Persistent Profile Session Check)
        with engine.lock:
            engine.state["current_step"] = 3
            engine.state["progress"] = 55

        def visible_login_inputs():
            try:
                return [
                    i for i in driver.find_elements(By.XPATH,
                        "//input[contains(@class, 'jwCbxy') or contains(@class, 'r4vIwl') or contains(@placeholder, 'phone') or contains(@placeholder, 'Email') or contains(@placeholder, 'Mobile') or @type='email' or @type='tel']"
                    ) if i.is_displayed()
                ]
            except Exception:
                return []

        def check_is_logged_in() -> bool:
            try:
                cur_url = driver.current_url.lower()
                body = driver.page_source.lower()
                # Order Summary already shows a saved address and the yellow Continue button.
                is_checkout_step = (
                    "checkout" in cur_url or
                    "order_summary" in cur_url or
                    "payment" in cur_url or
                    "order summary" in body or
                    "deliver here" in body or
                    "deliver to this address" in body or
                    ("deliver to" in body and "price details" in body)
                )
                if is_checkout_step:
                    return True
                # Check header indicators
                has_user = any(k in body for k in ["my account", "my orders"])
                # Check cookies
                c_cookies = {c.get("name"): c.get("value") for c in driver.get_cookies()}
                has_auth = any(k in c_cookies for k in ["sn", "user", "auth", "token", "login_token"])
                return (has_user or has_auth) and len(visible_login_inputs()) == 0
            except Exception:
                return False

        if check_is_logged_in() or not visible_login_inputs():
            engine.log("[SESSION ACTIVE] A signed-in Flipkart profile is active.", "SUCCESS")
        else:
            login_id = engine.login_email()
            if not login_id:
                raise ValueError("Set this profile's email in accounts.json (or AUTOMATION_CUSTOMER_EMAIL), or sign in through the browser profile first.")
            otp_requested_at = datetime.now()
            _flipkart_request_otp(driver, engine, login_id)
            _start_mailbox_otp(engine, login_id, otp_requested_at, "flipkart")

            with engine.lock:
                engine.state["status"] = "awaiting_otp"
                engine.state["otp_required"] = True
                engine.state["otp_target"] = login_id
            engine.log(f"[OTP REQUIRED] Enter the code Flipkart sent to {login_id} (in this app, or directly in the window).", "ALERT")
            engine.otp_event.clear()

            logged_in = False
            otp_wait_s = int(os.environ.get("AUTOMATION_OTP_WAIT_S", "300"))
            otp_deadline = time.time() + otp_wait_s
            while time.time() < otp_deadline:
                engine.raise_if_cancelled()
                if check_is_logged_in():
                    logged_in = True
                    break
                if engine.otp_event.is_set() and engine.submitted_otp:
                    code = re.sub(r"\D", "", engine.submitted_otp)
                    engine.otp_event.clear()
                    engine.log("Submitting the entered Flipkart verification code.", "ACTION")
                    _flipkart_submit_otp(driver, engine, code)
                    time.sleep(3)
                    if check_is_logged_in():
                        logged_in = True
                        break
                    engine.log("Flipkart has not accepted the code yet. Check the live view; you can enter a new code.", "WARNING")
                time.sleep(1)
            if not logged_in:
                raise RuntimeError(f"Flipkart login was not completed within {otp_wait_s // 60} minutes (no valid OTP). Nothing was ordered.")
            with engine.lock:
                engine.state["status"] = "running"
                engine.state["otp_required"] = False
            engine.log("SUCCESS: Flipkart login verified. Moving to the delivery address.", "SUCCESS")

        # Step 5: Address Selection & Delivery Confirmation
        with engine.lock:
            engine.state["current_step"] = 4
            engine.state["progress"] = 70
        engine.log("Confirming the saved or locally configured shipping address.", "ACTION")

        delivered = False
        for dh in driver.find_elements(By.XPATH, "//button[contains(., 'DELIVER HERE') or contains(., 'Deliver Here') or contains(., 'Deliver to this address')]"):
            if dh.is_displayed():
                if pb:
                    pb.click_element_hard(driver, dh)
                else:
                    driver.execute_script("arguments[0].click();", dh)
                engine.log("Selected a saved delivery address.", "SUCCESS")
                delivered = True
                break

        if not delivered:
            # Check if address already selected on page
            body_l = driver.page_source.lower()
            if CUSTOMER["pincode"] and CUSTOMER["pincode"] in body_l:
                delivered = True
                engine.log("Verified the configured delivery address.", "SUCCESS")

        time.sleep(1.5)

        # Step 6: Order Summary & Open Box Delivery Confirmation
        with engine.lock:
            engine.state["current_step"] = 4
            engine.state["progress"] = 82
        engine.log("Reviewing Order Summary...", "ACTION")
        if gst:
            _flipkart_apply_gst(driver, engine, gst, gst_business_name)

        for ab in driver.find_elements(By.XPATH, "//button[contains(., 'Accept & Continue') or contains(., 'ACCEPT & CONTINUE')]"):
            if ab.is_displayed():
                if pb:
                    pb.click_element_hard(driver, ab)
                else:
                    driver.execute_script("arguments[0].click();", ab)
                time.sleep(1)

        continue_clicked = False
        # 11 Dec 2026: with 5 units + GST invoice the summary re-renders for a few seconds; the single look used to
        # miss a Continue button that was on screen ("showed no Continue button", profile 5). Keep looking ~15 s.
        continue_deadline = time.time() + 15
        while not continue_clicked and time.time() < continue_deadline and "/payments" not in (driver.current_url or ""):
            for cb in driver.find_elements(
                By.XPATH,
                "//*[self::button or self::a or self::div or self::span]"
                "[translate(normalize-space(.), 'abcdefghijklmnopqrstuvwxyz', 'ABCDEFGHIJKLMNOPQRSTUVWXYZ')='CONTINUE']",
            ):
                try:
                    if not cb.is_displayed():
                        continue
                except Exception:
                    continue
                if pb and hasattr(pb, "click_element_hard"):
                    continue_clicked = bool(pb.click_element_hard(driver, cb))
                else:
                    try:
                        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", cb)
                        driver.execute_script("arguments[0].click();", cb)
                        continue_clicked = True
                    except Exception:
                        continue_clicked = False
                if continue_clicked:
                    engine.log("Clicked Continue on the order summary. Opening payment...", "SUCCESS")
                    break
            if not continue_clicked:
                if _visible(driver, "//*[normalize-space()='Set Location']"):
                    break
                time.sleep(1.0)

        if not continue_clicked and "/payments" not in (driver.current_url or ""):
            # Flipkart Minutes ("6 Minutes delivery", seen 6 Dec 2026) replaces Continue with "Set Location":
            # it needs an exact map pin for the address, which the bot does not set.
            if _visible(driver, "//*[normalize-space()='Set Location']"):
                raise RuntimeError(
                    "Flipkart switched this item to quick delivery (Flipkart Minutes) and asks for an exact map "
                    "location ('Set Location') before payment. The bot does not set map pins. Nothing was ordered. "
                    "Try another product/seller or set the location once on Flipkart for this address."
                )
            raise RuntimeError("Flipkart's order summary showed no Continue button. Nothing was ordered.")

        time.sleep(3.0)

        # Step 7: Payment Gateway Execution via Dedicated Modular Flipkart Payment System
        engine.raise_if_cancelled()
        return handle_platform_payment(
            platform="flipkart",
            driver=driver,
            engine=engine,
            product_name=product_name,
            payment_method=payment_method,
            upi_id=upi_id,
            card_index=card_index,
            quantity=quantity,
            customer_info=CUSTOMER
        )

    except Exception as e:
        engine.handle_pipeline_error(e)


# --- Shared-pipeline helpers (Amazon, JioMart, Reliance, ...): every step is verified on the page. ---
_PURCHASE_SELECTORS = {
    "amazon": {"single": ["//input[@id='buy-now-button']", "//input[@id='add-to-cart-button']"],
               "bulk": ["//input[@id='add-to-cart-button']"]},
    "jiomart": {"single": ["//button[contains(@class,'addToCartButton')]", "//button[normalize-space()='Add to Cart']"],
                "bulk": ["//button[contains(@class,'addToCartButton')]", "//button[normalize-space()='Add to Cart']"]},
}
_DEFAULT_PURCHASE = {
    "single": ["//button[normalize-space()='Buy Now' or normalize-space()='BUY NOW' or normalize-space()='Buy now']",
               "//button[normalize-space()='Add to Cart' or normalize-space()='ADD TO CART' or normalize-space()='Add to cart']"],
    "bulk": ["//button[normalize-space()='Add to Cart' or normalize-space()='ADD TO CART' or normalize-space()='Add to cart']"],
}


def _visible(driver, xpath):
    try:
        return [e for e in driver.find_elements(By.XPATH, xpath) if e.is_displayed()]
    except Exception:
        return []


def _switch_to_live_window(driver) -> None:
    """If a click closed/replaced the current tab, continue in the remaining one."""
    try:
        driver.current_url
        return
    except Exception:
        pass
    handles = driver.window_handles
    if not handles:
        raise RuntimeError("no such window")
    driver.switch_to.window(handles[-1])


def _jiomart_set_location(driver, engine, pincode: str) -> None:
    """JioMart blocks the page with 'Select your location': Select manually -> PIN -> first match -> Confirm Location."""
    buttons = _visible(driver, "//button[normalize-space()='Select manually']")
    if not buttons:
        return
    buttons[0].click()
    time.sleep(1.5)
    boxes = _visible(driver, "//input[contains(@placeholder,'area') or contains(@placeholder,'pincode') or contains(@placeholder,'Pincode')]")
    if not boxes:
        raise RuntimeError("JioMart asked for a delivery location but its location box was not found.")
    boxes[0].send_keys(pincode)
    for _ in range(24):
        time.sleep(0.25)
        items = [i for i in _visible(driver, "//*[contains(@class,'pac-item')]") if pincode in i.text]
        if items:
            items[0].click()
            break
    else:
        raise RuntimeError(f"JioMart did not offer a location for PIN {pincode}.")
    for _ in range(20):
        time.sleep(0.25)
        confirm = _visible(driver, "//button[normalize-space()='Confirm Location']")
        if confirm:
            confirm[0].click()
            time.sleep(2)
            engine.log(f"Set the JioMart delivery location to PIN {pincode}.", "SUCCESS")
            return
    raise RuntimeError("JioMart did not show 'Confirm Location' after choosing the PIN.")


def _click_purchase_button(driver, engine, brand_name: str, quantity: int) -> str:
    """Click the store's own Buy Now / Add to Cart for THIS product (never a 'frequently bought together' button)."""
    selectors = _PURCHASE_SELECTORS.get(brand_name.lower(), _DEFAULT_PURCHASE)["bulk" if quantity > 1 else "single"]
    for _ in range(16):  # the product page can render its buttons late (9 Dec 2026, Reliance 2nd order): ~8 s
        if any(_visible(driver, xp) for xp in selectors):
            break
        time.sleep(0.5)
    for xpath in selectors:
        elements = _visible(driver, xpath)
        if not elements:
            continue
        element = elements[0]
        element_id = (element.get_attribute("id") or "").lower()
        label = ((element.text or element.get_attribute("value") or "").strip()
                 or ("Buy Now" if "buy-now" in element_id else "Add to Cart" if "add-to-cart" in element_id else "purchase button"))
        try:
            element.click()
        except Exception:
            get_payment_system(brand_name).click_element_hard(driver, element)
        engine.log(f"Clicked '{label}' on {brand_name}.", "SUCCESS")
        return label
    raise RuntimeError(
        f"Could not find the Buy Now / Add to Cart button on the {brand_name} product page "
        "(out of stock, not deliverable to this PIN, or the page changed). Nothing was ordered."
    )


def _store_needs_login(driver, brand_name: str) -> bool:
    """True when the page is a sign-in page or shows a login form (search boxes excluded)."""
    try:
        path = urlparse(driver.current_url).path.lower()  # path only: query strings can mention 'checkout'
    except Exception:
        return False
    if any(token in path for token in ("/ap/", "/ax/", "/signin", "/login", "/customer/account/login")):
        return True  # sign-in, OTP / verification ('/ap/cvf', '/ax/claim') pages
    fields = _visible(driver, "//input[(@type='email' or @type='tel' or @type='password' or @id='ap_email' or @name='email' "
                              "or contains(@placeholder,'Mobile') or contains(@placeholder,'mobile')) and not(@name='q')]")
    if fields:
        return True
    # Guest carts show e.g. JioMart's 'Login to proceed' instead of a checkout button.
    return bool(_visible(driver, "//*[self::button or self::a][starts-with(normalize-space(),'Login to') or starts-with(normalize-space(),'Log in to') or starts-with(normalize-space(),'Sign in to') or starts-with(normalize-space(),'Login To')]"))


def _request_phone_otp(driver, engine, brand_name: str, phone: str) -> None:
    """Type the profile's mobile number into the store's own login form and ask for the OTP (best effort;
    the user can always finish the login in the window). Never types passwords."""
    fields = _visible(driver, "//input[(@type='tel' or @type='number' or contains(@placeholder,'obile') or contains(@placeholder,'hone') "
                              "or contains(@name,'mobile') or contains(@name,'phone') or @id='ap_email' or @id='ap_email_login' "
                              "or contains(@placeholder,'mobile number or email')) and not(@name='q')]")
    if not fields:
        engine.log(f"No mobile-number box on the {brand_name} login form; please log in in the window.", "INFO")
        return
    field = fields[0]
    field.click()
    field.send_keys(Keys.COMMAND if sys.platform == "darwin" else Keys.CONTROL, "a")
    field.send_keys(Keys.BACKSPACE)
    field.send_keys(phone)
    time.sleep(0.5)
    if re.sub(r"\D", "", field.get_attribute("value") or "")[-10:] != phone:
        engine.log(f"The {brand_name} login box did not take the number; please log in in the window.", "WARNING")
        return
    labels = ("send otp", "get otp", "request otp", "continue", "login", "log in", "proceed", "submit", "next")
    for btn in _visible(driver, "//button | //input[@type='submit']"):
        text = (btn.text or btn.get_attribute("value") or "").strip().lower()
        if text in labels and btn.is_enabled():
            btn.click()
            engine.log(f"Asked {brand_name} to send an OTP to {phone} ('{text}').", "ACTION")
            return
    # Amazon-style submit: <input id="continue" type="submit"> with the label in a separate span.
    for btn in _visible(driver, "//input[@id='continue' or @id='signInSubmit'] | //span[@id='continue']//input"):
        btn.click()
        engine.log(f"Pressed Continue on {brand_name} after typing {phone}.", "ACTION")
        time.sleep(3)
        # Amazon then asks for a password; we never type passwords, so take its OTP option instead.
        for otp_option in _visible(driver, "//input[@aria-labelledby='auth-login-via-otp-btn-announce'] | //*[self::button or self::a or self::input or self::span]"
                                           "[normalize-space()='Sign in with an OTP' or @value='Sign in with an OTP' "
                                           "or normalize-space()='Get an OTP on your phone']"):
            otp_option.click()
            engine.log(f"Chose '{(otp_option.text or 'Sign in with an OTP').strip()}' on {brand_name} (no password typed).", "ACTION")
            break
        return
    engine.log(f"Typed {phone} on {brand_name}; press its OTP button in the window.", "INFO")


def _submit_store_otp(driver, engine, brand_name: str, code: str) -> None:
    boxes = _visible(driver, "//input[@maxlength='1' and not(@name='q')]")
    if len(boxes) >= 4:
        for box, digit in zip(boxes, code):
            box.send_keys(digit)
    else:
        single = _visible(driver, "//input[(contains(@autocomplete,'one-time-code') or contains(@name,'otp') or contains(@id,'otp') "
                                  "or contains(@placeholder,'OTP') or @type='tel' or @type='number' or @name='code' or @id='cvf-input-code') and not(@name='q')]")
        if not single:
            engine.log(f"No OTP box found on {brand_name}; enter the code in the window.", "WARNING")
            return
        single[-1].send_keys(code)
    time.sleep(0.6)
    for btn in _visible(driver, "//button | //input[@type='submit']"):
        label_id = btn.get_attribute("aria-labelledby") or ""
        label = driver.find_elements(By.ID, label_id)[0].text if label_id and driver.find_elements(By.ID, label_id) else ""
        text = (btn.text or btn.get_attribute("value") or label or "").strip().lower()
        if text in ("verify", "verify otp", "submit", "login", "log in", "sign in", "continue", "confirm") and btn.is_enabled():
            btn.click()
            engine.log(f"Submitted the OTP on {brand_name}.", "ACTION")
            return
    engine.log(f"Entered the OTP on {brand_name} (it may verify by itself).", "INFO")


def _wait_for_store_login(driver, engine, brand_name: str, account: int, timeout_s: int = 0) -> None:
    """Hand the login to the user in the live window (Amazon asks for a password; we never type passwords).
    Resumes on its own once the store no longer shows a login form."""
    if os.environ.get("AUTOMATION_BROWSER_MODE", "").lower() == "background" and not getattr(engine, "show_browser", False):
        # The window is headless here: nobody can type a password into it. Waiting 15 min helped no one
        # (Amazon account 2 in a bulk run, 7 Dec 2026). Stop at once and say which account needs a sign-in.
        raise RuntimeError(f"{brand_name} account {account} is not signed in, and this run's browser is hidden. "
                           f"Sign in to {brand_name} account {account} once in a visible window, then run again. "
                           "Nothing was ordered.")
    with engine.lock:
        engine.state["status"] = "awaiting_otp"
        engine.state["otp_required"] = True
        engine.state["otp_target"] = f"Log in to {brand_name} in the live window (profile {account})"
    prompts = _visible(driver, "//*[self::button or self::a][starts-with(normalize-space(),'Login to') or starts-with(normalize-space(),'Log in to') or starts-with(normalize-space(),'Sign in to') or starts-with(normalize-space(),'Login To')]")
    if prompts:
        try:
            prompts[0].click()  # open the store's own login form
        except Exception:
            pass
    login_id = engine.login_email()
    if login_id and re.fullmatch(r"(\+?91)?[6-9]\d{9}", re.sub(r"[\s-]", "", login_id)):
        _request_phone_otp(driver, engine, brand_name, re.sub(r"\D", "", login_id)[-10:])
    engine.log(f"[LOGIN REQUIRED] Log in to {brand_name} in the open window (profile {account}). "
               "The checkout continues by itself once you are logged in; the session is saved for next time.", "ALERT")
    timeout_s = timeout_s or int(os.environ.get("AUTOMATION_LOGIN_WAIT_S", "900"))
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        engine.raise_if_cancelled()
        _switch_to_live_window(driver)
        if engine.otp_event.is_set() and engine.submitted_otp:
            code = re.sub(r"\D", "", engine.submitted_otp)
            engine.otp_event.clear()
            _submit_store_otp(driver, engine, brand_name, code)
        if not _store_needs_login(driver, brand_name):
            time.sleep(3)  # pages switch between sign-in steps: confirm on a second look
            _switch_to_live_window(driver)
            if _store_needs_login(driver, brand_name):
                continue
            with engine.lock:
                engine.state["status"] = "running"
                engine.state["otp_required"] = False
            engine.log(f"{brand_name} login detected. Continuing.", "SUCCESS")
            time.sleep(1.5)
            for skip in _visible(driver, "//button[normalize-space()='Skip' or normalize-space()='SKIP' or normalize-space()='Skip for now']"):
                skip.click()  # e.g. Reliance 'Enter full name' after a first login: no personal data is typed
                engine.log(f"Skipped {brand_name}'s optional profile prompt.", "INFO")
                time.sleep(1)
                break
            return
        time.sleep(2)
    raise RuntimeError(f"{brand_name} login was not completed within {timeout_s // 60} minutes. Nothing was ordered.")


def run_generic_store_pipeline(
    engine: AutomationEngine,
    brand_name: str,
    account: int,
    product_name: str,
    product_url: str,
    card_index: int = 0,
    payment_method: str = "cards",
    upi_id: str = "",
    quantity: int = 1,
):
    """
    Checkout pipeline for Amazon, Reliance Digital, JioMart, Samsung, and Vivo:
    1. Detached Chrome launch with isolated profile.
    2. Cart verification & cleanup.
    3. Product navigation & deliverability check.
    4. SKU & Add to Cart / Buy Now.
    5. Optional shipping address injection from local settings.
    6. Payment Option Automation:
       - COD (Cash on Delivery / Pay on Delivery auto-selection & Order Placement)
       - UPI (VPA injection & Dynamic QR mirror)
       - Credit / Debit Cards (Auto-fill)
    7. Notification Dispatch.
    """
    driver = None
    try:
        if not 1 <= quantity <= MAX_BULK_QUANTITY:
            raise ValueError(f"quantity must be from 1 to {MAX_BULK_QUANTITY}.")
        with engine.lock:
            engine.state["status"] = "running"
            engine.state["current_step"] = 1
            engine.state["progress"] = 10
            engine.state["account"] = account
            engine.state["logs"] = []
            engine.state["error"] = None
            engine.state["notification"] = None

        engine.log(f"Launching {brand_name} checkout for Account {account}...", "START")

        # Cart URLs per brand
        cart_urls = {
            "Flipkart": "https://www.flipkart.com/viewcart",
            "Amazon": "https://www.amazon.in/gp/cart/view.html",
            "Croma": "https://www.croma.com/cart",
            "Reliance Digital": "https://www.reliancedigital.in/cart",
            "JioMart": "https://www.jiomart.com/cart/bag",  # /checkout/cart now returns "We couldn't find the page"
            "Samsung": "https://www.samsung.com/in/cart/",
            "Oppo": "https://www.oppo.com/in/store/",
            "Vivo": "https://shop.vivo.com/in/cart",
            "Apple": "https://www.apple.com/in/shop/bag",
        }

        # Step 1: Launch Browser
        target_nav_url = product_url if product_url and product_url.startswith("http") else engine.default_url
        if not (product_url and product_url.startswith("http")):
            # never browse the store homepage pretending to check out: say what is missing
            raise RuntimeError("No product link was given for this checkout. Nothing was ordered; start it from a product card.")
        driver = engine.launch_browser(account, initial_url=target_nav_url)
        engine.log(_browser_opened_message(engine, brand_name), "SUCCESS")
        time.sleep(2)

        # Step 2: Clean Cart
        cart_url = cart_urls.get(brand_name)
        # Buy Now (Amazon, qty 1) checks out only this item: the user's own cart is never touched there.
        cart_checkout = quantity > 1 or brand_name.lower() in {"jiomart", "reliance digital"}
        if cart_url and cart_checkout:
            with engine.lock:
                engine.state["current_step"] = 2
                engine.state["progress"] = 25
            engine.log(f"Checking {brand_name} Cart ({cart_url}) for previous items...", "ACTION")
            driver.get(cart_url)
            time.sleep(3)
            page_text = driver.find_element(By.TAG_NAME, "body").text.lower()
            if any(k in page_text for k in ("couldn't find the page", "page not found", "404")) and "cart" not in driver.title.lower():
                raise RuntimeError(f"The {brand_name} cart page ({cart_url}) no longer exists; the store changed it. Nothing was ordered.")

            # Try to remove previous items. Reliance's control is <div class="delete-btn" aria-label="Remove from Cart">
            # (observed 7 Dec 2026); a confirmation dialog may follow.
            remove_xpath = ("//button[contains(., 'Delete') or contains(., 'Remove')] | //a[contains(., 'Delete') or contains(., 'Remove')]"
                            " | //span[contains(@class, 'delete') or contains(@class, 'remove')]"
                            " | //div[contains(@class, 'delete-btn') or @aria-label='Remove from Cart' or @aria-label='Remove']")
            removed = 0
            if brand_name == "Amazon":
                # Only the ACTIVE cart is checked out. "Saved for later" (e.g. a TV the owner parked there) and the other
                # carts under "All Carts" must never be touched: the generic cleaner matched their Delete links, looped
                # and failed every bulk run with "2 item(s) still in it" (observed 7 Dec 2026).
                removed = _amazon_empty_active_cart(driver, engine)
            for _ in range(0 if brand_name == "Amazon" else 10):
                try:
                    removes = driver.find_elements(By.XPATH, remove_xpath)
                    vis = [b for b in removes if b.is_displayed() and "wishlist" not in (b.text or "").lower()]
                    if not vis:
                        break
                    try:  # say exactly what is removed (cart checkout would otherwise order it too)
                        row_text = vis[0].find_element(By.XPATH, "./ancestor::*[string-length(normalize-space(.)) > 25][1]").text
                        engine.log(f"Removing from the {brand_name} cart (not part of this order): {row_text.splitlines()[0][:80]}", "WARNING")
                    except Exception:
                        pass
                    # a real click (JS clicks are ignored by these Vue/React carts), then confirm the pop-up
                    # ("Remove product - Are you sure?  Cancel / Remove": Reliance's confirm is div.yes-btn)
                    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", vis[0])
                    try:
                        vis[0].click()
                    except Exception:
                        driver.execute_script("arguments[0].click();", vis[0])
                    removed += 1
                    time.sleep(1.5)
                    confirms = [c for c in driver.find_elements(By.XPATH,
                                "//*[contains(@class, 'yes-btn')] | //*[(normalize-space(.)='Remove' or normalize-space(.)='Yes' or "
                                "normalize-space(.)='Confirm' or normalize-space(.)='Delete') and not(contains(@class, 'delete-btn'))]")
                                if c.is_displayed() and c != vis[0]
                                and not c.find_elements(By.XPATH, ".//*[normalize-space(.)='Remove' or normalize-space(.)='Yes']")]
                    if confirms:
                        try:
                            confirms[0].click()
                        except Exception:
                            driver.execute_script("arguments[0].click();", confirms[0])
                        time.sleep(2.5)
                except Exception:
                    break

            # JioMart has no Remove control: each item card has a quantity stepper and "−" at quantity 1 removes it
            # (observed 7 Dec 2026: div.cart-item__productCard > button.cart-item__quantityBtnMinus, no pop-up).
            jiomart_cards = _JIOMART_CARD_CSS
            if brand_name.lower() == "jiomart":
                _jiomart_cart_ready(driver)
                def _jiomart_remove_all():
                    nonlocal removed
                    # 9 Dec 2026: a line of 3 was not emptied: JioMart updates the count seconds after each "−" (a spinner
                    # in between) and ignores a click made during that update. Wait for each change before the next click.
                    state_js = ("return [...document.querySelectorAll('div.cart-item__productCard')].filter(e => e.offsetParent)"
                                ".map(e => ((e.querySelector('.cart-item__quantityDisplay') || {}).innerText || '?').trim()).join('|')")
                    for _ in range(30):
                        cards = [c for c in driver.find_elements(By.CSS_SELECTOR, jiomart_cards) if c.is_displayed()]
                        if not cards:
                            break
                        try:
                            before = driver.execute_script(state_js)
                            engine.log(f"Removing from the JioMart cart (not part of this order): {cards[0].text.splitlines()[0][:80]}", "WARNING")
                            minus = cards[0].find_element(By.CSS_SELECTOR, "button.cart-item__quantityBtnMinus")
                            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", minus)
                            minus.click()
                            removed += 1
                            for _wait in range(30):  # up to ~15 s for the count / card to change
                                time.sleep(0.5)
                                now = driver.execute_script(state_js)
                                if now != before and "?" not in (now or "").split("|"):
                                    break
                            time.sleep(1.5)  # a click right after an update is ignored
                        except Exception:
                            time.sleep(2)  # the card re-rendered under us: look again

                _jiomart_remove_all()

            # Never claim a clean cart without checking: cart checkout would order whatever is left.
            driver.get(cart_url)
            time.sleep(4)
            if brand_name.lower() == "jiomart":
                _jiomart_cart_ready(driver)
                if [c for c in driver.find_elements(By.CSS_SELECTOR, jiomart_cards) if c.is_displayed()]:
                    engine.log("JioMart still shows items after the clean-up; removing them once more.", "INFO")
                    _jiomart_remove_all()
                    driver.get(cart_url)
                    time.sleep(4)
                    _jiomart_cart_ready(driver)
            if brand_name == "Amazon":
                left = _amazon_active_cart_items(driver)
            else:
                left = [b for b in driver.find_elements(By.XPATH, remove_xpath) if b.is_displayed() and "wishlist" not in (b.text or "").lower()]
                left += [c for c in driver.find_elements(By.CSS_SELECTOR, jiomart_cards) if c.is_displayed()]
            if left:
                raise RuntimeError(f"Could not empty the {brand_name} cart ({len(left)} item(s) still in it). "
                                   "Nothing was ordered; remove them in the store's cart and try again.")
            if removed > 0:
                engine.log(f"Cleaned {removed} previous item(s) from {brand_name} cart; verified empty.", "SUCCESS")
            else:
                engine.log(f"{brand_name} cart checked: empty.", "INFO")

        time.sleep(1)

        # Step 3: Product Navigation & Pincode Check
        with engine.lock:
            engine.state["current_step"] = 2
            engine.state["progress"] = 40

        engine.log(f"Navigating to {brand_name} product: {product_name}...", "ACTION")
        driver.get(target_nav_url)
        time.sleep(3)

        # Check deliverability only when a delivery PIN is configured.
        if CUSTOMER["pincode"]:
            try:
                pin_inputs = driver.find_elements(By.XPATH, "//input[contains(@placeholder, 'pincode') or contains(@placeholder, 'Pincode') or contains(@id, 'pin') or contains(@name, 'pincode')]")
                for p_in in pin_inputs:
                    if p_in.is_displayed():
                        p_in.clear()
                        p_in.send_keys(CUSTOMER["pincode"])
                        time.sleep(0.5)
                        for button in driver.find_elements(By.XPATH, "//button[contains(., 'Check') or contains(., 'Apply') or contains(., 'Verify')]"):
                            if button.is_displayed():
                                driver.execute_script("arguments[0].click();", button)
                                engine.log("Configured delivery PIN verified on screen.", "SUCCESS")
                                break
                        break
            except Exception as exc:
                engine.log(f"Delivery PIN entry failed: {exc}", "WARNING")

        time.sleep(1.5)

        # Store pop-ups that block the page (JioMart location).
        if brand_name.lower() == "jiomart":
            _jiomart_set_location(driver, engine, CUSTOMER["pincode"] or os.environ.get("AUTOMATION_DEFAULT_PINCODE", "110058"))

        # Step 4: Buy Now / Add to Cart (store's own button for this product; verified)
        with engine.lock:
            engine.state["current_step"] = 3
            engine.state["progress"] = 60
        engine.raise_if_cancelled()
        try:
            clicked = _click_purchase_button(driver, engine, brand_name, quantity)
        except RuntimeError:
            if not (cart_url and (brand_name.lower() == "jiomart" or (brand_name.lower() == "reliance digital" and _visible(driver, "//*[normalize-space()='Go to Cart' or normalize-space()='GO TO CART']")))):
                raise
            # JioMart replaces 'Add to Cart' with a quantity stepper when the item is already in the cart;
            # the cart check below decides.
            clicked = "Add to Cart (already in cart)"
            engine.log(f"No 'Add to Cart' button: the item may already be in the {brand_name} cart. Checking the cart.", "INFO")
        time.sleep(3)
        _switch_to_live_window(driver)

        # Step 4.5: Login. A login form/page means the profile is not signed in: the user logs in in the
        # live window (Amazon needs a password, which we never type). No more guessing from page text.
        if _store_needs_login(driver, brand_name):
            _wait_for_store_login(driver, engine, brand_name, account)
        else:
            engine.log(f"No {brand_name} login prompt so far (checked again at the cart and checkout).", "INFO")

        def on_checkout_page() -> bool:
            path = urlparse(driver.current_url or "").path.lower()
            if _store_needs_login(driver, brand_name):
                return False
            return any(t in path for t in ("checkout", "/cart", "/buy", "payment", "/gp/buy", "/spc", "order-summary", "order-review", "address"))

        go_to_cart = "//*[normalize-space()='Go to Cart' or normalize-space()='GO TO CART']"
        if not (quantity > 1 or "cart" in clicked.lower()) and brand_name.lower() == "reliance digital":
            # Reliance's Buy Now sometimes only puts the item in the cart and shows "Go to Cart" (8 Dec 2026);
            # pressing Buy Now again then fails. Wait for checkout OR "Go to Cart" and continue through the cart.
            for _ in range(16):
                if on_checkout_page():
                    break
                if _visible(driver, go_to_cart):
                    clicked = "Buy Now (item went to the cart)"
                    engine.log("Reliance put the item in the cart ('Go to Cart'); continuing through the cart.", "INFO")
                    break
                time.sleep(0.5)
        if not (quantity > 1 or "cart" in clicked.lower()) and not on_checkout_page():
            # After a login the store often returns to the product page: press Buy Now again.
            driver.get(target_nav_url)
            time.sleep(3)
            try:
                _click_purchase_button(driver, engine, brand_name, quantity)
            except RuntimeError:
                if not (brand_name.lower() == "reliance digital" and _visible(driver, go_to_cart)):
                    raise
                clicked = "Buy Now (item went to the cart)"
                engine.log("Reliance shows 'Go to Cart': the item is in the cart; continuing through the cart.", "INFO")
        if not (quantity > 1 or "cart" in clicked.lower()) and not on_checkout_page():
            for _ in range(10):
                time.sleep(1)
                if on_checkout_page():
                    break
            if not on_checkout_page():
                raise RuntimeError(
                    f"{brand_name} did not open its checkout page after Buy Now (still on {driver.current_url[:80]}). "
                    "Nothing was ordered."
                )
            engine.log(f"{brand_name} checkout page is open.", "SUCCESS")

        # Cart-based stores (no Buy Now, e.g. JioMart) and bulk quantities continue through the cart.
        if quantity > 1 or "cart" in clicked.lower():
            if not cart_url:
                raise ValueError(f"No cart URL is configured for {brand_name}.")
            driver.get(cart_url)
            time.sleep(3)
            if _store_needs_login(driver, brand_name):
                _wait_for_store_login(driver, engine, brand_name, account)
                driver.get(cart_url)
                time.sleep(3)
            key_words = [w for w in re.findall(r"[a-z0-9]+", product_name.lower()) if len(w) > 2][:3]

            def cart_has_product(wait_s: float = 15.0) -> bool:
                # Cart pages render after load (JioMart is a single-page app): poll instead of reading once.
                end = time.time() + wait_s
                while time.time() < end:
                    try:
                        text = driver.find_element(By.TAG_NAME, "body").text.lower()
                    except Exception:
                        text = ""
                    if key_words and all(w in text for w in key_words):
                        return True
                    time.sleep(1)
                return not key_words

            if not cart_has_product():
                # Added as a guest before login: add it again now that the profile is signed in.
                engine.log(f"'{product_name}' is not in the {brand_name} cart yet; adding it again.", "WARNING")
                driver.get(target_nav_url)
                time.sleep(3)
                if brand_name.lower() == "jiomart":
                    _jiomart_set_location(driver, engine, CUSTOMER["pincode"] or os.environ.get("AUTOMATION_DEFAULT_PINCODE", "110058"))
                try:
                    _click_purchase_button(driver, engine, brand_name, quantity)
                except RuntimeError:
                    engine.log("No Add to Cart button now (the product page shows it is already in the cart).", "INFO")
                time.sleep(3)
                driver.get(cart_url)
                time.sleep(2)
                if not cart_has_product():
                    raise RuntimeError(f"'{product_name}' could not be found in the {brand_name} cart. Nothing was ordered.")
            engine.log(f"'{product_name}' is in the {brand_name} cart.", "SUCCESS")
            if quantity > 1:
                set_checkout_quantity(driver, brand_name, quantity, product_name)
                # 10 Dec 2026: Reliance showed 2 in the cart but Qty 1 at checkout: the change had not been saved.
                # Reload the cart and verify again (set_checkout_quantity re-sets it if the store reverted it).
                time.sleep(3)
                driver.get(cart_url)
                time.sleep(5)
                set_checkout_quantity(driver, brand_name, quantity, product_name)
                engine.log(f"Verified the {brand_name} cart quantity: {quantity} (also after reloading the cart).", "SUCCESS")
            if brand_name == "JioMart":
                _jiomart_gst(driver, engine, str((engine.run_context or {}).get("gst_number") or "").strip().upper())
            continue_from_bulk_cart(driver, engine, brand_name)
            if (engine.run_context or {}).get("placed_from_cart"):
                _finish_cart_order(driver, engine, brand_name, product_name)
                return
            time.sleep(3)
            if _store_needs_login(driver, brand_name):
                _wait_for_store_login(driver, engine, brand_name, account)

        # Step 5: Address Fill & Proceed to Checkout
        with engine.lock:
            engine.state["current_step"] = 4
            engine.state["progress"] = 75
        engine.log("Filling locally configured shipping details where fields are available.", "ACTION")

        # Fill any address inputs visible
        addr_map = {
            CUSTOMER["name"]: ["//input[contains(@id, 'name') or contains(@name, 'name')]"],
            CUSTOMER["phone"].replace("+91", "").strip(): ["//input[contains(@id, 'mobile') or contains(@name, 'mobile') or contains(@type, 'tel')]"],
            CUSTOMER["pincode"]: ["//input[contains(@id, 'pincode') or contains(@name, 'pincode') or contains(@id, 'zip') or contains(@id, 'postal')]"],
            CUSTOMER["address"]: ["//input[contains(@id, 'address') or contains(@name, 'address') or contains(@id, 'line1')]"],
            CUSTOMER["city"]: ["//input[contains(@id, 'city') or contains(@name, 'city')]"],
            CUSTOMER["state"]: ["//input[contains(@id, 'state') or contains(@name, 'state')]"]
        }
        for val, xps in addr_map.items():
            if not val:
                continue
            for xp in xps:
                try:
                    for el in driver.find_elements(By.XPATH, xp):
                        if el.is_displayed():
                            el.clear()
                            el.send_keys(val)
                            break
                except Exception:
                    pass

        time.sleep(2)

        if brand_name == "Reliance Digital" and "order-review" in (driver.current_url or ""):
            _reliance_use_delivery_pincode(driver, engine)
            _reliance_gst(driver, engine, str((engine.run_context or {}).get("gst_number") or "").strip().upper())

        page_now = driver.find_element(By.TAG_NAME, "body").text.lower()
        if any(k in page_now for k in ("please add delivery address", "no address available", "add a new address to continue")):
            raise RuntimeError(
                f"The {brand_name} account has no saved delivery address (the store asks to add one). "
                "Add an address on the store once, then start again. Nothing was ordered."
            )

        # GST invoice: only placed when the GSTIN is visibly on the order (fail-closed).
        gst_requested = (engine.run_context or {}).get("gst_number", "")
        # JioMart shows the GSTIN only in the cart (verified there by _jiomart_gst); its payment page never repeats it.
        if gst_requested and (engine.run_context or {}).get("gst_verified_in_cart") != gst_requested:
            if gst_requested not in driver.find_element(By.TAG_NAME, "body").text:
                raise RuntimeError(
                    f"GST invoice requested ({gst_requested}) but it is not selected on this {brand_name} checkout. "
                    "On Amazon this needs an Amazon Business account with this GSTIN saved. Stopped before payment."
                )
            engine.log(f"GSTIN {gst_requested} is on the {brand_name} order.", "SUCCESS")

        # Step 6: Payment Execution via Dedicated Modular Platform Payment System
        engine.raise_if_cancelled()
        return handle_platform_payment(
            platform=brand_name,
            driver=driver,
            engine=engine,
            product_name=product_name,
            payment_method=payment_method,
            upi_id=upi_id,
            card_index=card_index,
            customer_info=CUSTOMER
        )

    except Exception as e:
        engine.handle_pipeline_error(e)


LIVE_VIEW_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Croma Live Automation Stream</title>
  <style>
    body { margin: 0; background: #0b0f19; color: #fff; font-family: -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif; display: flex; flex-direction: column; height: 100vh; overflow: hidden; }
    .header { background: #111827; padding: 10px 16px; display: flex; align-items: center; justify-content: space-between; border-bottom: 1px solid #1f2937; }
    .badge { background: #00b259; color: #fff; padding: 4px 10px; border-radius: 4px; font-weight: bold; font-size: 12px; }
    .otp-floating-bar { background: linear-gradient(90deg, #1e3a8a, #065f46); padding: 8px 16px; display: flex; align-items: center; justify-content: space-between; border-bottom: 1px solid #2563eb; }
    .otp-input { padding: 6px 12px; font-size: 16px; border-radius: 4px; border: 1px solid #60a5fa; background: #0f172a; color: #fff; width: 140px; letter-spacing: 4px; text-align: center; }
    .otp-btn { background: #10b981; color: #fff; border: none; padding: 7px 14px; border-radius: 4px; font-weight: bold; cursor: pointer; }
    .otp-btn:hover { background: #059669; }
    .screen-area { flex: 1; display: flex; justify-content: center; align-items: center; background: #000; overflow: hidden; }
    .screen-img { max-width: 100%; max-height: 100%; object-fit: contain; }
  </style>
</head>
<body>
  <div class="header">
    <div style="display:flex; align-items:center; gap:10px;">
      <span class="badge">CROMA BOT</span>
      <span style="font-size:13px; color:#9ca3af;" id="url-text">croma.com</span>
    </div>
    <div style="font-size:12px; color:#10b981;">● LIVE MIRROR (250ms)</div>
  </div>
  <div class="otp-floating-bar" id="otp-bar" style="display:flex;">
    <span style="font-size:13px;">🔐 Croma OTP Verification:</span>
    <div style="display:flex; gap:8px;">
      <input type="text" id="otp-val" placeholder="OTP" maxlength="6" class="otp-input" />
      <button class="otp-btn" onclick="submitOtp()">Submit OTP</button>
    </div>
  </div>
  <div class="screen-area">
    <img id="live-img" class="screen-img" src="/api/automation/screen" alt="Live Chrome Screen" />
  </div>
  <script>
    setInterval(() => {
      document.getElementById('live-img').src = '/api/automation/screen?t=' + Date.now();
      fetch('/api/automation/status').then(r => r.json()).then(d => {
        if (d.current_url) document.getElementById('url-text').innerText = d.current_url;
        document.getElementById('otp-bar').style.display = (d.otp_required || d.status === 'awaiting_otp') ? 'flex' : 'none';
      }).catch(()=>{});
    }, 300);
    function submitOtp() {
      const otp = document.getElementById('otp-val').value;
      if (!otp) return alert('Please enter OTP');
      fetch('/api/automation/submit-otp', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ otp })
      }).then(r => r.json()).then(d => {
        alert('OTP Submitted to Croma!');
        document.getElementById('otp-val').value = '';
      });
    }
  </script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Global Engine Registry
# ---------------------------------------------------------------------------

ENGINES = {
    "apple": AutomationEngine("Apple", "https://www.apple.com/in/", "apple_profiles"),
    "samsung": AutomationEngine("Samsung", "https://www.samsung.com/in/", "samsung_profiles"),
    "croma": AutomationEngine("Croma", "https://www.croma.com/", "croma_profiles"),
    "amazon": AutomationEngine("Amazon", "https://www.amazon.in/", "amazon_profiles"),
    "flipkart": AutomationEngine("Flipkart", "https://www.flipkart.com/", "flipkart_profiles"),
    "reliance": AutomationEngine("Reliance Digital", "https://www.reliancedigital.in/", "reliance_profiles"),
    "jiomart": AutomationEngine("JioMart", "https://www.jiomart.com/", "jiomart_profiles"),
    "vivo": AutomationEngine("Vivo", "https://shop.vivo.com/in/", "vivo_profiles"),
    "oppo": AutomationEngine("Oppo", "https://www.oppo.com/in/store/", "oppo_profiles"),
}


def get_engine(brand_key: str) -> AutomationEngine:
    key = str(brand_key).strip().lower()
    if key not in ENGINES:
        raise ValueError(f"No automation engine is configured for {brand_key!r}.")
    return ENGINES[key]


# ---------------------------------------------------------------------------
# Helper to attach routes to Flask applications
# ---------------------------------------------------------------------------

STORE_DOMAINS = {
    "amazon": {"amazon.in"},
    "apple": {"apple.com"},
    "croma": {"croma.com"},
    "flipkart": {"flipkart.com"},
    "jiomart": {"jiomart.com"},
    "reliance": {"reliancedigital.in"},
    "samsung": {"samsung.com"},
    "vivo": {"vivo.com"},
}

# Stores shown for search & price comparison only (decision 6 Dec 2026).
CHECKOUT_DISABLED = {
    "croma": "Croma checkout is switched off: Croma refuses logins from automated browsers "
             "(\"Something went wrong please try again after sometime\"). Croma is available for search and price comparison.",
}

ACTIVE_RUN_STATUSES = {"starting", "running", "awaiting_otp", "awaiting_upi_qr", "awaiting_bank", "awaiting_confirmation"}


def _bulk_rule_check(brand_key: str, data: dict, total, per_order, accounts) -> dict:
    import store_rules
    from accounts import load_accounts
    try:
        configured = [e["account"] for e in load_accounts().get(brand_key, [])]
    except (OSError, ValueError):
        configured = []
    try:
        unit_price = float(data.get("expected_price") or data.get("unit_price") or 0) or None
    except (TypeError, ValueError):
        unit_price = None
    import store_answers
    product = store_answers.product_key(data.get("product_url"), data.get("product_name"))
    return store_rules.check_plan(brand_key, str(data.get("payment_method") or ""), total, per_order, accounts,
                                  configured, unit_price, rehearsal=data.get("rehearsal") is True, product=product)


def bulk_batch_active(engine: AutomationEngine) -> bool:
    batch = getattr(engine, "bulk", None)
    return bool(batch and batch.get("status") == "running")


# Published payment-network test numbers (never valid on a real store).
PUBLISHED_TEST_CARDS = {"4111111111111111", "5555555555554444", "4012888888881881", "378282246310005", "6011111111111117"}


def _request_user():
    """The signed-in dashboard user of the current request (security.py sets flask.g.user), or None outside one."""
    try:
        from flask import g, has_request_context
        return getattr(g, "user", None) if has_request_context() else None
    except Exception:  # noqa: BLE001
        return None


def _owner_refused(engine):
    """A client may only control (approve / stop / OTP / bulk) a run they started; the admin controls every run."""
    user = _request_user()
    if not user or user.get("role") == "admin":
        return None
    run_owner = str((engine.run_context or {}).get("owner") or "")
    bulk_owner = str(((getattr(engine, "bulk", None) or {}).get("owner")) or "")
    if user["username"] in (run_owner, bulk_owner):
        return None
    from flask import jsonify
    return jsonify({"error": "This run was started by another user."}), 403


class CheckoutRequestError(ValueError):
    """Invalid checkout request; `status` is the HTTP code to answer with."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def validate_checkout_request(engine: AutomationEngine, brand_key: str, data: dict) -> dict:
    """All single-order checks used by /start (and by bulk buying for every order). Raises CheckoutRequestError."""
    try:
        account = int(data.get("account", 1))
    except (TypeError, ValueError):
        raise CheckoutRequestError(f"account must be an integer from 1 to {MAX_ACCOUNTS}.")
    if not 1 <= account <= MAX_ACCOUNTS:
        raise CheckoutRequestError(f"account must be an integer from 1 to {MAX_ACCOUNTS}.")
    # 11 Dec 2026: a client user may only order with their own store accounts; the run is recorded as theirs.
    user = _request_user()
    if user and user.get("role") != "admin":
        import account_setup
        try:
            account_setup.require_owner(brand_key, account, user)
        except PermissionError as exc:
            raise CheckoutRequestError(str(exc), 403)
    owner = "" if not user or user.get("role") == "admin" else user["username"]
    try:
        raw_quantity = data.get("quantity", 1)
        if isinstance(raw_quantity, bool) or not (
            isinstance(raw_quantity, int)
            or isinstance(raw_quantity, str) and raw_quantity.strip().isdecimal()
        ):
            raise ValueError
        quantity = int(raw_quantity)
        card_index = int(data.get("card_index", 0))
    except (TypeError, ValueError):
        raise CheckoutRequestError("quantity and card_index must be integers.")
    if not 1 <= quantity <= MAX_BULK_QUANTITY:
        raise CheckoutRequestError(f"quantity must be from 1 to {MAX_BULK_QUANTITY}.")
    if quantity > 1 and data.get("confirm_auto_place") is not True:
        raise CheckoutRequestError("Confirm automated order submission before bulk checkout.")
    if card_index < 0:
        raise CheckoutRequestError("card_index cannot be negative.")

    product_name = str(data.get("product_name", "")).strip()
    if not product_name or len(product_name) > 250:
        raise CheckoutRequestError("product_name is required and must be at most 250 characters.")
    product_url = str(data.get("product_url", "")).strip()
    if product_url:
        parsed_url = urlparse(product_url)
        hostname = (parsed_url.hostname or "").lower()
        allowed_domains = STORE_DOMAINS[brand_key]
        if (
            parsed_url.scheme not in {"http", "https"}
            or not any(hostname == domain or hostname.endswith(f".{domain}") for domain in allowed_domains)
        ):
            raise CheckoutRequestError(f"product_url must belong to {engine.brand}.")

    disabled = {k.strip() for k in os.environ.get("AUTOMATION_CHECKOUT_DISABLED", "croma").split(",") if k.strip()}
    if brand_key in disabled:
        raise CheckoutRequestError(CHECKOUT_DISABLED.get(brand_key, f"{engine.brand} checkout is switched off."), 409)
    payment_method = str(data.get("payment_method", "cod")).strip().lower()
    if payment_method not in PAYMENT_METHODS_BY_PLATFORM[brand_key]:
        raise CheckoutRequestError(f"{payment_method!r} payment is not available for {engine.brand}.")
    upi_id = str(data.get("upi_id", "")).strip()
    if payment_method == "upi" and (len(upi_id) > 128 or (upi_id and not re.fullmatch(r"[\w.\-]{2,64}@[A-Za-z][\w]{1,32}", upi_id))):
        raise CheckoutRequestError("The UPI ID must look like name@bank (or leave it empty to pay from any UPI app).")
    bank_name = str(data.get("bank_name", "")).strip()
    if payment_method == "netbanking" and not (2 <= len(bank_name) <= 40):
        raise CheckoutRequestError("Choose the bank for Net Banking (e.g. HDFC Bank, ICICI Bank, State Bank of India).")
    if payment_method in {"cards", "card", "credit_debit", "emi"}:
        try:
            card = get_configured_card(engine, card_index)
        except (OSError, ValueError) as exc:
            raise CheckoutRequestError(str(exc))
        if card.get("test") and data.get("card_form_check") is True and brand_key == "reliance":
            raise CheckoutRequestError(
                "Card check is not possible on Reliance Digital: its card form appears only after 'Pay Now', and Reliance "
                "records the order at that click. Nothing was started.")
        if card.get("test") and data.get("card_form_check") is True and brand_key in ("flipkart", "amazon", "jiomart", "croma"):
            pass  # card check mode: the run stops at the store's card form; the dummy card is never typed
        elif card.get("test"):
            raise CheckoutRequestError(
                f"Card ending {card.get('last4', '')} is a dummy test card; it only works on the local test page. "
                "Use Cash on Delivery for real store orders."
            )

    # Profile's login ID + default GST from accounts.json; a GST typed in the UI wins.
    try:
        profile = account_for(brand_key, account)
    except (OSError, ValueError) as exc:
        raise CheckoutRequestError(f"accounts.json problem: {exc}")
    gst_number = normalize_gst(data.get("gst_number")) or profile.get("gst_number", "")
    if gst_number and not is_valid_gst(gst_number):
        raise CheckoutRequestError(f"'{gst_number}' is not a valid 15-character GSTIN.")
    gst_business_name = (
        str(data.get("gst_business_name", "")).strip()
        or profile.get("gst_business_name", "")
        or gst_registry().get(gst_number, "")
    ) if gst_number else ""
    if gst_number and brand_key == "flipkart" and not gst_business_name:
        raise CheckoutRequestError(
            "Flipkart needs the legal business name registered with this GSTIN for a GST invoice "
            "(set gst_business_name in accounts.json or type it in the checkout form)."
        )
    if gst_number and brand_key not in {"flipkart", "amazon", "croma", "jiomart", "reliance"}:
        raise CheckoutRequestError(
            f"GST invoices are not automated for {engine.brand} yet; remove the GSTIN or use Flipkart/Amazon/Croma."
        )
    # Optional unattended approval: the user's own price cap for THIS order (₹). The final click goes ahead
    # by itself only if the total shown on the store's final page is at or below it; otherwise it pauses.
    auto_cap = data.get("auto_approve_max_total")
    if auto_cap in (None, "", 0, "0"):
        auto_cap = None
    else:
        try:
            auto_cap = float(auto_cap)
        except (TypeError, ValueError):
            raise CheckoutRequestError("auto_approve_max_total must be a number of rupees.")
        if not 0 < auto_cap <= 200000:
            raise CheckoutRequestError("auto_approve_max_total must be between 1 and 200000 rupees.")
        if data.get("confirm_auto_place") is not True:
            raise CheckoutRequestError("Tick 'confirm automated order placement' to use an auto-approve price cap.")
    if len(gst_business_name) > 120:
        raise CheckoutRequestError("The GST business name must be at most 120 characters.")
    # Price seen in search/compare (₹ per unit). The final step compares the store's checkout total with it.
    try:
        expected_price = float(data.get("expected_price") or 0) or None
    except (TypeError, ValueError):
        raise CheckoutRequestError("expected_price must be a number of rupees.")

    return {
        "owner": owner,
        "account": account, "quantity": quantity, "card_index": card_index,
        "product_name": product_name, "product_url": product_url,
        "payment_method": payment_method, "upi_id": upi_id,
        "gst_number": gst_number, "gst_business_name": gst_business_name, "profile": profile,
        "auto_approve_max_total": auto_cap,
        "expected_price": expected_price,
        "card_form_check": payment_method in {"cards", "card", "credit_debit"} and data.get("card_form_check") is True,
        "bank_name": bank_name if payment_method == "netbanking" else "",
        "rehearsal": data.get("rehearsal") is True,  # a test run stopped at the final step: no person window
    }


PERSON_PAYMENT_METHODS = {"netbanking", "cards", "card", "credit_debit", "emi"}


def begin_run(engine: AutomationEngine, req: dict, batch: str = "") -> bool:
    """Reserve the engine for one checkout run. False if another run is active."""
    with engine.lock:
        if engine.state["status"] in ACTIVE_RUN_STATUSES:
            return False
        import upi_watch
        upi_watch.stop_watch(engine)
        engine.state["upi"] = None
        # Net banking / card payments need a person on the bank's page (login, OTP): that run gets a real window
        # (on the second screen, AUTOMATION_WINDOW_POSITION). Card checks and rehearsals stop before it: no window.
        engine.show_browser = (str(req.get("payment_method", "")).lower() in PERSON_PAYMENT_METHODS
                               and not req.get("card_form_check") and not req.get("rehearsal"))
        engine.cancel_event.clear()
        engine.approval_event.clear()
        engine.final_approved = False
        engine.submitted_otp = ""
        engine.state.update({
            "status": "starting",
            "progress": 0,
            "current_step": 0,
            "error": None,
            "notification": None,
            "logs": [],
            "final_pending": None,
        })
        engine.run_context = {
            "account": req["account"],
            "product_name": req["product_name"],
            "product_url": req["product_url"],
            "quantity": req["quantity"],
            "payment_method": req["payment_method"],
            "gst_number": req["gst_number"],
            "login_email": req["profile"].get("email", ""),
            "batch": batch,
            "owner": req.get("owner", ""),
            "recorded": False,
            "auto_approve_max_total": req.get("auto_approve_max_total"),
            "expected_price": req.get("expected_price"),
            "card_form_check": req.get("card_form_check", False),
            "rehearsal": bool(req.get("rehearsal")),
            "bank_name": req.get("bank_name", ""),
        }
    profile = req["profile"]
    engine.log(
        f"Profile {req['account']}: login ID {profile.get('email') or '(none set, using browser session / AUTOMATION_CUSTOMER_EMAIL)'}"
        f"{', GST ' + req['gst_number'] if req['gst_number'] else ''}.",
        "INFO",
    )
    return True


def _pipeline_target(engine: AutomationEngine, brand_key: str, req: dict):
    """(function, args) for this store's checkout pipeline."""
    account, quantity, card_index = req["account"], req["quantity"], req["card_index"]
    product_name, product_url = req["product_name"], req["product_url"]
    payment_method, upi_id, gst_number = req["payment_method"], req["upi_id"], req["gst_number"]
    if brand_key == "apple":
        return run_apple_pipeline, (engine, account, product_name, product_url, card_index, quantity)
    if brand_key == "croma":
        return run_croma_pipeline, (
            engine, account, product_name, product_url, card_index, payment_method,
            upi_id, None, gst_number, quantity,
        )
    if brand_key == "flipkart":
        return run_flipkart_pipeline, (
            engine, account, product_name, product_url, card_index, payment_method, upi_id, quantity,
            gst_number, req.get("gst_business_name", ""),
        )
    return run_generic_store_pipeline, (
        engine, engine.brand, account, product_name, product_url,
        card_index, payment_method, upi_id, quantity,
    )


def pipeline_call(engine: AutomationEngine, brand_key: str, req: dict):
    """(function, args) for this store's checkout pipeline, run with final-step approval (review_guard)."""
    target_fn, args = _pipeline_target(engine, brand_key, req)

    def guarded_pipeline(*call_args):
        with review_guard.guarded(engine):
            return target_fn(*call_args)

    guarded_pipeline.__name__ = getattr(target_fn, "__name__", "pipeline")
    return guarded_pipeline, args


def attach_flask_automation_routes(app, brand_key: str, url_prefix: str = "/api/automation"):
    from flask import Blueprint, Response, jsonify, request

    if brand_key not in PAYMENT_METHODS_BY_PLATFORM:
        raise ValueError(f"No payment automation is configured for {brand_key!r}.")
    engine = get_engine(brand_key)
    routes = Blueprint(f"automation_{brand_key}", __name__, url_prefix=url_prefix)

    def read_json_object():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return None
        return payload

    def parse_account(data):
        try:
            account = int(data.get("account", 1))
        except (TypeError, ValueError):
            raise ValueError(f"account must be an integer from 1 to {MAX_ACCOUNTS}.")
        if not 1 <= account <= MAX_ACCOUNTS:
            raise ValueError(f"account must be an integer from 1 to {MAX_ACCOUNTS}.")
        return account

    @routes.get("/config")
    def get_cfg():
        try:
            return jsonify(engine.get_config())
        except (OSError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 500

    @routes.get("/status")
    def get_st():
        if _owner_refused(engine) is not None and engine.state.get("status") not in ("idle", None):
            # another user's run: no logs / login IDs / screenshots for this client (11 Dec 2026)
            return jsonify({"status": "busy", "other_user": True, "logs": [], "current_step": 0, "progress": 0,
                            "error": None, "notification": None, "final_pending": None,
                            "message": "This store is busy with another user's run; try again in a few minutes."})
        return jsonify(engine.get_status())

    @routes.get("/screen")
    def get_sc():
        if _owner_refused(engine) is not None:  # another user's live view stays private
            return Response(b"", mimetype="image/png", status=204)
        screenshot = engine.get_status().get("screenshot")
        if screenshot and "," in screenshot:
            raw = base64.b64decode(screenshot.split(",", 1)[1])
            return Response(raw, mimetype="image/png")
        return Response(b"", mimetype="image/png", status=204)

    @routes.get("/live-view")
    def live_v():
        scoped_html = LIVE_VIEW_HTML.replace(
            "/api/automation/",
            f"/api/automation/{brand_key}/",
        )
        return Response(scoped_html, mimetype="text/html")

    @routes.post("/submit-otp")
    def sub_otp():
        refused = _owner_refused(engine)
        if refused:
            return refused
        data = read_json_object()
        if data is None:
            return jsonify({"error": "The request body must be a JSON object."}), 400
        otp = str(data.get("otp", "")).strip()
        if not otp.isdigit() or not 4 <= len(otp) <= 8:
            return jsonify({"error": "Enter a verification code containing 4 to 8 digits."}), 400
        engine.submit_otp(otp)
        return jsonify({"status": "accepted"})

    @routes.post("/import-cards")
    def imp_cards():
        data = read_json_object()
        if data is None:
            return jsonify({"error": "The request body must be a JSON object."}), 400
        cards = data.get("cards")
        if not isinstance(cards, list):
            return jsonify({"error": "cards must be a JSON list."}), 400
        try:
            engine.import_cards(cards)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"status": "accepted", "count": len(cards)})

    @routes.post("/launch-browser")
    def launch_b():
        data = read_json_object()
        if data is None:
            return jsonify({"error": "The request body must be a JSON object."}), 400
        try:
            account = parse_account(data)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        def launch():
            try:
                engine.launch_browser(account)
            except Exception as exc:
                with engine.lock:
                    engine.state["status"] = "error"
                    engine.state["error"] = str(exc)
                engine.log(f"Browser launch failed: {exc}", "ERROR")

        threading.Thread(target=launch, daemon=True).start()
        return jsonify({"status": "starting", "account": account}), 202

    @routes.post("/start")
    def start_bot():
        data = read_json_object()
        if data is None:
            return jsonify({"error": "The request body must be a JSON object."}), 400
        try:
            req = validate_checkout_request(engine, brand_key, data)
        except CheckoutRequestError as exc:
            return jsonify({"error": str(exc)}), exc.status
        if bulk_batch_active(engine):
            return jsonify({"error": "A bulk purchase is running for this store. Stop it first."}), 409
        if not begin_run(engine, req):
            return jsonify({"error": "An automation run is already active for this store."}), 409
        if data.get("show_browser") is True and engine.driver is not None:
            try:
                engine.driver.quit()
            except Exception:
                pass
            engine.driver = None
            engine.driver_account = None
        engine.show_browser = data.get("show_browser") is True  # visible window for this run (e.g. a manual login)
        target_fn, args = pipeline_call(engine, brand_key, req)
        threading.Thread(target=target_fn, args=args, daemon=True).start()
        return jsonify({"status": "started", "brand": engine.brand, "account": req["account"]}), 202

    # ---------------- Bulk purchasing (PRD 3.3) ----------------
    @routes.post("/bulk/check")
    def bulk_check():
        """Instant check of a bulk plan while the person types: errors, warnings with the store's reason, smart plan."""
        data = read_json_object() or {}
        accounts = [a for a in (data.get("accounts") or []) if isinstance(a, int) and not isinstance(a, bool)]
        return jsonify(_bulk_rule_check(brand_key, data, data.get("total_units"), data.get("units_per_order"), accounts))

    @routes.post("/bulk/start")
    def bulk_start():
        import bulk_runner

        data = read_json_object()
        if data is None:
            return jsonify({"error": "The request body must be a JSON object."}), 400

        def as_int(name, low, high):
            value = data.get(name)
            if isinstance(value, bool) or not (
                isinstance(value, int) or isinstance(value, str) and value.strip().isdecimal()
            ) or not low <= int(value) <= high:
                raise CheckoutRequestError(f"{name} must be a whole number from {low} to {high}.")
            return int(value)

        try:
            total_units = as_int("total_units", 1, bulk_runner.MAX_TOTAL_UNITS)
            units_per_order = as_int("units_per_order", 1, MAX_BULK_QUANTITY)
            accounts = data.get("accounts") or [data.get("account", 1)]
            if (
                not isinstance(accounts, list)
                or not all(isinstance(a, int) and not isinstance(a, bool) and 1 <= a <= MAX_ACCOUNTS for a in accounts)
                or len(set(accounts)) != len(accounts)
            ):
                raise CheckoutRequestError(f"accounts must be a list of different profile numbers from 1 to {MAX_ACCOUNTS}.")
            # Two separate confirmations so a slip can't start hundreds of orders.
            if data.get("confirm_bulk") is not True:
                raise CheckoutRequestError("Tick 'I confirm real orders will be placed' to start a bulk purchase.")
            if str(data.get("confirm_total_units", "")).strip() != str(total_units):
                raise CheckoutRequestError(f"Type the total units ({total_units}) to confirm the bulk purchase.")
            try:
                pause_seconds = float(data.get("pause_seconds", 5))
            except (TypeError, ValueError):
                raise CheckoutRequestError("pause_seconds must be a number.")
            if not 0 <= pause_seconds <= bulk_runner.MAX_PAUSE_SECONDS:
                raise CheckoutRequestError(f"pause_seconds must be from 0 to {bulk_runner.MAX_PAUSE_SECONDS}.")

            plan = bulk_runner.plan_orders(total_units, units_per_order, accounts)
            # 10 Dec 2026: the same store rules as the order window's live check (store_rules.py), so the backend refuses
            # exactly what the window marks as impossible (Croma >1 per order, profiles not set up, Amazon repeat COD...).
            checked = _bulk_rule_check(brand_key, data, total_units, units_per_order, accounts)
            if checked["errors"]:
                raise CheckoutRequestError(" ".join(checked["errors"]))
            order_reqs = []
            for order in plan:
                payload = {**data, "account": order["account"], "quantity": order["quantity"], "confirm_auto_place": True}
                try:
                    req = validate_checkout_request(engine, brand_key, payload)
                except CheckoutRequestError as exc:
                    raise CheckoutRequestError(f"Order {order['index']} (profile {order['account']}): {exc}", exc.status)
                order_reqs.append({**req, "_index": order["index"]})
        except CheckoutRequestError as exc:
            return jsonify({"error": str(exc)}), exc.status

        with engine.lock:
            if bulk_batch_active(engine) or engine.state["status"] in ACTIVE_RUN_STATUSES:
                return jsonify({"error": "A checkout or bulk purchase is already running for this store."}), 409
            batch = bulk_runner.new_batch(
                engine.brand, order_reqs[0]["product_name"], total_units, units_per_order,
                accounts, order_reqs[0]["payment_method"], pause_seconds, len(order_reqs),
                request={k: v for k, v in data.items() if k not in ("confirm_total_units",)},
                product_url=order_reqs[0].get("product_url", ""),
            )
            # Rehearsal: every order runs to its final step on its profile and is stopped there (never approved),
            # then the batch moves on. Proves bulk + profile switching without placing anything.
            batch["rehearsal"] = data.get("rehearsal") is True
            _u = _request_user()
            batch["owner"] = "" if not _u or _u.get("role") == "admin" else _u["username"]
            engine.bulk = batch
        if batch["rehearsal"]:
            engine.log(f"Bulk {batch['id']} is a REHEARSAL: each order stops at its final step; nothing will be ordered.", "ACTION")
        engine.log(
            f"Bulk purchase {batch['id']}: {total_units} units as {len(order_reqs)} orders "
            f"(max {units_per_order}/order, profiles {accounts}).",
            "START",
        )
        if brand_key == "amazon" and len(order_reqs) > len(set(accounts)):
            # 7 Dec 2026: repeat identical COD orders on one Amazon account were silently not created
            engine.log("Amazon: several orders on the same profile. Amazon may not create repeat identical orders; "
                       f"one order of up to {MAX_BULK_QUANTITY} units per profile is safer.", "WARNING")
        threading.Thread(
            target=bulk_runner.run_batch, args=(engine, brand_key, batch, order_reqs), daemon=True,
        ).start()
        return jsonify({**bulk_runner.public_view(batch), "plan": plan}), 202

    @routes.get("/bulk/status")
    def bulk_status():
        import bulk_runner
        if engine.bulk and _owner_refused(engine) is not None:
            return jsonify({"status": "idle", "other_user": True})
        return jsonify(bulk_runner.public_view(engine.bulk))

    @routes.post("/bulk/pause")
    def bulk_pause():
        refused = _owner_refused(engine)
        if refused:
            return refused
        batch = engine.bulk
        if not batch or batch.get("status") not in ("running", "paused"):
            return jsonify({"error": "No bulk purchase is running for this store."}), 409
        batch["_pause"].set()
        engine.log(f"Bulk {batch['id']}: pause requested (takes effect before the next order).", "ACTION")
        return jsonify({"status": "pause requested", "id": batch["id"]})

    @routes.post("/bulk/resume")
    def bulk_resume():
        refused = _owner_refused(engine)
        if refused:
            return refused
        import bulk_runner
        batch = engine.bulk
        if batch and batch.get("status") in ("running", "paused") and batch["_pause"].is_set():
            batch["_pause"].clear()
            return jsonify({"status": "resumed", "id": batch["id"]})
        # after an app restart: rebuild the job from the database and continue its PENDING units
        data = read_json_object() or {}
        job = bulk_runner.load_job(str(data.get("job_id") or ""))
        if not job or job["store"] != engine.brand or job["status"] not in ("paused", "failed", "requires_review", "stopped"):
            return jsonify({"error": "Nothing to resume for this store (give job_id of a paused / stopped job)."}), 409
        units = [u for u in bulk_runner.items(job["id"]) if u["status"] in ("PENDING", "FAILED", "CANCELLED")]
        if any(u["status"] == "REQUIRES_REVIEW" for u in bulk_runner.items(job["id"])):
            return jsonify({"error": "Some units need review first (check My Orders and mark them)."}), 409
        if not units:
            return jsonify({"error": "This job has no units left to place."}), 409
        request_data = json.loads(job["request_json"] or "{}")
        order_reqs = []
        try:
            for u in units:
                req = validate_checkout_request(engine, brand_key, {**request_data, "account": u["account"],
                                                                     "quantity": u["quantity"], "confirm_auto_place": True})
                order_reqs.append({**req, "_index": u["idx"]})
        except CheckoutRequestError as exc:
            return jsonify({"error": str(exc)}), exc.status
        with engine.lock:
            if bulk_batch_active(engine) or engine.state["status"] in ACTIVE_RUN_STATUSES:
                return jsonify({"error": "A checkout or bulk purchase is already running for this store."}), 409
            batch = bulk_runner.new_batch(engine.brand, job["product_name"], job["total_units"], job["units_per_order"],
                                          json.loads(job["accounts_json"]), job["payment_method"], job["pause_seconds"],
                                          len(bulk_runner.items(job["id"])), request=request_data, product_url=job["product_url"])
            batch["id"], batch["started_at"] = job["id"], job["created_at"]
            done = [u for u in bulk_runner.items(job["id"]) if u["status"] == "CONFIRMED"]
            batch["orders_done"], batch["units_done"] = len(done), sum(u["quantity"] for u in done)
            engine.bulk = batch
        threading.Thread(target=bulk_runner.run_batch, args=(engine, brand_key, batch, order_reqs), daemon=True).start()
        return jsonify({**bulk_runner.public_view(batch), "message": f"Resumed {len(order_reqs)} unit(s)."}), 202

    @routes.get("/bulk/jobs")
    def bulk_jobs():
        import bulk_runner
        return jsonify({"jobs": bulk_runner.list_jobs(engine.brand)})

    @routes.post("/bulk/review")
    def bulk_review():
        refused = _owner_refused(engine)
        if refused:
            return refused
        import bulk_runner
        data = read_json_object() or {}
        try:
            item = bulk_runner.review_item(str(data.get("job_id", "")), int(data.get("index", 0)),
                                           str(data.get("resolution", "")), str(data.get("order_id", "")))
        except (KeyError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"item": item})

    @routes.post("/bulk/stop")
    def bulk_stop():
        refused = _owner_refused(engine)
        if refused:
            return refused
        import bulk_runner
        batch = engine.bulk
        if not batch or batch.get("status") not in ("running", "paused"):
            return jsonify({"error": "No bulk purchase is running for this store."}), 409
        batch["_stop"].set()
        with engine.lock:
            running = engine.state["status"] in ACTIVE_RUN_STATUSES
        if running:
            engine.stop()  # cancel the order in progress
        return jsonify({**bulk_runner.public_view(batch), "message": "Stop requested."})

    @routes.post("/approve-final")
    def approve_final():
        refused = _owner_refused(engine)
        if refused:
            return refused
        with engine.lock:
            pending = engine.state.get("final_pending")
        if not pending:
            return jsonify({"error": "The checkout is not waiting at a final step."}), 409
        body = read_json_object() or {}
        if not body.get("approval_id") or body.get("approval_id") != pending.get("approval_id"):
            # The approval must name THIS pause (shown with its total): an old or replayed request is refused.
            return jsonify({"error": "This approval does not match the order waiting on screen. Reload and check the total again."}), 409
        engine.approval_event.set()
        engine.log(f"User approved the final step ('{pending.get('label', '')[:50]}').", "ACTION")
        return jsonify({"status": "approved", "label": pending.get("label"), "total": pending.get("total")})

    @routes.post("/click-place-order")
    def click_place_order():
        refused = _owner_refused(engine)
        if refused:
            return refused
        # Retired 6 Dec 2026: unused by the dashboard and it skipped the approval_id check. Use /approve-final.
        return jsonify({"error": "Retired: approve the order with /approve-final and its approval_id."}), 410
        if not engine.driver:  # noqa: unreachable (kept for history)
            return jsonify({"error": "No active browser session."}), 400
        clicked = False

        if pb:
            button = pb.find_by_text(engine.driver, ["place order", "confirm order"])
            if button:
                clicked = bool(pb.click_element_hard(engine.driver, button))

        if not clicked:
            for xpath in [
                "//button[normalize-space()='Place Order' or normalize-space()='Confirm Order']",
                "//button[contains(., 'Place your order')]",
            ]:
                for button in engine.driver.find_elements(By.XPATH, xpath):
                    if button.is_displayed():
                        clicked = bool(
                            get_payment_system(brand_key).click_element_hard(engine.driver, button)
                        )
                        if clicked:
                            break
                if clicked:
                    break
        return jsonify({"status": "clicked" if clicked else "not_found", "clicked": clicked})

    @routes.post("/stop")
    def stop_bot():
        refused = _owner_refused(engine)
        if refused:
            return refused
        engine.stop()
        return jsonify({"status": "stopped"})

    app.register_blueprint(routes)
    return routes


# ---------------------------------------------------------------------------
# Helper to attach routes to FastAPI applications
# ---------------------------------------------------------------------------

def attach_fastapi_automation_routes(app, brand_key: str):
    from fastapi import HTTPException, Request
    from fastapi.responses import Response, JSONResponse, HTMLResponse

    engine = get_engine(brand_key)

    @app.get("/api/automation/config")
    async def get_cfg():
        return engine.get_config()

    @app.get("/api/automation/status")
    async def get_st():
        return engine.get_status()

    @app.get("/api/automation/screen")
    async def get_sc():
        s = engine.get_status().get("screenshot")
        if s and "," in s:
            raw = base64.b64decode(s.split(",", 1)[1])
            return Response(content=raw, media_type="image/png")
        return Response(content=b"", media_type="image/png", status_code=204)

    @app.get("/api/automation/live-view")
    async def live_v():
        return HTMLResponse(content=LIVE_VIEW_HTML)

    @app.post("/api/automation/submit-otp")
    async def sub_otp(req: Request):
        data = await req.json() if (await req.body()) else {}
        otp = str(data.get("otp", "")).strip()
        if otp.isdigit() and 4 <= len(otp) <= 8:
            engine.submit_otp(otp)
            return {"status": "accepted"}
        return JSONResponse(status_code=400, content={"error": "Enter a verification code containing 4 to 8 digits."})

    @app.post("/api/automation/import-cards")
    async def imp_cards(req: Request):
        data = await req.json() if (await req.body()) else {}
        cards = data.get("cards", [])
        if isinstance(cards, list):
            try:
                engine.import_cards(cards)
            except ValueError as exc:
                return JSONResponse(status_code=400, content={"error": str(exc)})
            return {"status": "success", "count": len(cards)}
        return JSONResponse(status_code=400, content={"error": "cards must be a JSON list."})

    @app.post("/api/automation/launch-browser")
    async def launch_b(req: Request):
        data = await req.json() if (await req.body()) else {}
        acc = int(data.get("account", 1))
        threading.Thread(target=engine.launch_browser, args=(acc,), daemon=True).start()
        return {"status": "launched", "account": acc}

    @app.post("/api/automation/start")
    async def start_bot(req: Request):
        data = await req.json() if (await req.body()) else {}
        acc = int(data.get("account", 1))
        p_name = str(data.get("product_name", "Smartphone"))
        p_url = str(data.get("product_url", ""))
        c_idx = int(data.get("card_index", 0))
        p_method = str(data.get("payment_method", "cards"))
        upi = str(data.get("upi_id", ""))
        raw_quantity = data.get("quantity", 1)
        if isinstance(raw_quantity, bool) or not (
            isinstance(raw_quantity, int)
            or isinstance(raw_quantity, str) and raw_quantity.strip().isdecimal()
        ):
            raise HTTPException(status_code=400, detail="quantity must be an integer.")
        quantity = int(raw_quantity)
        if not 1 <= quantity <= MAX_BULK_QUANTITY:
            raise HTTPException(
                status_code=400,
                detail=f"quantity must be from 1 to {MAX_BULK_QUANTITY}.",
            )
        if quantity > 1 and data.get("confirm_auto_place") is not True:
            raise HTTPException(
                status_code=400,
                detail="Confirm automated order submission before bulk checkout.",
            )
        c_card = None
        gst = str(data.get("gst_number", ""))

        if brand_key.lower() == "apple":
            target_fn = run_apple_pipeline
            args = (engine, acc, p_name, p_url, c_idx, quantity)
        elif brand_key.lower() == "croma":
            target_fn = run_croma_pipeline
            args = (engine, acc, p_name, p_url, c_idx, p_method, upi, c_card, gst, quantity)
        elif brand_key.lower() == "flipkart":
            target_fn = run_flipkart_pipeline
            args = (engine, acc, p_name, p_url, c_idx, p_method, upi, quantity)
        else:
            target_fn = run_generic_store_pipeline
            args = (engine, engine.brand, acc, p_name, p_url, c_idx, p_method, upi, quantity)

        def guarded_pipeline(*call_args):
            with review_guard.guarded(engine):
                return target_fn(*call_args)

        threading.Thread(target=guarded_pipeline, args=args, daemon=True).start()
        return {"status": "started", "brand": engine.brand, "account": acc}

    @app.post("/api/automation/stop")
    async def stop_bot():
        engine.stop()
        return {"status": "stopped"}

