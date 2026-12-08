"""Record the Scalefox dashboard while driving it like a user (9 Dec 2026 showcase).

The dashboard runs in its own Chrome window on the LG monitor; a second, read-only session attached to the same
Chrome takes ~4 screenshots a second, and ffmpeg turns them into an MP4 in analysis/recordings/. No macOS screen
recording permission is needed (Chrome renders its own page). A small caption at the bottom names each step.

Safety: real orders are approved ONLY when the store's total at the approval pause matches the amount the owner
approved in chat (APPROVED_TOTALS, ±₹10); otherwise the run is stopped ("Stop, do not order") and reported.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "analysis" / "recordings"
BASE = "http://127.0.0.1:5077"
DEBUG_PORT = 9555
TOKEN = (Path.home() / ".sale-fox" / "api_token").read_text().strip()
STORE_KEYS = {"Amazon": "amazon", "Flipkart": "flipkart", "JioMart": "jiomart", "Croma": "croma", "Reliance Digital": "reliance"}


def api(path, method="GET", body=None):
    req = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"X-SaleFox-Token": TOKEN, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"{}")


def rupees(text) -> float | None:
    m = re.search(r"[\d,]+(?:\.\d+)?", str(text or ""))
    return float(m.group(0).replace(",", "")) if m else None


class Recorder:
    def __init__(self, name: str, fps: float = 4.0):
        self.name, self.fps = name, fps
        self.frames = OUT / f"_frames_{name}"
        self.stop_ev = threading.Event()
        self.stamps: list[float] = []

    def start(self):
        shutil.rmtree(self.frames, ignore_errors=True)
        self.frames.mkdir(parents=True)
        o = webdriver.ChromeOptions()
        o.debugger_address = f"127.0.0.1:{DEBUG_PORT}"
        self.cap = webdriver.Chrome(options=o)
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()
        return self

    def _loop(self):
        i = 0
        while not self.stop_ev.is_set():
            t0 = time.time()
            try:
                (self.frames / f"{i:06d}.png").write_bytes(self.cap.get_screenshot_as_png())
                self.stamps.append(t0)
                i += 1
            except Exception:
                pass
            self.stop_ev.wait(max(0.0, 1 / self.fps - (time.time() - t0)))

    def stop(self) -> Path:
        self.stop_ev.set()
        self.thread.join(10)
        try:
            self.cap.quit()  # ends only this attached session, not the Chrome window
        except Exception:
            pass
        lst = self.frames / "list.txt"
        with lst.open("w") as f:
            for k, t in enumerate(self.stamps):
                dur = (self.stamps[k + 1] - t) if k + 1 < len(self.stamps) else 1.0
                f.write(f"file '{k:06d}.png'\nduration {max(dur, 0.05):.3f}\n")
            if self.stamps:
                f.write(f"file '{len(self.stamps) - 1:06d}.png'\n")
        out = OUT / f"{self.name}.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
                        "-crf", "23", "-r", "25", str(out)], check=True)
        shutil.rmtree(self.frames, ignore_errors=True)
        return out


class UI:
    def __init__(self):
        o = webdriver.ChromeOptions()
        o.add_argument(f"--user-data-dir={OUT / '_dashboard_profile'}")
        o.add_argument(f"--remote-debugging-port={DEBUG_PORT}")
        o.add_argument("--window-position=-2540,-200")  # LG monitor
        o.add_argument("--window-size=1600,1000")
        o.add_argument("--no-first-run")
        o.add_argument("--no-default-browser-check")
        self.d = webdriver.Chrome(options=o)
        self.d.set_page_load_timeout(60)

    # ------------------------------------------------------------------ basics
    def js(self, script, *args):
        return self.d.execute_script(script, *args)

    def wait(self, cond: str, timeout: float = 30, *args) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            try:
                if self.js(cond, *args):
                    return True
            except Exception:
                pass
            time.sleep(0.4)
        raise TimeoutError(f"timed out ({timeout}s) waiting for: {cond[:100]}")

    def caption(self, text: str):
        self.js("""let c = document.getElementById('__rec_caption');
          if (!c) { c = document.createElement('div'); c.id = '__rec_caption'; document.body.appendChild(c);
            c.style.cssText = 'position:fixed;left:16px;bottom:16px;z-index:2147483647;background:rgba(15,23,42,.92);color:#fff;'
              + 'font:600 15px -apple-system,Segoe UI,sans-serif;padding:9px 14px;border-radius:9px;border:1px solid #38bdf8;'
              + 'box-shadow:0 4px 18px rgba(0,0,0,.35);max-width:70%;pointer-events:none'; }
          c.textContent = arguments[0];""", text)

    def pause(self, s: float):
        time.sleep(s)

    def click_text(self, text: str, selector: str = "button, a", exact: bool = True, timeout: float = 20):
        cond = ("return [...document.querySelectorAll(arguments[1])].find(e => e.offsetParent && "
                + ("(e.innerText||'').trim() === arguments[0]" if exact else "(e.innerText||'').includes(arguments[0])") + ") || null")
        end = time.time() + timeout
        while time.time() < end:
            el = self.js(cond, text, selector)
            if el is not None:
                self.js("arguments[0].scrollIntoView({block:'center'})", el)
                time.sleep(0.5)
                el.click()
                return el
            time.sleep(0.4)
        raise TimeoutError(f"no visible '{text}' ({selector})")

    def scroll(self, el_or_selector, block="center"):
        self.js("const e = typeof arguments[0] === 'string' ? document.querySelector(arguments[0]) : arguments[0];"
                "e && e.scrollIntoView({behavior:'smooth', block: arguments[1]})", el_or_selector, block)

    # ------------------------------------------------------------------ dashboard
    def home(self):
        self.d.get(BASE)
        self.wait("return document.querySelectorAll('input').length > 0", 40)

    def search(self, q: str):
        for attempt in range(3):  # the search box can re-render while typing (stale element): find it again
            try:
                box = [e for e in self.d.find_elements(By.CSS_SELECTOR, "input") if e.is_displayed()][0]
                box.click()
                box.clear()
                for ch in q:
                    box.send_keys(ch)
                    time.sleep(0.05)
                box.send_keys(Keys.ENTER)
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(1)
        self.wait("return [...document.querySelectorAll('.scraper-chip')].filter(c => /\\(/.test(c.innerText)).length >= 10", 120)

    def all_listings(self):
        self.wait("return !!document.querySelector('.mg-toggle')")
        self.js("[...document.querySelectorAll('.mg-toggle button')].find(b => b.innerText.startsWith('All store listings')).click()")
        self.wait("return document.querySelectorAll('.product-card').length > 0")

    def one_card_per_product(self):
        self.js("[...document.querySelectorAll('.mg-toggle button')].find(b => b.innerText.startsWith('One card')).click()")

    def compare_card(self, name_re: str):
        card = self.js("""const rx = new RegExp(arguments[0], 'i');
          return [...document.querySelectorAll('.mg-card')].find(c => rx.test(c.querySelector('.mg-name')?.innerText || '')) || null""", name_re)
        if card is None:
            raise RuntimeError(f"no product card matching /{name_re}/")
        self.scroll(card)
        time.sleep(1)
        card.find_element(By.CSS_SELECTOR, ".mg-compare").click()
        self.wait("return !!document.querySelector('.ce-table') && !document.querySelector('.ce-loading')", 120)

    def order_listing(self, store: str, title_re: str):
        """'Order with bot' on the listing card of `store` whose title matches `title_re`."""
        btn = self.js("""const rx = new RegExp(arguments[1], 'i');
          for (const b of document.querySelectorAll('button')) {
            if ((b.innerText||'').trim() !== 'Order with bot') continue;
            let c = b; while (c && !(c.classList && c.classList.contains('product-card'))) c = c.parentElement;
            if (c && new RegExp(arguments[0], 'i').test(c.innerText) && rx.test(c.innerText)) return b; }
          return null;""", store, title_re)
        if btn is None:
            raise RuntimeError(f"no {store} listing matching /{title_re}/")
        self.scroll(btn)
        time.sleep(1.2)
        btn.click()
        self.wait("return document.body.innerText.includes('Start Checkout Flow')", 30)

    # ------------------------------------------------------------------ order window
    def choose_profile(self, n: int):
        cards = self.d.find_elements(By.CSS_SELECTOR, ".account-card")
        self.scroll(cards[n - 1])
        time.sleep(0.6)
        cards[n - 1].click()
        time.sleep(0.8)

    def choose_payment(self, label: str):
        self.click_text(label, "button strong", timeout=10)
        time.sleep(0.8)

    def choose_bank(self, bank: str):
        sel = self.js("return [...document.querySelectorAll('select')].find(s => [...s.options].some(o => /HDFC/.test(o.text))) || null")
        self.js("""const s = arguments[0]; const o = [...s.options].find(o => o.text.includes(arguments[1]));
          const set = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set; set.call(s, o.value);
          s.dispatchEvent(new Event('change', {bubbles: true}));""", sel, bank)
        time.sleep(0.8)

    def start_checkout(self, store_key: str = ""):
        before = self.store_status(store_key).get("logs", [""])[-1:] if store_key else None
        self.click_text("Start Checkout Flow", "button", exact=False)
        if store_key:  # wait until the NEW run is under way (the old run's 'cancelled' would end a wait at once)
            end = time.time() + 30
            while time.time() < end:
                st = self.store_status(store_key)
                if st.get("status") in ("starting", "running") or st.get("logs", [""])[-1:] != before:
                    break
                time.sleep(0.5)

    def store_status(self, store_key: str) -> dict:
        return api(f"/api/automation/{store_key}/status")

    def wait_final(self, store_key: str, timeout: float = 420) -> dict:
        end = time.time() + timeout
        while time.time() < end:
            st = self.store_status(store_key)
            if st.get("final_pending"):
                return st["final_pending"]
            if st.get("status") in ("error", "cancelled", "completed") and time.time() > end - timeout + 15:
                raise RuntimeError(f"{store_key} ended before the final step: {st.get('error') or (st.get('notification') or {}).get('reason')}")
            time.sleep(1.5)
        raise TimeoutError(f"{store_key}: no final step within {timeout}s")

    def approve_if_total(self, store_key: str, expected: float, tol: float = 10.0) -> bool:
        """Approve in the UI only when the store's own total matches what the owner approved; otherwise Stop."""
        pending = self.wait_final(store_key)
        total = rupees(pending.get("total"))
        self.wait("return document.body.innerText.includes('Final step reached')", 20)
        self.scroll(".final-approval-panel")
        time.sleep(2.5)
        if total is None or total > expected + tol or total < expected * 0.85:  # never more than approved
            self.caption(f"Total {pending.get('total')} is not within the approved ₹{expected:,.0f}: stopping, nothing ordered")
            time.sleep(2)
            self.click_text("Stop, do not order", "button")
            print(f"STOPPED {store_key}: page total {pending.get('total')} vs approved {expected}")
            return False
        self.click_text("Approve and place order", "button", exact=False)
        print(f"APPROVED {store_key}: '{pending.get('label')}' {pending.get('total')}")
        return True

    def approve_step(self, store_key: str, button_text: str):
        """Approve a non-order step the owner asked to show (UPI QR / bank page); no total check needed (nothing is paid)."""
        pending = self.wait_final(store_key)
        self.wait("return document.body.innerText.includes('Final step reached')", 20)
        self.scroll(".final-approval-panel")
        time.sleep(2.5)
        self.click_text(button_text, "button", exact=False)
        print(f"APPROVED STEP {store_key}: '{pending.get('label')}' {pending.get('total')}")

    def wait_run_end(self, store_key: str, timeout: float = 240, accept=("completed", "awaiting_upi_qr", "awaiting_bank",
                                                                           "error", "cancelled", "awaiting_confirmation")) -> dict:
        end = time.time() + timeout
        st = {}
        while time.time() < end:
            st = self.store_status(store_key)
            if st.get("status") in accept and not st.get("final_pending"):
                return st
            time.sleep(1.5)
        return st

    def stop_run(self, store_key: str):
        try:
            api(f"/api/automation/{store_key}/stop", "POST", {})
        except Exception:
            pass

    def close_modal(self):
        self.js("const b = document.querySelector('.bulk-modal-close-btn'); b && b.click()")
        time.sleep(1)

    def quit(self):
        self.d.quit()
