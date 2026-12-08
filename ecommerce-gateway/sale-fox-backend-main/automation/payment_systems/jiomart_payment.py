"""
Dedicated JioMart Autonomous Payment System
Handles:
- Cash on Delivery (COD) auto-selection
- Order placement progression
- Real JioMart Order ID extraction
- UPI & Card injection
"""

import time
import logging
from typing import Dict, Any, Optional
from selenium.webdriver.common.by import By

from .base_payment import BasePaymentSystem, get_configured_card

logger = logging.getLogger("JioMartPaymentSystem")


class JioMartPaymentSystem(BasePaymentSystem):
    def __init__(self):
        super().__init__("JioMart")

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
        """Executes JioMart checkout and payment."""
        with engine.lock:
            engine.state["current_step"] = 5
            engine.state["progress"] = 90

        p_meth = (payment_method or "cards").lower()
        engine.log(f"Arrived on JioMart Payment Stage. Selected Option: {p_meth.upper()}", "ACTION")
        self._advance_to_payment(driver, engine)

        if "cod" in p_meth:
            return self._pay_cod(driver, engine, product_name)
        if "upi" in p_meth:
            return self._pay_upi(driver, engine, product_name, upi_id)
        return self._pay_card(driver, engine, product_name, card_index, custom_card)

    def _advance_to_payment(self, driver, engine, timeout: int = 30) -> None:
        engine.log("Continuing JioMart checkout to the payment page...", "ACTION")
        deadline = time.time() + timeout
        while time.time() < deadline:
            engine.raise_if_cancelled()
            if self._payment_ready(driver):
                engine.log("JioMart payment options are on screen.", "SUCCESS")
                return
            if (
                self._click_label(driver, "proceed to checkout")
                or self._click_label(driver, "deliver here")
                or self._click_label(driver, "continue")
            ):
                engine.log("Advanced the JioMart checkout step.", "SUCCESS")
                time.sleep(1.5)
                continue
            time.sleep(1.0)
        if not self._payment_ready(driver):
            engine.log("JioMart payment options were not detected yet. Trying the payment controls anyway.", "WARNING")

    def _payment_ready(self, driver) -> bool:
        try:
            body = driver.page_source.lower()
        except Exception:
            return False
        return "cash on delivery" in body and any(
            token in body for token in ("credit", "debit", "upi", "place order", "make payment")
        )

    def _click_label(self, driver, label: str) -> bool:
        wanted = " ".join(label.split()).lower()
        xpath = (
            "//*[self::button or self::a or self::span or self::div or self::input or self::label]"
            "[translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz')"
            f"='{wanted}' or translate(normalize-space(@value), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz')"
            f"='{wanted}']"
        )

        def attempt(current) -> bool:
            try:
                elements = [el for el in current.find_elements(By.XPATH, xpath) if el.is_displayed()]
            except Exception:
                return False
            elements.sort(key=lambda el: 0 if el.tag_name.lower() in {"button", "input", "a"} else 1)
            for element in elements:
                width = (element.size or {}).get("width") or 0
                height = (element.size or {}).get("height") or 0
                if width < 30 or height < 16:
                    continue
                if self.click_element_hard(current, element):
                    return True
            return False

        try:
            driver.switch_to.default_content()
        except Exception:
            return False
        if attempt(driver):
            return True
        try:
            frames = driver.find_elements(By.CSS_SELECTOR, "iframe, frame")
        except Exception:
            return False
        for frame in frames:
            try:
                driver.switch_to.frame(frame)
                if attempt(driver):
                    driver.switch_to.default_content()
                    return True
            except Exception:
                pass
            try:
                driver.switch_to.default_content()
            except Exception:
                return False
        return False

    def _pay_cod(self, driver, engine, product_name: str) -> bool:
        engine.log("Selecting Cash on Delivery on JioMart...", "ACTION")
        if not self._click_label(driver, "cash on delivery"):
            raise RuntimeError("JioMart did not show a Cash on Delivery option.")
        engine.log("Cash on Delivery selected on JioMart.", "SUCCESS")
        time.sleep(1.2)
        if not (
            self._click_label(driver, "place order")
            or self._click_label(driver, "confirm order")
            or self._click_label(driver, "make payment")
        ):
            raise RuntimeError("JioMart's COD Place Order button was not found. Nothing was ordered.")
        else:
            engine.log("Clicked Place Order for JioMart Cash on Delivery.", "SUCCESS")
        confirmed, order_id = self.watch_order_confirmation(driver, timeout=12)
        engine.finish_flow(
            success=confirmed,
            status_title="Order Confirmed (Cash on Delivery)" if confirmed else "Place Order clicked - confirmation not seen",
            reason=(
                f"JioMart order confirmed! Order ID: {order_id}."
                if confirmed
                else "Cash on Delivery was selected on JioMart. Check the Chrome window if Place Order is still visible."
            ),
            card_last4="COD",
            product_name=product_name,
            status=None if confirmed else "awaiting_confirmation",
        )
        return True

    def generate_qr(self, driver, engine) -> bool:
        """JioOnePay (JioMart and Reliance): after 'Pay via QR Code' a 'Generate QR code' button shows the payable
        QR. It is the final step: review_guard pauses on this click until a person approves (with the amount read
        here), then the QR stays in the live view to be scanned. False when the button is not there."""
        import re as _re
        body = ""
        for _ in range(20):  # the button appears a moment after 'Pay via QR Code' is selected (missed at 1.5 s, 8 Dec)
            body = driver.execute_script("return document.body ? document.body.innerText : ''") or ""
            if "generate qr code" in body.lower():
                break
            time.sleep(0.5)
        else:
            return False
        amount = _re.search(r"₹\s*[\d,]+(?:\.\d+)?", body)
        if amount and isinstance(getattr(engine, "run_context", None), dict):
            engine.run_context["checkout_total_text"] = amount.group(0).replace(" ", "")
        engine.log(f"JioOnePay: 'Generate QR code' is the final step{' (' + amount.group(0) + ')' if amount else ''}; needs approval.", "ACTION")
        if not self._click_label(driver, "generate qr code"):
            raise RuntimeError("JioOnePay's 'Generate QR code' button could not be clicked. Nothing was paid.")
        for _ in range(20):
            time.sleep(1)
            shown = driver.execute_script(
                "return [...document.querySelectorAll('img,canvas,svg')].some(e => { const r = e.getBoundingClientRect();"
                " return r.width >= 120 && r.height >= 120 && Math.abs(r.width - r.height) < 30; })")
            if shown:
                engine.log("UPI QR is on screen: scan it in the live view and pay in a UPI app.", "HANDOFF")
                return True
        engine.log("Generate QR code was clicked; the QR did not show within 20 s. Check the live view.", "WARNING")
        return True

    def _pay_upi(self, driver, engine, product_name: str, upi_id: str) -> bool:
        engine.log("Handling JioMart UPI payment.", "ACTION")
        # JioOnePay (payments.jio.com, Dec 2026) lists UPI as "Pay via QR Code"; older pages say "UPI" / "Pay by any UPI app".
        # The gateway is sometimes slow or times out: wait for the options, refresh once, and say so if it never loads.
        labels = ("pay via qr code", "upi", "pay by any upi app", "pay via upi", "upi id")
        page = (driver.execute_script("return document.body ? document.body.innerText : ''") or "").lower()
        if "max limit reached" in page or ("your cart is empty" in page and "/cart" in (driver.current_url or "")):
            # Observed 8 Dec 2026: "Cart Updated. Max limit reached for 1 item" after 'Proceed to pay', and JioMart
            # removed the item: this account has used its purchase limit for this product.
            raise RuntimeError(f"JioMart: 'Max limit reached' for '{product_name}' on this account. JioMart removed it "
                               "from the cart (per-customer purchase limit). Nothing was ordered; use another account "
                               "or product.")
        refreshed = False
        for _ in range(25):
            if any(self._click_label(driver, label) for label in labels):
                break
            body = (driver.execute_script("return document.body ? document.body.innerText : ''") or "").lower()
            if ("can’t be reached" in body or "can't be reached" in body or "err_" in body) and not refreshed:
                engine.log("JioMart's payment page did not load; refreshing it once.", "WARNING")
                driver.refresh()
                refreshed = True
            time.sleep(1)
        else:
            body = (driver.execute_script("return document.body ? document.body.innerText : ''") or "").lower()
            if "can’t be reached" in body or "can't be reached" in body or "err_" in body:
                raise RuntimeError("JioMart's payment page (payments.jio.com) did not load. Nothing was ordered; try again.")
            raise RuntimeError("JioMart did not show a UPI option.")
        time.sleep(1.5)
        if self.generate_qr(driver, engine):
            engine.finish_flow(
                success=True,
                status_title="Awaiting UPI payment",
                reason="JioMart: UPI QR is on screen (live view). Scan and pay it in a UPI app.",
                card_last4="UPI",
                product_name=product_name,
                status="awaiting_upi_qr",
            )
            return True
        entered = False
        for field in driver.find_elements(By.XPATH, "//input[contains(@placeholder, 'UPI ID') or contains(@placeholder, 'VPA') or contains(@name, 'upi')]"):
            if field.is_displayed():
                field.clear()
                field.send_keys(upi_id)
                entered = True
                engine.log("Entered the configured JioMart UPI ID.", "SUCCESS")
                break
        if not entered:
            engine.log("JioMart UPI was selected. Enter the UPI ID in the browser if the field is not visible yet.", "ALERT")
        self._click_label(driver, "verify") or self._click_label(driver, "continue") or self._click_label(driver, "pay now")
        with engine.lock:
            engine.state["status"] = "awaiting_upi_qr"
            engine.state["upi_qr_active"] = True
        engine.finish_flow(
            success=True,
            status_title="UPI Gateway Active",
            reason="JioMart UPI payment request is active.",
            card_last4="UPI",
            product_name=product_name,
            status="awaiting_upi_qr",
        )
        return True

    def _pay_card(self, driver, engine, product_name: str, card_index: int, custom_card) -> bool:
        card = get_configured_card(engine, card_index, custom_card)
        number = "".join(char for char in str(card.get("number", "")) if char.isdigit())
        last4 = number[-4:]
        expiry = str(card.get("expiry", "")).strip()
        cvv = str(card.get("cvv", "")).strip()
        holder = str(card.get("name") or card.get("holder") or "").strip()
        if len(number) < 12 or not expiry or not cvv:
            raise ValueError("The selected card is missing its number, expiry, or CVV.")

        engine.log(f"Opening JioMart cards for the selected card ending in {last4}.", "ACTION")
        if self._click_label(driver, last4):
            engine.log(f"Chose the saved JioMart card ending in {last4}.", "SUCCESS")
        else:
            opened = (
                self._click_label(driver, "credit / debit card")
                or self._click_label(driver, "credit/debit card")
                or self._click_label(driver, "debit / credit card")
                or self._click_label(driver, "add a new card")
            )
            if not opened:
                engine.log("Card option label was not found. Looking for the card form directly.", "WARNING")
            time.sleep(1.0)
            if not self._fill_card(driver, number, holder, expiry, cvv, last4):
                raise RuntimeError(
                    f"Could not enter the selected card ending in {last4}. Payment was not submitted."
                )
            engine.log(f"Entered the selected card ending in {last4}.", "SUCCESS")

        if not (
            self._click_label(driver, "pay now")
            or self._click_label(driver, "place order")
            or self._click_label(driver, "make payment")
        ):
            raise RuntimeError("JioMart did not show a Pay button after the selected card was applied.")
        engine.log(f"Submitted the selected card ending in {last4}. Complete any bank verification in the browser.", "SUCCESS")
        confirmed, order_id = self.watch_order_confirmation(driver, timeout=12)
        engine.finish_flow(
            success=confirmed,
            status_title="JioMart Order Confirmed" if confirmed else "JioMart Payment Awaiting Authorization",
            reason=(
                f"Order confirmation detected{f' ({order_id})' if order_id else ''}."
                if confirmed
                else f"Card ending in {last4} was submitted. Complete any bank verification in the visible browser."
            ),
            card_last4=last4,
            product_name=product_name,
            status=None if confirmed else "awaiting_confirmation",
        )
        return True

    def _fill_card(self, driver, number: str, holder: str, expiry: str, cvv: str, last4: str) -> bool:
        def first(xpaths):
            for xpath in xpaths:
                for element in driver.find_elements(By.XPATH, xpath):
                    try:
                        if element.is_displayed() and element.is_enabled():
                            return element
                    except Exception:
                        continue
            return None

        number_field = first([
            "//input[contains(@placeholder, 'Card Number') or contains(@placeholder, 'Card number') or contains(@name, 'cardNumber') or contains(@autocomplete, 'cc-number')]",
        ])
        if number_field is None:
            return False
        number_field.clear()
        number_field.send_keys(number)
        typed = "".join(char for char in (number_field.get_attribute("value") or "") if char.isdigit())
        if typed and not typed.endswith(last4):
            return False
        if holder:
            name_field = first([
                "//input[contains(@placeholder, 'Name on card') or contains(@name, 'cardName') or contains(@autocomplete, 'cc-name')]",
            ])
            if name_field is not None:
                name_field.clear()
                name_field.send_keys(holder)
        expiry_digits = "".join(char for char in expiry if char.isdigit())
        expiry_field = first([
            "//input[contains(@placeholder, 'MM') or contains(@name, 'expiry') or contains(@autocomplete, 'cc-exp')]",
        ])
        if expiry_field is not None and len(expiry_digits) >= 4:
            expiry_field.clear()
            expiry_field.send_keys(f"{expiry_digits[:2]}/{expiry_digits[2:4]}")
        cvv_field = first([
            "//input[contains(@placeholder, 'CVV') or contains(@name, 'cvv') or contains(@autocomplete, 'cc-csc')]",
        ])
        if cvv_field is None:
            return False
        cvv_field.clear()
        cvv_field.send_keys(cvv)
        return True
