"""Product identity from a store listing title: brand, model, storage, RAM, colour, refurbished.

Built from how each store writes titles (observed 7 Dec 2026):
  Amazon   "Samsung Galaxy S25 5G Smartphone with Galaxy AI (Navy, 12GB RAM, 256GB Storage), Snapdragon 8 Elite, ..."
           "Apple iPhone 17 256 GB: 6.3-inch Display with ProMotion ..., Lavender"
  Flipkart "Samsung Galaxy S25 5G Snapdragon (Navy, 128 GB)"
  Croma    "SAMSUNG Galaxy S25 5G (12GB RAM, 256GB, Icyblue)"
  JioMart / Reliance "Samsung Galaxy S25 5G 128 GB, 12 GB RAM, Navy, Mobile Phone"
  Samsung  "Samsung Galaxy S25 Certified Re-Newed 5G (Icyblue, 256 GB)"
  OPPO     "OPPO Reno16 5G Starry White 8+128GB"      vivo "vivo X300 FE 8GB+256GB Urban Olive"

Two listings are the SAME MODEL when brand and model words are identical (variant words such as Pro / Max /
Ultra / Plus / Lite / FE / Edge / Neo must match) and both are new or both refurbished. Storage, RAM and colour
are the variant of that model.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

BRANDS = {
    "samsung": "samsung", "apple": "apple", "iphone": "apple", "ipad": "apple", "macbook": "apple", "airpods": "apple",
    "vivo": "vivo", "iqoo": "iqoo", "oppo": "oppo", "xiaomi": "xiaomi", "redmi": "xiaomi", "poco": "xiaomi", "mi": "xiaomi",
    "oneplus": "oneplus", "realme": "realme", "motorola": "motorola", "moto": "motorola", "google": "google",
    "pixel": "google", "nothing": "nothing", "cmf": "nothing", "nokia": "nokia", "infinix": "infinix", "tecno": "tecno",
    "lava": "lava", "boat": "boat", "sony": "sony", "lg": "lg", "hp": "hp", "dell": "dell", "lenovo": "lenovo",
    "asus": "asus", "acer": "acer", "jbl": "jbl", "noise": "noise", "honor": "honor",
}
# brand words that are part of the model name on every store (kept as model words)
SERIES_KEEP = {"iphone", "ipad", "macbook", "airpods", "redmi", "poco", "pixel", "galaxy", "moto", "cmf"}
NOISE = {
    "5g", "4g", "lte", "volte", "smartphone", "smart", "phone", "mobile", "mobiles", "dual", "sim", "unlocked",
    "snapdragon", "mediatek", "dimensity", "helio", "exynos", "ai", "with", "new", "latest", "india", "indian",
    "version", "certified", "re-newed", "renewed", "refurbished", "pre-owned", "ram", "rom", "storage", "and", "the",
    "for", "edition", "launch", "octa-core", "octa", "core", "-", "–", "&", "+", "global",
    # product-type words some stores put before the brackets ("boAt Airdopes 141 ANC TWS Earbuds with ...")
    "tws", "earbuds", "earbud", "earphones", "earphone", "headphones", "headphone", "headset", "bluetooth",
    "wireless", "truly", "true", "in-ear", "neckband", "gaming",
}
CATALOG_CODE_RE = re.compile(r"\b[A-Z]{2,3}\d{3,5}\b")  # Croma-style catalogue codes: PP0043, PA0028
COLOUR_WORDS = {
    "black", "white", "blue", "green", "mint", "navy", "silver", "shadow", "icyblue", "icy", "gray", "grey", "titanium",
    "gold", "golden", "lavender", "purple", "violet", "pink", "red", "orange", "yellow", "starry", "twilight", "urban",
    "olive", "mist", "sage", "cosmic", "jetblack", "jet", "phantom", "natural", "desert", "teal", "ultramarine", "coral",
    "cream", "beige", "bronze", "graphite", "midnight", "starlight", "obsidian", "porcelain", "hazel", "frost", "ice",
    "ocean", "sky", "forest", "aqua", "lime", "peach", "rose", "silverblue", "jadegreen", "whitesilver", "awesome",
    "marble", "space", "deep", "light", "dark", "pearl", "glacier", "aurora", "sunset", "lunar", "stellar", "nebula",
    "emerald", "sapphire", "ruby", "jade", "onyx", "charcoal", "copper", "champagne", "lilac", "mocha", "cobalt",
    "iceblue", "skyblue", "sea", "glow", "luxe", "frosted", "matte", "glossy", "titan", "metallic", "fusion",
}
REFURB_RE = re.compile(r"\b(certified\s+re-?newed|re-?newed|refurbished|renewed|pre-?owned|certified\s+re\b)", re.I)
SEPARATORS = re.compile(r"\s*(?:\(|\[|,|\||:|\s[-–]\s|\swith\s)", re.I)


def _split_glued(text: str) -> str:
    """'S25' -> 's 25', 'Reno16' -> 'reno 16', '8+128GB' stays for the size parser (run that first)."""
    text = re.sub(r"(?<=[a-z])(?=\d)", " ", text.lower())
    return re.sub(r"(?<=\d)(?=[a-z])", " ", text)


def _sizes(title: str) -> Dict[str, Optional[float]]:
    t = title.replace(" ", " ")
    ram = storage = None
    m = re.search(r"(\d+)\s*(?:GB)?\s*\+\s*(\d+)\s*(GB|TB)\b", t, re.I)  # "8+128GB", "8GB+256GB"
    if m:
        ram = float(m.group(1))
        storage = float(m.group(2)) * (1024 if m.group(3).lower() == "tb" else 1)
    m = re.search(r"(\d+(?:\.\d+)?)\s*GB\s*RAM", t, re.I) or re.search(r"RAM\s*(\d+(?:\.\d+)?)\s*GB", t, re.I)
    if m:
        ram = float(m.group(1))
    m = re.search(r"(\d+(?:\.\d+)?)\s*(GB|TB)\s*(?:Storage|ROM|internal)", t, re.I)
    if m:
        storage = float(m.group(1)) * (1024 if m.group(2).lower() == "tb" else 1)
    if storage is None:
        sizes = [float(x) * (1024 if u.lower() == "tb" else 1)
                 for x, u in re.findall(r"(\d+(?:\.\d+)?)\s*(GB|TB)\b(?!\s*RAM)", t, re.I)]
        sizes = [s for s in sizes if s >= 32 and s != ram]
        storage = max(sizes) if sizes else None
    return {"ram_gb": ram, "storage_gb": storage}


def _colour(title: str) -> Optional[str]:
    """Colour from a bracket / comma segment, else colour words anywhere in the title."""
    segments = re.split(r"[(),|:\[\]]", title)
    for seg in segments:
        words = re.findall(r"[A-Za-z]+", seg)
        if not words or len(words) > 3 or re.search(r"\d", seg):
            continue
        low = [w.lower() for w in words]
        if any(w in COLOUR_WORDS for w in low) and not any(w in NOISE - {"ice"} for w in low):
            return " ".join(w.capitalize() for w in words)
    # titles without brackets ("OPPO Reno16 5G Starry White 8+128GB"): longest run of colour words
    best: List[str] = []
    run: List[str] = []
    for w in re.findall(r"[A-Za-z]+", title):
        if w.lower() in COLOUR_WORDS:
            run.append(w)
            if len(run) > len(best):
                best = list(run)
        else:
            run = []
    return " ".join(w.capitalize() for w in best) or None


CODE_RE = re.compile(r"\b(?=[A-Za-z0-9-]*\d)(?=[A-Za-z0-9-]*[A-Za-z])[A-Za-z0-9]{1,8}(?:-[A-Za-z0-9]{2,12})+\b")
CPU_RE = re.compile(r"^(i[3579]|ryzen|core|m[1-4]|n\d|celeron|ultra)", re.I)


def model_codes(title: str) -> List[str]:
    """Manufacturer model codes ('K-55S25M2', '15-fa1351TX', 'SM-S931B'): the strongest identity for TVs / laptops."""
    codes = []
    for c in CODE_RE.findall(title or ""):
        if CPU_RE.match(c) or re.fullmatch(r"\d+-\w+", c) and len(c) < 7 or re.search(r"(?i)\d+(gb|tb|mah|mp|hz|w)\b", c):
            continue
        codes.append(c.upper().replace("-", ""))
    return codes


def colour_key(colour: Optional[str]) -> str:
    return re.sub(r"[^a-z]", "", (colour or "").lower())


def parse(title: str, store: str = "") -> Dict[str, Any]:
    title = str(title or "").strip()
    sizes = _sizes(title)
    colour = _colour(title)
    head = SEPARATORS.split(title, maxsplit=1)[0]
    head = re.sub(r"(\d+)\s*(?:GB)?\s*\+\s*(\d+)\s*(GB|TB)\b", " ", head, flags=re.I)
    head = re.sub(r"\d+(?:\.\d+)?\s*(GB|TB|MB)\b", " ", head, flags=re.I)
    head = CATALOG_CODE_RE.sub(" ", head)
    head = REFURB_RE.sub(" ", head)
    head = re.sub(r"\b[2345]g\b", " ", head, flags=re.I)  # network words before letters/digits are split
    words = _split_glued(head).replace("/", " ").split()
    colour_words = {w.lower() for w in re.findall(r"[A-Za-z]+", colour or "")}
    brand = None
    model: List[str] = []
    for w in words:
        w = w.strip(".,;'\"")
        if not w:
            continue
        if brand is None and w in BRANDS:
            brand = BRANDS[w]
            if w in SERIES_KEEP:
                model.append(w)
            continue
        if w in BRANDS and BRANDS[w] == brand and w not in SERIES_KEEP:
            continue
        if w in NOISE or w in colour_words:
            continue
        model.append(w)
    if brand is None and store in ("samsung", "apple", "vivo", "oppo", "xiaomi"):
        brand = {"xiaomi": "xiaomi"}.get(store, store)
    if brand == "apple" and model and model[0] != "iphone" and "iphone" in model:
        model = model[model.index("iphone"):]
    return {
        "brand": brand,
        "model": " ".join(model),
        "model_key": f"{brand or '?'}|{' '.join(model)}",
        "storage_gb": sizes["storage_gb"],
        "ram_gb": sizes["ram_gb"],
        "colour": colour,
        "colour_key": colour_key(colour),
        "refurbished": bool(REFURB_RE.search(title)),
        "codes": model_codes(title),
    }


def same_model(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    if a.get("brand") and b.get("brand") and a["brand"] != b["brand"]:
        return False
    if a.get("refurbished") != b.get("refurbished"):
        return False
    if a.get("codes") and b.get("codes") and set(a["codes"]) & set(b["codes"]):
        return True  # same manufacturer model code
    if not a.get("model") or not b.get("model"):
        return False
    return a["model"].split() == b["model"].split()


def search_query(identity: Dict[str, Any]) -> str:
    """What a person types on every store: brand + model, e.g. 'samsung galaxy s25' / 'oppo reno 16'."""
    model = re.sub(r"\b([a-z]) (\d)", r"\1\2", identity.get("model", ""))  # 'galaxy s 25' -> 'galaxy s25'
    brand = identity.get("brand") or ""
    if model.split(" ")[0] in {"iphone", "ipad", "macbook", "airpods", "redmi", "poco", "pixel"}:
        return model  # 'iphone 17', 'redmi note 14' (the series name is what people search)
    return f"{brand} {model}".strip() if brand and brand not in model else model


def display_name(identity: Dict[str, Any]) -> str:
    """'Samsung Galaxy S25', 'iPhone 17', 'Redmi Note 14', 'vivo T4 Lite' (one name for the model on every store)."""
    q = search_query(identity)
    words = []
    for w in q.split():
        if w == "iphone":
            words.append("iPhone")
        elif w in ("vivo", "iqoo"):
            words.append(w)
        elif w in ("oppo", "hp", "lg", "jbl"):
            words.append(w.upper())
        elif re.fullmatch(r"[a-z]\d+\w*", w) or w in ("fe", "se", "xl", "gt"):
            words.append(w.upper())
        else:
            words.append(w.capitalize())
    return " ".join(words)


def tag(product: Dict[str, Any], store: str) -> Dict[str, Any]:
    """Identity fields added to every listing the API returns (so the dashboard groups one card per model)."""
    if product.get("_model_key"):
        return product
    ident = parse(product.get("title") or product.get("name") or "", store)
    return {**product, "_model_key": ident["model_key"] + ("|refurbished" if ident["refurbished"] else ""),
            "_model_name": display_name(ident) + (" (refurbished)" if ident["refurbished"] else ""),
            "_storage_gb": ident["storage_gb"], "_ram_gb": ident["ram_gb"], "_colour": ident["colour"]}
