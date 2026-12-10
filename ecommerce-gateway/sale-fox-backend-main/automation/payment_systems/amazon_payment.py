"""
Dedicated Amazon Autonomous Payment System
Handles:
- Pay on Delivery (Cash on Delivery / COD) auto-selection
- 'Use this payment method' / 'Continue' CTA progression
- 'Place your order' final button execution
- Real Amazon Order ID extraction (e.g. 402-1234567-1234567)
- UPI & Card injection
"""

import re
import time
import logging
from typing import Dict, Any, Optional
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import Select

from .base_payment import (BasePaymentSystem, card_has_full_details, card_last4, card_not_saved_error,
                           get_configured_card, stop_if_card_check, wait_for_person_cvv)

logger = logging.getLogger("AmazonPaymentSystem")


class AmazonPaymentSystem(BasePaymentSystem):
    def __init__(self):
        super().__init__("Amazon")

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
        """Executes Amazon final checkout and payment stage."""
        with engine.lock:
            engine.state["current_step"] = 5
            engine.state["progress"] = 90

        p_meth = (payment_method or "cards").lower()
        engine.log(f"Arrived on Amazon Payment Stage. Selected Method: {p_meth.upper()}", "ACTION")
        self._advance_to_payment(driver, engine)

        if "cod" in p_meth:
            return self._pay_cod(driver, engine, product_name)
        if "upi" in p_meth or "netbank" in p_meth:
            return self._pay_online_boundary(driver, engine, product_name, upi_id, is_upi="upi" in p_meth)
        return self._pay_card(driver, engine, product_name, card_index, custom_card)

    def _advance_to_payment(self, driver, engine, timeout: int = 30) -> None:
        engine.log("Continuing Amazon checkout to the payment page...", "ACTION")
        deadline = time.time() + timeout
        while time.time() < deadline:
            engine.raise_if_cancelled()
            if self._payment_ready(driver):
                engine.log("Amazon payment options are on screen.", "SUCCESS")
                return
            if self._click_label(driver, "deliver to this address") or self._click_label(driver, "use this address"):
                engine.log("Confirmed the Amazon delivery address.", "SUCCESS")
                time.sleep(1.5)
                continue
            time.sleep(1.0)
        if not self._payment_ready(driver):
            engine.log("Amazon payment options were not detected yet. Trying the payment controls anyway.", "WARNING")

    def _payment_ready(self, driver) -> bool:
        try:
            url = driver.current_url.lower()
            body = driver.page_source.lower()
        except Exception:
            return False
        on_checkout = "checkout" in url or "/gp/buy" in url
        has_method = any(token in body for token in (
            "credit or debit card",
            "pay on delivery",
            "cash on delivery",
            "place your order",
            "use this payment method",
        ))
        return has_method and (on_checkout or "payment method" in body)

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

    _PRIME_UPSELL_JS = r"""
const text = document.body ? document.body.innerText : '';
if (!/sign up for prime|prime lite|join prime/i.test(text) || !/\/offers/.test(location.pathname + location.search)
    && !/select "not right now"/i.test(text)) return null;
const vis = e => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
const byId = document.getElementById('noThanksCtaButtonId');
const candidates = [byId, ...document.querySelectorAll('a, button, span, input[type=submit]')]
  .filter(e => e && vis(e) && /^(no thanks|not right now)$/i.test((e.innerText || e.value || '').trim()));
return candidates[0] || 'UPSELL_WITHOUT_DECLINE';
"""

    def _decline_prime_upsell(self, driver, engine) -> bool:
        """10 Dec 2026: on profile 2 Amazon inserts a Prime Lite sign-up step ('/offers': "Sign up for Prime or select
        'Not right now' to continue checking out", "Join Prime Lite" ₹799/year). Only its own decline control
        ("No Thanks" / "Not right now") is ever clicked; "Join" is never touched. True when it declined."""
        try:
            target = driver.execute_script(self._PRIME_UPSELL_JS)
        except Exception:
            return False
        if not target:
            return False
        if target == "UPSELL_WITHOUT_DECLINE":
            raise RuntimeError("Amazon shows a Prime sign-up step without a 'No Thanks' option. Nothing was ordered; "
                               "decline it once in the window (never join) and start again.")
        if isinstance(target, str):  # anything else the page answered is not a control to click
            return False
        label = (target.text or target.get_attribute("value") or "").strip()
        if re.search(r"join|subscribe|start", label, re.I):  # belt and braces: never a sign-up control
            raise RuntimeError("Amazon's Prime step could not be declined safely. Nothing was ordered.")
        context = getattr(engine, "run_context", None)
        if not isinstance(context, dict):
            context = {}
        tries = int(context.get("prime_declines") or 0) + 1
        context["prime_declines"] = tries
        if tries > 3:
            raise RuntimeError("Amazon kept showing its Prime sign-up step after 'No Thanks' and 'Next step'. Nothing was "
                               "ordered; continue once in the window (choose No Thanks, never Join) and start again.")
        from selenium.webdriver.common.action_chains import ActionChains

        def real_click(element) -> None:  # 10 Dec 2026: script clicks on these spans were ignored; mouse clicks work
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
            time.sleep(0.4)
            try:
                ActionChains(driver).move_to_element(element).click().perform()
            except Exception:
                driver.execute_script("arguments[0].click();", element)

        real_click(target)
        engine.log("Amazon offered Prime Lite at checkout: chose 'No Thanks' (nothing joined).", "ACTION")
        time.sleep(2)
        # Declining only closes the offer; the page stays on '/offers' until its 'Next step' is pressed ("You'll still
        # have a chance to review and edit your order before it's final"). Pressed only when nothing Prime is ticked;
        # the final 'Place your order and pay' stays behind the approval pause.
        nxt = driver.execute_script(self._NEXT_STEP_JS)
        if nxt == "PRIME_SELECTED":
            raise RuntimeError("Amazon's checkout has a Prime option selected. Nothing was ordered; untick it in the window.")
        if nxt and not isinstance(nxt, str):
            real_click(nxt)
            engine.log("Pressed Amazon's 'Next step' to the order review (nothing is ordered here).", "ACTION")
            time.sleep(4)
        return True

    _NEXT_STEP_JS = r"""
if (!/\/offers/.test(location.pathname)) return false;
const vis = e => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
const primeTicked = [...document.querySelectorAll('input[type=radio], input[type=checkbox]')]
  .some(e => e.checked && /prime/i.test(((e.closest('label, div') || e).innerText || '').slice(0, 200)));
if (primeTicked) return 'PRIME_SELECTED';
const label = document.getElementById('checkout-secondary-continue-button-id-announce');
if (!label || !vis(label) || !/next step/i.test(label.innerText || '')) return false;
return label.closest('.a-button') || label;  // clicked with a real mouse click by the caller
"""

    _COD_UNAVAILABLE_JS = r"""
const t = (document.body ? document.body.innerText : '').replace(/\s+/g, ' ');
const i = t.search(/cash on delivery\/pay on delivery/i);
return i >= 0 && /^.{0,160}unavailable/i.test(t.slice(i, i + 200));
"""

    def _pay_cod(self, driver, engine, product_name: str) -> bool:
        engine.log("Selecting Amazon Cash on Delivery / Pay on Delivery...", "ACTION")
        self._decline_prime_upsell(driver, engine)
        try:
            cod_off = bool(driver.execute_script(self._COD_UNAVAILABLE_JS))
        except Exception:
            cod_off = False
        if cod_off:
            # 10 Dec 2026, profile 2: "Cash on Delivery/Pay on Delivery … Unavailable for this payment" while an earlier
            # COD order of the same item was still open on that account; the old code "selected" it and failed later.
            raise RuntimeError("COD not available on this account: Amazon marks Cash on Delivery 'Unavailable' for this "
                               "order (often because an earlier COD order of the same item is still open on this "
                               "account). Nothing was ordered; use another profile or another payment method.")
        selected = (
            self._click_label(driver, "cash on delivery/pay on delivery")
            or self._click_label(driver, "pay on delivery")
            or self._click_label(driver, "cash on delivery")
        )
        if not selected:
            raise RuntimeError("Amazon did not show a Cash on Delivery option.")
        engine.log("Cash on Delivery selected on Amazon.", "SUCCESS")
        time.sleep(1.2)
        self._click_label(driver, "use this payment method") or self._click_label(driver, "continue")
        clicked = False
        for _ in range(12):  # the button can appear late (9 Dec 2026, profile 2): look for up to ~12 s
            time.sleep(1)
            self._decline_prime_upsell(driver, engine)
            if self._click_label(driver, "place your order") or self._click_label(driver, "place order"):
                clicked = True
                break
            # 9 Dec 2026 demo: on a repeat order of the same item on the same account Amazon dropped COD and switched
            # the checkout to the saved card ("Pay with credit card **0009"). Never pay that way; say why.
            card_button = driver.execute_script(
                "return [...document.querySelectorAll('input[type=submit],button,span.a-button-text')].filter(e => e.offsetParent)"
                ".map(e => (e.innerText || e.value || '').trim()).find(t => /^pay with .*card/i.test(t)) || ''")
            if card_button:
                raise RuntimeError(
                    f"Amazon switched this order from Cash on Delivery to the saved card ('{card_button}'): Amazon offers no "
                    "COD for a repeat order of this item on this account right now. Nothing was ordered or paid. Use another "
                    "profile, or put the units in one order (Units per order).")
        if not clicked:
            raise RuntimeError("Amazon's 'Place your order' button was not found. Nothing was ordered.")
        else:
            engine.log("Clicked Place your order for Amazon Cash on Delivery.", "SUCCESS")
        confirmed, order_id = self.watch_order_confirmation(
            driver,
            extra_keywords=["order placed, thank you", "thank you for your order"],
            timeout=15,
        )
        try:
            after_text = driver.find_element(By.TAG_NAME, "body").text
        except Exception:
            after_text = ""
        if re.search(r"already ordered|duplicate order|already placed (an|this) order|recently ordered", after_text, re.I):
            engine.log("Amazon shows a duplicate-order warning after 'Place your order' (same item ordered recently).", "WARNING")
        on_thank_you = "thankyou" in (driver.current_url or "").lower() or bool(
            re.search(r"order placed,? thank you|thank you, your order has been placed", after_text, re.I))
        if confirmed and not on_thank_you:
            # an order-number-shaped text on some other page (e.g. a warning naming an earlier order) is not proof
            engine.log("No Amazon thank-you page after 'Place your order': not treating this as a new order.", "WARNING")
            confirmed = False
        if confirmed:
            # The thank-you page holds other 3-7-7 numbers: take the ID from Your Orders (verified live 6 Dec).
            order_id = self._latest_order_id(driver, product_name) or None
        engine.finish_flow(
            success=confirmed,
            status_title="Order Confirmed (Cash on Delivery)" if confirmed else "Place Order clicked - confirmation not seen",
            reason=(
                f"Amazon order confirmed! Order ID: {order_id}."
                if confirmed
                else "Cash on Delivery was selected on Amazon. Check the Chrome window if Place your order is still visible."
            ),
            card_last4="COD",
            product_name=product_name,
            status=None if confirmed else "awaiting_confirmation",
        )
        return True

    def _pay_online_boundary(self, driver, engine, product_name: str, upi_id: str, is_upi: bool) -> bool:
        """UPI or Net Banking up to the payment boundary. 'Place your order and pay' is held by review_guard
        until a person approves this exact pause; the UPI PIN / bank login stays with the person."""
        label = "UPI" if is_upi else "Net Banking"
        engine.log(f"Selecting {label} on Amazon...", "ACTION")
        if is_upi:
            # 8 Dec 2026: Amazon lists UPI as "Scan and Pay with [UPI]" ("You will need to Scan the QR code on the payment
            # page"), radio value …paymentMethod=UnifiedPaymentsInterface…QrCode. Without a UPI ID that QR option is
            # used: after the approved "Place your order and pay" Amazon's payment page shows the QR (upi_watch shows it).
            qr_radio = None
            for _ in range(10):
                qr_radio = next((r for r in driver.find_elements(
                    By.CSS_SELECTOR, "input[type='radio'][value*='UnifiedPaymentsInterface']") if r.is_enabled()), None)
                if qr_radio is not None:
                    break
                time.sleep(1)
            picked = False
            if upi_id:
                picked = self._click_label(driver, "other upi apps") or self._click_label(driver, "upi")
            if not picked and qr_radio is not None:
                picked = bool(self.click_element_hard(driver, qr_radio))  # choosing the option pays nothing
                upi_id = ""  # the QR option has no UPI ID field
                if picked:
                    engine.log("Chose Amazon's 'Scan and Pay with UPI' (QR on Amazon's payment page).", "SUCCESS")
            if not picked:
                raise RuntimeError("UPI not offered: Amazon shows no UPI option for this order (only cards / Pay Later / "
                                   "Net Banking / EMI / COD). Nothing was paid.")
            time.sleep(1)
            if upi_id:
                for field in driver.find_elements(By.XPATH, "//input[contains(@placeholder, 'UPI ID') or contains(@placeholder, 'VPA') or contains(@name, 'upi')]"):
                    if field.is_displayed():
                        field.clear()
                        field.send_keys(upi_id)
                        engine.log("Entered the UPI ID chosen for this order.", "SUCCESS")
                        self._click_label(driver, "verify")
                        time.sleep(2)
                        break
        else:
            if not self._click_label(driver, "net banking"):
                raise RuntimeError("Amazon did not show a Net Banking option. Nothing was paid.")
            time.sleep(1)
            bank = str((getattr(engine, "run_context", None) or {}).get("bank_name") or "").strip()
            if not bank:
                raise RuntimeError("Choose the bank for Net Banking. Nothing was paid.")
            from selenium.webdriver.support.ui import Select
            picked = False
            for sel in driver.find_elements(By.TAG_NAME, "select"):
                try:
                    if sel.is_displayed():
                        opt = next((o for o in Select(sel).options if bank.lower() in (o.text or "").lower()), None)
                        if opt:
                            Select(sel).select_by_visible_text(opt.text)
                            picked = True
                            break
                except Exception:
                    continue
            if not (picked or self._click_label(driver, bank.lower())):
                raise RuntimeError(f"Amazon's Net Banking list has no '{bank}'. Nothing was paid.")
            engine.log(f"Selected {bank} for Net Banking.", "SUCCESS")
        time.sleep(1)
        self._click_label(driver, "use this payment method") or self._click_label(driver, "continue")
        time.sleep(2)
        # Held by the approval pause (approval_id); continues only after a person approves this order + total.
        # The button can appear a moment after "Use this payment method" (9 Dec 2026, profile 2): look for up to 12 s.
        clicked = False
        for _ in range(12):
            self._decline_prime_upsell(driver, engine)
            if (self._click_label(driver, "pay with net banking") or self._click_label(driver, "pay with upi")
                    or self._click_label(driver, "place your order and pay") or self._click_label(driver, "place your order")
                    or self._click_label(driver, "pay now")):
                clicked = True
                break
            time.sleep(1)
        if not clicked:
            raise RuntimeError(f"Amazon's 'Place your order and pay' button was not found for {label}. Nothing was paid.")
        time.sleep(4)
        with engine.lock:
            engine.state["status"] = "awaiting_upi_qr" if is_upi else "awaiting_bank"
            engine.state["upi_qr_active"] = is_upi
        engine.finish_flow(
            success=True,
            status_title="Awaiting UPI approval in your UPI app" if is_upi else "Awaiting your bank login",
            reason=(f"Place your order and pay was approved and clicked on Amazon. Complete the payment in your "
                    f"{'UPI app' if is_upi else 'bank page'}; the order is confirmed only after the payment succeeds."),
            card_last4="UPI" if is_upi else "NETBANKING",
            product_name=product_name,
            status="awaiting_upi_qr" if is_upi else "awaiting_bank",
        )
        return True

    def _pay_card(self, driver, engine, product_name: str, card_index: int, custom_card) -> bool:
        card = get_configured_card(engine, card_index, custom_card)
        number = "".join(char for char in str(card.get("number", "")) if char.isdigit())
        last4 = card_last4(card)
        expiry = str(card.get("expiry", "")).strip()
        cvv = str(card.get("cvv", "")).strip()
        holder = str(card.get("name") or card.get("holder") or "").strip()
        check_mode = bool((getattr(engine, "run_context", None) or {}).get("card_form_check"))
        if len(last4) != 4:
            raise ValueError("The selected card has no last 4 digits.")

        engine.log(f"Opening Amazon cards for the selected card ending in {last4}.", "ACTION")
        saved = not check_mode and self._select_saved_card(driver, last4)
        if saved:
            engine.log(f"Chose the saved Amazon card ending in {last4}.", "SUCCESS")
        elif not check_mode and not card_has_full_details(card):
            account = (getattr(engine, "run_context", None) or {}).get("account", "?")
            raise card_not_saved_error("Amazon", last4, account)
        else:
            self._click_label(driver, "credit or debit card")
            time.sleep(0.8)
            if not (
                self._click_phrase(driver, "add a new credit or debit card")
                or self._click_phrase(driver, "add a credit or debit card")
            ):
                raise RuntimeError("Amazon did not show Add a new credit or debit card.")
            engine.log("Opened Add a new credit or debit card.", "SUCCESS")
            if not self._wait_for_add_card_popup(driver, engine):
                raise RuntimeError("The add-card popup did not open.")
            stop_if_card_check(driver, engine, "Amazon")
            self._fill_add_card_popup(driver, engine, number, holder, expiry, last4)
            engine.log(f"Entered the selected card ending in {last4}.", "SUCCESS")
            if not self._confirm_add_card_popup(driver, engine):
                raise RuntimeError(
                    f"The card ending in {last4} was entered, but Continue on the add-card popup did not close it."
                )
            engine.log("Clicked Continue on the add-card popup.", "SUCCESS")
            time.sleep(1.0)

        if cvv:
            self._confirm_card_cvv(driver, engine, last4, cvv)
        else:  # saved card, no CVV on the laptop: the person types it
            self._select_saved_card(driver, last4)
            wait_for_person_cvv(driver, engine, last4, "Amazon", length_fn=lambda d: self._cvv_field_length(d, last4))
            if not self._click_use_payment_method(driver, engine):
                raise RuntimeError("Use this payment method stayed unavailable after the CVV was entered.")
            engine.log("Clicked Use this payment method.", "SUCCESS")
        self._confirm_billing_address(driver, engine)
        placed = False
        for _attempt in range(8):
            engine.raise_if_cancelled()
            if self._label_visible(driver, "select a billing address"):
                self._confirm_billing_address(driver, engine)
                continue
            if self._click_label(driver, "place your order") or self._click_label(driver, "pay now"):
                engine.log("Clicked Place your order.", "SUCCESS")
                placed = True
                break
            if self._click_pay_with_card(driver, last4):
                engine.log(f"Clicked Pay with card **{last4}.", "SUCCESS")
                placed = True
                time.sleep(1.2)
                if not self._pay_with_card_visible(driver, last4):
                    break
            time.sleep(1.0)
        if not placed:
            raise RuntimeError(f"Amazon did not show Pay with card **{last4} after the address was confirmed.")
        engine.log(f"Submitted the selected card ending in {last4}. Complete any bank verification in the browser.", "SUCCESS")
        confirmed, order_id = self.watch_order_confirmation(driver, timeout=12)
        engine.finish_flow(
            success=confirmed,
            status_title="Amazon Order Confirmed" if confirmed else "Amazon Payment Awaiting Authorization",
            reason=(
                f"Amazon order confirmation detected{f' ({order_id})' if order_id else ''}."
                if confirmed
                else f"Card ending in {last4} was submitted. Enter the bank OTP in the window on your second screen; the "
                     "order is confirmed here once the payment succeeds."
            ),
            card_last4=last4,
            product_name=product_name,
            status=None if confirmed else "awaiting_bank",
        )
        return True

    def _click_phrase(self, driver, phrase: str) -> bool:
        wanted = " ".join(phrase.lower().split())

        def attempt(current) -> bool:
            try:
                elements = current.find_elements(By.CSS_SELECTOR, "a, button, span, div, label, input")
            except Exception:
                return False
            matches = []
            for element in elements:
                try:
                    if not element.is_displayed():
                        continue
                    height = (element.size or {}).get("height") or 0
                    width = (element.size or {}).get("width") or 0
                    if width < 30 or height < 12 or height > 64:
                        continue
                    text = element.text or element.get_attribute("value") or ""
                    first_line = " ".join(text.replace(">", " ").split()).lower()
                    if first_line != wanted and not first_line.startswith(wanted + " "):
                        continue
                    if len(first_line) > len(wanted) + 12:
                        continue
                    matches.append(element)
                except Exception:
                    continue
            matches.sort(key=lambda el: 0 if el.tag_name.lower() in {"a", "button", "input"} else 1)
            for element in matches:
                if self.click_element_hard(current, element):
                    return True
            return False

        return self._visit_documents(driver, attempt)

    def _wait_for_add_card_popup(self, driver, engine, timeout: int = 8) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            engine.raise_if_cancelled()
            if self._add_card_popup_open(driver):
                return True
            time.sleep(0.4)
        return False

    def _add_card_popup_open(self, driver) -> bool:
        def check(current) -> bool:
            try:
                text = current.execute_script(
                    "return (document.body && document.body.innerText || '').toLowerCase();"
                )
            except Exception:
                return False
            return (
                "add a new credit or debit card" in text
                and "card number" in text
                and "expiry" in text
            )

        return self._visit_documents(driver, check)

    def _fill_add_card_popup(self, driver, engine, number: str, holder: str, expiry: str, last4: str) -> None:
        month, year = self._expiry_parts(expiry)
        entered = {"number": False, "expiry": False}

        def fill(current) -> bool:
            try:
                text = current.execute_script(
                    "return (document.body && document.body.innerText || '').toLowerCase();"
                )
            except Exception:
                text = ""
            in_popup = "card number" in text and "expiry" in text
            if not entered["number"]:
                field = self._card_number_input(current)
                if field is not None and (in_popup or self._is_secure_card_frame(current)):
                    if self._type_card_number(current, field, number, last4):
                        entered["number"] = True
            if not entered["expiry"] and self._set_expiry_dropdowns(current, month, year):
                entered["expiry"] = True
                engine.log(f"Set the expiry dropdowns to {month}/{year}.", "SUCCESS")
            if holder and in_popup:
                self._fill_nickname_if_empty(current, holder)
            return False

        self._visit_documents(driver, fill)
        if not entered["number"] or not entered["expiry"]:
            missing = []
            if not entered["number"]:
                missing.append("card number")
            if not entered["expiry"]:
                missing.append("expiry date")
            raise RuntimeError(
                f"The add-card popup is open, but the {' and '.join(missing)} could not be entered."
            )

    def _confirm_add_card_popup(self, driver, engine) -> bool:
        for _attempt in range(5):
            engine.raise_if_cancelled()
            if not self._add_card_popup_open(driver):
                return True
            self._click_popup_continue(driver)
            time.sleep(1.2)
        return not self._add_card_popup_open(driver)

    def _click_popup_continue(self, driver) -> bool:
        def attempt(current) -> bool:
            try:
                elements = current.find_elements(By.CSS_SELECTOR, "button, span, input, a")
            except Exception:
                return False
            for element in elements:
                try:
                    if not element.is_displayed():
                        continue
                    text = " ".join(((element.text or element.get_attribute("value") or "").split())).lower()
                    if text != "continue":
                        continue
                    in_popup = current.execute_script(
                        """
                        let node = arguments[0];
                        for (let i = 0; i < 10 && node; i++) {
                          const text = (node.innerText || '').toLowerCase();
                          if (text.includes('card number') && text.includes('expiry')) return true;
                          node = node.parentElement;
                        }
                        return false;
                        """,
                        element,
                    )
                    if in_popup and self.click_element_hard(current, element):
                        return True
                except Exception:
                    continue
            return False

        return self._visit_documents(driver, attempt)

    def _card_number_input(self, driver):
        xpaths = [
            "//input[contains(translate(@name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'addcreditcardnumber')]",
            "//input[contains(translate(@name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'cardnumber') or contains(translate(@autocomplete,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'cc-number')]",
            "//*[self::label or self::span or self::div][translate(normalize-space(.),'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz')='card number']/following::input[not(@type='hidden') and not(@type='submit')][1]",
        ]
        for xpath in xpaths:
            for element in driver.find_elements(By.XPATH, xpath):
                try:
                    if element.is_displayed() and element.is_enabled():
                        return element
                except Exception:
                    continue
        if not self._is_secure_card_frame(driver):
            return None
        inputs = []
        for element in driver.find_elements(By.CSS_SELECTOR, "input"):
            try:
                field_type = (element.get_attribute("type") or "text").lower()
                if field_type in {"hidden", "submit", "button", "checkbox", "radio", "search"}:
                    continue
                if element.is_displayed() and element.is_enabled():
                    inputs.append(element)
            except Exception:
                continue
        if len(inputs) == 1:
            return inputs[0]
        return None

    def _is_secure_card_frame(self, driver) -> bool:
        try:
            src = driver.execute_script(
                "return ((window.frameElement && (window.frameElement.src || window.frameElement.id || window.frameElement.name)) || '').toLowerCase();"
            )
            text = driver.execute_script("return (document.body && document.body.innerText || '').toLowerCase();")
        except Exception:
            return False
        return any(token in src for token in ("card", "apx", "credit", "pmts")) or "card number" in text

    def _type_card_number(self, driver, field, number: str, last4: str) -> bool:
        self.click_element_hard(driver, field)
        try:
            field.send_keys(Keys.CONTROL, "a")
            field.send_keys(Keys.BACKSPACE)
            field.send_keys(number)
        except Exception:
            return False
        typed = "".join(char for char in (field.get_attribute("value") or "") if char.isdigit())
        if typed.endswith(last4):
            return True
        try:
            field.send_keys(Keys.CONTROL, "a")
            field.send_keys(Keys.BACKSPACE)
            for digit in number:
                field.send_keys(digit)
                time.sleep(0.02)
        except Exception:
            return False
        typed = "".join(char for char in (field.get_attribute("value") or "") if char.isdigit())
        return not typed or typed.endswith(last4)

    def _set_expiry_dropdowns(self, driver, month: str, year: str) -> bool:
        month_choices = [month, str(int(month))]
        year_choices = [year, year[-2:]]
        try:
            widgets = driver.execute_script(
                """
                const norm = (value) => (value || '').replace(/\\s+/g, ' ').trim().toLowerCase();
                const visible = (el) => {
                  const rect = el.getBoundingClientRect();
                  const style = window.getComputedStyle(el);
                  return rect.width > 28 && rect.height > 16 && style.display !== 'none' && style.visibility !== 'hidden';
                };
                const labels = [...document.querySelectorAll('label, span, div, p, td')].filter((el) => {
                  const text = norm(el.innerText || el.textContent);
                  if (!['expiry date', 'expiration date', 'expiry'].includes(text)) return false;
                  const rect = el.getBoundingClientRect();
                  return rect.width > 20 && rect.height >= 8 && rect.height < 48;
                });
                if (!labels.length) return null;
                const label = labels[0];
                let node = label.parentElement;
                const isDropdownFace = (el) => {
                  const compact = (el.innerText || el.textContent || '').replace(/\\s+/g, '');
                  const digits = compact.replace(/\\D/g, '');
                  if (!digits || digits.length > 4 || compact.length > digits.length + 2 || !visible(el)) return false;
                  const rect = el.getBoundingClientRect();
                  return rect.width <= 180 && rect.height <= 64;
                };
                const distinct = (items) => {
                  const picked = [];
                  items.sort((a, b) => a.getBoundingClientRect().left - b.getBoundingClientRect().left);
                  for (const item of items) {
                    const left = item.getBoundingClientRect().left;
                    if (picked.every((other) => Math.abs(other.getBoundingClientRect().left - left) > 24)) picked.push(item);
                  }
                  return picked;
                };
                for (let depth = 0; depth < 6 && node; depth += 1) {
                  const faces = distinct([...node.querySelectorAll('button, select, span, div')].filter(isDropdownFace));
                  if (faces.length >= 2) {
                    const selectFor = (face) => {
                      const root = face.closest('.a-dropdown-container') || face.parentElement;
                      return face.tagName === 'SELECT' ? face : (root ? root.querySelector('select') : null);
                    };
                    return {
                      monthSelect: selectFor(faces[0]),
                      yearSelect: selectFor(faces[1]),
                      monthButton: faces[0],
                      yearButton: faces[1],
                    };
                  }
                  const labelRect = label.getBoundingClientRect();
                  const nearby = [...node.querySelectorAll('select')].filter((sel) => {
                    const box = (sel.closest('.a-dropdown-container') || sel.parentElement || sel).getBoundingClientRect();
                    return Math.abs(box.top - labelRect.top) < 80 && box.left + 8 >= labelRect.left;
                  });
                  const orderedSelects = distinct(nearby);
                  if (orderedSelects.length >= 2) {
                    return {
                      monthSelect: orderedSelects[0],
                      yearSelect: orderedSelects[1],
                      monthButton: orderedSelects[0],
                      yearButton: orderedSelects[1],
                    };
                  }
                  node = node.parentElement;
                }
                return null;
                """
            )
        except Exception:
            widgets = None
        if not widgets:
            return False
        month_ok = self._apply_expiry_dropdown(
            driver, widgets.get("monthSelect"), widgets.get("monthButton"), month_choices
        )
        year_ok = self._apply_expiry_dropdown(
            driver, widgets.get("yearSelect"), widgets.get("yearButton"), year_choices
        )
        return month_ok and year_ok

    def _apply_expiry_dropdown(self, driver, select_box, button, choices) -> bool:
        if select_box is not None:
            self._choose_option(select_box, choices)
            if self._dropdown_shows(select_box, choices) or self._dropdown_shows(button, choices):
                return True
        if button is None:
            return False
        self.click_element_hard(driver, button)
        time.sleep(0.4)
        if not self._click_dropdown_choice(driver, choices):
            return self._dropdown_shows(button, choices)
        time.sleep(0.3)
        return self._dropdown_shows(select_box, choices) or self._dropdown_shows(button, choices)

    def _dropdown_shows(self, element, choices) -> bool:
        if element is None:
            return False
        try:
            if element.tag_name.lower() == "select":
                selected = Select(element).first_selected_option
                texts = [selected.get_attribute("value") or "", selected.text or ""]
            else:
                texts = [element.text or "", element.get_attribute("value") or ""]
        except Exception:
            return False
        return any(self._choice_matches(text, choices) for text in texts)

    def _choice_matches(self, text, choices) -> bool:
        cleaned = " ".join((text or "").split())
        if not cleaned:
            return False
        digits = re.sub(r"\D", "", cleaned)
        for choice in choices:
            choice_digits = re.sub(r"\D", "", str(choice))
            if cleaned == str(choice) or (digits and digits == choice_digits):
                return True
            if digits and choice_digits and digits.lstrip("0") == choice_digits.lstrip("0") and abs(len(digits) - len(choice_digits)) <= 1:
                return True
        return False

    def _click_dropdown_choice(self, driver, choices) -> bool:
        matches = []
        try:
            elements = driver.find_elements(By.CSS_SELECTOR, "a, button, li, option, span, div")
        except Exception:
            return False
        for element in elements:
            try:
                if not element.is_displayed():
                    continue
                text = " ".join((element.text or "").split())
                if len(text) > 6 or not self._dropdown_shows(element, choices):
                    continue
                height = (element.size or {}).get("height") or 0
                width = (element.size or {}).get("width") or 0
                if height < 12 or height > 52 or width < 16:
                    continue
                matches.append(element)
            except Exception:
                continue
        matches.sort(key=lambda el: 0 if el.tag_name.lower() in {"a", "option", "li", "button"} else 1)
        for element in matches:
            if self.click_element_hard(driver, element):
                return True
        return False

    def _select_kind(self, element) -> str:
        values = []
        for option in element.find_elements(By.TAG_NAME, "option"):
            raw = f"{option.get_attribute('value') or ''} {option.text or ''}"
            digits = re.sub(r"\D", "", raw)
            if digits:
                values.append(digits)
        if any(len(value) == 4 and value.startswith("20") for value in values):
            return "year"
        numeric = [int(value) for value in values if value.isdigit() and len(value) <= 2]
        if numeric and all(1 <= value <= 12 for value in numeric):
            return "month"
        return ""

    def _choose_option(self, element, choices) -> bool:
        wanted = {str(choice).strip() for choice in choices if str(choice).strip()}
        try:
            selected = element.parent.execute_script(
                """
                const select = arguments[0];
                const wanted = new Set(arguments[1]);
                const option = [...select.options].find((item) => {
                  const value = (item.value || '').trim();
                  const text = (item.textContent || '').replace(/\\s+/g, ' ').trim();
                  return wanted.has(value) || wanted.has(text);
                });
                if (!option) return false;
                select.value = option.value;
                option.selected = true;
                const root = select.closest('.a-dropdown-container') || select.parentElement;
                const prompt = root && root.querySelector('.a-dropdown-prompt');
                if (prompt) prompt.textContent = (option.textContent || '').trim();
                select.dispatchEvent(new Event('input', {bubbles: true}));
                select.dispatchEvent(new Event('change', {bubbles: true}));
                return true;
                """,
                element,
                list(wanted),
            )
            if selected:
                return True
        except Exception:
            pass
        try:
            select = Select(element)
        except Exception:
            return False
        for choice in wanted:
            for method in (select.select_by_visible_text, select.select_by_value):
                try:
                    method(choice)
                    return True
                except Exception:
                    continue
        return False

    def _fill_nickname_if_empty(self, driver, holder: str) -> None:
        fields = driver.find_elements(
            By.XPATH,
            "//*[self::label or self::span][translate(normalize-space(.),'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz')='nickname']/following::input[not(@type='hidden')][1]",
        )
        for field in fields:
            try:
                if field.is_displayed() and not (field.get_attribute("value") or "").strip():
                    field.send_keys(holder)
                    return
            except Exception:
                continue

    def _select_saved_card(self, driver, last4: str) -> bool:
        phrase = f"ending in {last4}"

        def attempt(current) -> bool:
            matches = []
            try:
                elements = current.find_elements(By.CSS_SELECTOR, "label, span, div, a, input")
            except Exception:
                return False
            for element in elements:
                try:
                    if not element.is_displayed():
                        continue
                    text = " ".join((element.text or "").split()).lower()
                    if phrase not in text or "enter cvv" in text or len(text) > 60:
                        continue
                    height = (element.size or {}).get("height") or 0
                    if height < 10 or height > 56:
                        continue
                    matches.append(element)
                except Exception:
                    continue
            matches.sort(key=lambda el: (0 if el.tag_name.lower() in {"label", "a", "input"} else 1, len(el.text or "")))
            for element in matches:
                self.click_element_hard(current, element)
                try:
                    current.execute_script(
                        """
                        let node = arguments[0];
                        for (let i = 0; i < 6 && node; i += 1) {
                          const radio = node.querySelector && node.querySelector('input[type="radio"]');
                          if (radio) { radio.click(); break; }
                          node = node.parentElement;
                        }
                        """,
                        element,
                    )
                except Exception:
                    pass
                return True
            return False

        return self._visit_documents(driver, attempt)

    def _confirm_card_cvv(self, driver, engine, last4: str, cvv: str) -> None:
        entered = False
        for _attempt in range(4):
            engine.raise_if_cancelled()
            self._select_saved_card(driver, last4)
            time.sleep(0.7)
            if self._enter_card_cvv(driver, last4, cvv):
                entered = True
                break
        if not entered:
            raise RuntimeError(f"Could not enter the CVV for the card ending in {last4}.")
        engine.log(f"Entered the CVV for the card ending in {last4}.", "SUCCESS")
        if not self._click_use_payment_method(driver, engine):
            raise RuntimeError("Use this payment method stayed unavailable after the CVV was entered.")
        engine.log("Clicked Use this payment method.", "SUCCESS")

    def _enter_card_cvv(self, driver, last4: str, cvv: str) -> bool:
        try:
            driver.switch_to.default_content()
        except Exception:
            return False
        iframe = self._cvv_iframe(driver, last4)
        if iframe is not None and self._type_cvv_in_frame(driver, iframe, cvv):
            return True

        def attempt(current) -> bool:
            field = self._cvv_input(current, last4)
            return field is not None and self._type_cvv(field, cvv)

        return self._visit_documents(driver, attempt)

    def _cvv_iframe(self, driver, last4: str):
        try:
            frames = [frame for frame in driver.find_elements(By.CSS_SELECTOR, "iframe") if frame.is_displayed()]
        except Exception:
            return None
        matches = []
        for frame in frames:
            marker = " ".join(
                frame.get_attribute(attr) or ""
                for attr in ("name", "id", "src", "class")
            ).lower()
            if not any(token in marker for token in ("verificationnumber", "cvv", "secure-field", "securefield")):
                continue
            matches.append(frame)
            try:
                owned = driver.execute_script(
                    """
                    const last4 = arguments[1];
                    const norm = (value) => (value || '').replace(/\\s+/g, ' ').trim().toLowerCase();
                    let node = arguments[0];
                    for (let i = 0; i < 12 && node; i += 1) {
                      const text = norm(node.innerText);
                      const endings = text.match(/ending in \\d{4}/g) || [];
                      if (endings.length === 1 && endings[0] === 'ending in ' + last4) return true;
                      node = node.parentElement;
                    }
                    return false;
                    """,
                    frame,
                    last4,
                )
            except Exception:
                owned = False
            if owned:
                return frame
        if len(matches) == 1:
            try:
                page = driver.execute_script("return (document.body && document.body.innerText || '').toLowerCase();")
            except Exception:
                page = ""
            if f"ending in {last4}" in page:
                return matches[0]
        return None

    def _type_cvv_in_frame(self, driver, iframe, cvv: str) -> bool:
        try:
            self.click_element_hard(driver, iframe)
            driver.switch_to.frame(iframe)
            field = self._first_cvv_input(driver)
            if field is None:
                nested = driver.find_elements(By.CSS_SELECTOR, "iframe")
                if nested:
                    driver.switch_to.frame(nested[0])
                    field = self._first_cvv_input(driver)
            if field is None:
                return False
            return self._type_cvv(field, cvv)
        except Exception:
            return False
        finally:
            try:
                driver.switch_to.default_content()
            except Exception:
                pass

    def _first_cvv_input(self, driver):
        for element in driver.find_elements(By.CSS_SELECTOR, "input"):
            try:
                field_type = (element.get_attribute("type") or "text").lower()
                if field_type in {"hidden", "submit", "button", "checkbox", "radio", "search"}:
                    continue
                if element.is_displayed() and element.is_enabled():
                    return element
            except Exception:
                continue
        return None

    def _cvv_field_length(self, driver, last4: str) -> int:
        """Characters in this card's CVV field (iframe or page); the value itself is never read."""
        length_js = "return (arguments[0].value || '').length;"
        try:
            driver.switch_to.default_content()
        except Exception:
            return 0
        iframe = self._cvv_iframe(driver, last4)
        if iframe is not None:
            try:
                driver.switch_to.frame(iframe)
                field = self._first_cvv_input(driver)
                if field is None:
                    nested = driver.find_elements(By.CSS_SELECTOR, "iframe")
                    if nested:
                        driver.switch_to.frame(nested[0])
                        field = self._first_cvv_input(driver)
                if field is not None:
                    return int(driver.execute_script(length_js, field) or 0)
            except Exception:
                pass
            finally:
                try:
                    driver.switch_to.default_content()
                except Exception:
                    pass
        found = [0]

        def visit(current) -> bool:
            field = self._cvv_input(current, last4)
            if field is None:
                return False
            found[0] = int(current.execute_script(length_js, field) or 0)
            return True

        self._visit_documents(driver, visit)
        return found[0]

    def _cvv_input(self, driver, last4: str):
        try:
            return driver.execute_script(
                """
                const last4 = arguments[0];
                const norm = (value) => (value || '').replace(/\\s+/g, ' ').trim().toLowerCase();
                const inputs = [...document.querySelectorAll('input')].filter((el) => {
                  const type = (el.getAttribute('type') || 'text').toLowerCase();
                  const rect = el.getBoundingClientRect();
                  return !['hidden', 'submit', 'button', 'checkbox', 'radio', 'search'].includes(type)
                    && rect.width > 24 && rect.height > 14;
                });
                return inputs.find((input) => {
                  let node = input.parentElement;
                  for (let i = 0; i < 8 && node; i += 1) {
                    const text = norm(node.innerText);
                    const endings = text.match(/ending in \\d{4}/g) || [];
                    if (text.includes('cvv') && endings.length === 1 && endings[0] === 'ending in ' + last4) return true;
                    node = node.parentElement;
                  }
                  return false;
                }) || null;
                """,
                last4,
            )
        except Exception:
            return None

    def _type_cvv(self, field, cvv: str) -> bool:
        try:
            field.click()
            field.send_keys(Keys.CONTROL, "a")
            field.send_keys(Keys.BACKSPACE)
            for digit in cvv:
                field.send_keys(digit)
                time.sleep(0.05)
        except Exception:
            return False
        typed = "".join(char for char in (field.get_attribute("value") or "") if char.isdigit())
        return not typed or typed == cvv

    def _click_use_payment_method(self, driver, engine) -> bool:
        for _attempt in range(8):
            engine.raise_if_cancelled()
            if self._card_save_dialog_visible(driver):
                if self._click_enabled_label(driver, "continue without saving"):
                    time.sleep(1.0)
                    if not self._card_save_dialog_visible(driver):
                        engine.log("Clicked Continue without saving.", "SUCCESS")
                continue
            if self._place_order_visible(driver):
                return True
            if self._label_visible(driver, "select a billing address"):
                return True
            if self._click_enabled_label(driver, "use this payment method"):
                time.sleep(1.2)
                if self._card_save_dialog_visible(driver):
                    continue
                if self._place_order_visible(driver) or not self._label_visible(driver, "enter cvv"):
                    return True
            time.sleep(0.6)
        return self._place_order_visible(driver) and not self._card_save_dialog_visible(driver)

    def _confirm_billing_address(self, driver, engine) -> None:
        if not self._label_visible(driver, "select a billing address"):
            return
        engine.log("Confirming the Amazon billing address...", "ACTION")
        for _attempt in range(6):
            engine.raise_if_cancelled()
            if not self._label_visible(driver, "select a billing address"):
                engine.log("Clicked Use this address.", "SUCCESS")
                return
            self._click_label(driver, "use this address")
            time.sleep(1.2)
        if self._label_visible(driver, "select a billing address"):
            raise RuntimeError("Amazon asked to confirm the billing address, but Use this address was not accepted.")
        engine.log("Clicked Use this address.", "SUCCESS")

    def _card_save_dialog_visible(self, driver) -> bool:
        return self._label_visible(driver, "your card is not saved yet")

    def _label_visible(self, driver, label: str) -> bool:
        wanted = " ".join(label.split()).lower()

        def check(current) -> bool:
            try:
                text = current.execute_script("return (document.body && document.body.innerText || '').toLowerCase();")
            except Exception:
                return False
            return wanted in text

        return self._visit_documents(driver, check)

    def _click_enabled_label(self, driver, label: str) -> bool:
        wanted = " ".join(label.split()).lower()

        def attempt(current) -> bool:
            try:
                elements = current.find_elements(By.CSS_SELECTOR, "button, span, input, a, div")
            except Exception:
                return False
            for element in elements:
                try:
                    if not element.is_displayed():
                        continue
                    text = " ".join(((element.text or element.get_attribute("value") or "").split())).lower()
                    if text != wanted:
                        continue
                    enabled = current.execute_script(
                        """
                        let node = arguments[0];
                        for (let i = 0; i < 6 && node; i += 1) {
                          const cls = (node.className || '').toString().toLowerCase();
                          if (cls.includes('disabled') || node.getAttribute('aria-disabled') === 'true') return false;
                          if (node.matches && node.matches('input[disabled], button[disabled]')) return false;
                          if (cls.includes('a-button') && node.querySelector('input[disabled], button[disabled]')) return false;
                          node = node.parentElement;
                        }
                        return true;
                        """,
                        element,
                    )
                    if enabled and self.click_element_hard(current, element):
                        return True
                except Exception:
                    continue
            return False

        return self._visit_documents(driver, attempt)

    def _click_pay_with_card(self, driver, last4: str) -> bool:
        def attempt(current) -> bool:
            try:
                elements = current.find_elements(By.CSS_SELECTOR, "button, input, a, span, div")
            except Exception:
                return False
            matches = []
            for element in elements:
                try:
                    if not element.is_displayed():
                        continue
                    text = " ".join(((element.text or element.get_attribute("value") or "").split())).lower()
                    if not text.startswith("pay with card") or last4 not in text or len(text) > 40:
                        continue
                    width = (element.size or {}).get("width") or 0
                    height = (element.size or {}).get("height") or 0
                    if width < 80 or height < 24:
                        continue
                    matches.append(element)
                except Exception:
                    continue
            matches.sort(key=lambda el: 0 if el.tag_name.lower() in {"button", "input", "a"} else 1)
            for element in matches:
                if self.click_element_hard(current, element):
                    return True
            return False

        return self._visit_documents(driver, attempt)

    def _pay_with_card_visible(self, driver, last4: str) -> bool:
        def check(current) -> bool:
            try:
                text = current.execute_script("return (document.body && document.body.innerText || '').toLowerCase();")
            except Exception:
                return False
            return "pay with card" in text and last4 in text

        return self._visit_documents(driver, check)

    def _place_order_visible(self, driver) -> bool:
        def check(current) -> bool:
            try:
                text = current.execute_script("return (document.body && document.body.innerText || '').toLowerCase();")
            except Exception:
                return False
            return "place your order" in text

        return self._visit_documents(driver, check)

    def _expiry_parts(self, expiry: str):
        digits = re.sub(r"\D", "", expiry)
        if len(digits) >= 6:
            return digits[:2], digits[2:6]
        if len(digits) >= 4:
            return digits[:2], "20" + digits[2:4]
        raise ValueError("The selected card expiry must include a month and a year.")

    def _visit_documents(self, driver, visitor) -> bool:
        def run_here() -> bool:
            try:
                return bool(visitor(driver))
            except Exception:
                return False

        try:
            driver.switch_to.default_content()
        except Exception:
            return False
        if run_here():
            try:
                driver.switch_to.default_content()
            except Exception:
                pass
            return True
        try:
            frame_count = len(driver.find_elements(By.CSS_SELECTOR, "iframe, frame"))
        except Exception:
            frame_count = 0
        for index in range(frame_count):
            try:
                driver.switch_to.default_content()
                frames = driver.find_elements(By.CSS_SELECTOR, "iframe, frame")
                if index >= len(frames):
                    break
                driver.switch_to.frame(frames[index])
                if run_here():
                    driver.switch_to.default_content()
                    return True
                nested_count = len(driver.find_elements(By.CSS_SELECTOR, "iframe, frame"))
                for nested_index in range(nested_count):
                    driver.switch_to.default_content()
                    parent_frames = driver.find_elements(By.CSS_SELECTOR, "iframe, frame")
                    if index >= len(parent_frames):
                        break
                    driver.switch_to.frame(parent_frames[index])
                    nested_frames = driver.find_elements(By.CSS_SELECTOR, "iframe, frame")
                    if nested_index >= len(nested_frames):
                        break
                    driver.switch_to.frame(nested_frames[nested_index])
                    if run_here():
                        driver.switch_to.default_content()
                        return True
            except Exception:
                continue
        try:
            driver.switch_to.default_content()
        except Exception:
            pass
        return False

    def _latest_order_id(self, driver, product_name: str):
        import re as _re
        words = [w for w in _re.findall(r"[a-z0-9]+", (product_name or "").lower()) if len(w) > 2][:3]
        try:
            driver.get("https://www.amazon.in/gp/css/order-history")
            for _ in range(10):
                time.sleep(1)
                text = driver.find_element(By.TAG_NAME, "body").text
                for block in _re.split(r"(?i)order placed", text)[1:]:
                    match = _re.search(r"ORDER #\s*(\d{3}-\d{7}-\d{7})", block)
                    if match and all(w in block.lower() for w in words):
                        return match.group(1)
        except Exception:
            return None
        return None
