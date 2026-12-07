"""Open the local app in headless Chromium, run a few steps, save screenshots. Usage: look.py <step-file.py>"""
import json, sys, os
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "screenshots"
URL = "http://127.0.0.1:5077/"

def main(step_file):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        console = []
        page.on("console", lambda m: console.append(f"{m.type}: {m.text}") if m.type in ("error", "warning") else None)
        page.on("pageerror", lambda e: console.append(f"PAGEERROR: {e}"))
        page.on("dialog", lambda d: (console.append(f"DIALOG: {d.message}"), d.dismiss()))
        page.goto(URL, wait_until="networkidle")
        shot = lambda name, **kw: page.screenshot(path=str(SHOTS / f"{name}.png"), **kw)
        exec(Path(step_file).read_text(), {"page": page, "shot": shot, "json": json})
        print("\n--- console errors/warnings ---")
        print("\n".join(console[-30:]) or "(none)")
        browser.close()

if __name__ == "__main__":
    main(sys.argv[1])
