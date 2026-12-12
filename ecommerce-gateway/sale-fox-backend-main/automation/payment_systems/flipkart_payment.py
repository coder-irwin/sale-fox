"""
Dedicated Flipkart Autonomous Payment System
Handles:
- Cash on Delivery (COD) auto-selection
- Hardware click 'Place Order' / 'Confirm Order' via CDP
- 3-character Captcha loop with real-time UI modal alert
- Real Order ID extraction (OD...) & orders.csv record
- UPI & Card injection
"""

import re
import time
import logging
from typing import Dict, Any, Optional
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from .base_payment import (card_form_visible, BasePaymentSystem, card_has_full_details, card_last4, card_not_saved_error,
                           cvv_length_anywhere, get_configured_card, stop_if_card_check, wait_for_person_cvv)

logger = logging.getLogger("FlipkartPaymentSystem")


class FlipkartPaymentSystem(BasePaymentSystem):
    def __init__(self):
        super().__init__("Flipkart")

    def ensure_checkout_payment_page(self, driver, engine, timeout: int = 45) -> None:
        """Move from the post-Buy-Now checkout screens onto Flipkart payment options."""
        engine.log("Continuing Flipkart checkout to the payment page...", "ACTION")
        deadline = time.time() + timeout
        last_action = ""
        while time.time() < deadline:
            engine.raise_if_cancelled()
            try:
                driver.switch_to.default_content()
            except Exception:
                pass
            if self._payment_page_ready(driver):
                engine.log("Flipkart payment options are on screen.", "SUCCESS")
                return
            if self._login_is_blocking(driver):
                time.sleep(1.2)
                continue
            action = self._click_exact(driver, ["deliver here", "deliver to this address"])
            if not action:
                action = self._click_exact(driver, ["accept & continue"])
            if not action and self._ready_for_order_continue(driver):
                action = self._click_exact(driver, ["continue"])
            if action and action != last_action:
                engine.log(f"Advanced Flipkart checkout with '{action}'.", "ACTION")
                last_action = action
            time.sleep(1.2)
        raise RuntimeError("Flipkart did not reach the payment page after Buy Now.")

    def process_payment(
        self,
        driver,
        engine,
        product_name: str,
        payment_method: str = "cod",
        upi_id: str = "",
        card_index: int = 0,
        custom_card: Optional[Dict[str, Any]] = None,
        quantity: int = 1,
        customer_info: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Executes Flipkart final payment step according to selected payment method."""
        p_meth = (payment_method or "cod").lower()
        engine.log(f"Arrived on Flipkart Payment Stage. Selected Option: {p_meth.upper()}", "ACTION")

        with engine.lock:
            engine.state["current_step"] = 5
            engine.state["progress"] = 90

        self.ensure_checkout_payment_page(driver, engine)

        # ---------------- 1. CASH ON DELIVERY (COD) ----------------
        if "cod" in p_meth:
            engine.log("Selecting Cash on Delivery on Flipkart...", "ACTION")
            # Flipkart greys COD out per order and explains why in its (?) bubble (11 Dec 2026: "Cash on Delivery(CoD) is
            # not available for this order. It may not be supported for the product or selected area, or because of
            # recent account activity."). Show those words; stop instead of pretending.
            import store_says
            words = store_says.option_unavailable(driver, r"cash on delivery")
            if words:
                raise RuntimeError(store_says.unavailable_message(engine, "Flipkart", "Cash on Delivery", words,
                                                                  store_says.page_total(driver)))
            if not self._select_cash_on_delivery(driver):
                # 11 Dec 2026, profile 1: Flipkart offers COD only with an online advance ("Pay ₹250 advance").
                # Paying it is a real online payment: never done automatically; say what Flipkart asks for.
                advance = store_says.advance_words(driver)
                if advance:
                    raise RuntimeError(store_says.unavailable_message(
                        engine, "Flipkart", "Cash on Delivery", advance, store_says.page_total(driver),
                        headline="Cash on Delivery needs an online advance on this profile"))
                raise RuntimeError("Flipkart did not show a usable Cash on Delivery option (no Place Order button "
                                   "after selecting it). Nothing was ordered.")
            engine.log("Cash on Delivery selected. Waiting for the COD payment action...", "SUCCESS")
            time.sleep(1.5)

            place_order_clicked = False
            place_clicks = 0
            last_click = 0.0
            for _attempt in range(10):
                engine.raise_if_cancelled()
                if place_clicks >= 2:
                    break
                if self._click_cod_confirm(driver):
                    place_clicks += 1
                    last_click = time.time()
                    engine.log(f"Clicked the yellow Place Order button (click {place_clicks} of max 2).", "SUCCESS")
                    place_order_clicked = True
                    # Give Flipkart time to react (COD confirm dialog, captcha or success page) before any retry.
                    for _ in range(10):
                        time.sleep(0.5)
                        if (not self._place_order_visible(driver) or self._cod_confirm_dialog_visible(driver)
                                or "thanks for shopping with us" in driver.page_source.lower()):
                            break
                    if not self._place_order_visible(driver) or self._cod_confirm_dialog_visible(driver):
                        break
                    engine.log("Place Order is still on screen after 5 s. Clicking it once more.", "ACTION")
                time.sleep(0.8)
            if not place_order_clicked:
                raise RuntimeError("Cash on Delivery is open, but the Place Order button was not clicked.")

            engine.log("Monitoring order confirmation and captcha verification...", "ACTION")
            order_confirmed = False
            confirmed_id = None
            deadline = time.time() + 45

            while time.time() < deadline:
                engine.raise_if_cancelled()
                time.sleep(1.0)
                if self._cod_confirm_dialog_visible(driver):
                    if self._click_visible_label(driver, "confirm order"):
                        engine.log("Clicked Confirm order on the Cash on Delivery dialog.", "SUCCESS")
                    continue
                if self._place_order_visible(driver) and place_clicks < 3 and time.time() - last_click > 6:
                    if self._click_cod_confirm(driver):
                        place_clicks += 1
                        last_click = time.time()
                        engine.log(f"Clicked the yellow Place Order button (click {place_clicks} of max 3).", "SUCCESS")
                    continue
                # Check if Flipkart requires 3-digit Captcha
                captcha_inputs = driver.find_elements(By.XPATH, "//input[@id='captcha' or contains(@placeholder, 'characters') or contains(@class, '_16q7du') or contains(@class, 'captcha')]")
                if any(ci.is_displayed() for ci in captcha_inputs):
                    engine.log("[ACTION REQUIRED] Flipkart displayed a 3-character Captcha. Please enter it in Chrome to confirm your order!", "ALERT")
                    with engine.lock:
                        engine.state["status"] = "awaiting_otp"
                        engine.state["otp_required"] = True
                        engine.state["otp_target"] = "3-Digit Captcha"
                    while any(ci.is_displayed() for ci in driver.find_elements(By.XPATH, "//input[@id='captcha' or contains(@placeholder, 'characters') or contains(@class, '_16q7du') or contains(@class, 'captcha')]")) and time.time() < deadline:
                        time.sleep(1.0)
                    # Click Confirm Order after captcha
                    for cb in driver.find_elements(By.XPATH, "//button[contains(., 'CONFIRM ORDER') or contains(., 'Confirm Order') or contains(., 'SUBMIT')]"):
                        if cb.is_displayed():
                            self.click_element_hard(driver, cb)
                            time.sleep(2)
                            break

                cur_body = driver.page_source
                cur_url = driver.current_url.lower()
                matches = self.watch_order_confirmation(driver, ["thanks for shopping with us"], timeout=1)
                if matches[0]:
                    confirmed_id = matches[1]
                    order_confirmed = True
                    break

            if order_confirmed and not confirmed_id:
                confirmed_id = self._latest_order_id(driver, product_name)
            if order_confirmed:
                engine.log(
                    f"FLIPKART ORDER CONFIRMED!{f' Order ID: {confirmed_id}' if confirmed_id else ''}",
                    "SUCCESS",
                )
                # (The order is recorded by finish_flow -> order_log, the single order store. A second legacy CSV
                #  in ~/.sale-fox/orders.csv was written here until 6 Dec 2026; removed: duplicate data outside the project.)

                engine.finish_flow(
                    success=True,
                    status_title="Order Confirmed (Cash on Delivery)",
                    reason=(
                        f"Order successfully placed on Flipkart! Order ID: {confirmed_id}."
                        if confirmed_id
                        else "Flipkart order confirmation detected. Verify the order details in the browser."
                    ),
                    card_last4="COD",
                    product_name=product_name
                )
                return True
            else:
                engine.log("Notice: Order pending final confirmation or captcha in Chrome.", "ALERT")
                engine.finish_flow(
                    success=True,
                    status_title="Order Pending Final Confirmation",
                    reason=f"Checkout reached payment step. Please verify and confirm it in the live view.",
                    card_last4="COD",
                    product_name=product_name,
                    status="awaiting_confirmation",
                )
                return True

        # ---------------- 2. UPI / NET BANKING (stop at the payment boundary) ----------------
        # The bot selects the method (+ UPI ID / bank), then clicks "Pay ₹X". That click is held by review_guard
        # until a person approves this exact pause (approval_id). After it, the UPI PIN or the bank login is
        # done by the person in their UPI app / bank page; the bot never handles either.
        elif "upi" in p_meth or "netbank" in p_meth:
            is_upi = "upi" in p_meth
            label = "UPI" if is_upi else "Net Banking"
            engine.log(f"Selecting {label} on Flipkart...", "ACTION")
            # Flipkart greys out methods it does not allow for an order ("UPI  Unavailable" on a ₹5.98 lakh order,
            # 8 Dec 2026). Clicking it changed nothing and the card form's Pay button was taken instead: stop here.
            import store_says
            words = store_says.option_unavailable(driver, "UPI" if is_upi else "Net ?Banking")
            if words:  # 11 Dec 2026, ₹1,06,280 order: "UPI cannot be used for payments over ₹1,00,000."
                raise RuntimeError(store_says.unavailable_message(engine, "Flipkart", label, words,
                                                                  store_says.page_total(driver)))
            option = self._click_contains(driver, ["upi"] if is_upi else ["net banking", "netbanking"])
            if not option:
                raise RuntimeError(f"Flipkart offers no {label} for this order (it lists payment methods per order; "
                                   f"9 Dec 2026 a ₹159 cable had none). Nothing was paid; choose another method.")
            time.sleep(1.5)
            opened = lambda: bool(driver.execute_script("""return [...document.querySelectorAll('button,[role=button],input')]
                .some(e => e.offsetParent && (/^(show qr code|pay\\b)/i.test((e.innerText || '').trim()) || /upi id|vpa/i.test(e.placeholder || '')));"""))
            if not opened():
                # 8 Dec 2026: the click hit the label, which does not react; the whole tile opens the panel ("Show QR code")
                tile = driver.execute_script("""const want = arguments[0];
                  const leaf = [...document.querySelectorAll('*')].find(e => e.offsetParent && e.childElementCount === 0 &&
                    new RegExp('^' + want + '$', 'i').test((e.innerText || '').trim()));
                  let n = leaf; for (let i = 0; i < 6 && n; i++) { const r = n.getBoundingClientRect();
                    if (r.width > 400 && r.height > 40) return n; n = n.parentElement; }
                  return leaf || null;""", "UPI" if is_upi else "Net Banking")
                if tile is not None:
                    from selenium.webdriver.common.action_chains import ActionChains
                    ActionChains(driver).move_to_element(tile).click().perform()
                    time.sleep(2)
            if is_upi and upi_id:
                for u_inp in driver.find_elements(By.XPATH, "//input[contains(@placeholder, 'UPI ID') or contains(@placeholder, 'VPA') or contains(@name, 'upi')]"):
                    if u_inp.is_displayed():
                        u_inp.clear()
                        u_inp.send_keys(upi_id)
                        driver.execute_script("arguments[0].dispatchEvent(new Event('input', {bubbles: true}));", u_inp)
                        engine.log("Entered the UPI ID chosen for this order.", "SUCCESS")
                        for v_btn in driver.find_elements(By.XPATH, "//button[normalize-space()='Verify' or normalize-space()='VERIFY']"):
                            if v_btn.is_displayed():
                                self.click_element_hard(driver, v_btn)
                                time.sleep(2)
                                break
                        break
            if not is_upi:
                bank = str((getattr(engine, "run_context", None) or {}).get("bank_name") or "").strip()
                if not bank:
                    raise RuntimeError("Choose the bank for Net Banking. Nothing was paid.")
                if not (self._click_contains(driver, [bank]) or self._select_bank_dropdown(driver, bank)):
                    raise RuntimeError(f"Flipkart's Net Banking list has no '{bank}'. Nothing was paid.")
                engine.log(f"Selected {bank} for Net Banking.", "SUCCESS")
                time.sleep(1)
            if is_upi and [f for f in driver.find_elements(By.XPATH, "//input[contains(@placeholder, 'XXXX XXXX')]") if f.is_displayed()]:
                raise RuntimeError("Flipkart is still showing the card form, not UPI. Nothing was paid.")
            pay = [b for b in driver.find_elements(By.XPATH, "//button[starts-with(normalize-space(.), 'Pay') or starts-with(normalize-space(.), 'PAY')]") if b.is_displayed()]
            if not pay and is_upi:  # desktop UPI = "Scan QR and Pay": the QR is revealed only after approval
                pay = [b for b in driver.find_elements(By.XPATH, "//*[normalize-space()='Show QR code']") if b.is_displayed()]
            if not pay:
                raise RuntimeError(f"Flipkart showed no 'Pay' button for {label}. Nothing was paid.")
            self.click_element_hard(driver, pay[0])  # held by the approval pause; continues only after approval
            time.sleep(4)
            with engine.lock:
                engine.state["status"] = "awaiting_upi_qr" if is_upi else "awaiting_bank"
                engine.state["upi_qr_active"] = is_upi
            engine.finish_flow(
                success=True,
                status_title="Awaiting UPI approval in your UPI app" if is_upi else "Awaiting your bank login",
                reason=(f"Pay was approved and clicked on Flipkart. Complete the payment in your {'UPI app' if is_upi else 'bank page'}; "
                        "the order is confirmed only after the payment succeeds (check My Orders / tracking)."),
                card_last4="UPI" if is_upi else "NETBANKING",
                product_name=product_name,
                status="awaiting_upi_qr" if is_upi else "awaiting_bank",
            )
            return True

        # ---------------- 3. CREDIT / DEBIT CARDS ----------------
        else:
            return self._pay_with_selected_card(
                driver,
                engine,
                product_name,
                card_index,
                custom_card,
            )

    @staticmethod
    def _card_panel_open(driver) -> bool:
        try:
            return bool(driver.execute_script("""const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
              return [...document.querySelectorAll('input')].some(i => vis(i) && /card number|cardnumber|cc-number/i.test(
                       (i.placeholder || '') + ' ' + (i.name || '') + ' ' + (i.autocomplete || '') + ' ' + (i.getAttribute('aria-label') || '')))
                || [...document.querySelectorAll('div,span,button')].some(e => vis(e) && e.childElementCount === 0
                       && /^(add new card|add a new card|saved cards)$/i.test((e.innerText || '').trim()));"""))
        except Exception:
            return False

    def _pay_with_selected_card(self, driver, engine, product_name, card_index, custom_card) -> bool:
        """Use only the card chosen in the local checkout, then click Pay."""
        card = get_configured_card(engine, card_index, custom_card)
        number = re.sub(r"\D", "", str(card.get("number", "")))
        expiry = str(card.get("expiry", "")).strip()
        cvv = str(card.get("cvv", "")).strip()
        holder = str(card.get("name") or card.get("holder") or "").strip()
        last4 = card_last4(card)
        if len(last4) != 4:
            raise ValueError("The selected card has no last 4 digits.")
        brand = card.get("brand") or "card"

        engine.log(
            f"Opening Flipkart cards for the selected {brand} ending in {last4}.",
            "ACTION",
        )
        driver.switch_to.default_content()
        card_labels = ["credit / debit / atm card", "credit / debit card", "debit / credit card"]
        opened = self._click_contains(driver, card_labels)
        if not opened:
            opened = self._attempt_in_frames(
                driver, lambda current: bool(self._click_contains(current, card_labels))
            )
        if not opened:
            fallback_labels = ["credit card", "debit card", "atm card"]
            driver.switch_to.default_content()
            opened = self._click_contains(driver, fallback_labels) or self._attempt_in_frames(
                driver, lambda current: bool(self._click_contains(current, fallback_labels))
            )
        if not opened:
            try:
                seen = [" ".join((e.text or "").split())[:60] for e in driver.find_elements(By.XPATH, "//*[contains(translate(., 'CARD', 'card'), 'card')][not(*)]") if e.is_displayed()][:12]
                engine.log(f"Card option not matched; visible card texts: {seen}", "INFO")
            except Exception:
                pass
            raise RuntimeError("Flipkart did not show a credit or debit card payment option.")
        time.sleep(1.2)
        # 11 Dec 2026 (10 units, UPI/COD unavailable): the card row is the first, pre-selected row and one click
        # toggled it CLOSED (no card panel). If no card panel shows, open the row again with a real click.
        for _ in range(8):
            if card_form_visible(driver) or self._card_panel_open(driver):
                break
            time.sleep(0.5)
        else:
            rows = [e for e in driver.find_elements(By.XPATH, "//*[normalize-space()='Credit / Debit / ATM Card']") if e.is_displayed()]
            if rows:
                engine.log("Flipkart's card row did not open; opening it again.", "INFO")
                try:
                    rows[-1].click()
                except Exception:
                    self.click_element_hard(driver, rows[-1])
                time.sleep(1.5)
        if (getattr(engine, "run_context", None) or {}).get("card_form_check"):
            new_card_labels = ["add a new card", "add new card", "enter card details", "new card"]
            self._click_contains(driver, new_card_labels)
            stop_if_card_check(driver, engine, "Flipkart")

        used_saved_card = False
        if self._select_saved_card(driver, last4):
            used_saved_card = True
            engine.log(f"Chose the saved Flipkart card ending in {last4}.", "SUCCESS")
            if cvv:
                cvv_entered = False
                for _ in range(6):
                    if self._fill_cvv(driver, cvv, required=False):
                        cvv_entered = True
                        break
                    time.sleep(0.4)
                if not cvv_entered:
                    engine.log("Flipkart did not ask for a CVV after the saved card was selected.", "INFO")
            else:  # no CVV on the laptop: the person types it when Flipkart asks for one
                asks = False
                for _ in range(3):  # give Flipkart a moment to show the CVV box
                    time.sleep(0.8)
                    if cvv_length_anywhere(driver) >= 0:
                        asks = True
                        break
                if asks:
                    wait_for_person_cvv(driver, engine, last4, "Flipkart")
                else:
                    engine.log("Flipkart did not ask for a CVV after the saved card was selected.", "INFO")
        elif not card_has_full_details(card):
            account = (getattr(engine, "run_context", None) or {}).get("account", "?")
            raise card_not_saved_error("Flipkart", last4, account)
        else:
            engine.log(
                f"No saved Flipkart card ends in {last4}. Entering that card.",
                "ACTION",
            )
            new_card_labels = ["add a new card", "add new card", "enter card details", "new card"]
            driver.switch_to.default_content()
            self._click_contains(driver, new_card_labels)
            self._attempt_in_frames(
                driver, lambda current: bool(self._click_contains(current, new_card_labels))
            )
            entered = False
            for _ in range(6):
                if self._fill_new_card(driver, number, holder, expiry, cvv, last4):
                    entered = True
                    break
                time.sleep(0.5)
            if not entered:
                raise RuntimeError(
                    f"Could not apply the selected card ending in {last4}. "
                    "Payment was not submitted."
                )
            engine.log(f"Entered the selected card ending in {last4}.", "SUCCESS")

        self._fill_card_pin_if_present(driver, card)
        driver.switch_to.default_content()
        self._require_selected_card(driver, last4, used_saved_card)
        if not self._dismiss_card_security_popup(driver, engine):
            raise RuntimeError(
                "Flipkart is still showing 'Secure your card'. Maybe later was not clicked, so Pay was not submitted."
            )
        if not self._click_pay(driver) or self._card_security_popup_visible(driver):
            self._dismiss_card_security_popup(driver, engine)
            if self._card_security_popup_visible(driver) or not self._click_pay(driver):
                raise RuntimeError(
                    f"The selected card ending in {last4} was applied, but Flipkart did not accept Pay."
                )
        engine.log(
            f"Submitted the selected card ending in {last4}. Complete any bank verification in the browser.",
            "SUCCESS",
        )

        confirmed, order_id = self.watch_order_confirmation(driver, timeout=8)
        engine.finish_flow(
            success=True,
            status_title="Flipkart Order Confirmed" if confirmed else "Payment Gateway Awaiting Bank OTP",
            reason=(
                f"Order confirmation detected{f' ({order_id})' if order_id else ''}."
                if confirmed
                else f"Card ending in {last4} submitted. Enter the bank OTP in the window on your second screen; the "
                     "order is confirmed here once the payment succeeds."
            ),
            card_last4=last4,
            product_name=product_name,
            status=None if confirmed else "awaiting_bank",
        )
        return True

    def _payment_page_ready(self, driver) -> bool:
        # Visible text only: page_source always mentions "upi"/"cash on delivery" in scripts, and the order
        # summary URL (/viewcheckout) contains "checkout" - both gave a false "payment options on screen".
        try:
            url = driver.current_url.lower()
            body = (driver.execute_script("return document.body.innerText") or "").lower()
        except Exception:
            return False
        on_checkout = "/payments" in url or "payment" in url.split("?")[0]
        heading = "payment option" in body or "select payment" in body or "complete payment" in body
        method_hits = sum(
            1 for token in ("credit / debit", "cash on delivery", "net banking", "upi")
            if token in body
        )
        return method_hits >= 2 and (on_checkout or heading)

    def _login_is_blocking(self, driver) -> bool:
        try:
            body = driver.page_source.lower()
            if "deliver here" in body or "order summary" in body or "payment option" in body:
                return False
            inputs = driver.find_elements(
                By.XPATH,
                "//input[contains(translate(@placeholder, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'email') "
                "or contains(translate(@placeholder, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'phone') "
                "or contains(translate(@placeholder, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'mobile') "
                "or contains(translate(@placeholder, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'otp')]",
            )
            return any(element.is_displayed() for element in inputs)
        except Exception:
            return False

    def _ready_for_order_continue(self, driver) -> bool:
        try:
            body = driver.page_source.lower()
        except Exception:
            return False
        return "order summary" in body or "delivery address" in body or "deliver here" in body

    def _select_cash_on_delivery(self, driver) -> bool:
        """Click the Cash on Delivery row, not the card form or the UPI row."""
        script = """
            const nodes = Array.from(document.querySelectorAll('div, span, label, button, p, li, a'));
            const label = nodes.find((el) => {
                const text = (el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim().toLowerCase();
                if (text !== 'cash on delivery') return false;
                const rect = el.getBoundingClientRect();
                return rect.width > 20 && rect.height > 8 && rect.height < 90;
            });
            if (!label) return false;
            label.scrollIntoView({block: 'center'});
            const row = label.closest('label, li, button, [role="button"]') || label.parentElement || label;
            row.click();
            label.click();
            return true;
        """

        def attempt(current) -> bool:
            try:
                return bool(current.execute_script(script))
            except Exception:
                return False

        try:
            driver.switch_to.default_content()
        except Exception:
            pass
        # A real (WebDriver) click on the innermost 'Cash on Delivery' text; Flipkart ignores JS clicks here.
        labels = [e for e in driver.find_elements(By.XPATH, "//*[normalize-space()='Cash on Delivery']") if e.is_displayed()]
        if labels:
            try:
                labels[-1].click()
            except Exception:
                attempt(driver)
        else:
            attempt(driver) or self._attempt_in_frames(driver, attempt)
        # Verified: COD is only 'selected' once its Place Order button (or COD fee note) is on screen.
        for _ in range(16):
            time.sleep(0.25)
            if self._place_order_visible(driver):
                return True
        return False

    def _latest_order_id(self, driver, product_name: str) -> Optional[str]:

        """Flipkart's 'Thanks for shopping with us' page has no Order ID: read it from My Orders (newest card

        whose text matches the product)."""

        words = [w for w in re.findall(r"[a-z0-9]+", (product_name or "").lower()) if len(w) > 2][:3]

        try:

            driver.get("https://www.flipkart.com/account/orders")

            for _ in range(10):

                time.sleep(1)

                cards = driver.execute_script(

                    "return [...document.querySelectorAll(\"a[href*='order_details']\")].map(a => [a.href, a.innerText.toLowerCase()])"

                ) or []

                for href, text in cards:

                    if all(w in text for w in words):

                        match = re.search(r"order_id=(OD\d+)", href)

                        if match:

                            return match.group(1)

        except Exception:

            return None

        return None



    def _place_order_button(self, driver):
        xpath = (
            "//*[self::button or self::a or self::div or self::span]"
            "[translate(normalize-space(.), 'abcdefghijklmnopqrstuvwxyz', 'ABCDEFGHIJKLMNOPQRSTUVWXYZ')='PLACE ORDER'"
            " or translate(normalize-space(.), 'abcdefghijklmnopqrstuvwxyz', 'ABCDEFGHIJKLMNOPQRSTUVWXYZ')='CONFIRM ORDER']"
        )
        best = None
        try:
            elements = driver.find_elements(By.XPATH, xpath)
        except Exception:
            return None
        for element in elements:
            try:
                if not element.is_displayed():
                    continue
                width = element.size.get("width") or 0
                height = element.size.get("height") or 0
                if width < 80 or height < 28:
                    continue
                text = " ".join((element.text or "").split()).lower()
                if text not in {"place order", "confirm order"}:
                    continue
                rank = (0 if element.tag_name.lower() == "button" else 1, -(width * height))
                if best is None or rank < best[0]:
                    best = (rank, element)
            except Exception:
                continue
        return best[1] if best else None

    def _place_order_visible(self, driver) -> bool:
        def attempt(current) -> bool:
            return self._place_order_button(current) is not None

        try:
            driver.switch_to.default_content()
        except Exception:
            pass
        return attempt(driver) or self._attempt_in_frames(driver, attempt)

    def _click_cod_confirm(self, driver) -> bool:
        """Click the yellow Place Order button with a real mouse event."""
        def attempt(current) -> bool:
            element = self._place_order_button(current)
            if element is None:
                return False
            if self.click_element_hard(current, element):
                return True
            try:
                current.execute_script("arguments[0].click();", element)
                return True
            except Exception:
                return False

        try:
            driver.switch_to.default_content()
        except Exception:
            pass
        return attempt(driver) or self._attempt_in_frames(driver, attempt)

    def _labeled_button(self, driver, label: str):
        wanted = " ".join(label.split()).lower()
        xpath = (
            "//*[self::button or self::a or self::div or self::span]"
            "[translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz')"
            f"='{wanted}']"
        )
        best = None
        try:
            elements = driver.find_elements(By.XPATH, xpath)
        except Exception:
            return None
        for element in elements:
            try:
                if not element.is_displayed():
                    continue
                text = " ".join((element.text or "").split()).lower()
                if text != wanted:
                    continue
                width = element.size.get("width") or 0
                height = element.size.get("height") or 0
                if width < 40 or height < 20:
                    continue
                rank = (0 if element.tag_name.lower() == "button" else 1, -(width * height))
                if best is None or rank < best[0]:
                    best = (rank, element)
            except Exception:
                continue
        return best[1] if best else None

    def _click_visible_label(self, driver, label: str) -> bool:
        def attempt(current) -> bool:
            element = self._labeled_button(current, label)
            if element is None:
                return False
            return bool(self.click_element_hard(current, element))

        try:
            driver.switch_to.default_content()
        except Exception:
            pass
        return attempt(driver) or self._attempt_in_frames(driver, attempt)

    def _cod_confirm_dialog_visible(self, driver) -> bool:
        script = """
            const text = (document.body && document.body.innerText || '').toLowerCase();
            return text.includes('confirm cash on delivery order');
        """

        def attempt(current) -> bool:
            try:
                return bool(current.execute_script(script))
            except Exception:
                return False

        try:
            driver.switch_to.default_content()
        except Exception:
            pass
        return attempt(driver) or self._attempt_in_frames(driver, attempt)

    def _card_security_popup_visible(self, driver) -> bool:
        script = """
            const text = (document.body && document.body.innerText || '').toLowerCase();
            return text.includes('secure your card') && text.includes('maybe later');
        """

        def attempt(current) -> bool:
            try:
                return bool(current.execute_script(script))
            except Exception:
                return False

        try:
            driver.switch_to.default_content()
        except Exception:
            pass
        return attempt(driver) or self._attempt_in_frames(driver, attempt)

    def _dismiss_card_security_popup(self, driver, engine, timeout: int = 8) -> bool:
        """Click Maybe later inside the payment frame, including Flipkart's card iframe."""
        deadline = time.time() + timeout
        appeared = time.time() + 3
        while time.time() < appeared:
            engine.raise_if_cancelled()
            if self._card_security_popup_visible(driver):
                break
            time.sleep(0.3)
        while time.time() < deadline:
            engine.raise_if_cancelled()
            if not self._card_security_popup_visible(driver):
                return True
            try:
                driver.switch_to.default_content()
            except Exception:
                pass
            clicked = self._click_visible_label(driver, "maybe later")
            if clicked:
                time.sleep(0.7)
                if not self._card_security_popup_visible(driver):
                    engine.log("Clicked Maybe later on the Flipkart card-security prompt.", "SUCCESS")
                    return True
            time.sleep(0.4)
        return not self._card_security_popup_visible(driver)

    def _click_exact(self, driver, labels) -> Optional[str]:
        try:
            driver.switch_to.default_content()
        except Exception:
            pass
        for label in labels:
            wanted = label.upper()
            xpath = (
                "//*[self::button or self::a or self::div or self::span or self::label]"
                "[normalize-space(translate(., 'abcdefghijklmnopqrstuvwxyz', 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'))="
                f"'{wanted}']"
            )
            try:
                elements = [el for el in driver.find_elements(By.XPATH, xpath) if el.is_displayed()]
            except Exception:
                elements = []
            elements.sort(key=lambda el: 0 if el.tag_name.lower() in {"button", "a"} else 1)
            for element in elements:
                if self.click_element_hard(driver, element):
                    return label
        return None

    def _select_bank_dropdown(self, driver, bank: str) -> bool:
        from selenium.webdriver.support.ui import Select
        for sel in driver.find_elements(By.TAG_NAME, "select"):
            try:
                if not sel.is_displayed():
                    continue
                for opt in Select(sel).options:
                    if bank.lower() in (opt.text or "").lower():
                        Select(sel).select_by_visible_text(opt.text)
                        return True
            except Exception:
                continue
        return False

    def _click_contains(self, driver, phrases) -> Optional[str]:
        wanted = [phrase.upper() for phrase in phrases]
        best = None
        try:
            elements = driver.find_elements(By.XPATH, "//button|//a|//label|//li|//span|//div|//p")
        except Exception:
            return None
        for element in elements:
            try:
                if not element.is_displayed():
                    continue
                text = " ".join((element.text or "").split())
                if not text or len(text) > 90:
                    continue
                upper = text.upper()
                if any(token in upper for token in ("%", "DISCOUNT", "CASHBACK", "OFFER")):
                    continue
                if any(phrase in upper for phrase in wanted):
                    if best is None or len(text) < len(best[0]):
                        best = (text, element)
            except Exception:
                continue
        if best and self.click_element_hard(driver, best[1]):
            return best[0]
        return None

    def _select_saved_card(self, driver, last4: str) -> bool:
        def attempt(current):
            element = self._best_saved_card(current, last4)
            return bool(element and self.click_element_hard(current, element))

        try:
            driver.switch_to.default_content()
        except Exception:
            pass
        if attempt(driver):
            time.sleep(0.6)
            return True
        if self._attempt_in_frames(driver, attempt):
            time.sleep(0.6)
            return True
        return False

    def _best_saved_card(self, driver, last4: str):
        best = None
        try:
            elements = driver.find_elements(By.XPATH, f"//*[contains(., '{last4}')]")
        except Exception:
            return None
        for element in elements:
            try:
                if not element.is_displayed() or element.tag_name.lower() in {"script", "style", "html", "body", "input", "textarea"}:
                    continue
                text = " ".join(
                    part for part in (
                        element.text,
                        element.get_attribute("aria-label"),
                        element.get_attribute("title"),
                    ) if part
                )
                text = " ".join(text.split())
                if not text or len(text) > 140:
                    continue
                groups = re.findall(r"\d{4}", re.sub(r"\D", "", text))
                if last4 not in groups:
                    continue
                if any(group != last4 and not self._looks_like_expiry(group) for group in groups):
                    continue
                if best is None or len(text) < len(best[0]):
                    best = (text, element)
            except Exception:
                continue
        return best[1] if best else None

    def _fill_new_card(self, driver, number: str, holder: str, expiry: str, cvv: str, last4: str) -> bool:
        def attempt(current) -> bool:
            field = self._first_input(current, [
                "//input[contains(translate(@placeholder, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'card number')]",
                "//input[contains(translate(@name, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'cardnumber') or contains(translate(@name, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'card_number')]",
                "//input[contains(translate(@id, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'cardnumber')]",
                "//input[contains(translate(@autocomplete, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'cc-number')]",
            ])
            if field is None:
                return False
            typed = re.sub(r"\D", "", self._type_into(current, field, number))
            if not typed.endswith(last4):
                return False
            if holder:
                name_field = self._first_input(current, [
                    "//input[contains(translate(@autocomplete, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'cc-name')]",
                    "//input[contains(translate(@placeholder, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'name on card') or contains(translate(@placeholder, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'cardholder')]",
                    "//input[contains(translate(@name, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'cardholder') or contains(translate(@name, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'nameoncard')]",
                ])
                if name_field is not None:
                    self._type_into(current, name_field, holder)
            if not self._fill_expiry(current, expiry):
                return False
            if self._first_input(current, self._cvv_xpaths()) is not None and not self._type_cvv(current, cvv):
                return False
            return True

        try:
            driver.switch_to.default_content()
        except Exception:
            pass
        entered = attempt(driver) or self._attempt_in_frames(driver, attempt)
        if not entered:
            return False
        return self._fill_cvv(driver, cvv, required=False)

    def _fill_expiry(self, driver, expiry: str) -> bool:
        digits = re.sub(r"\D", "", expiry)
        if len(digits) < 4:
            return False
        month, year = digits[:2], digits[2:4]
        month_field = self._first_input(driver, [
            "//input[contains(translate(@autocomplete, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'cc-exp-month')]",
            "//input[@maxlength='2' and contains(translate(@placeholder, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'mm')]",
        ])
        year_field = self._first_input(driver, [
            "//input[contains(translate(@autocomplete, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'cc-exp-year')]",
            "//input[@maxlength='2' and contains(translate(@placeholder, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'yy')]",
        ])
        if month_field is not None and year_field is not None and month_field.id != year_field.id:
            self._type_into(driver, month_field, month)
            self._type_into(driver, year_field, year)
            return True
        field = self._first_input(driver, [
            "//input[contains(translate(@autocomplete, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'cc-exp')]",
            "//input[contains(translate(@placeholder, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'mm')]",
            "//input[contains(translate(@placeholder, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'valid')]",
            "//input[contains(translate(@name, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'expiry') or contains(translate(@name, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'expir')]",
        ])
        if field is None:
            return False
        for candidate in (expiry, f"{month}/{year}", f"{month}{year}"):
            typed = re.sub(r"\D", "", self._type_into(driver, field, candidate))
            if month in typed and year in typed:
                return True
        return False

    def _cvv_xpaths(self):
        return [
            "//input[contains(translate(@autocomplete, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'cc-csc')]",
            "//input[contains(translate(@placeholder, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'cvv')]",
            "//input[contains(translate(@name, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'cvv') or contains(translate(@name, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'cvc')]",
            "//input[contains(translate(@id, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'cvv')]",
        ]

    def _type_cvv(self, driver, cvv: str) -> bool:
        field = self._first_input(driver, self._cvv_xpaths())
        if field is None:
            return False
        typed = re.sub(r"\D", "", self._type_into(driver, field, cvv))
        if typed == cvv:
            return True
        return (field.get_attribute("type") or "").lower() == "password" and not typed

    def _fill_cvv(self, driver, cvv: str, required: bool) -> bool:
        saw_field = False

        def attempt(current) -> bool:
            nonlocal saw_field
            if self._first_input(current, self._cvv_xpaths()) is None:
                return False
            saw_field = True
            return self._type_cvv(current, cvv)

        try:
            driver.switch_to.default_content()
        except Exception:
            pass
        if attempt(driver) or self._attempt_in_frames(driver, attempt):
            return True
        if saw_field:
            raise RuntimeError("Could not enter the CVV for the selected card.")
        if required:
            raise RuntimeError("Flipkart did not show a CVV field for the selected card.")
        return False

    def _fill_card_pin_if_present(self, driver, card: Dict[str, Any]) -> None:
        # 9 Dec 2026: card PINs / passwords are never typed by the app (the person types them in the window).
        secret = ""
        if not secret:
            return
        try:
            if "flipkart.com" not in driver.current_url.lower():
                return
        except Exception:
            return
        field = self._first_input(driver, [
            "//input[@type='password' and (contains(translate(@placeholder, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'pin') "
            "or contains(translate(@placeholder, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'password') "
            "or contains(translate(@name, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'pin'))]",
        ])
        if field is not None:
            self._type_into(driver, field, secret)

    def _card_number_xpaths(self):
        return [
            "//input[contains(translate(@placeholder, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'card number')]",
            "//input[contains(translate(@name, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'cardnumber') or contains(translate(@name, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'card_number')]",
            "//input[contains(translate(@id, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'cardnumber')]",
            "//input[contains(translate(@autocomplete, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'cc-number')]",
        ]

    def _visible_card_numbers(self, driver) -> list:
        numbers = []

        def attempt(current) -> bool:
            for xpath in self._card_number_xpaths():
                try:
                    elements = current.find_elements(By.XPATH, xpath)
                except Exception:
                    continue
                for element in elements:
                    try:
                        if not element.is_displayed():
                            continue
                        digits = re.sub(r"\D", "", element.get_attribute("value") or "")
                        if digits:
                            numbers.append(digits)
                    except Exception:
                        continue
            return False

        try:
            driver.switch_to.default_content()
        except Exception:
            pass
        attempt(driver)
        self._attempt_in_frames(driver, attempt)
        return numbers

    def _different_saved_card_selected(self, driver, last4: str) -> bool:
        def attempt(current) -> bool:
            try:
                radios = current.find_elements(By.CSS_SELECTOR, "input[type='radio']")
            except Exception:
                return False
            for radio in radios:
                try:
                    if not radio.is_selected():
                        continue
                    text = current.execute_script(
                        "const el = arguments[0]; const root = el.closest('label, li, div') || el; return root.innerText || '';",
                        radio,
                    )
                    groups = [
                        group for group in re.findall(r"\d{4}", re.sub(r"\D", "", text or ""))
                        if not self._looks_like_expiry(group)
                    ]
                    if groups and last4 not in groups:
                        return True
                except Exception:
                    continue
            return False

        try:
            driver.switch_to.default_content()
        except Exception:
            pass
        return attempt(driver) or self._attempt_in_frames(driver, attempt)

    def _require_selected_card(self, driver, last4: str, used_saved_card: bool) -> None:
        if self._different_saved_card_selected(driver, last4):
            raise RuntimeError(
                f"Flipkart still has a different card selected. The card ending in {last4} was not submitted."
            )
        numbers = self._visible_card_numbers(driver)
        if any(not value.endswith(last4) for value in numbers):
            raise RuntimeError(
                f"Flipkart is not using the selected card ending in {last4}. Payment was not submitted."
            )
        if not used_saved_card and not numbers:
            return

    def _click_pay(self, driver) -> bool:
        """Click the card Pay amount button, not the UPI row labeled 'Pay by any UPI app'."""
        def attempt(current) -> bool:
            try:
                elements = current.find_elements(
                    By.XPATH,
                    "//button|//input[@type='submit' or @type='button']|//*[@role='button']|//div|//span",
                )
            except Exception:
                return False
            candidates = []
            for element in elements:
                try:
                    if not element.is_displayed():
                        continue
                    text = " ".join((element.text or element.get_attribute("value") or "").split())
                    if not text or len(text) > 32:
                        continue
                    lowered = text.lower()
                    if any(token in lowered for token in ("upi", "qr", "pay by", "pay later", "phonepe", "gpay", "net banking")):
                        continue
                    if not re.match(r"^pay\s*(₹|rs\.?|inr)?\s*[\d,]+", lowered):
                        continue
                    candidates.append((0 if element.tag_name.lower() == "button" else 1, len(text), element))
                except Exception:
                    continue
            candidates.sort(key=lambda item: (item[0], item[1]))
            for _, _, element in candidates:
                if self.click_element_hard(current, element):
                    return True
            return False

        try:
            driver.switch_to.default_content()
        except Exception:
            pass
        return attempt(driver) or self._attempt_in_frames(driver, attempt)

    def _attempt_in_frames(self, driver, attempt) -> bool:
        def walk(depth: int) -> bool:
            try:
                frames = driver.find_elements(By.CSS_SELECTOR, "iframe, frame")
            except Exception:
                return False
            for frame in frames:
                try:
                    driver.switch_to.frame(frame)
                except Exception:
                    continue
                try:
                    if attempt(driver):
                        return True
                    if depth < 2 and walk(depth + 1):
                        return True
                finally:
                    try:
                        driver.switch_to.parent_frame()
                    except Exception:
                        pass
            return False

        try:
            driver.switch_to.default_content()
        except Exception:
            pass
        found = walk(0)
        try:
            driver.switch_to.default_content()
        except Exception:
            pass
        return found

    def _first_input(self, driver, xpaths):
        for xpath in xpaths:
            try:
                elements = driver.find_elements(By.XPATH, xpath)
            except Exception:
                continue
            for element in elements:
                try:
                    if not element.is_displayed() or not element.is_enabled():
                        continue
                    field_type = (element.get_attribute("type") or "").lower()
                    if field_type in {"hidden", "radio", "checkbox", "submit", "button"}:
                        continue
                    return element
                except Exception:
                    continue
        return None

    def _type_into(self, driver, element, value: str) -> str:
        try:
            self.click_element_hard(driver, element)
        except Exception:
            pass
        try:
            element.send_keys(Keys.CONTROL, "a")
            element.send_keys(Keys.DELETE)
        except Exception:
            try:
                element.clear()
            except Exception:
                pass
        try:
            element.send_keys(value)
        except Exception:
            pass
        typed = element.get_attribute("value") or ""
        expected = re.sub(r"\D", "", value)
        if expected and expected not in re.sub(r"\D", "", typed):
            driver.execute_script(
                """
                const el = arguments[0];
                const proto = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value');
                proto.set.call(el, arguments[1]);
                el.dispatchEvent(new Event('input', {bubbles: true}));
                el.dispatchEvent(new Event('change', {bubbles: true}));
                """,
                element,
                value,
            )
            typed = element.get_attribute("value") or ""
        else:
            driver.execute_script(
                """
                arguments[0].dispatchEvent(new Event('input', {bubbles: true}));
                arguments[0].dispatchEvent(new Event('change', {bubbles: true}));
                """,
                element,
            )
        return typed

    @staticmethod
    def _looks_like_expiry(group: str) -> bool:
        if len(group) != 4 or not group.isdigit():
            return False
        month = int(group[:2])
        return 1 <= month <= 12

