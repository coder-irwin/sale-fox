"""
Croma payment step.

Observed on croma.com on 7 Dec 2026 (iPhone 17, [client locality] 110058 address, account 1):
  /checkout  -> "Proceed To Payment" (a div.btn-payment-checkout or a button)
  /payment   -> an "Additional Offers" pop-up (bank offers) covers the page; its X is
                button.paymentOffer-closeButton-hotfix
             -> the payment methods load inside a Juspay iframe (payments.juspay.in/payment-page/client/croma),
                0 x 0 until the pop-up is closed, then ~735 x 600 within about 3 s:
                "Credit / Debit Cards | EMI on Cards | UPI | Netbanking" (no Cash on Delivery)
             -> UPI tab: "Pay by any UPI app ... Generate QR Code"
             -> Cards tab: "Enter card number here", "MM/YY", "CVV", "Place Order & Pay"
             -> the main page shows "Payable amount: ₹95,079.00" (price + delivery)
Clicks inside the frame use element-based pointer actions: coordinate clicks (CDP) are page-relative and miss
inside an iframe. "Generate QR Code" and "Place Order & Pay" are final steps: review_guard pauses for approval.
"""

import re
import time
import logging
from typing import Dict, Any, Optional
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains

from .base_payment import (_CVV_LEN_JS, _SAVED_CARD_JS, BasePaymentSystem, bank_names, card_has_full_details, card_last4,
                           card_not_saved_error, get_configured_card, stop_if_card_check, wait_for_person_cvv)

logger = logging.getLogger("CromaPaymentSystem")

JUSPAY_SRC = "juspay"
TAB_LABELS = {
    "upi": "UPI",
    "cards": "Credit / Debit Cards",
    "emi": "EMI on Cards",
    "netbanking": "Netbanking",
}


class CromaPaymentSystem(BasePaymentSystem):
    def __init__(self):
        super().__init__("Croma")

    # ----------------------------------------------------------------- helpers
    @staticmethod
    def _visible_leaf(driver, text: str):
        for el in driver.find_elements(By.XPATH, f"//*[normalize-space(.)='{text}']"):
            try:
                if el.is_displayed() and not el.find_elements(By.XPATH, f".//*[normalize-space(.)='{text}']"):
                    return el
            except Exception:
                continue
        return None

    @staticmethod
    def _click(driver, el) -> None:
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", el)
        time.sleep(0.2)
        try:
            ActionChains(driver).move_to_element(el).click().perform()
        except Exception:
            el.click()

    def _reach_payment_page(self, driver, engine) -> None:
        for attempt in range(25):
            url = (driver.current_url or "").lower()
            if "/payment" in url:
                return
            if "/cart" in url and attempt in (6, 16):
                # 8 Dec 2026: once, Croma sent the shipping step back to the cart. Go through Checkout again - unless a
                # GSTIN was set on that shipping step (it would be lost silently).
                if (getattr(engine, "run_context", None) or {}).get("gst_verified_in_cart"):
                    raise RuntimeError("Croma went back to the cart after the shipping step, so the GST number set there "
                                       "is gone. Nothing was ordered; start again.")
                engine.log("Croma went back to the cart; pressing Checkout again.", "WARNING")
                for el in driver.find_elements(By.XPATH, "//button[normalize-space(.)='Checkout']"):
                    if el.is_displayed():
                        self._click(driver, el)
                        break
            if "/checkout" in url and attempt in (5, 10, 15, 20):  # still on shipping: press "Proceed To Payment" again
                for el in driver.find_elements(By.CSS_SELECTOR, "div.btn-payment-checkout, button"):
                    try:
                        if el.is_displayed() and re.search(r"proceed\s*to\s*payment", el.text or "", re.I):
                            self._click(driver, el)
                            break
                    except Exception:
                        continue
            time.sleep(1)
        raise RuntimeError(f"Croma did not open its payment page (still on {driver.current_url}). Nothing was ordered.")

    def _payable_amount(self, driver) -> str:
        text = driver.execute_script("return document.body ? document.body.innerText : ''") or ""
        m = re.search(r"payable\s*amount\s*:?\s*(₹\s*[\d,]+(?:\.\d+)?)", text, re.I)
        return m.group(1).replace(" ", "") if m else ""

    def _open_juspay(self, driver, engine):
        """Close the offers pop-up, wait for the Juspay payment frame and switch into it."""
        for _ in range(10):
            closers = [b for b in driver.find_elements(By.CSS_SELECTOR, "button.paymentOffer-closeButton-hotfix") if b.is_displayed()]
            if closers:
                self._click(driver, closers[0])
                engine.log("Closed Croma's 'Additional Offers' pop-up.", "INFO")
                time.sleep(1.5)
                break
            if self._juspay_frame(driver):
                break
            time.sleep(1)
        frame = None
        for _ in range(30):
            frame = self._juspay_frame(driver)
            if frame:
                break
            time.sleep(1)
        if not frame:
            raise RuntimeError("Croma's payment options (Juspay) did not load. Nothing was ordered.")
        payable = self._payable_amount(driver)
        if payable:
            context = getattr(engine, "run_context", None)
            if isinstance(context, dict):
                context["checkout_total_text"] = payable  # the approval pause shows it (frame has no total)
            engine.log(f"Croma payable amount: {payable}.", "INFO")
        driver.switch_to.frame(frame)
        for _ in range(20):
            if self._visible_leaf(driver, "UPI") or self._visible_leaf(driver, "Credit / Debit Cards"):
                return payable
            time.sleep(1)
        driver.switch_to.default_content()
        raise RuntimeError("Croma's payment frame opened but showed no payment methods. Nothing was ordered.")

    @staticmethod
    def _juspay_frame(driver):
        for f in driver.find_elements(By.TAG_NAME, "iframe"):
            try:
                if JUSPAY_SRC in (f.get_attribute("src") or "") and f.rect.get("height", 0) > 100:
                    return f
            except Exception:
                continue
        return None

    def _select_tab(self, driver, key: str) -> None:
        label = TAB_LABELS[key]
        tab = self._visible_leaf(driver, label)
        if not tab:
            raise RuntimeError(f"Croma's payment page has no '{label}' option. Nothing was ordered.")
        self._click(driver, tab)
        time.sleep(2)

    def _bank_tile(self, driver, bank: str):
        """Exact bank name first ('HDFC'), then a list entry starting with it ('Kotak' -> 'Kotak Bank')."""
        names = bank_names(bank)
        for name in names:
            tile = self._visible_leaf(driver, name)
            if tile is not None:
                return tile
        for name in names:
            for el in driver.find_elements(By.XPATH, "//*[self::button or self::div or self::span or self::li]"):
                try:
                    text = (el.text or "").strip()
                    if text.lower().startswith(name.lower()) and len(text) < 40 and el.is_displayed() \
                            and not el.find_elements(By.XPATH, "./*[string-length(normalize-space(.)) > 0]"):
                        return el
                except Exception:
                    continue
        return None

    def _fill(self, driver, placeholder_re: str, value: str) -> bool:
        for el in driver.find_elements(By.TAG_NAME, "input"):
            try:
                if el.is_displayed() and re.search(placeholder_re, el.get_attribute("placeholder") or "", re.I):
                    el.clear()
                    el.send_keys(value)
                    return True
            except Exception:
                continue
        return False

    # ----------------------------------------------------------------- main
    def process_payment(
        self,
        driver,
        engine,
        product_name: str,
        payment_method: str = "cards",
        upi_id: str = "",
        card_index: int = 0,
        custom_card: Optional[Dict[str, Any]] = None,
        gst_number: str = "",
        customer_info: Optional[Dict[str, Any]] = None
    ) -> bool:
        with engine.lock:
            engine.state["current_step"] = 5
            engine.state["progress"] = 90

        p_meth = (payment_method or "cards").lower()
        if p_meth in {"cod", "cash", "cash_on_delivery"}:
            raise RuntimeError("Croma does not offer Cash on Delivery here (its payment page lists Cards, EMI, UPI and "
                               "Netbanking only). Nothing was ordered.")

        self._reach_payment_page(driver, engine)
        engine.log(f"Arrived on Croma payment page ({driver.current_url}). Payment option: '{p_meth.upper()}'.", "ACTION")
        payable = self._open_juspay(driver, engine)
        try:
            # ---------------- UPI: Generate QR Code (guarded final step) ----------------
            if "upi" in p_meth:
                self._select_tab(driver, "upi")
                qr = self._visible_leaf(driver, "Generate QR Code")
                if not qr:
                    raise RuntimeError("Croma's UPI option did not show 'Generate QR Code'. Nothing was ordered.")
                engine.log("Croma UPI selected. 'Generate QR Code' is the final step (needs approval).", "ACTION")
                self._click(driver, qr)  # review_guard pauses here until the person approves
                time.sleep(4)
                with engine.lock:
                    engine.state["status"] = "awaiting_upi_qr"
                    engine.state["upi_qr_active"] = True
                engine.finish_flow(
                    success=True,
                    status_title="Awaiting UPI payment",
                    reason=f"Croma: UPI QR generated{f' for {payable}' if payable else ''}. Scan and pay in a UPI app.",
                    card_last4="UPI",
                    product_name=product_name,
                    status="awaiting_upi_qr",
                )
                return True

            # ---------------- Cards / EMI ----------------
            if p_meth in {"cards", "card", "credit_debit"} or "card" in p_meth or "emi" in p_meth:
                card = get_configured_card(engine, card_index, custom_card)
                number = str(card.get("number", "")).replace(" ", "")
                last4 = card_last4(card)
                check_mode = bool((getattr(engine, "run_context", None) or {}).get("card_form_check"))
                if "emi" in p_meth:
                    self._select_tab(driver, "emi")
                    engine.log("Croma EMI on Cards opened: choose the bank and plan in the live view.", "HANDOFF")
                    engine.finish_flow(success=True, status_title="Choose EMI plan",
                                       reason="Croma EMI options are open; pick the bank / tenure and approve in the live view.",
                                       card_last4=last4, product_name=product_name, status="awaiting_confirmation")
                    return True
                self._select_tab(driver, "cards")
                stop_if_card_check(driver, engine, "Croma")  # card check mode ends here: nothing typed
                time.sleep(1.0)
                saved = driver.execute_script(_SAVED_CARD_JS, last4)  # inside the Juspay frame we are already in
                if saved is not None:
                    driver.execute_script("arguments[0].scrollIntoView({block: 'center'}); arguments[0].click();", saved)
                    engine.log(f"Chose the saved Croma card ending in {last4}.", "SUCCESS")
                    time.sleep(1.0)
                    if card.get("cvv"):
                        self._fill(driver, r"CVV", str(card["cvv"]))
                        engine.log(f"Entered the CVV for the card ending in {last4} (from the local cards file).", "SUCCESS")
                    else:
                        wait_for_person_cvv(driver, engine, last4, "Croma",
                                            length_fn=lambda d: int(d.execute_script(_CVV_LEN_JS) or 0))
                elif not card_has_full_details(card):
                    raise card_not_saved_error("Croma", last4, (getattr(engine, "run_context", None) or {}).get("account", "?"))
                else:
                    if not self._fill(driver, r"card number", number):
                        raise RuntimeError("Croma's card number field was not found. Nothing was ordered.")
                    self._fill(driver, r"MM\s*/\s*YY", card["expiry"])
                    self._fill(driver, r"CVV", card["cvv"])
                    engine.log(f"Card ending in {last4} filled on Croma.", "SUCCESS")
                pay = self._visible_leaf(driver, "Place Order & Pay")
                if not pay:
                    raise RuntimeError("Croma's 'Place Order & Pay' control was not found. Nothing was ordered.")
                self._click(driver, pay)  # guarded final step
                driver.switch_to.default_content()
                confirmed, order_id = self.watch_order_confirmation(driver, timeout=10)
                engine.finish_flow(
                    success=confirmed,
                    status_title="Croma Order Confirmed" if confirmed else "Awaiting card OTP",
                    reason=f"Order placed. ID: {order_id}" if confirmed else (
                        f"Card ending in {last4} submitted; enter the bank OTP in the window on your second screen. "
                        "The order is confirmed here once the payment succeeds."),
                    card_last4=last4,
                    product_name=product_name,
                    status=None if confirmed else "awaiting_bank",
                )
                return True

            # ---------------- Netbanking ----------------
            # Juspay "Netbanking": Popular Banks tiles (Axis, HDFC, ICICI, SBI) + a "More Banks" list + Search.
            # Clicking a bank IS the payment step (8 Dec 2026: the HDFC tile went straight to HDFC's login page and
            # Croma recorded a 'Payment Pending' order), so the approval pause comes before that click.
            bank = str((getattr(engine, "run_context", None) or {}).get("bank_name") or "").strip()
            if not bank:
                raise RuntimeError("Choose the bank for Net Banking. Nothing was ordered.")
            self._select_tab(driver, "netbanking")
            tile = self._bank_tile(driver, bank)
            if tile is None:
                raise RuntimeError(f"Croma's Net Banking list has no '{bank}'. Nothing was ordered.")
            import review_guard
            engine.log(f"Net Banking: {bank} found on Croma. Choosing it opens the bank's payment page (final step).", "ACTION")
            driver.switch_to.default_content()
            review_guard.confirm_final(driver, f"Pay with Net Banking · {bank}")
            driver.switch_to.frame(self._juspay_frame(driver))
            tile = self._bank_tile(driver, bank)
            if tile is None:
                raise RuntimeError(f"Croma's '{bank}' option disappeared before it could be chosen. Nothing was paid.")
            self._click(driver, tile)
            driver.switch_to.default_content()
            for _ in range(25):
                if "croma.com" not in (driver.current_url or ""):
                    break
                time.sleep(1)
            engine.finish_flow(success=True, status_title="Awaiting your bank login",
                               reason=f"Croma: Net Banking with {bank} approved; log in and confirm on the bank's page in "
                                      "the window on your second screen. The order is confirmed here once it is paid.",
                               card_last4="NETBANKING", product_name=product_name, status="awaiting_bank")
            return True
        finally:
            try:
                driver.switch_to.default_content()
            except Exception:
                pass
