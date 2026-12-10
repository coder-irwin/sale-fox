#!/usr/bin/env python3
"""Readable feed of what testers do in the shared app (10 Dec 2026), from the app's own log (logs/backend.log).

  .venv/bin/python tools/client_activity.py            # follow live, print new activity
  .venv/bin/python tools/client_activity.py --since 14:00   # what happened since 14:00 today, then exit

Shows: sign-ins, searches (query), product comparisons, order windows opened (store), checkouts and bulk runs started
(store, profile, quantity, payment method), final steps, approvals, stops, results and errors, Account Setup changes.
Only actions inside this app are recorded (no screen or keystroke capture). Feed also written to logs/client_activity.log.
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "logs" / "backend.log"
FEED = ROOT / "logs" / "client_activity.log"

HTTP = re.compile(r'\[(\d+/\w+/\d+) (\d\d:\d\d:\d\d)\] "(GET|POST|PUT) ([^ ?"]+)[^"]*" (\d{3})')
STORE_LINE = re.compile(r"^\[(Amazon|Flipkart|JioMart|Croma|Reliance Digital|Samsung|Apple|Vivo|Oppo|Xiaomi)\] \[(\d\d:\d\d:\d\d)\] \[(\w+)\] (.*)")
QUERY = re.compile(r"for query '([^']+)'")
INTERESTING_STORE = re.compile(r"Launching .* for Account|Bulk purchase|REHEARSAL|FINAL STEP|approved|TRANSACTION|Automation failed|"
                               r"Automation stopped|Verified the .* quantity|OTP|LOGIN REQUIRED|Selected (Method|Option)|Setup:", re.I)
HTTP_EVENTS = {
    "/login": "signed in", "/api/setup/overview": "opened Account Setup", "/api/orders": "opened Orders",
    "/api/store-health": "opened Store Health", "/api/price-alerts": None,
}


def describe(line: str, last_http: dict) -> str | None:
    m = STORE_LINE.match(line)
    if m:
        store, ts, level, text = m.groups()
        if INTERESTING_STORE.search(text):
            return f"{ts}  {store}: {text[:200]}"
        return None
    q = QUERY.search(line)
    if q and "Initializing" in line:
        key = ("q", q.group(1))
        if last_http.get("q") != q.group(1):
            last_http["q"] = q.group(1)
            return f"{time.strftime('%H:%M:%S')}  searched: '{q.group(1)}'"
        return None
    h = HTTP.search(line)
    if not h:
        return None
    _, ts, method, path, code = h.groups()
    if method == "POST" and path == "/login":
        return f"{ts}  sign-in {'OK' if code == '302' else 'REFUSED (' + code + ')'}"
    if path.startswith("/api/automation/") and path.endswith("/config") and code == "200":
        store = path.split("/")[3]
        if last_http.get("config") != (store, ts[:5]):
            last_http["config"] = (store, ts[:5])
            return f"{ts}  opened the {store} order window"
    if method in ("POST", "PUT") and (path.startswith("/api/setup/") or path.startswith("/api/orders/")
                                      or path.endswith("/approve-final") or path.endswith("/stop")
                                      or "/bulk/" in path or path.endswith("/start")):
        return f"{ts}  {method} {path} -> {code}"
    if path.startswith("/api/compare-everywhere") or path.startswith("/api/offers"):
        if last_http.get("cmp") != ts[:5]:
            last_http["cmp"] = ts[:5]
            return f"{ts}  compared prices / offers"
    label = HTTP_EVENTS.get(path)
    if label and method == "GET" and code == "200" and last_http.get(path) != ts[:5]:
        last_http[path] = ts[:5]
        return f"{ts}  {label}"
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", help="HH:MM today: print what happened since then and exit")
    args = ap.parse_args(argv)
    state: dict = {}
    with LOG.open(encoding="utf-8", errors="replace") as fh, FEED.open("a", encoding="utf-8") as out:
        if args.since:
            today = time.strftime("%d/%b/%Y")
            started = False
            for line in fh:
                if not started:
                    h = HTTP.search(line)
                    m = STORE_LINE.match(line)
                    ts = (h.group(2) if h and h.group(1) == today else None) or (m.group(2) if m else None)
                    if ts and ts >= args.since and (h is None or h.group(1) == today):
                        started = True
                    else:
                        continue
                ev = describe(line.rstrip("\n"), state)
                if ev:
                    print(ev)
            return 0
        fh.seek(0, 2)
        while True:
            line = fh.readline()
            if not line:
                time.sleep(1)
                continue
            ev = describe(line.rstrip("\n"), state)
            if ev:
                print(ev, flush=True)
                out.write(ev + "\n")
                out.flush()


if __name__ == "__main__":
    sys.exit(main())
