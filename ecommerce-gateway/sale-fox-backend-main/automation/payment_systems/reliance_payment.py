"""
Dedicated Reliance Digital Autonomous Payment System
Handles:
- Cash on Delivery (COD) auto-selection
- Order placement execution
- Real Reliance Order ID extraction
- UPI & Card injection
"""

import time
import logging
from typing import Dict, Any, Optional
from selenium.webdriver.common.by import By

from .base_payment import BasePaymentSystem, get_configured_card

logger = logging.getLogger("ReliancePaymentSystem")


class ReliancePaymentSystem(BasePaymentSystem):
    def __init__(self):
        super().__init__("Reliance Digital")

    def process_payment(
        self,
        driver,
        engine,
        product_name: str,
        payment_method: str = "cod",
        upi_id: str = "",
        card_index: int = 0,
        custom_card: Optional[Dict[str, Any]] = None,
        customer_info: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Executes Reliance Digital checkout and payment."""
        with engine.lock:
            engine.state["current_step"] = 5
            engine.state["progress"] = 90

        p_meth = (payment_method or "cards").lower()
        engine.log(f"Arrived on Reliance Digital Payment Stage. Selected Option: {p_meth.upper()}", "ACTION")

        # ---------------- 1. CASH ON DELIVERY (COD) ----------------
        if "cod" in p_meth:
            engine.log("Selecting Cash on Delivery on Reliance Digital...", "ACTION")
            # Only a COD control may be clicked: never "any radio" and never a label that merely
            # contains the letters "COD" (e.g. "Apply coupon CODE").
            cod_xpath = (
                "//input[@type='radio' and (contains(translate(@value, 'cod', 'COD'), 'COD')"
                " or contains(translate(@id, 'COD', 'cod'), 'cod'))]"
                " | //label[contains(., 'Cash on Delivery') or contains(., 'Pay on Delivery')"
                " or normalize-space(.)='COD']"
            )
            try:
                cod_selected = False
                for r in driver.find_elements(By.XPATH, cod_xpath):
                    if r.is_displayed():
                        cod_selected = bool(self.click_element_hard(driver, r))
                        if cod_selected:
                            engine.log("Selected Cash on Delivery on Reliance Digital.", "SUCCESS")
                            break
                if not cod_selected:
                    # Do NOT go on to "Confirm Order": that would submit whatever method is selected.
                    raise RuntimeError(
                        "Reliance Digital did not show a Cash on Delivery option. Nothing was submitted."
                    )

                time.sleep(1.5)
                placed = False
                for b in driver.find_elements(By.XPATH, "//button[contains(., 'CONFIRM ORDER') or contains(., 'Place Order') or contains(., 'Proceed To Pay')]"):
                    if b.is_displayed():
                        self.click_element_hard(driver, b)
                        engine.log("Clicked Confirm Order for Reliance COD!", "SUCCESS")
                        placed = True
                        break
                if not placed:
                    raise RuntimeError("Reliance Digital's COD Confirm Order button was not found. Nothing was ordered.")
            except Exception as e:
                engine.log(f"Reliance COD step failed: {e}", "ERROR")
                raise

            confirmed, order_id = self.watch_order_confirmation(driver, timeout=12)
            engine.finish_flow(
                success=confirmed,
                status_title="Order Confirmed (Cash on Delivery)" if confirmed else "Place Order clicked - confirmation not seen",
                reason=f"Reliance Digital order confirmed! Order ID: {order_id}." if confirmed else "COD selected on Reliance Digital. Verify in Chrome.",
                card_last4="COD",
                product_name=product_name,
                status=None if confirmed else "awaiting_confirmation",
            )
            # The outcome (confirmed or awaiting confirmation) is already recorded by finish_flow.
            # Returning False here made the caller raise and mark the run as an error.
            return True

        # ---------------- 2. UPI ----------------
        # Observed 7 Dec 2026: Reliance shows "Pay Now" on /cart/order-review; the payment methods appear only
        # after it, on the JioOnePay gateway (payments.jio.com), where UPI is "Pay via QR Code". "Pay Now" is a
        # guarded final step (review_guard pauses for approval). After approval: open the gateway, pick
        # "Pay via QR Code" and stop before "Generate QR code" - the person scans and pays in their UPI app.
        elif "upi" in p_meth:
            engine.log("Handling Reliance UPI payment (JioOnePay gateway).", "ACTION")
            self._open_jioonepay(driver, engine)
            from payment_systems.jiomart_payment import JioMartPaymentSystem
            gateway = JioMartPaymentSystem()
            selected = False
            for _ in range(25):
                if any(gateway._click_label(driver, label) for label in ("pay via qr code", "upi", "pay via upi")):
                    selected = True
                    break
                time.sleep(1)
            if not selected:
                raise RuntimeError("The JioOnePay page did not show a UPI / QR option. Nothing was paid.")
            engine.log("Selected 'Pay via QR Code' on JioOnePay.", "SUCCESS")
            time.sleep(1.5)
            if gateway.generate_qr(driver, engine):  # already approved at "Pay Now": no second pause
                with engine.lock:
                    engine.state["status"] = "awaiting_upi_qr"
                    engine.state["upi_qr_active"] = True
                engine.finish_flow(success=True, status_title="Awaiting UPI payment",
                                   reason="Reliance Digital: UPI QR is on screen (live view). Scan and pay it in a UPI app.",
                                   card_last4="UPI", product_name=product_name, status="awaiting_upi_qr")
                return True
            with engine.lock:
                engine.state["status"] = "awaiting_upi_qr"
                engine.state["upi_qr_active"] = True
            engine.finish_flow(
                success=True,
                status_title="Awaiting UPI payment",
                reason="Reliance Digital: JioOnePay is open with 'Pay via QR Code' selected; scan and pay in a UPI app.",
                card_last4="UPI",
                product_name=product_name,
                status="awaiting_upi_qr",
            )
            return True

        # ---------------- 3. CARDS / NET BANKING (JioOnePay, after Pay Now) ----------------
        # Observed 8 Dec 2026: card and bank choices exist only on JioOnePay, after Reliance's "Pay Now" (guarded final
        # step: Reliance records the order there). The old code typed into any input with 'card' in its id on the
        # order-review page; now: Pay Now (approval) -> JioOnePay -> the same card / bank steps as JioMart.
        else:
            from payment_systems.jiomart_payment import JioMartPaymentSystem
            self._open_jioonepay(driver, engine)
            gateway = JioMartPaymentSystem()
            if "netbank" in p_meth:
                return gateway.pay_netbanking(driver, engine, product_name, store="Reliance Digital")
            return gateway._pay_card(driver, engine, product_name, card_index, custom_card, store="Reliance Digital")

    @staticmethod
    def _pay_button(driver):
        """Pay Now, ignoring buttons Reliance redraws while we look (stale element, 9 Dec 2026)."""
        for _ in range(10):
            for b in driver.find_elements(By.CSS_SELECTOR, "button"):
                try:
                    if b.is_displayed() and (b.text or "").strip().lower() in ("pay now", "proceed to pay", "proceed to payment"):
                        return b
                except Exception:
                    continue
            time.sleep(0.5)
        return None

    def _open_jioonepay(self, driver, engine) -> None:
        """Reliance 'Pay Now' -> the JioOnePay payment page. The approval pause comes FIRST and the button is looked up
        afterwards: 9 Dec 2026 Reliance redrew order review during the pause (address switch) and the click on the
        button found before it did nothing. Normal element click (the CDP click misses this React button headless)."""
        import review_guard
        if self._pay_button(driver) is None:
            raise RuntimeError("Reliance Digital's Pay Now button was not found. Nothing was paid.")
        review_guard.confirm_final(driver, "Pay Now")
        for attempt in range(2):  # at most two clicks; the second only if the page did not react at all
            pay = self._pay_button(driver)
            if pay is None and attempt == 0:
                raise RuntimeError("Reliance Digital's Pay Now button disappeared. Nothing was paid.")
            if pay is not None:
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", pay)
                time.sleep(0.5)
                try:
                    pay.click()
                except Exception:
                    driver.execute_script("arguments[0].click();", pay)
            for _ in range(15):
                if "payments.jio.com" in (driver.current_url or ""):
                    return
                body = (driver.execute_script("return document.body ? document.body.innerText : ''") or "").lower()
                if "currently unavailable for the selected pin code" in body:
                    # 9 Dec 2026: Reliance checks delivery only at Pay Now ("The product is currently unavailable for
                    # the selected PIN Code. Please add another PIN Code."); nothing is recorded or paid.
                    raise RuntimeError("Reliance Digital does not deliver this product to the selected PIN code (110058) "
                                       "right now (Reliance said so after Pay Now). Nothing was ordered or paid.")
                time.sleep(1)
            engine.log("Reliance did not open its payment page after Pay Now; trying once more.", "WARNING")
        raise RuntimeError("Reliance Digital's payment page (JioOnePay) did not open. Nothing was paid.")
