"""What the stores actually answered (11 Dec 2026): every time a store accepted or refused a payment method on a real
checkout (rehearsals included), keep store / profile / units / order total / the store's own words. The smart plan
and the instant checks use these answers instead of fixed numbers, and show the evidence to the user.

Seen 11 Dec 2026 with a ~₹11k phone: Amazon COD ok at ₹22,418, 'Unavailable for this payment' at ₹33,602 (profile 1);
profile 2 refused even ₹663. Flipkart COD ok at ₹63,937, 'not available' at ₹74,630 (profile 2).
File: data/store_answers.json (local only, gitignored). SALEFOX_STORE_ANSWERS overrides the path (tests).
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

_LOCK = threading.Lock()
MAX_RECORDS = 3000
FRESH_DAYS = 21  # older answers no longer decide anything (stores change their rules)


def _path() -> Path:
    return Path(os.environ.get("SALEFOX_STORE_ANSWERS") or Path(__file__).resolve().parent / "data" / "store_answers.json")


def _load() -> List[Dict[str, Any]]:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def product_key(url: Any = "", name: Any = "") -> str:
    """Which item an answer was for: Amazon ASIN, Flipkart pid, else the page path, else the name."""
    import re
    url, name = str(url or ""), str(name or "")
    m = re.search(r"/dp/([A-Z0-9]{10})", url) or re.search(r"[?&]pid=([A-Z0-9]+)", url)
    if m:
        return m.group(1)
    m = re.match(r"https?://[^/]+(/[^?#]*)", url)
    if m and len(m.group(1)) > 1:
        return m.group(1).rstrip("/").lower()[-120:]
    return re.sub(r"\s+", " ", name).strip().lower()[:120]


def record(store: str, account: Any, method: str, quantity: Any, total: Optional[float], ok: bool,
           words: Optional[List[str]] = None, rehearsal: bool = False, product: str = "") -> None:
    """Remember one answer. Never raises (a full disk must not break a checkout). Only real runs (a store + a
    numbered profile) are remembered."""
    if not str(store or "").strip() or not str(account).strip().isdigit():
        return
    try:
        entry = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "ts": time.time(), "store": str(store).lower(),
                 "account": int(account) if str(account).isdigit() else str(account), "method": str(method).lower(),
                 "quantity": int(quantity or 1), "total": float(total) if total else None, "ok": bool(ok),
                 "words": list(words or [])[:4], "rehearsal": bool(rehearsal), "product": str(product or "")}
        with _LOCK:
            rows = _load()
            rows.append(entry)
            path = _path()
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(rows[-MAX_RECORDS:], ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(path)
    except Exception:
        pass


def facts(store: str, method: str = "cod", product: str = "") -> Dict[str, Any]:
    """What this store did recently for `method`, per profile and overall.

    profiles[n]["off"] is True when, for a 1-unit order, the store
      - refused 2+ different items since this profile's last accepted order  (scope "account": every item), or
      - refused THIS item (`product`) the last time it was tried on this profile  (scope "item").
    One refused item never blocks a profile for other items (11 Dec 2026: Amazon profile 1 refused COD for a pen
    drive but accepted it for a phone minutes later).
    ok_max      = highest order total the store accepted (any profile)
    refused_min = lowest order total refused on a profile that accepts smaller orders (= a value limit, not the account)
    """
    store, method = str(store).lower(), str(method).lower()
    cutoff = time.time() - FRESH_DAYS * 86400
    rows = [r for r in _load() if r.get("store") == store and r.get("method") == method and (r.get("ts") or 0) >= cutoff]
    rows.sort(key=lambda r: r.get("ts") or 0)
    profiles: Dict[Any, Dict[str, Any]] = {}
    for r in rows:  # oldest -> newest
        p = profiles.setdefault(r["account"], {"ok_max": None, "last_ok": 0.0, "refused": [], "single": [], "item": {}})
        item = r.get("product") or f"?{r.get('ts')}"
        if r["ok"]:
            p["last_ok"] = r.get("ts") or 0.0
            if r.get("total"):
                p["ok_max"] = max(p["ok_max"] or 0, r["total"])
        else:
            p["refused"].append(r)
            if r.get("quantity", 1) == 1:
                p["single"].append(r)
        if r.get("quantity", 1) == 1:
            p["item"][item] = r  # latest 1-unit answer per item
    out: Dict[Any, Dict[str, Any]] = {}
    for acc, p in profiles.items():
        since = [r for r in p["single"] if (r.get("ts") or 0) > p["last_ok"]]
        distinct = {r.get("product") or f"?{r.get('ts')}" for r in since}
        this = p["item"].get(product) if product else None
        if len(distinct) >= 2:
            last = since[-1]
            out[acc] = {"off": True, "scope": "account", "words": last.get("words") or [], "at": last["at"],
                        "items": len(distinct), "ok_max": p["ok_max"]}
        elif this is not None and not this["ok"]:
            out[acc] = {"off": True, "scope": "item", "words": this.get("words") or [], "at": this["at"],
                        "items": 1, "ok_max": p["ok_max"]}
        else:
            out[acc] = {"off": False, "scope": "", "words": [], "at": "", "items": len(distinct), "ok_max": p["ok_max"]}
    ok_totals = [r["total"] for r in rows if r["ok"] and r.get("total")]
    refused_limit = []
    for acc, p in profiles.items():
        if out[acc]["off"] or not p["ok_max"]:
            continue
        refused_limit += [r for r in p["refused"] if r.get("total") and r["total"] > p["ok_max"] and r.get("quantity", 1) > 1]
    refused_min = min((r["total"] for r in refused_limit), default=None)
    ok_max = max((t for t in ok_totals if refused_min is None or t < refused_min), default=None)
    limit_words = next((r.get("words") for r in sorted(refused_limit, key=lambda r: r["total"]) if r.get("words")), [])
    return {"profiles": out, "ok_max": ok_max, "refused_min": refused_min, "limit_words": limit_words,
            "answers": len(rows),
            "latest_words": next((r.get("words") for r in reversed(rows) if not r["ok"] and r.get("words")), [])}
