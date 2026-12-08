"""Search-query understanding shared by the backend.

1. `matches_query()` is a line-by-line port of the frontend's `parseSmartQuery` keyword extraction
   + `filterProducts` keyword/brand rules (frontend/src/services/searchService.js). The backend
   applies it to every store's results BEFORE saving them, so the saved catalog, store counts and
   home grid only contain products that match the search (previously stores saved everything
   they returned, e.g. 22 other Acer monitors for one specific monitor search).
   Price/rating limits are NOT applied here: the API already passes them to the scrapers.

2. `is_non_phone_query()` tells scrapers when a search is clearly for something other than a
   phone (monitor, laptop, TV, earbuds, ...), so they can skip their phone-only filters.
   Phone searches keep the existing behaviour exactly.
"""

from __future__ import annotations

import re
import threading
from contextlib import contextmanager
from typing import Optional

_NUM_UNIT = r"(?:rs\.?|inr|₹)?\s*(\d+(?:\.\d+)?)\s*(k|thousand|l|lakh)?"
_BETWEEN = re.compile(rf"(?:between|from)\s*{_NUM_UNIT}\s*(?:to|and|-)\s*{_NUM_UNIT}", re.I)
_UNDER = re.compile(rf"(?:under|below|less\s+than|up\s+to|within|max|<=|<)\s*{_NUM_UNIT}", re.I)
_ABOVE = re.compile(rf"(?:above|over|more\s+than|min|>=|>)\s*{_NUM_UNIT}", re.I)
_RATING = re.compile(r"(?:above|over|>=|>)?\s*(\d(?:\.\d)?)\s*(?:star|\*|rating)", re.I)

# Same order as the frontend list: the first one found wins.
_BRANDS = ["Apple", "iPhone", "Samsung", "Galaxy", "Croma", "OnePlus", "Google", "Pixel", "Xiaomi",
           "Redmi", "Realme", "Vivo", "Oppo", "Motorola", "Nothing", "Asus", "Sony", "Reliance"]

_GENERIC_KEYWORDS = {"phone", "phones", "mobile", "mobiles", "all"}
_NOISE = {"phone", "phones", "mobile", "mobiles", "smartphone", "smartphones", "under", "below", "buy",
          "online", "price", "the", "in", "a", "an", "and", "with"}


def _strip_first(text: str, pattern: re.Pattern) -> tuple[str, bool]:
    match = pattern.search(text)
    if not match:
        return text, False
    return text[:match.start()] + " " + text[match.end():], True


def parse_query(query: str) -> dict:
    """Keyword (price/rating phrases removed) and detected brand, as parseSmartQuery does."""
    raw = normalize_query(str(query or "").strip())  # same as the UI's parseSmartQuery
    working = raw
    working, had_between = _strip_first(working, _BETWEEN)
    if not had_between:
        working, _ = _strip_first(working, _UNDER)
        working, _ = _strip_first(working, _ABOVE)
    else:
        # between sets both limits, so the frontend skips under/above
        pass
    working, _ = _strip_first(working, _RATING)
    brand = None
    for name in _BRANDS:
        if re.search(rf"\b{name}\b", raw, re.I):
            brand = "Apple" if name == "iPhone" else "Samsung" if name == "Galaxy" else name
            break
    return {"keyword": re.sub(r"\s+", " ", working).strip(), "brand": brand}


def _join_letter_numbers(text: str) -> str:
    # "m 17" -> "m17", "17 e" -> "17e"
    text = re.sub(r"\b([a-zA-Z])\s+(\d+)", r"\1\2", text)
    return re.sub(r"(\d+)\s+([a-zA-Z])\b", r"\1\2", text)


# How people type vs. how stores write names. Mirrored exactly in the UI (searchService.js).
_SPACING_ALIASES = [
    (r"\bi\s+phone", "iphone"), (r"\bi\s+pad", "ipad"), (r"\bair\s+pods\b", "airpods"),
    (r"\bmac\s+book", "macbook"), (r"\bone\s+plus\b", "oneplus"), (r"\bplay\s+station\b", "playstation"),
    (r"\bear\s+buds\b", "earbuds"), (r"\bhead\s+phones\b", "headphones"), (r"\bear\s+phones\b", "earphones"),
    (r"\bsmart\s+watch\b", "smartwatch"), (r"\bair\s+dopes\b", "airdopes"), (r"\bred\s+mi\b", "redmi"),
]


def _split_glued(text: str) -> str:
    """Titles get the same word/number split as searches: 'OPPO Reno16 5G' -> 'oppo reno 16 5g'
    ('Reno16c' stays whole: a different model)."""
    return re.sub(r"\b([A-Za-z]{4,})(\d+)\b", r"\1 \2", text)


def normalize_query(query: str) -> str:
    """'i phone 17' -> 'iphone 17', 'iphone17' -> 'iphone 17', 'one plus 12' -> 'oneplus 12'.
    Model codes with 1-3 letters ('s24', 'a07', 'ED340CUR', 'XV272U') are left alone."""
    text = str(query or "")
    for pattern, replacement in _SPACING_ALIASES:
        text = re.sub(pattern, replacement, text, flags=re.I)
    text = re.sub(r"\b([A-Za-z]{4,})(\d+)\b", r"\1 \2", text)  # word glued to a number
    return re.sub(r"\s+", " ", text).strip()


def related_score(query: str, title: str) -> float:
    """Share of the search's words found in the title (0..1). Used only to pick 'related' results
    when a store has no exact match; never to decide exact matches."""
    keyword = parse_query(query)["keyword"].lower().split("|")[0]
    keyword = re.sub(r"\binches\b", "inch", re.sub(r"[-–]", " ", keyword))
    words = [w for w in _join_letter_numbers(re.sub(r"\s+", " ", keyword).strip()).split(" ")
             if w and w not in _NOISE]
    if not words:
        return 0.0
    target = _join_letter_numbers(_split_glued(re.sub(r"\binches\b", "inch", re.sub(r"[-–]", " ", str(title or "").lower()))))

    def found(word: str) -> float:
        if word.isdigit():  # "13" must not match "13.2 inch" or "6.13"
            if re.search(rf"(^|[^a-z0-9.]){word}($|[^a-z0-9.])", target):
                return 1.0
            # a variant of that model number ("13s", "13r") counts half, so it ranks above other products
            return 0.5 if re.search(rf"(^|[^a-z0-9.]){word}[a-z]{{1,2}}($|[^a-z0-9])", target) else 0.0
        return 1.0 if re.search(rf"(^|[^a-z0-9]){re.escape(word)}($|[^a-z0-9])", target) else 0.0

    return sum(found(w) for w in words) / len(words)


_ADD_ON_RE = re.compile(
    r"\b(case|cases|cover|covers|tempered|glass|screen guard|protector|skin|skins|sticker|stickers|strap|straps|"
    r"pouch|sleeve|compatible|charger|cable|adapter|adaptor|holder|stand|mount|stylus|refurbished|renewed)\b",
    re.I,
)


def is_add_on_listing(query: str, title: str) -> bool:
    """Stricter accessory check used only for 'related' picks: any case/skin/charger/'compatible with'
    listing is skipped unless the search itself asks for one."""
    if _ADD_ON_RE.search(str(query or "")):
        return False
    return bool(_ADD_ON_RE.search(str(title or "")))


def matches_query(query: str, title: str, brand: str = "", seller: str = "") -> bool:
    """True if a product title is a match for the search, using the frontend's rules."""
    parsed = parse_query(query)
    keyword = parsed["keyword"].lower()
    name = str(title or "").lower()
    brand_l = str(brand or "").lower()
    seller_l = str(seller or "").lower()

    if keyword and keyword not in _GENERIC_KEYWORDS:
        if False:  # the old "ai / pulse matches every Galaxy, 5G, Pro, Samsung, Apple" rule is gone (7 Dec 2026)
            pass
        else:
            # Only the product name before the first "|" (pasted titles add a spec list after it).
            identity = keyword.split("|")[0]
            identity = re.sub(r"[-–]", " ", identity)
            identity = re.sub(r"\binches\b", "inch", identity)  # "55 inches" == "55 inch"
            identity = _join_letter_numbers(re.sub(r"\s+", " ", identity).strip())
            words = [w for w in identity.split(" ") if w and w not in _NOISE]
            if words:
                target = _join_letter_numbers(_split_glued(
                    re.sub(r"\binches\b", "inch", re.sub(r"[-–]", " ", f"{name} {brand_l} {seller_l}".lower()))
                ))
                is_samsung = "samsung" in brand_l or "samsung" in name
                for word in words:
                    if word == "galaxy" and is_samsung:
                        continue
                    if not re.search(rf"(^|[^a-z0-9]){re.escape(word)}($|[^a-z0-9])", target, re.I):
                        return False

    search_brand = (parsed["brand"] or "").lower()
    if search_brand and search_brand not in name and search_brand not in brand_l:
        return False
    return True


# ---------------------------------------------------------------------------
# Accessories made FOR the searched product
# ---------------------------------------------------------------------------

_ACCESSORY_RE = re.compile(
    r"\b(case|cases|cover|covers|back cover|flip cover|tempered glass|screen guard|screen protector|"
    r"lens protector|camera protector|protector|skin|skins|strap|straps|pouch|silicone sleeve)\b",
    re.I,
)


def is_accessory_for_other(query: str, title: str) -> bool:
    """True for listings like 'Case for boAt Airdopes 141' or 'Tempered Glass for iPhone 15' when the
    search did not ask for an accessory. Requires the word 'for', so phone titles such as
    'vivo T4 Lite 5G Charger in The Box' are not affected."""
    if _ACCESSORY_RE.search(str(query or "")):
        return False  # the user is looking for an accessory
    text = str(title or "")
    return bool(_ACCESSORY_RE.search(text) and re.search(r"\b(for|compatible\s+with|fits)\b", text, re.I))


# ---------------------------------------------------------------------------
# Phone vs. other products
# ---------------------------------------------------------------------------

_NON_PHONE_WORDS = [
    "monitor", "laptop", "notebook", "macbook", "chromebook", "desktop", "tv", "television", "smart tv",
    "led tv", "oled", "qled", "projector", "earbuds", "earphones", "earphone", "headphones", "headphone",
    "headset", "neckband", "airpods", "airdopes", "tws", "speaker", "speakers", "soundbar", "home theatre",
    "smartwatch", "smart watch", "watch", "fitness band", "tablet", "ipad", "tab", "kindle", "camera",
    "dslr", "printer", "keyboard", "mouse", "router", "hard disk", "ssd", "pendrive", "pen drive",
    "power bank", "powerbank", "charger", "adapter", "cable", "refrigerator", "fridge", "washing machine",
    "air conditioner", "ac", "microwave", "oven", "air fryer", "mixer", "grinder", "iron", "vacuum",
    "cooler", "fan", "geyser", "water purifier", "trimmer", "shaver", "hair dryer", "console",
    "playstation", "xbox", "gpu", "graphics card", "processor",
]
_NON_PHONE_RE = re.compile(r"\b(" + "|".join(re.escape(w) for w in _NON_PHONE_WORDS) + r")\b", re.I)


def non_phone_category(query: str) -> Optional[str]:
    """The non-phone category word in the search (e.g. 'monitor'), or None for phone searches."""
    match = _NON_PHONE_RE.search(str(query or "").split("|")[0])
    return match.group(1).lower() if match else None


_mode = threading.local()


@contextmanager
def any_product_mode():
    """Within this block (same thread), scrapers treat every search as 'any product' and skip their
    phone-only filters. Used for one wider retry when a phone search found nothing on a store."""
    previous = getattr(_mode, "any_product", False)
    _mode.any_product = True
    try:
        yield
    finally:
        _mode.any_product = previous


def in_wider_retry() -> bool:
    """True inside any_product_mode(): the one wider retry after a phone search found nothing. Its listings
    can only become 'related', so scrapers keep it short (first pages only)."""
    return bool(getattr(_mode, "any_product", False))


def is_non_phone_query(query: str) -> bool:
    return bool(getattr(_mode, "any_product", False)) or non_phone_category(query) is not None
