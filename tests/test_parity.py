"""Parity: the in-browser port (static/demo_rules.js, used by the GitHub Pages demo) must give the same
outfit suggestions, reasons, warnings, scores and counts as app/outfits.py and app/colors.py."""
import datetime as dt
import itertools
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image
import io

from app import garments
from app.colors import NAMED, describe, dominant_color, harmony, _is_background
from app.outfits import complete_the_look, suggest

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node not installed")
TODAY = dt.date(2026, 12, 8)


def ago(n):
    return (TODAY - dt.timedelta(days=n)).isoformat()


def closet_demo():
    worn = {2: ago(0), 4: ago(1), 8: ago(2), 9: ago(3), 6: ago(10)}
    return [{"id": i, "title": t, "category": c, "rgb": list(rgb), "tags": tags, "price": p, "last_worn": worn.get(i)}
            for i, (t, c, rgb, tags, p) in enumerate(garments.DEMO_CLOSET, start=1)]


def closet_colourful():  # no neutral shoes, so clashes and return risk show up
    rows = [("Red top", "top", (190, 30, 40)), ("Mustard top", "top", (200, 160, 40)),
            ("Green trousers", "bottom", (50, 140, 70)), ("Purple skirt", "bottom", (110, 60, 150)),
            ("Orange shoes", "shoes", (230, 120, 40)), ("Teal dress", "dress", (30, 130, 130)),
            ("Pink coat", "outer", (230, 150, 170))]
    return [{"id": i, "title": t, "category": c, "rgb": list(rgb), "tags": ["casual"] if i % 2 else ["work"],
             "price": None, "last_worn": ago(1) if i == 3 else None} for i, (t, c, rgb) in enumerate(rows, start=1)]


CLOSETS = {"demo": closet_demo(), "colourful": closet_colourful(), "tiny": closet_demo()[:2]}
CANDIDATES = [
    {"id": 101, "title": "Olive long-sleeve top", "category": "top", "rgb": [110, 115, 50]},
    {"id": 102, "title": "Purple long-sleeve top", "category": "top", "rgb": [130, 50, 160]},
    {"id": 103, "title": "Teal straight trousers", "category": "bottom", "rgb": [30, 130, 130]},
    {"id": 104, "title": "Camel wool coat", "category": "outer", "rgb": [200, 165, 120]},
    {"id": 105, "title": "Red sneakers", "category": "shoes", "rgb": [190, 30, 40]},
    {"id": 106, "title": "Yellow dress", "category": "dress", "rgb": [235, 200, 50]},
]


def with_colour(items):
    return [dict(i, color=describe(tuple(i["rgb"]))) for i in items]


def pixels(png):
    im = Image.open(io.BytesIO(png)).convert("RGB")
    im.thumbnail((64, 64))
    return [list(p) for p in (im.get_flattened_data() if hasattr(im, "get_flattened_data") else im.getdata())]


@pytest.fixture(scope="module")
def results():
    # complete_the_look() scores against the real date (dt.date.today()), so the JS side gets that date for it.
    fx = {"today": TODAY.isoformat(), "today_real": dt.date.today().isoformat(), "closets": CLOSETS, "suggest": [], "complete": [],
          "harmony": [list(p) for p in itertools.combinations(NAMED.values(), 2)] + [[[255, 0, 0], [255, 0, 1]], [[0, 0, 255], [255, 0, 0]]],
          "describe": [[0, 0, 0], [255, 255, 255], [128, 129, 127], [200, 165, 121], [12, 200, 90]],
          "round": [[0.0625, 3], [0.1875, 3], [2.675, 2], [1.005, 2], [0.8125, 3], [0.73, 3], [17.5, 0], [18.5, 0], [0.5, 0], [2.5, 0]],
          "cpw": [[70, 3], [55, 0], [None, 2], [0, 4], [10, 3], [120, 7]],
          "pixels": [pixels(garments.draw(c, rgb)) for _t, c, rgb, _tg, _p in garments.DEMO_CLOSET]}
    py = {"suggest": [], "complete": []}
    for name in CLOSETS:
        for weather in ("mild", "cold", "hot"):
            for occ in (None, "work", "casual", "church"):
                for limit in (6, 1000):
                    fx["suggest"].append({"closet": name, "weather": weather, "occasion": occ, "limit": limit})
                    py["suggest"].append(suggest(with_colour(CLOSETS[name]), weather, occ, limit, TODAY))
        for cand in CANDIDATES:
            for weather in ("mild", "cold"):
                fx["complete"].append({"closet": name, "candidate": cand, "weather": weather})
                py["complete"].append(complete_the_look(with_colour([cand])[0], with_colour(CLOSETS[name]), weather))
    py["harmony"] = [list(harmony(describe(tuple(a)), describe(tuple(b)))) for a, b in fx["harmony"]]
    py["describe"] = [describe(tuple(x)) for x in fx["describe"]]
    py["round"] = [round(x, nd) for x, nd in fx["round"]]
    py["cpw"] = [round(p / w, 2) if p and w else p for p, w in fx["cpw"]]
    py["dominant"] = [dominant_color(garments.draw(c, rgb)) for _t, c, rgb, _tg, _p in garments.DEMO_CLOSET]
    out = subprocess.run([NODE, str(ROOT / "tests" / "parity_runner.js")], input=json.dumps(fx), capture_output=True,
                         text=True, timeout=60, check=True)
    return fx, json.loads(json.dumps(py)), json.loads(out.stdout)


def test_suggestions_identical(results):
    fx, py, js = results
    assert len(js["suggest"]) == len(py["suggest"]) == 3 * 3 * 4 * 2
    for case, a, b in zip(fx["suggest"], py["suggest"], js["suggest"]):
        assert a == b, case
    assert any(o["warnings"] for r in py["suggest"] for o in r)  # rest, clash and cold rules were exercised
    assert any(any("worn" in w for w in o["warnings"]) for r in py["suggest"] for o in r)
    assert any(any("compete" in w for w in o["warnings"]) for r in py["suggest"] for o in r)
    assert any(any("tagged" in x for x in o["reasons"]) for r in py["suggest"] for o in r)


def test_complete_the_look_identical(results):
    fx, py, js = results
    assert len(js["complete"]) == len(py["complete"]) == 3 * 6 * 2
    for case, a, b in zip(fx["complete"], py["complete"], js["complete"]):
        assert a == b, (case["closet"], case["candidate"]["title"], case["weather"])
    notes = [r["return_risk"] or "" for r in py["complete"]]
    for prefix in ("Return risk:", "Low versatility:"):  # all three verdicts were exercised
        assert any(n.startswith(prefix) for n in notes), prefix
    assert "" in notes


def test_colour_helpers_identical(results):
    _fx, py, js = results
    assert js["harmony"] == py["harmony"] and js["describe"] == py["describe"]
    assert js["round"] == py["round"] and js["cpw"] == py["cpw"]


def test_colour_extraction_same_name_on_demo_garments(results):
    """Same pixels in: the JS k-means names the same garment colour (its seeding differs, so rgb may differ slightly)."""
    _fx, py, js = results
    assert [c["name"] for c in js["dominant"]] == [c["name"] for c in py["dominant"]]
