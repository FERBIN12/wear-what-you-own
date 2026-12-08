"""Headless check of the static GitHub Pages demo (live URL or a local copy). Saves PNGs to shots/.

Usage: python scripts/pages_walkthrough.py https://ferbin12.github.io/wear-what-you-own/
Needs Playwright (not a project dependency). Exits non-zero on any failed check or JS console error.
"""
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import garments  # noqa: E402

url = sys.argv[1]
out = ROOT / "shots"
out.mkdir(exist_ok=True)
cand = Path(tempfile.mkdtemp()) / "olive-top.png"
cand.write_bytes(garments.draw("top", (110, 115, 50)))  # same bytes as demo/samples/olive-top.png
checks = []


def check(name, ok):
    checks.append((name, bool(ok)))
    print(("PASS " if ok else "FAIL ") + name)


with sync_playwright() as p:
    b = p.chromium.launch(headless=True, args=["--mute-audio"])
    pg = b.new_page(viewport={"width": 1360, "height": 900})
    errors = []
    pg.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    pg.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
    pg.goto(url)
    pg.evaluate("localStorage.clear()")
    pg.reload()
    pg.wait_for_selector(".item")
    banner = pg.inner_text(".demo-banner")
    check("banner shown", "Static demo:" in banner and "pre-computed" in banner)
    check("closet has 9 seed items", pg.locator("#closet .item").count() == 9)
    check("mode pill says mock", "Mock mode" in pg.inner_text("#mode"))
    pg.click("[data-wear='1']")
    pg.wait_for_function("document.querySelector('#closet').innerText.includes('Worn 1x')")
    check("wear log + cost per wear", "$18.0 per wear" in pg.inner_text("#closet .item >> nth=0")
          or "$18 per wear" in pg.inner_text("#closet .item >> nth=0"))
    pg.screenshot(path=str(out / "pages_1_closet.png"), full_page=True)

    pg.click("#t-outfits")
    pg.wait_for_selector(".look")
    looks = pg.locator(".look").count()
    check(f"outfits tab shows suggestions ({looks})", looks > 0)
    check("outfit reasons shown", "colours work" in pg.inner_text("#outfits"))
    first = pg.inner_text(".look >> nth=0")
    check("worn piece rests (not in the top outfit, or flagged)", "White long-sleeve tee" not in first or "worn 0 day(s) ago" in first)
    pg.select_option("#outfit-form select[name=weather]", "cold")
    pg.click("#outfit-form button")
    pg.wait_for_function("document.querySelector('#outfits').innerText.includes('Beige wool coat')")
    pg.screenshot(path=str(out / "pages_2_outfits.png"), full_page=True)

    pg.click("#t-me")
    r = pg.evaluate("""fetch('api/person', {method:'POST', body: JSON.stringify({image:'data:image/png;base64,AAAA'})})
                       .then(async r => [r.status, (await r.json()).code])""")
    check(f"photo refused without consent {r}", r == [400, "consent_required"])
    pg.click("#mannequin")
    pg.wait_for_function("document.querySelector('#me-status').innerText.includes('Photo saved')")

    pg.click("#t-complete")
    pg.set_input_files("#cand-form input[type=file]", str(cand))
    pg.fill("#cand-form input[name=title]", "Olive long-sleeve top")
    pg.select_option("#cand-form select[name=category]", "top")
    pg.fill("#cand-form input[name=price]", "29")
    pg.click("#cand-form button")
    pg.wait_for_selector("#go-tryon")
    head = pg.inner_text("#verdict .big")
    check(f"complete-the-look headline: {head}", head.startswith("Goes with"))
    r = pg.evaluate("""fetch('api/tryon', {method:'POST', body: JSON.stringify({item_id: 1, consent: false})})
                       .then(async r => [r.status, (await r.json()).code])""")
    check(f"try-on refused without consent (api) {r}", r == [400, "consent_required"])
    pg.click("#go-tryon")
    pg.wait_for_function("document.querySelector('#toast').innerText.includes('consent')")
    check("try-on refused without consent (ui)", pg.locator("#pair img").count() == 0)
    pg.check("#tryon-consent")
    pg.click("#go-tryon")
    pg.wait_for_selector("#s2 img")
    pg.wait_for_function("[...document.querySelectorAll('#pair img')].every(i => i.complete && i.naturalWidth > 0)")
    labels = pg.inner_text("#pair")
    check("two try-ons shown with MOCK labels", pg.locator("#pair img").count() == 2 and labels.count("MOCK preview") == 2)
    pg.wait_for_timeout(3800)  # let the toast clear
    pg.screenshot(path=str(out / "pages_3_complete_tryon.png"), full_page=True)

    check(f"0 JS console errors {errors}", not errors)
    b.close()

failed = [n for n, ok in checks if not ok]
print(f"{len(checks) - len(failed)}/{len(checks)} checks passed")
sys.exit(1 if failed else 0)
