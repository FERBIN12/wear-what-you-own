"""Headless UI walk-through: closet, outfits, complete-the-look + mock try-on. Saves PNGs to shots/.

Usage: python scripts/screenshot.py http://127.0.0.1:8765 /path/to/candidate.png
Needs Playwright (not a project dependency). Assumes the mannequin person is set (mock mode).
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

base, cand = sys.argv[1], sys.argv[2]
out = Path(__file__).resolve().parent.parent / "shots"
out.mkdir(exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch(headless=True, args=["--mute-audio"])
    pg = b.new_page(viewport={"width": 1360, "height": 900})
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(base)
    pg.wait_for_selector(".item")
    pg.screenshot(path=str(out / "1_closet.png"), full_page=True)
    pg.click("#t-outfits")
    pg.wait_for_selector(".look")
    pg.screenshot(path=str(out / "2_outfits.png"), full_page=True)
    pg.keyboard.press("ArrowRight")  # keyboard tab navigation -> Complete the look
    pg.set_input_files("#cand-form input[type=file]", cand)
    pg.fill("#cand-form input[name=title]", "Teal long-sleeve top")
    pg.click("#cand-form button")
    pg.wait_for_selector("#go-tryon")
    pg.click("#go-tryon")  # without consent: must be refused
    assert pg.locator("#pair figure").count() == 0, "try-on ran without consent"
    pg.check("#tryon-consent")
    pg.click("#go-tryon")
    pg.wait_for_selector("#s2 .ailabel", timeout=20000)
    pg.wait_for_function("!document.querySelector('#toast').classList.contains('show')", timeout=8000)
    pg.wait_for_timeout(800)  # let the toast fade-out transition finish
    pg.screenshot(path=str(out / "3_complete_the_look.png"), full_page=True)
    print("labels:", pg.locator(".ailabel").all_inner_texts(), "js errors:", errors)
    b.close()
