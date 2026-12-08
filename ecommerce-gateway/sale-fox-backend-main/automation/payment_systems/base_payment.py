"""
Base Payment System Architecture for Scalefox Automation
Provides common card utilities, hardware clicks, DOM helpers,
and payment gateway verification across all 5 e-commerce platforms.
"""

import os
import re
import json
import time
import logging
from typing import List, Dict, Any, Optional
from selenium.webdriver.common.by import By

logger = logging.getLogger("BasePaymentSystem")

DEFAULT_CARDS: List[Dict[str, Any]] = []

from order_log import ORDER_ID_RE  # noqa: E402  (one definition of the store order-ID shapes)


_ON_TARGET_JS = """
const e = arguments[0], at = document.elementFromPoint(arguments[1], arguments[2]);
if (!at) return false;
const box = n => (n.closest && n.closest('.a-button, button, a, [role=button], label')) || n;
return at === e || e.contains(at) || box(at) === box(e) || box(at).contains(e);
"""


class CardFormReached(Exception):
    """Card check mode: the store's card-entry form is on screen; the run stops before anything is typed."""


CARD_INPUT_CSS = ("input[autocomplete='cc-number'], input[name*='cardnumber' i], input[name*='card_number' i], "
                  "input[name*='cardNumber'], input[id*='cardnumber' i], input[placeholder*='card number' i], "
                  "input[aria-label*='card number' i], input[name='addCreditCardNumber']")


def card_form_visible(driver) -> bool:
    """True when a card-number field is visible in the page or any of its frames (nothing is typed)."""
    def here() -> bool:
        try:
            return any(e.is_displayed() for e in driver.find_elements(By.CSS_SELECTOR, CARD_INPUT_CSS))
        except Exception:
            return False
    try:
        driver.switch_to.default_content()
        if here():
            return True
        for frame in driver.find_elements(By.TAG_NAME, "iframe"):
            try:
                driver.switch_to.default_content()
                driver.switch_to.frame(frame)
                if here():
                    return True
            except Exception:
                continue
    finally:
        try:
            driver.switch_to.default_content()
        except Exception:
            pass
    return False


def stop_if_card_check(driver, engine, store: str) -> None:
    """In card check mode: wait for the card-entry form, then stop the run (no card details typed)."""
    if not (getattr(engine, "run_context", None) or {}).get("card_form_check"):
        return
    for _ in range(20):
        if card_form_visible(driver):
            raise CardFormReached(f"CARD CHECK PASSED: {store}'s card-entry form is on screen. "
                                  "Stopped here: no card number, expiry or CVV was typed and nothing was ordered.")
        time.sleep(0.5)
    raise RuntimeError(f"Card check: {store} did not show a card-number field after choosing card payment. Nothing was ordered.")


def load_cards() -> List[Dict[str, Any]]:
    """Load payment cards from an explicitly configured local JSON file."""
    cards_path = os.environ.get("AUTOMATION_CARDS_FILE")
    if not cards_path:
        return []

    with open(cards_path, "r", encoding="utf-8") as file:
        cards = json.load(file)
    if not isinstance(cards, list):
        raise ValueError("AUTOMATION_CARDS_FILE must contain a JSON list.")

    normalized = []
    for index, card in enumerate(cards):
        if not isinstance(card, dict):
            raise ValueError(f"Card entry {index + 1} must be a JSON object.")
        number = re.sub(r"\D", "", str(card.get("number", "")))
        expiry = str(card.get("expiry", "")).strip()
        cvv = str(card.get("cvv", "")).strip()
        if len(number) < 12 or not expiry or not cvv:
            raise ValueError(f"Card entry {index + 1} must include number, expiry, and CVV.")
        normalized.append({
            **card,
            "number": number,
            "expiry": expiry,
            "cvv": cvv,
            "last4": number[-4:],
            # Dummy/test cards (published test numbers) are only for the local test page, never a real store.
            "test": bool(card.get("test")),
            "brand": card.get("brand") or (
                "Visa" if number.startswith("4")
                else "Mastercard" if number.startswith("5")
                else "Card"
            ),
        })
    return normalized


def get_configured_card(engine, card_index: int, custom_card: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if custom_card is not None:
        return custom_card

    cards = getattr(engine, "imported_cards", None) or load_cards()
    if not cards:
        raise ValueError(
            "No payment card is configured. Import a card through the local UI or set AUTOMATION_CARDS_FILE."
        )
    if not 0 <= card_index < len(cards):
        raise ValueError("Selected payment card index is unavailable.")
    return cards[card_index]


class BasePaymentSystem:
    """Base class providing shared payment routines for any e-commerce storefront."""

    def __init__(self, brand_name: str):
        self.brand_name = brand_name

    def fill_card_inputs(self, driver, engine, card: Dict[str, Any]) -> None:
        """Fill visible payment fields without submitting the payment form."""
        values = (
            (
                str(card.get("number", "")),
                [
                    "input[autocomplete='cc-number']",
                    "input[name*='cardNumber' i]",
                    "input[placeholder*='card number' i]",
                ],
                "card number",
            ),
            (
                str(card.get("name", "")),
                [
                    "input[autocomplete='cc-name']",
                    "input[name*='cardHolder' i]",
                    "input[placeholder*='cardholder' i]",
                ],
                "cardholder name",
            ),
            (
                str(card.get("expiry", "")),
                [
                    "input[autocomplete='cc-exp']",
                    "input[name*='expiry' i]",
                    "input[placeholder*='expiry' i]",
                ],
                "card expiry",
            ),
            (
                str(card.get("cvv", "")),
                [
                    "input[autocomplete='cc-csc']",
                    "input[name*='cvv' i]",
                    "input[name*='cvc' i]",
                    "input[placeholder*='cvv' i]",
                ],
                "card security code",
            ),
        )

        for value, selectors, field_name in values:
            if not value:
                raise ValueError(f"Configured card is missing its {field_name}.")
            for selector in selectors:
                elements = driver.find_elements(By.CSS_SELECTOR, selector)
                target = next((element for element in elements if element.is_displayed()), None)
                if target is not None:
                    target.clear()
                    target.send_keys(value)
                    break
            else:
                raise RuntimeError(f"Could not find a visible {field_name} field.")

    def click_element_hard(self, driver, el) -> bool:
        """Clicks an element using CDP hardware mouse events if possible, else JS click.
        An operator Stop raised by the approval guard is never swallowed here (8 Dec 2026: after Stop the Flipkart step
        went on and reported 'Pay was approved and clicked')."""
        try:
            return self._click_element_hard(driver, el)
        except Exception as exc:
            if type(exc).__name__ == "AutomationCancelled":
                raise
            return False

    def _click_element_hard(self, driver, el) -> bool:
        def stop_wins(exc):
            if type(exc).__name__ == "AutomationCancelled":
                raise exc
        try:
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", el)
            time.sleep(0.2)
        except Exception as exc:
            stop_wins(exc)

        try:
            rect = driver.execute_script("return arguments[0].getBoundingClientRect();", el)
            x = int(rect.get("left", 0) + rect.get("width", 0) / 2)
            y = int(rect.get("top", 0) + rect.get("height", 0) / 2)
            # The point must really be on this element (8 Dec 2026: Amazon's sticky "Pay with Net Banking" sat
            # outside the viewport; the coordinate click hit nothing but was reported as clicked). Otherwise fall
            # through to an element click (review_guard inspects that one by the element's own text).
            on_target = driver.execute_script(_ON_TARGET_JS, el, x, y)
            if x > 0 and y > 0 and on_target:
                driver.execute_cdp_cmd("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
                driver.execute_cdp_cmd("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "clickCount": 1})
                time.sleep(0.05)
                driver.execute_cdp_cmd("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1})
                return True
        except Exception as exc:
            stop_wins(exc)

        try:
            driver.execute_script("arguments[0].click();", el)
            return True
        except Exception as exc:
            stop_wins(exc)
            try:
                el.click()
                return True
            except Exception as exc2:
                stop_wins(exc2)
                return False

    def click_final_action(self, driver, labels: List[str]) -> str:
        """Click a visible final checkout/payment action or fail explicitly."""
        for element in driver.find_elements(
            By.CSS_SELECTOR,
            "button, input[type='submit'], a[role='button']",
        ):
            if not element.is_displayed() or not element.is_enabled():
                continue
            label = (
                element.text
                or element.get_attribute("value")
                or element.get_attribute("aria-label")
                or ""
            ).strip().lower()
            matched = next(
                (
                    candidate
                    for candidate in labels
                    if label == candidate
                    or (
                        candidate != "continue"
                        and label.startswith(f"{candidate} ")
                    )
                ),
                None,
            )
            if not matched:
                continue
            if not self.click_element_hard(driver, element):
                raise RuntimeError(f"Could not click the {self.brand_name} {matched} control.")
            return matched
        raise RuntimeError(
            f"Could not find a visible {self.brand_name} final action "
            f"({', '.join(labels)})."
        )

    def find_by_text(self, driver, keywords: List[str], tags: Optional[List[str]] = None):
        """Locates first visible DOM element containing one of the provided keywords."""
        tag_str = " or ".join([f"self::{t}" for t in tags]) if tags else "self::*"
        for kw in keywords:
            kw_up = kw.upper()
            xpath = f"//*[({tag_str}) and contains(translate(normalize-space(.), 'abcdefghijklmnopqrstuvwxyz', 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'), '{kw_up}')]"
            try:
                for el in driver.find_elements(By.XPATH, xpath):
                    if el.is_displayed():
                        return el
            except Exception:
                pass
        return None

    def watch_order_confirmation(self, driver, extra_keywords: Optional[List[str]] = None, timeout: int = 15) -> tuple[bool, Optional[str]]:
        """Watches the VISIBLE page text and the URL for the store's order confirmation. 9 Dec 2026: scanning the raw
        HTML picked a random '659000396728516z' as JioMart's order number; the real one was in the URL
        (order_id=JM6B18543401ECF970C8)."""
        default_keywords = [
            "order placed", "order confirmed", "your order has been placed",
            "order is confirmed", "thank you for your order", "placed successfully"
        ]
        target_keywords = default_keywords + (extra_keywords or [])

        deadline = time.time() + timeout
        while time.time() < deadline:
            time.sleep(1.0)
            try:
                text = driver.find_element(By.TAG_NAME, "body").text or ""
                url = driver.current_url or ""
                match = ORDER_ID_RE.search(text)
                if match:
                    return True, match.group(1)
                in_url = re.search(r"[?&]order_?id=([A-Za-z0-9-]{8,30})", url, re.I)
                if in_url and "success" in url.lower():
                    return True, in_url.group(1)
                if any(k in text.lower() for k in target_keywords):
                    return True, (in_url.group(1) if in_url else None)
                if any(u in url.lower() for u in ["order-confirm", "orderconfirm", "thankyou", "orderresponse", "success=true"]):
                    return True, (in_url.group(1) if in_url else None)
            except Exception:
                pass

        return False, None



# Net banking: the bank the person chose (free text from the order form) -> the short names stores list
# (Croma Juspay "Popular Banks": Axis / HDFC / ICICI / SBI; JioOnePay: Axis / HDFC / ICICI / SBI / Kotak / PNB).
BANK_ALIASES = {
    "state bank": "SBI", "sbi": "SBI", "hdfc": "HDFC", "icici": "ICICI", "axis": "Axis", "kotak": "Kotak",
    "punjab national": "PNB", "pnb": "PNB", "yes bank": "Yes Bank", "indusind": "IndusInd Bank", "idfc": "IDFC Bank",
    "bank of baroda": "Bank of Baroda", "canara": "Canara Bank", "union bank": "Union Bank of India",
}


def bank_names(bank: str) -> List[str]:
    """Names to look for on a store's bank list, most specific first ('HDFC Bank' -> ['HDFC Bank', 'HDFC'])."""
    bank = " ".join(str(bank or "").split())
    low = bank.lower()
    names = [bank] if bank else []
    for key, short in BANK_ALIASES.items():
        if key in low and short not in names:
            names.append(short)
    return names
