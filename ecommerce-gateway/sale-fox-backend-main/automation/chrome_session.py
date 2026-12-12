"""Keep checkout Chrome windows usable across server restarts.

Checkout windows are started detached (they stay open when the server stops). Before this module,
a restart lost the handle to such a window and its profile stayed locked ("already open outside the
current session") until someone closed it by hand.

- Every profile gets a fixed DevTools port, so after a restart the server re-attaches to the window
  that is already open (session, cart and login kept).
- An older window without that port (opened by a previous version) is closed gracefully (SIGTERM,
  Chrome saves its cookies) and the profile is relaunched.
"""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import time
import urllib.request
import zlib
from pathlib import Path
from typing import Optional

BASE_PORT = int(os.environ.get("AUTOMATION_DEVTOOLS_BASE_PORT", "9400"))


def debug_port(brand_directory: str, account: int) -> int:
    """Stable per store × profile: 9400 + (store slot × 10) + account (1–10; each store has a block of 10 ports)."""
    slot = zlib.crc32(brand_directory.encode()) % 50
    return BASE_PORT + slot * 10 + int(account)


def devtools_alive(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1.5) as response:
            return response.status == 200
    except Exception:
        return False


def has_pages(port: int) -> bool:
    """True if that Chrome still has at least one open tab (re-attaching to a window-less Chrome hangs ~60 s)."""
    import json
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=1.5) as response:
            return any(t.get("type") == "page" for t in json.loads(response.read() or b"[]"))
    except Exception:
        return False


def profile_owner_pid(profile_dir: Path) -> Optional[int]:
    """PID of the Chrome that holds this profile's lock, if it is running on this machine."""
    lock = Path(profile_dir) / "SingletonLock"
    try:
        target = os.readlink(lock)  # "<hostname>-<pid>"
    except OSError:
        return None
    host, _, pid_text = target.rpartition("-")
    if not pid_text.isdigit():
        return None
    pid = int(pid_text)
    if host and host.split(".")[0] != socket.gethostname().split(".")[0]:
        return None
    command = _ps(pid, "command")
    if not command:
        return None
    if "Z" in _ps(pid, "stat"):
        # Chrome already exited but its leftover chromedriver has not collected it: still "holds" the lock.
        parent = _ps(pid, "ppid")
        return pid if parent.isdigit() and "chromedriver" in _ps(int(parent), "command") else None
    # Only ever touch a Chrome process started for THIS automation profile.
    if "chrome" not in command.lower() or str(Path(profile_dir).resolve()) not in command:
        return None
    return pid


def _ps(pid: int, field: str) -> str:
    try:
        return subprocess.run(["ps", "-p", str(pid), "-o", f"{field}="], capture_output=True, text=True,
                              timeout=5).stdout.strip()
    except Exception:
        return ""


def _running(pid: int) -> bool:
    """Alive and not a zombie (an exited Chrome whose parent chromedriver has not collected it)."""
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return "Z" not in _ps(pid, "stat")


def close_profile_window(pid: int, timeout_s: float = 15.0) -> bool:
    """Ask that Chrome to quit (SIGTERM = normal shutdown, cookies saved). True once it has exited.
    Its leftover chromedriver (from the earlier server run) is stopped too, so the profile is unlocked."""
    parent = _ps(pid, "ppid")
    driver_pid = int(parent) if parent.isdigit() and "chromedriver" in _ps(int(parent), "command") else None
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        pass
    deadline = time.time() + timeout_s
    while time.time() < deadline and _running(pid):
        time.sleep(0.3)
    if _running(pid):
        return False
    if driver_pid:
        try:
            os.kill(driver_pid, signal.SIGTERM)
        except OSError:
            pass
        end = time.time() + 5
        while time.time() < end and _running(driver_pid):
            time.sleep(0.2)
    return True
