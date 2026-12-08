"""Build the static GitHub Pages demo into web/ (no Python server, no Clothsy key, no network calls).

    .venv/bin/python scripts/build_pages.py [--out web] [--real-cache data/tryons]

What it writes:
  web/index.html, app.js, styles.css      the normal SPA (from static/), plus a banner and the demo scripts
  web/demo_rules.js, demo_api.js          in-browser port of the rules and a shim for the SPA's api/* calls
  web/demo/seed.json, demo/seed/*.png     the drawn demo closet (app/garments.py), colours from app/colors.py
  web/demo/samples/*.png                  drawn "thinking of buying" products for the Complete-the-look tab
  web/demo/tryons/manifest.json + *.png   pre-computed try-ons, one per (person, garment, title)

Try-ons: by default every entry is the MOCK placeholder that the server's mock mode draws (MockClient), so it
stays watermarked MOCK. To publish real cached Clothsy results later, pass --real-cache with the server's
data/tryons folder: for any demo pair whose real cache file ({cache_key}.png, no "-mock" suffix) exists, the
real image is used and labelled as an AI-generated try-on. The demo person is the drawn mannequin only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import garments  # noqa: E402
from app.clothsy import MockClient, cache_key  # noqa: E402
from app.colors import dominant_color  # noqa: E402

# Drawn products for the Complete-the-look tab: (file stem, title, category, rgb, price)
SAMPLES = [
    ("olive-top", "Olive long-sleeve top", "top", (110, 115, 50), 29),
    ("purple-top", "Purple long-sleeve top", "top", (130, 50, 160), 32),
    ("teal-trousers", "Teal straight trousers", "bottom", (30, 130, 130), 45),
    ("camel-coat", "Camel wool coat", "outer", (200, 165, 120), 140),
]

BANNER = ('<div class="demo-banner" role="note"><span><strong>Static demo:</strong> runs in your browser. '
          'Try-ons shown here are pre-computed; live Clothsy try-ons run in the server version '
          '(<a href="https://github.com/FERBIN12/wear-what-you-own#quick-start">see README</a>).</span> '
          '<button type="button" class="ghost" id="demo-reset">Reset demo</button></div>')


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def patch_index(html: str) -> str:
    def sub(old, new):
        nonlocal html
        assert old in html, f"index.html changed, cannot find: {old[:60]}"
        html = html.replace(old, new, 1)

    sub("<body>\n", "<body>\n" + BANNER + "\n")
    sub("</title>\n", "</title>\n<link rel=\"icon\" href=\"data:,\">\n")
    sub('<script src="app.js"></script>',
        '<script src="demo_rules.js"></script>\n<script src="demo_api.js"></script>\n<script src="app.js"></script>')
    sub("Your photo stays on this server and is sent only to the Clothsy try-on API.",
        "Static demo: your photo never leaves this browser and is not stored; only its SHA-256 fingerprint is kept "
        "to look up pre-computed try-ons. Uploaded photos have none, so use the drawn mannequin here.")
    links = ", ".join(f'<a href="demo/samples/{stem}.png" download>{title}</a> ({cat})'
                      for stem, title, cat, _rgb, _p in SAMPLES)
    sub('<button class="primary">Check it against my closet</button>',
        '<button class="primary">Check it against my closet</button>\n'
        f'      <p class="hint">Demo sample products (download one, then use the same title and category): {links}.</p>')
    return html


def secret_value() -> str | None:
    val = os.environ.get("CLOTHSY_API_KEY")
    env = ROOT / ".env"
    if not val and env.exists():
        for line in env.read_text().splitlines():
            if line.strip().startswith("CLOTHSY_API_KEY="):
                val = line.split("=", 1)[1].strip().strip('"').strip("'")
    return val or None


def build(out: Path, real_cache: Path | None = None) -> dict:
    if out.exists():
        shutil.rmtree(out)
    (out / "demo" / "seed").mkdir(parents=True)
    (out / "demo" / "samples").mkdir()
    (out / "demo" / "tryons").mkdir()
    static = ROOT / "static"
    for name in ("app.js", "styles.css", "demo_rules.js", "demo_api.js"):
        shutil.copy2(static / name, out / name)
    (out / "index.html").write_text(patch_index((static / "index.html").read_text()))
    (out / ".nojekyll").write_text("")

    person = garments.mannequin()
    (out / "demo" / "mannequin.png").write_bytes(person)
    seed_items, pairs = [], []
    for iid, (title, cat, rgb, tags, price) in enumerate(garments.DEMO_CLOSET, start=1):
        png = garments.draw(cat, rgb)
        name = f"item-{iid}.png"
        (out / "demo" / "seed" / name).write_bytes(png)
        seed_items.append({"id": iid, "title": title, "category": cat, "color": dominant_color(png), "tags": tags,
                           "price": price, "image": name, "image_url": f"demo/seed/{name}", "garment_sha256": sha(png)})
        pairs.append((png, title))
    for stem, title, cat, rgb, _price in SAMPLES:
        png = garments.draw(cat, rgb)
        (out / "demo" / "samples" / f"{stem}.png").write_bytes(png)
        pairs.append((png, title))
    (out / "demo" / "seed.json").write_text(json.dumps(
        {"items": seed_items, "mannequin": {"sha256": sha(person), "image_url": "demo/mannequin.png"}}, indent=1))

    mock, entries = MockClient(), []
    for garment, title in pairs:
        base = {"person_sha256": sha(person), "garment_sha256": sha(garment), "title": title}
        key = cache_key(person, garment, title)
        if real_cache and (real_cache / f"{key}.png").is_file():  # real cached Clothsy result, listed first
            shutil.copy2(real_cache / f"{key}.png", out / "demo" / "tryons" / f"{key}.png")
            entries.append({"key": key, "file": f"{key}.png", "mock": False, "source": "cached Clothsy result", **base})
        mkey = key + "-mock"
        (out / "demo" / "tryons" / f"{mkey}.png").write_bytes(mock.tryon(person, garment, title))
        entries.append({"key": mkey, "file": f"{mkey}.png", "mock": True,
                        "source": "MOCK placeholder from app/clothsy.py MockClient", **base})
    (out / "demo" / "tryons" / "manifest.json").write_text(json.dumps({
        "about": "Pre-computed try-ons for the static demo, looked up by person + garment SHA-256 (then title). "
                 "mock=true entries are placeholders; mock=false entries are cached Clothsy results.",
        "entries": entries}, indent=1))

    secret = secret_value()
    if secret:
        for p in out.rglob("*"):
            if p.is_file() and secret.encode() in p.read_bytes():
                raise SystemExit(f"refusing to publish: API key value found in {p.relative_to(out)}")
    for p in out.rglob("*"):
        if p.is_file() and p.suffix in (".html", ".js", ".json", ".css"):
            assert not re.search(rb"/home/[a-z]", p.read_bytes()), f"local path leaked into {p}"
    return {"items": len(seed_items), "tryons": len(entries), "real": sum(not e["mock"] for e in entries)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(ROOT / "web"))
    ap.add_argument("--real-cache", default=None, help="server data/tryons folder with real cached Clothsy results")
    a = ap.parse_args()
    r = build(Path(a.out), Path(a.real_cache) if a.real_cache else None)
    print(f"built {a.out}: {r['items']} seed items, {r['tryons']} pre-computed try-ons ({r['real']} real)")


if __name__ == "__main__":
    main()
