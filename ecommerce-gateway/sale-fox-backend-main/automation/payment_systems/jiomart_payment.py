"""
Dedicated JioMart Autonomous Payment System
Handles:
- Cash on Delivery (COD) auto-selection
- Order placement progression
- Real JioMart Order ID extraction
- UPI & Card injection
"""

import re
import time
import logging
from typing import Dict, Any, Optional
from selenium.webdriver.common.by import By

from .base_payment import (BasePaymentSystem, bank_names, card_has_full_details, card_last4, card_not_saved_error,
                           cvv_length_anywhere, fill_cvv_anywhere, get_configured_card, select_saved_card_generic,
                           stop_if_card_check, wait_for_person_cvv)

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
        if "netbank" in p_meth:
            return self.pay_netbanking(driver, engine, product_name)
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

    # ---------------- JioOnePay (payments.jio.com; JioMart and Reliance Digital), observed 8 Dec 2026 ----------------
    # Cards: "Credit/Debit/ATM Card" section -> "Add new card" -> its "Proceed" -> form (cardNumber, cc-expiry MM/YY,
    # cvc, cc-name). Net banking: one row per bank (Axis, HDFC, ICICI, SBI, Kotak, PNB; "View all" for more), each
    # with its own "Pay ₹<total>" button. Every "Pay ₹…" click is a final step for review_guard.
    _NEW_CARD_JS = """const bs=[...document.querySelectorAll('button')].filter(b=>b.offsetParent);
      const i=bs.findIndex(b=>/^add new card/i.test((b.innerText||'').trim())); if(i<0) return 'none';
      bs[i].click(); return 'clicked';"""
    _PROCEED_JS = """const bs=[...document.querySelectorAll('button')].filter(b=>b.offsetParent);
      const i=bs.findIndex(b=>/^add new card/i.test((b.innerText||'').trim()));
      const p=i<0?null:bs.slice(i+1).find(b=>/^proceed$/i.test((b.innerText||'').trim()));
      if(!p) return false; p.scrollIntoView({block:'center'}); p.click(); return true;"""
    _PAY_AFTER_JS = """const a=arguments[0];
      return [...document.querySelectorAll('button')].find(b => b.offsetParent && /^pay\\s*(₹|rs)/i.test((b.innerText||'').trim())
        && (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING)) || null;"""

    def open_new_card_form(self, driver, engine) -> bool:
        for _ in range(15):
            if driver.execute_script(self._NEW_CARD_JS) == "clicked":
                time.sleep(1.2)
                if driver.execute_script(self._PROCEED_JS):
                    time.sleep(2)
                    return True
            time.sleep(1)
        return False

    def _click_pay_after(self, driver, anchor) -> bool:
        """The 'Pay ₹…' button that belongs to `anchor` (the next one after it on the page); guarded final step."""
        button = driver.execute_script(self._PAY_AFTER_JS, anchor)
        if button is None:
            return False
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", button)
        return bool(self.click_element_hard(driver, button))

    def _left_gateway(self, driver, seconds: int = 25) -> bool:
        for _ in range(seconds):
            if "payments.jio.com" not in (driver.current_url or "") or len(driver.window_handles) > 1:
                return True
            time.sleep(1)
        return False

    def pay_netbanking(self, driver, engine, product_name: str, store: str = "JioMart") -> bool:
        bank = str((getattr(engine, "run_context", None) or {}).get("bank_name") or "").strip()
        if not bank:
            raise RuntimeError("Choose the bank for Net Banking. Nothing was paid.")
        find = """const names=arguments[0].map(n=>n.toLowerCase());
          return [...document.querySelectorAll('button,li,[role=button],label')].find(b => b.offsetParent &&
            names.includes((b.innerText||'').trim().split('\\n')[0].toLowerCase())) || null;"""
        row = None
        for _ in range(20):
            row = driver.execute_script(find, bank_names(bank))
            if row is not None:
                break
            if not getattr(self, "_viewed_all", False) and self._click_label(driver, "view all"):
                self._viewed_all = True
                time.sleep(2)
                continue
            time.sleep(1)
        self._viewed_all = False
        if row is None:
            raise RuntimeError(f"{store}'s payment page (JioOnePay) lists no '{bank}' for Net Banking. Nothing was paid.")
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", row)
        driver.execute_script("arguments[0].click();", row)  # choosing the bank row is not a payment
        time.sleep(1)
        engine.log(f"Net Banking: {bank} chosen on JioOnePay. Its 'Pay' button is the final step (needs approval).", "ACTION")
        pay_text = driver.execute_script("const b = arguments[0]; return b ? b.innerText : '';",
                                         driver.execute_script(self._PAY_AFTER_JS, row)) or ""
        amount = re.search(r"₹\s*[\d,]+(?:\.\d+)?", pay_text)
        if amount and isinstance(getattr(engine, "run_context", None), dict):
            engine.run_context["checkout_total_text"] = amount.group(0).replace(" ", "")  # shown at the approval pause
        if not self._click_pay_after(driver, row):
            raise RuntimeError(f"JioOnePay showed no 'Pay' button for {bank}. Nothing was paid.")
        if not self._left_gateway(driver):
            engine.log("The bank page did not open within 25 s; check the window.", "WARNING")
        engine.finish_flow(
            success=True, status_title="Awaiting your bank login",
            reason=f"{store}: Net Banking with {bank} approved; log in and confirm on the bank's page in the window on your "
                   "second screen. The order is confirmed here once the payment succeeds.",
            card_last4="NETBANKING", product_name=product_name, status="awaiting_bank")
        return True

    def _pay_card(self, driver, engine, product_name: str, card_index: int, custom_card, store: str = "JioMart") -> bool:
        card = get_configured_card(engine, card_index, custom_card)
        number = "".join(char for char in str(card.get("number", "")) if char.isdigit())
        last4 = card_last4(card)
        expiry = str(card.get("expiry", "")).strip()
        cvv = str(card.get("cvv", "")).strip()
        holder = str(card.get("name") or card.get("holder") or "").strip()
        check_mode = bool((getattr(engine, "run_context", None) or {}).get("card_form_check"))
        if len(last4) != 4:
            raise ValueError("The selected card has no last 4 digits.")

        engine.log(f"Opening {store} cards for the selected card ending in {last4}.", "ACTION")
        if not check_mode and select_saved_card_generic(driver, last4):
            engine.log(f"Chose the saved {store} card ending in {last4}.", "SUCCESS")
            time.sleep(1.0)
            if cvv_length_anywhere(driver) >= 0:  # the saved card asks for its CVV
                if not (cvv and fill_cvv_anywhere(driver, cvv)):
                    wait_for_person_cvv(driver, engine, last4, store)
                else:
                    engine.log(f"Entered the CVV for the card ending in {last4} (from the local cards file).", "SUCCESS")
        elif not check_mode and not card_has_full_details(card):
            account = (getattr(engine, "run_context", None) or {}).get("account", "?")
            raise card_not_saved_error(store, last4, account)
        else:
            opened = (
                self.open_new_card_form(driver, engine)
                or self._click_label(driver, "credit / debit card")
                or self._click_label(driver, "credit/debit card")
                or self._click_label(driver, "debit / credit card")
                or self._click_label(driver, "add a new card")
            )
            if not opened:
                engine.log("Card option label was not found. Looking for the card form directly.", "WARNING")
            time.sleep(1.0)
            stop_if_card_check(driver, engine, store)  # card check mode ends here: nothing typed
            if not self._fill_card(driver, number, holder, expiry, cvv, last4):
                raise RuntimeError(
                    f"Could not enter the selected card ending in {last4}. Payment was not submitted."
                )
            engine.log(f"Entered the selected card ending in {last4}.", "SUCCESS")

        anchor = next((e for e in driver.find_elements(By.CSS_SELECTOR, "input[name='cardNumber'], input[autocomplete='cc-number']")
                       if e.is_displayed()), None)
        if not (
            (anchor is not None and self._click_pay_after(driver, anchor))
            or self._click_label(driver, "pay now")
            or self._click_label(driver, "place order")
            or self._click_label(driver, "make payment")
        ):
            raise RuntimeError(f"{store} did not show a Pay button after the selected card was applied.")
        engine.log(f"Submitted the card ending in {last4}. The bank's OTP page follows.", "SUCCESS")
        confirmed, order_id = self.watch_order_confirmation(driver, timeout=12)
        engine.finish_flow(
            success=confirmed,
            status_title=f"{store} Order Confirmed" if confirmed else "Awaiting card OTP",
            reason=(
                f"Order confirmation detected{f' ({order_id})' if order_id else ''}."
                if confirmed
                else f"Card ending in {last4} was submitted. Enter the bank OTP in the window on your second screen; "
                     "the order is confirmed here once the payment succeeds."
            ),
            card_last4=last4,
            product_name=product_name,
            status=None if confirmed else "awaiting_bank",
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
