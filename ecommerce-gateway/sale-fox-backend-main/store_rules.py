"""Store rules + the smart bulk plan (10 Dec 2026): ONE place for what each store allows, used by the order window
(instant messages while typing, via /api/automation/<store>/bulk/check) and by /bulk/start (same refusals).

Every rule below was seen on the real stores (REPORT.md of 10 Dec 2026, STORE_INTEGRATIONS.md, KNOWN_ISSUES.md).
check_plan() returns:
  errors    -> impossible; Start is disabled and the backend refuses it
  warnings  -> allowed but risky, with the store's reason
  plan      -> the smart plan: how many units per order, which profiles, how many orders
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

MAX_UNITS_PER_ORDER = 10
MAX_TOTAL_UNITS = 500

RULES: Dict[str, Dict[str, Any]] = {
    "amazon": {
        "name": "Amazon", "methods": ["cod", "upi", "cards", "netbanking"], "max_per_order": 10,
        "cod_one_order_per_profile": True,            # repeat COD of the same item on one account: dropped / switched to card
        "cod_multi_unit_low_value_max": 1000.0,       # COD refused for 2+ units of a ₹127 cable (10 Dec)
        "cod_published_max_order": 30000.0,           # Amazon help text; matched 11 Dec (₹22,418 ok, ₹33,602 refused)
    },
    "flipkart": {
        "name": "Flipkart", "methods": ["cod", "upi", "cards", "netbanking"], "max_per_order": 10,
        "netbanking_min_order": 500.0,                # no net banking on a ₹159 order (9-10 Dec)
        "upi_max_order": 100000.0,                    # "UPI cannot be used for payments over ₹1,00,000." (Flipkart)
        "cod_published_max_order": 50000.0,           # Flipkart payments page; 11 Dec it accepted ₹63,937 (learned wins)
    },
    "jiomart": {
        "name": "JioMart", "methods": ["cod", "upi", "cards", "netbanking"], "max_per_order": 3,  # 3 of a cable, 4 refused
        "cod_reliable_max_per_order": 1,              # COD offered for 2 once, then online only (9 Dec)
    },
    "croma": {
        "name": "Croma", "methods": ["upi", "cards", "emi", "netbanking"], "max_per_order": 1,  # no quantity control
    },
    "reliance": {
        "name": "Reliance Digital", "methods": ["cod", "upi", "cards", "netbanking"], "max_per_order": 10,
        "cod_low_value_max": 1000.0,                  # no COD on ₹199 / ₹339 items (9-10 Dec)
        "card_check_possible": False,
    },
}
METHOD_NAMES = {"cod": "Cash on Delivery", "upi": "UPI", "cards": "card", "emi": "EMI", "netbanking": "net banking"}


def _store_key(store: str) -> str:
    return str(store or "").strip().lower().replace(" digital", "").replace(" ", "")


def learned(store: str, method: str, product: str = "") -> Dict[str, Any]:
    """What the store answered recently on real checkouts (store_answers.py); empty when nothing is known."""
    try:
        import store_answers
        return store_answers.facts(_store_key(store), method, product)
    except Exception:
        return {"profiles": {}, "ok_max": None, "refused_min": None, "limit_words": [], "answers": 0, "latest_words": []}


def _says(name: str, words: List[str]) -> str:
    text = " ".join(w for w in words if w.strip().lower() != "unavailable" or len(words) == 1).strip()
    if text and text[-1:] not in ".!?":
        text += "."
    return f" {name} said: \u201c{text}\u201d" if text else ""


def value_cap_units(store: str, method: str, unit_price: Optional[float]) -> Optional[Dict[str, Any]]:
    """Most units per order the store has shown it accepts for this method at this unit price, with the evidence.
    Learned answers win; the store's published limit is used only when nothing was learned yet."""
    if not unit_price or unit_price <= 0:
        return None
    key = _store_key(store)
    rule = RULES.get(key, {})
    name = rule.get("name", store)
    facts = learned(key, method)
    if facts.get("refused_min"):
        boundary = float(facts["refused_min"]) * 0.97  # stay clearly below the lowest refused total (fees vary)
        units = max(1, int(boundary // unit_price))
        why = (f"{name} refused {METHOD_NAMES.get(method, method)} at ₹{facts['refused_min']:,.0f} per order"
               + (f" and accepted ₹{facts['ok_max']:,.0f}" if facts.get("ok_max") else "")
               + f".{_says(name, facts.get('limit_words') or [])} So at most {units} per order at ₹{unit_price:,.0f}.")
        return {"units": units, "why": why, "source": "learned"}
    published = rule.get(f"{method}_published_max_order")
    if published and not (facts.get("ok_max") and facts["ok_max"] > published):
        units = max(1, int(float(published) // unit_price))
        return {"units": units, "source": "published",
                "why": f"{name}'s published {METHOD_NAMES.get(method, method)} limit is ₹{published:,.0f} per order, "
                       f"so at most {units} per order at ₹{unit_price:,.0f}."}
    return None


def refused_profiles(store: str, method: str, product: str = "") -> Dict[int, str]:
    """Profiles on which the store recently did not offer this method for a 1-unit order: for every item (2+
    different items refused since the last accepted order) or for this item (`product`)."""
    name = RULES.get(_store_key(store), {}).get("name", store)
    m = METHOD_NAMES.get(method, method)
    out: Dict[int, str] = {}
    for acc, p in (learned(store, method, product).get("profiles") or {}).items():
        if p.get("off") and str(acc).isdigit():
            where = (f"for {p.get('items', 2)} different items" if p.get("scope") == "account" else "for this item")
            out[int(acc)] = (f"{name} did not offer plain {m} on profile {acc} {where}, even for 1 unit "
                             f"({p.get('at', '')[:16]}).{_says(name, p.get('words') or [])}")
    return out


def public_rules() -> Dict[str, Any]:
    return {"max_units_per_order": MAX_UNITS_PER_ORDER, "max_total_units": MAX_TOTAL_UNITS, "stores": RULES}


def smart_plan(store: str, method: str, total: int, profiles: List[int], unit_price: Optional[float] = None,
               product: str = "") -> Dict[str, Any]:
    """The plan a careful person would pick: the fewest orders the store accepts, spread over the profiles. When the
    store cannot take the whole quantity this way (Amazon: one COD order per profile), it plans what is possible and
    says how many units are left over and what would cover them."""
    key = _store_key(store)
    rule = RULES.get(key, {"name": store, "max_per_order": MAX_UNITS_PER_ORDER})
    name = rule.get("name", store)
    profiles = sorted({int(p) for p in profiles}) or [1]
    cap = min(MAX_UNITS_PER_ORDER, int(rule.get("max_per_order") or MAX_UNITS_PER_ORDER))
    why: List[str] = []
    off = refused_profiles(key, method, product) if method in ("cod", "upi", "netbanking") else {}
    if off:
        why += [off[p] for p in profiles if p in off]
        kept = [p for p in profiles if p not in off]
        if not kept:
            return {"units_per_order": 0, "orders": 0, "profiles": [], "plan": [], "covered": 0, "shortfall": total,
                    "why": why + [f"No ticked profile has {METHOD_NAMES.get(method, method)} on {name} right now: "
                                  "use another payment method or another profile."], "skipped_profiles": sorted(off)}
        profiles = kept
    value_cap = value_cap_units(key, method, unit_price) if method in ("cod", "upi") else None
    if value_cap and value_cap["units"] < cap:
        cap = value_cap["units"]
        why.append(value_cap["why"])
    if method == "cod" and rule.get("cod_reliable_max_per_order"):
        cap = min(cap, int(rule["cod_reliable_max_per_order"]))
        why.append(f"{name} Cash on Delivery is reliable only at {cap} unit per order.")
    low_value = bool(unit_price) and unit_price < float(rule.get("cod_multi_unit_low_value_max") or 0)
    if method == "cod" and low_value:
        cap = 1
        why.append(f"{name} refuses Cash on Delivery for 2+ units of low-value items, so 1 per order.")
    if method == "cod" and rule.get("cod_one_order_per_profile"):
        per = min(cap, max(1, math.ceil(total / len(profiles))))
        orders = min(len(profiles), math.ceil(total / per)) if total > 0 else 0
        why.append(f"{name} takes one Cash on Delivery order per profile.")
    else:
        # use every ticked profile (one order each) unless the store's per-order cap needs more orders
        orders = max(math.ceil(total / cap), min(len(profiles), total)) if total > 0 else 0
        per = math.ceil(total / orders) if orders else cap  # equal-sized orders where possible
    if method == "cod" and rule.get("cod_low_value_max") and unit_price and unit_price * per < float(rule["cod_low_value_max"]):
        why.append(f"{name} usually offers no Cash on Delivery on orders under ₹{float(rule['cod_low_value_max']):,.0f}: "
                   "choose UPI or net banking for this item.")
    planned = min(total, per * orders)
    plan = [{"index": i + 1, "account": profiles[i % len(profiles)],
             "quantity": planned // orders + (1 if i < planned % orders else 0)} for i in range(orders)]  # 7 -> 3, 2, 2
    left = total - planned
    covered = planned
    shortfall = max(0, left)
    if shortfall:
        why.append(f"Only {covered} of {total} units fit by Cash on Delivery on {len(profiles)} profile(s); "
                   f"the other {shortfall} need UPI / net banking or more {name} profiles.")
    return {"units_per_order": per, "orders": orders, "profiles": profiles, "plan": plan, "covered": covered,
            "shortfall": shortfall, "why": why, "skipped_profiles": sorted(off)}


def check_plan(store: str, method: str, total: Any, per_order: Any, accounts: List[int],
               configured: List[int], unit_price: Optional[float] = None, rehearsal: bool = False,
               product: str = "") -> Dict[str, Any]:
    """Errors / warnings for this bulk plan + the smart plan. `configured` = profiles set up for this store."""
    key = _store_key(store)
    rule = RULES.get(key)
    errors: List[str] = []
    warnings: List[str] = []
    method = str(method or "").lower()
    if method in ("card", "credit_debit"):
        method = "cards"
    try:
        total = int(total)
    except (TypeError, ValueError):
        total = 0
    try:
        per_order = int(per_order)
    except (TypeError, ValueError):
        per_order = 0
    accounts = sorted({int(a) for a in (accounts or []) if str(a).isdigit()})
    if rule is None:
        return {"errors": [], "warnings": [], "smart": None}
    name = rule["name"]
    if method not in rule["methods"]:
        options = ", ".join(METHOD_NAMES.get(m, m) for m in rule["methods"])
        errors.append(f"{name} has no {METHOD_NAMES.get(method, method)}: choose {options}.")
    if total < 1:
        errors.append("Enter how many units you want in total.")
    elif total > MAX_TOTAL_UNITS:
        errors.append(f"At most {MAX_TOTAL_UNITS} units in one bulk run.")
    if not 1 <= per_order <= MAX_UNITS_PER_ORDER:
        errors.append(f"Units per order must be 1 to {MAX_UNITS_PER_ORDER}.")
    elif per_order > rule["max_per_order"]:
        errors.append(f"{name} allows at most {rule['max_per_order']} unit{'s' if rule['max_per_order'] > 1 else ''} per order"
                      + (" (its cart has no quantity control)." if key == "croma" else " for items like this (more were refused)."))
    if not accounts:
        errors.append("Tick at least one profile.")
    missing = [a for a in accounts if configured and a not in configured]
    if missing:
        errors.append(f"Profile {', '.join(map(str, missing))} is not set up for {name} "
                      f"(set up: {', '.join(map(str, configured)) or 'none'}). Untick it or add it in Account Setup.")
    orders = math.ceil(total / per_order) if total > 0 and per_order > 0 else 0
    usable = [a for a in accounts if a not in missing] or accounts
    if method == "cod" and not errors:
        if rule.get("cod_one_order_per_profile") and orders > len(usable):
            msg = (f"{name} accepts one Cash on Delivery order of the same item per profile: {orders} orders on "
                   f"{len(usable)} profile(s) would repeat. Put more units in each order or tick more profiles.")
            (warnings if rehearsal else errors).append(msg)
        if rule.get("cod_multi_unit_low_value_max") and unit_price and unit_price < rule["cod_multi_unit_low_value_max"] and per_order > 1:
            warnings.append(f"{name} usually refuses Cash on Delivery for 2+ units of an item under "
                            f"₹{rule['cod_multi_unit_low_value_max']:,.0f} (seen with a ₹127 cable): use 1 per order or UPI.")
        if rule.get("cod_reliable_max_per_order") and per_order > rule["cod_reliable_max_per_order"]:
            warnings.append(f"{name} Cash on Delivery is reliable only at {rule['cod_reliable_max_per_order']} unit per order; "
                            "above that it may offer online payment only.")
        if rule.get("cod_low_value_max") and unit_price and unit_price * per_order < rule["cod_low_value_max"]:
            warnings.append(f"{name} usually offers no Cash on Delivery on orders under ₹{rule['cod_low_value_max']:,.0f} "
                            "(seen ₹199 and ₹339): the order would stop before payment. Use UPI or net banking.")
    if method in ("cod", "upi", "netbanking") and not errors:
        off = refused_profiles(key, method, product)
        for a in accounts:
            if a in off:
                warnings.append(off[a] + " Untick it or choose another payment method.")
        cap_info = value_cap_units(key, method, unit_price) if method in ("cod", "upi") else None
        if cap_info and per_order > cap_info["units"]:
            warnings.append(cap_info["why"] + " Use the smart plan or fewer units per order.")
    if method == "netbanking" and rule.get("netbanking_min_order") and unit_price and unit_price * per_order < rule["netbanking_min_order"]:
        warnings.append(f"{name} may not offer net banking on small orders (none on a ₹159 order): UPI is safer.")
    if method == "upi" and rule.get("upi_max_order") and unit_price and unit_price * per_order > rule["upi_max_order"]:
        said = _says(name, learned(key, "upi").get("latest_words") or [])
        errors.append(f"{name} turns UPI off above ₹{rule['upi_max_order']:,.0f} per order.{said} "
                      "Put fewer units in each order.")
    if method == "cards" and rule.get("card_check_possible") is False:
        warnings.append(f"{name} shows its card form only after 'Pay Now', so a card check or rehearsal cannot reach it.")
    smart = smart_plan(key, method, total, usable or configured or [1], unit_price, product) if total > 0 else None
    return {"errors": errors, "warnings": warnings, "smart": smart, "orders": orders}
