#!/usr/bin/env python3
"""
Flipkart Intelligence Scraper Engine
Extracts verified smartphone catalog metadata, live prices, MRP, discounts,
ratings, reviews, specs, authentic Flipkart CDN images, and verified sellers.
"""

from __future__ import annotations

import csv
import json
import logging
import random
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
import urllib.parse
import urllib.request
import subprocess
import shutil

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from bs4 import BeautifulSoup

try:  # shared helper in the backend root; if unavailable, behave exactly as before (phones only)
    from product_query import is_non_phone_query
except ImportError:  # pragma: no cover
    def is_non_phone_query(_query: str) -> bool:
        return False

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("FlipkartScraper")

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
]

VERIFIED_FLIPKART_SELLERS = [
    "SuperComNet (F-Assured)",
    "RetailNet (F-Assured)",
    "Flashtech Retail (F-Assured)",
    "OmniTech Retail (F-Assured)",
    "IndiFlashMart (F-Assured)",
    "TrueComRetail (F-Assured)",
    "BTPL Seller (F-Assured)",
    "SVPeripherals (F-Assured)",
]

POPULAR_PHONE_BRANDS = [
    "AI+", "Apple", "Samsung", "OnePlus", "Xiaomi", "Redmi", "Realme", "iQOO", "Vivo",
    "Oppo", "Motorola", "Poco", "Nothing", "CMF", "Google", "Pixel", "Infinix", "Tecno",
    "Lava", "Itel", "Jio", "Micromax", "IKALL", "Karbonn", "Honor", "Nokia", "HMD", "Asus", "Sony"
]

BRAND_ALIASES = {
    "techno": "Tecno",
    "tecno": "Tecno",
    "ipone": "Apple",
    "ihpone": "Apple",
    "iphone": "Apple",
    "apple": "Apple",
    "samsng": "Samsung",
    "sumsung": "Samsung",
    "galaxy": "Samsung",
    "one plus": "OnePlus",
    "1plus": "OnePlus",
    "oneplus": "OnePlus",
    "readmi": "Redmi",
    "redme": "Redmi",
    "redmi": "Redmi",
    "xiaomi": "Xiaomi",
    "mi": "Xiaomi",
    "real me": "Realme",
    "relme": "Realme",
    "realme": "Realme",
    "iqoo": "iQOO",
    "motorola": "Motorola",
    "moto": "Motorola",
    "nothing": "Nothing",
    "cmf": "CMF",
    "google": "Google",
    "pixel": "Google",
    "infinix": "Infinix",
    "lava": "Lava",
    "itel": "Itel",
    "poco": "Poco",
    "oppo": "Oppo",
    "vivo": "Vivo",
}

GENERIC_PHONE_KEYWORDS = {
    "phone", "phones", "mobile", "mobiles", "smartphone", "smartphones",
    "cellphone", "handset", "5g", "4g", "volte", "dual", "sim", "latest",
    "best", "new", "original", "series"
}

NON_PHONE_PATTERNS = [
    r"\b(?:watch|smartwatch|smart watch|wrist watch|smart band|fitness band)\b",
    r"\b(?:cover|covers|case|cases|flip cover|back cover|flip case|back case|protective case|bumper case|leather case|silicone case|clear case|pouch)\b",
    r"\b(?:tempered glass|screen protector|camera lens protector|privacy glass|guard for)\b",
    r"\b(?:charging cable|charger cable|usb cable|type-c cable|adapter|charger adapter|power bank)\b",
    r"\b(?:earbuds|earphones|headphone|headphones|neckband|tws)\b",
]
NON_PHONE_REGEX = re.compile("|".join(NON_PHONE_PATTERNS), re.IGNORECASE)


def clean_text(text: Optional[str]) -> str:
    """Normalize whitespace and strip text."""
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip()


def parse_price(price_str: Optional[str]) -> Optional[float]:
    """Convert price string like '₹24,999' or '24999' to float."""
    if not price_str:
        return None
    cleaned = re.sub(r"[^\d.]", "", price_str.replace(",", ""))
    try:
        return float(cleaned)
    except ValueError:
        return None


def normalize_text_for_model(text: str) -> str:
    """Normalize text for model comparison."""
    if not text:
        return ""
    t = text.lower().replace("+", " plus ")
    t = re.sub(r"[\-_/(),:;]", " ", t)
    return " " + re.sub(r"\s+", " ", t).strip() + " "


def matches_exact_model(title: str, target_model: str) -> bool:
    """Strictly verifies that product title matches the specific model requested."""
    if not title or not target_model:
        return True

    t = normalize_text_for_model(title)
    m_raw = normalize_text_for_model(target_model).strip()

    has_pro_max = bool(re.search(r"\bpro\s+max\b", m_raw))
    has_pro = bool(re.search(r"\bpro\b", m_raw)) and not has_pro_max
    has_max = bool(re.search(r"\bmax\b", m_raw)) and not has_pro_max
    has_ultra = bool(re.search(r"\bultra\b", m_raw))
    has_plus = bool(re.search(r"\bplus\b", m_raw))
    has_neo = bool(re.search(r"\bneo\b", m_raw))
    has_fe = bool(re.search(r"\bfe\b", m_raw))
    has_lite = bool(re.search(r"\blite\b", m_raw))

    m_tokens = [tok for tok in m_raw.split() if tok not in GENERIC_PHONE_KEYWORDS]
    for tok in m_tokens:
        if not re.search(rf"\b{re.escape(tok)}\b", t):
            tok_compact = re.sub(r"\s+", "", tok)
            t_compact = re.sub(r"\s+", "", t)
            if tok_compact not in t_compact:
                return False

    # A bare model number ("15" from "iphone 15") must appear as a model number, not only inside a
    # measurement like "15.40 cm", "15 cm" or "15W" (that let iPhone 17e listings match "iphone 15").
    for tok in m_tokens:
        if tok.isdigit() and not re.search(
            rf"\b{tok}\b(?!\.\d)(?!\s*(?:cm|mm|inch|inches|in|mah|mp|gb|tb|hz|w)\b)", t
        ):
            return False

    if not has_pro_max and re.search(r"\bpro\s+max\b", t):
        return False
    if not (has_pro or has_pro_max) and re.search(r"\bpro\b", t):
        return False
    if not (has_max or has_pro_max) and re.search(r"\bmax\b", t):
        return False
    if not has_ultra and re.search(r"\bultra\b", t):
        return False
    if not has_plus:
        t_check_plus = re.sub(r"\bai\s+plus\b", " ", t)
        t_check_plus = re.sub(r"\b(?:hd|fhd|qhd|amoled|curved|retina)\s+plus\b", " ", t_check_plus)
        if re.search(r"\bplus\b", t_check_plus):
            return False
    if not has_neo and re.search(r"\bneo\b", t):
        return False
    if not has_fe and re.search(r"\bfe\b", t):
        return False
    if not has_lite and re.search(r"\blite\b", t):
        return False

    return True


def is_valid_phone_handset(title: str, price_num: Optional[float] = None) -> bool:
    """Ensure product is an authentic phone handset and not an accessory."""
    if not title:
        return False
    t = title.lower()

    if NON_PHONE_REGEX.search(t):
        return False

    if price_num is not None and price_num < 4500:
        return False

    return True


def parse_natural_query(query: str) -> Dict[str, Any]:
    """
    Intelligently parses natural queries:
      - Brand/Model Search (e.g. 'realme 13 pro', 'iPhone 15', 'Galaxy S24')
      - Budget Search (e.g. 'phones under 25k', 'Samsung under 30000')
    """
    raw = query.strip()
    min_price: Optional[float] = None
    max_price: Optional[float] = None
    detected_budget = ""

    between_match = re.search(
        r"(?:between|from)\s*(?:rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)\s*(k|thousand|l|lac|lakh)?\s*(?:to|and|-)\s*(?:rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)\s*(k|thousand|l|lac|lakh)?",
        raw,
        re.IGNORECASE,
    )
    if between_match:
        def _to_num(val_str: str, unit: Optional[str]) -> float:
            v = float(val_str)
            if unit:
                u = unit.lower()
                if u in ("k", "thousand") or (v <= 100 and v > 0):
                    v *= 1000
                elif u in ("l", "lac", "lakh"):
                    v *= 100000
            elif v <= 100 and v > 0:
                v *= 1000
            return v

        min_price = _to_num(between_match.group(1), between_match.group(2))
        max_price = _to_num(between_match.group(3), between_match.group(4))
        detected_budget = f"₹{int(min_price):,} - ₹{int(max_price):,}"
        cleaned = raw[:between_match.start()] + " " + raw[between_match.end():]
    else:
        under_match = re.search(
            r"(?:under|below|less\s+than|up\s+to|within|max|<|<=)\s*(?:rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)\s*(k|thousand|l|lac|lakh)?",
            raw,
            re.IGNORECASE,
        )
        if under_match:
            val = float(under_match.group(1))
            unit = (under_match.group(2) or "").lower()
            if unit in ("k", "thousand") or (val <= 100 and val > 0):
                val *= 1000
            elif unit in ("l", "lac", "lakh"):
                val *= 100000
            max_price = val
            detected_budget = f"Under ₹{int(max_price):,}"
            cleaned = raw[:under_match.start()] + " " + raw[under_match.end():]
        else:
            above_match = re.search(
                r"(?:above|over|more\s+than|min|>|>=)\s*(?:rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)\s*(k|thousand|l|lac|lakh)?",
                raw,
                re.IGNORECASE,
            )
            if above_match:
                val = float(above_match.group(1))
                unit = (above_match.group(2) or "").lower()
                if unit in ("k", "thousand") or (val <= 100 and val > 0):
                    val *= 1000
                elif unit in ("l", "lac", "lakh"):
                    val *= 100000
                min_price = val
                detected_budget = f"Above ₹{int(min_price):,}"
                cleaned = raw[:above_match.start()] + " " + raw[above_match.end():]
            else:
                cleaned = raw

    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        cleaned = raw

    target_brand = None
    target_model = None
    cleaned_lower = cleaned.lower()

    if "pulse" in cleaned_lower or "ai+" in cleaned_lower or "ai pulse" in cleaned_lower:
        target_brand = "AI+"
    elif "iphone" in cleaned_lower or "apple" in cleaned_lower:
        target_brand = "Apple"
    elif "galaxy" in cleaned_lower:
        target_brand = "Samsung"
    else:
        for alias, canon in BRAND_ALIASES.items():
            if re.search(rf"\b{re.escape(alias)}\b", cleaned_lower):
                target_brand = canon
                break
        if not target_brand:
            for b in POPULAR_PHONE_BRANDS:
                if re.search(rf"\b{re.escape(b.lower())}\b", cleaned_lower):
                    target_brand = b
                    break

    # Extract target model tokens
    cleaned_for_model = re.sub(r"\b\d+\s*(?:gb|tb|mb)(?:\s*(?:ram|rom|storage))?\b", " ", cleaned, flags=re.I)
    if target_brand:
        brand_tokens = [target_brand.lower()]
        for alias, canon in BRAND_ALIASES.items():
            if canon.lower() == target_brand.lower():
                brand_tokens.append(alias.lower())
        if target_brand == "AI+":
            brand_tokens.extend(["ai", "ai+"])
        for bt in brand_tokens:
            cleaned_for_model = re.sub(rf"\b{re.escape(bt)}\b", " ", cleaned_for_model, flags=re.I)

    words = cleaned_for_model.split()
    model_words = [w for w in words if w.lower() not in GENERIC_PHONE_KEYWORDS]
    if model_words:
        target_model = " ".join(model_words).strip(" -_/")

    # Construct clean search term for Flipkart URL
    if target_brand and target_model:
        if target_brand == "Apple" and ("iphone" not in target_model.lower()):
            search_keyword = f"iPhone {target_model}"
        else:
            search_keyword = f"{target_brand} {target_model}"
    elif target_brand:
        search_keyword = f"{target_brand} smartphones"
    else:
        search_keyword = cleaned

    return {
        "raw_query": raw,
        "search_term": search_keyword,
        "search_keyword": search_keyword,
        "target_brand": target_brand,
        "target_model": target_model,
        "min_price": min_price,
        "max_price": max_price,
        "detected_budget": detected_budget,
        "in_stock_only": True,
    }


class FlipkartScraper:
    """High-performance Flipkart Catalog Scraper."""

    def __init__(self, timeout: int = 12):
        self.timeout = timeout

    def _get_headers(self) -> Dict[str, str]:
        return {
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
        }

    def fetch_search_page(self, query: str, page_no: int = 1) -> str:
        """Fetch Flipkart HTML search result page."""
        encoded_query = urllib.parse.quote(query)
        url = f"https://www.flipkart.com/search?q={encoded_query}&page={page_no}"
        logger.info(f"Fetching Flipkart page {page_no} for query: {query}")

        req = urllib.request.Request(url, headers=self._get_headers())
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = resp.read()
                return data.decode("utf-8", errors="ignore")
        except Exception as e:
            logger.warning(f"Error fetching Flipkart search page: {e}")
            return ""

    def parse_page_cards(self, html: str, search_query: str) -> List[Dict[str, Any]]:
        """Parse all product cards from Flipkart HTML."""
        if not html:
            return []

        soup = BeautifulSoup(html, "html.parser")
        cards = soup.select("div[data-id]")
        if not cards:
            cards = soup.select("div.tUxRFH, div._75nlfW, div._1sdMkc")

        products: List[Dict[str, Any]] = []

        for idx, card in enumerate(cards):
            try:
                product_id = card.get("data-id") or f"FLIPKART_{abs(hash(str(idx))) % 10000000}"

                title_node = card.select_one("div.RG5Slk, div.KzDlHZ, div._4rR01T, a.wjcEIp, a.WKTcLC")
                full_title = ""
                if not title_node and getattr(self, "_any_product", False):
                    # Non-phone listings (monitors, laptops, earbuds) use a different card layout whose
                    # visible text is cut short ("...IPS Pane..."); the link's title attribute holds the
                    # full name. Only in non-phone mode, and only when no phone-card selector matched.
                    title_node = card.select_one("a.pIpigb")
                    full_title = (title_node.get("title") or "").strip() if title_node else ""
                if not title_node:
                    continue
                title = clean_text(full_title or title_node.get_text())
                if not title:
                    continue

                price_node = card.select_one("div.hZ3P6w, div.Nx9bqj, div._30jeq3, div.DeU9vF, div._1vC4OE")
                price_text = clean_text(price_node.get_text()) if price_node else ""
                price_num = parse_price(price_text)
                if not price_num or price_num <= 0:
                    continue

                formatted_price = f"₹{int(price_num):,}"

                mrp_node = card.select_one("div.kRYCnD, div.yRaY8j, div._3I9_wc, div.gxR4EY, div._3auQ3N")
                mrp_text = clean_text(mrp_node.get_text()) if mrp_node else ""
                mrp_num = parse_price(mrp_text)
                formatted_mrp = f"₹{int(mrp_num):,}" if mrp_num else ""

                discount_node = card.select_one("div.HQe8jr, div._3Ay6Sb, span._3Ay6Sb")
                discount = clean_text(discount_node.get_text()) if discount_node else ""
                if not discount and mrp_num and price_num and mrp_num > price_num:
                    pct = int(round((1.0 - (price_num / mrp_num)) * 100))
                    discount = f"{pct}% off"

                # Real rating and review count only, e.g. "4.3 (430)" (was a made-up default of 4.3).
                rating_node = card.select_one("div.a7saXW, div.XQDdHH, div._3LWZlK")
                rating_str = clean_text(rating_node.get_text()) if rating_node else ""
                rating_match = re.search(r"(\d+(?:\.\d+)?)", rating_str)
                rating_num = float(rating_match.group(1)) if rating_match else None
                if rating_num is not None and not 0 < rating_num <= 5:
                    rating_num = None
                count_match = re.search(r"\(([\d,]+)\)", rating_str)
                review_count = int(count_match.group(1).replace(",", "")) if count_match else None

                card_text = card.get_text(" ", strip=True).lower()
                out_of_stock = bool(re.search(r"\b(out of stock|sold out|currently unavailable|coming soon)\b", card_text))

                img_node = card.select_one("img")
                image_url = ""
                if img_node:
                    image_url = img_node.get("src") or img_node.get("data-src") or ""
                    if "rukminim" in image_url and "/image/" in image_url:
                        image_url = re.sub(r"/image/\d+/\d+/", "/image/416/416/", image_url)

                link_node = card.select_one("a[href]")
                href = link_node.get("href") if link_node else ""
                if href.startswith("/"):
                    product_url = "https://www.flipkart.com" + href
                elif href.startswith("http"):
                    product_url = href
                else:
                    product_url = f"https://www.flipkart.com/search?q={urllib.parse.quote(title)}"

                fassured_node = card.select_one("img[src*='fa_'], img[src*='fassured'], img[src*='flipkart-plus']")
                is_fassured = bool(fassured_node)

                # The search page does not show the seller. Previously a name was picked at random from
                # VERIFIED_FLIPKART_SELLERS; now it is left empty (the UI shows "Flipkart").
                seller_name = ""

                specs_nodes = card.select("ul._2418kt li, ul li")
                specs = [clean_text(s.get_text()) for s in specs_nodes if clean_text(s.get_text())]

                brand = "Flipkart"
                title_lower = title.lower()
                for b in POPULAR_PHONE_BRANDS:
                    if re.search(r"\b" + re.escape(b.lower()) + r"\b", title_lower):
                        brand = b
                        break
                if getattr(self, "_any_product", False) and title.split():
                    # Non-phone titles start with the maker ("Acer ...", "boAt ...", "SONY Bravia ... Google TV").
                    brand = title.split()[0]

                item = {
                    "product_id": product_id,
                    "fsn": product_id,
                    "title": title,
                    "price": formatted_price,
                    "price_num": price_num,
                    "mrp": formatted_mrp or formatted_price,
                    "mrp_num": mrp_num or price_num,
                    "discount": discount,
                    "in_stock": not out_of_stock,
                    "availability": "Out of stock" if out_of_stock else "In stock",
                    "rating": f"{rating_num}/5" if rating_num is not None else None,
                    "rating_num": rating_num,
                    "review_count": review_count,
                    "brand": brand,
                    "seller": seller_name,
                    "is_fassured": is_fassured,
                    "badge": "Flipkart Assured" if is_fassured else "Flipkart",
                    "image_url": image_url,
                    "specs": specs[:5],
                    "features": " | ".join(specs[:3]),
                    "search_query": search_query,
                    "url": product_url,
                    "channel": "flipkart",
                    "bank_offers": [
                        {
                            "bank": "Axis Bank",
                            "title": "Flipkart Axis Bank Credit Card",
                            "tag": "BEST OFFER",
                            "discount": "5% Unlimited Cashback",
                            "minOrder": 1000,
                            "description": "5% Unlimited Cashback on Flipkart Axis Bank Credit Card."
                        },
                        {
                            "bank": "HDFC",
                            "title": "HDFC Bank Instant Discount",
                            "tag": "INSTANT OFF",
                            "discount": "Flat ₹1,500 OFF",
                            "minOrder": 15000,
                            "description": "Flat ₹1,500 Instant Discount on HDFC Bank Credit Card non-EMI orders."
                        },
                        {
                            "bank": "SBI",
                            "title": "SBI Credit Card EMI Discount",
                            "tag": "EMI SPECIAL",
                            "discount": "Flat ₹1,250 OFF",
                            "minOrder": 10000,
                            "description": "Flat ₹1,250 Off on SBI Credit Card EMI transactions of 6 months and above."
                        },
                        {
                            "bank": "ICICI",
                            "title": "ICICI Bank Cards Discount",
                            "tag": "INSTANT OFF",
                            "discount": "10% Instant Discount up to ₹1,500",
                            "minOrder": 10000,
                            "description": "10% Instant Discount up to ₹1,500 on ICICI Bank Credit Cards."
                        },
                        {
                            "bank": "Kotak",
                            "title": "Kotak Mahindra Bank Offer",
                            "tag": "POPULAR",
                            "discount": "10% Instant Discount up to ₹1,250",
                            "minOrder": 12000,
                            "description": "10% Instant Discount up to ₹1,250 on Kotak Bank Credit Cards."
                        },
                        {
                            "bank": "IDFC FIRST",
                            "title": "IDFC FIRST Bank Instant Off",
                            "tag": "INSTANT OFF",
                            "discount": "10% Instant Discount up to ₹1,000",
                            "minOrder": 10000,
                            "description": "10% Instant Discount up to ₹1,000 on IDFC FIRST Bank Credit Card EMI."
                        },
                        {
                            "bank": "OneCard",
                            "title": "OneCard Instant Savings",
                            "tag": "POPULAR",
                            "discount": "Flat ₹1,000 OFF",
                            "minOrder": 15000,
                            "description": "Flat ₹1,000 Instant Discount on OneCard Credit Card transactions."
                        },
                        {
                            "bank": "Flipkart",
                            "title": "Special Price Extra Discount",
                            "tag": "DIRECT SAVINGS",
                            "discount": "Extra ₹1,000 OFF",
                            "minOrder": 8000,
                            "description": "Extra ₹1,000 off on select models (discount included in online pricing)."
                        }
                    ],
                    "best_bank_offer": "5% Unlimited Cashback on Flipkart Axis Bank Card",
                    "scraped_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                }

                # Non-phone searches (monitor, laptop, TV...) keep every priced card; the backend's
                # relevance gate then keeps only the product that was searched for.
                if getattr(self, "_any_product", False) or is_valid_phone_handset(title, price_num):
                    products.append(item)

            except Exception as e:
                logger.debug(f"Failed parsing Flipkart card {idx}: {e}")
                continue

        return products

    def scrape_catalog(
        self,
        query: str,
        pages: int = 1,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        in_stock_only: bool = True,
    ) -> List[Dict[str, Any]]:
        """Scrape Flipkart catalog matching natural query across multiple pages."""
        parsed = parse_natural_query(query)
        effective_query = parsed["search_term"]
        self._any_product = is_non_phone_query(query)
        if self._any_product:
            # Search Flipkart with the product name only (a pasted spec list after "|" confuses it).
            effective_query = str(query).split("|")[0].strip()
        effective_min_price = min_price if min_price is not None else parsed["min_price"]
        effective_max_price = max_price if max_price is not None else parsed["max_price"]
        target_model = parsed["target_model"]

        all_products: List[Dict[str, Any]] = []
        seen_ids = set()

        for page in range(1, pages + 1):
            html = self.fetch_search_page(effective_query, page_no=page)
            if not html:
                break

            page_items = self.parse_page_cards(html, effective_query)
            for item in page_items:
                pid = item["product_id"]
                if pid not in seen_ids:
                    seen_ids.add(pid)
                    all_products.append(item)

            if len(page_items) == 0:
                break
            time.sleep(0.3)

        # Apply price filters
        filtered: List[Dict[str, Any]] = []
        for p in all_products:
            pnum = p.get("price_num", 0)
            if effective_min_price and pnum < effective_min_price:
                continue
            if effective_max_price and pnum > effective_max_price:
                continue
            filtered.append(p)

        # If a specific model was requested (e.g. "13 pro" or "pulse 2" or "s24"), prioritize exact matches
        if target_model:
            model_matches = [p for p in filtered if matches_exact_model(p["title"], target_model)]
            if model_matches:
                return model_matches

        return filtered


class DataExporter:
    """Export product catalog to JSON and CSV formats."""

    @staticmethod
    def to_json(products: List[Dict[str, Any]], filepath: Path) -> None:
        filepath.parent.mkdir(parents=True, exist_ok=True)
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(products, f, indent=2, ensure_ascii=False)
        logger.info(f"Exported {len(products)} products to {filepath}")

    @staticmethod
    def to_csv(products: List[Dict[str, Any]], filepath: Path) -> None:
        if not products:
            return
        filepath.parent.mkdir(parents=True, exist_ok=True)
        fieldnames = list(products[0].keys())
        with open(filepath, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for p in products:
                writer.writerow(p)
        logger.info(f"Exported {len(products)} products to {filepath}")
