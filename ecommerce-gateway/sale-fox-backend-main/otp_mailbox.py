"""Read store OTPs from a rediffmail inbox, so Flipkart logins on the rediffmail IDs need no one to copy codes.

Setup (once per ID, done by a person): tools/open_mailbox.py <id> -> log in to rediffmail with "Keep me signed in".
That session lives in ~/.sale-fox/chrome-profiles/mailbox/<id>; this module re-uses it (no password is ever typed
by the software). Verified 6 Dec 2026 on salefox.demo3@rediffmail.com: the inbox list shows rows like
    "Flipkart . com | 25/11/2026 10:37 PM | Flipkart Account - 226464 is your verification code for secure access"
and today's rows show only the time ("06:54 PM"). Only codes received AFTER the request are used.
"""

from __future__ import annotations

import logging
import re
import subprocess
import time
import urllib.request
import zlib
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional, Tuple

logger = logging.getLogger("otp-mailbox")
INBOX_URL = "https://mail.rediff.com/cgi-bin/login.cgi"
CODE_RE = {"flipkart": re.compile(r"(\d{6}) is your verification code", re.I)}
DATE_RE = re.compile(r"^(?:(\d{2})/(\d{2})/(\d{4})\s+)?(\d{1,2}):(\d{2})\s*([AP]M)$", re.I)


def profile_dir(mail_id: str) -> Path:
    return Path.home() / ".sale-fox" / "chrome-profiles" / "mailbox" / mail_id.strip().lower().replace("@", "_at_")


def port(mail_id: str) -> int:
    return 9700 + zlib.crc32(mail_id.strip().lower().encode()) % 90


def has_mailbox(mail_id: str) -> bool:
    """A mailbox profile exists (someone logged in once with tools/open_mailbox.py)."""
    return (profile_dir(mail_id) / "Default").exists()


def _alive(p: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{p}/json/version", timeout=1.5):
            return True
    except Exception:
        return False


def parse_inbox(text: str, store: str = "flipkart", now: Optional[datetime] = None) -> List[Tuple[datetime, str]]:
    """(received_at, code) for every OTP row in the inbox list text, newest first as listed."""
    now = now or datetime.now()
    lines = [line.strip() for line in (text or "").split("\n") if line.strip()]
    found = []
    for i, line in enumerate(lines):
        match = CODE_RE[store].search(line)
        if not match:
            continue
        for back in range(1, 4):  # the row's date/time sits just above the subject
            if i - back < 0:
                break
            d = DATE_RE.match(lines[i - back])
            if d:
                day, month, year, hour, minute, ampm = d.groups()
                hour = int(hour) % 12 + (12 if ampm.upper() == "PM" else 0)
                base = datetime(int(year), int(month), int(day)) if year else datetime(now.year, now.month, now.day)
                found.append((base.replace(hour=hour, minute=int(minute)), match.group(1)))
                break
    return found


def _driver(mail_id: str):
    from selenium import webdriver
    p = port(mail_id)
    if not _alive(p):  # start the mailbox profile in the background (session from the one-time login)
        subprocess.Popen(["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", f"--user-data-dir={profile_dir(mail_id)}",
                          f"--remote-debugging-port={p}", "--headless=new", "--window-size=1440,900",
                          "--no-first-run", "--no-default-browser-check", INBOX_URL],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        for _ in range(30):
            time.sleep(0.5)
            if _alive(p):
                break
    try:  # the mailbox window may have been closed (Chrome still running): open an inbox tab first
        import json as _json
        with urllib.request.urlopen(f"http://127.0.0.1:{p}/json/list", timeout=2) as response:
            pages = [t for t in _json.loads(response.read() or b"[]") if t.get("type") == "page"]
        if not pages:
            urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{p}/json/new?{INBOX_URL}", method="PUT"), timeout=5)
            time.sleep(2)
    except Exception:
        pass
    opts = webdriver.ChromeOptions()
    opts.debugger_address = f"127.0.0.1:{p}"
    driver = webdriver.Chrome(options=opts)
    if not driver.window_handles:
        driver.switch_to.new_window("window")
    driver.switch_to.window(driver.window_handles[-1])
    return driver


def logged_in_as(driver) -> Optional[str]:
    """Rediffmail's own login cookie (Rl = 'user%40rediffmail.com'), or None."""
    from urllib.parse import unquote
    for cookie in driver.get_cookies():
        if cookie.get("name") == "Rl" and cookie.get("value"):
            return unquote(cookie["value"]).strip().lower()
    return None


def check_identity(driver, mail_id: str) -> None:
    """Refuse an inbox that belongs to another ID (6 Dec 2026: three windows were logged into each other's IDs)."""
    actual = logged_in_as(driver)
    if actual and actual != mail_id.strip().lower():
        raise RuntimeError(f"The {mail_id} mailbox profile is logged in as {actual}; refusing to read its OTPs.")


def fetch_code(mail_id: str, since: datetime, store: str = "flipkart", timeout_s: int = 180) -> Optional[str]:
    """Wait for a NEW OTP email (received at/after `since`, minute precision) and return its code."""
    from selenium.webdriver.common.by import By
    driver = _driver(mail_id)
    floor = since.replace(second=0, microsecond=0) - timedelta(minutes=1)
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            driver.get(INBOX_URL)  # the kept-signed-in session lands on the inbox
            for _ in range(50):  # the list renders after placeholders: wait until rows (with dates) are there
                time.sleep(0.5)
                if any(DATE_RE.match(line.strip()) for line in driver.find_element(By.TAG_NAME, "body").text.split("\n")):
                    break
            if "login" in driver.current_url.lower() and "container" not in driver.current_url.lower():
                raise RuntimeError(f"The {mail_id} mailbox is not logged in any more; run tools/open_mailbox.py {mail_id}.")
            check_identity(driver, mail_id)
            rows = parse_inbox(driver.find_element(By.TAG_NAME, "body").text, store)
            fresh = [code for received, code in rows if received >= floor]
            if fresh:
                return fresh[0]
        except RuntimeError:
            raise
        except Exception as exc:  # noqa: BLE001 - page still loading; try again
            logger.info("Mailbox read retry: %s", exc)
        time.sleep(5)
    return None
