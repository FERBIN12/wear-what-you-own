import base64
import datetime as dt
import io
import json
import os
import re
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from PIL import Image

os.environ["CLOTHSY_MOCK"] = "1"

from app import garments  # noqa: E402
from app.clothsy import ClothsyError, MockClient, RealClient, TryonService, cache_key  # noqa: E402
from app.colors import describe, dominant_color, harmony, kmeans  # noqa: E402
from app.db import DB  # noqa: E402
from app.outfits import complete_the_look, score_outfit, suggest  # noqa: E402
from app.server import App, serve  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FAKE_KEY = "clothsy_live_TESTSECRET_123456"


def item(iid, cat, rgb, title=None, last_worn=None, tags=()):
    return {"id": iid, "title": title or f"{cat}{iid}", "category": cat, "color": describe(rgb),
            "last_worn": last_worn, "tags": list(tags)}


# ---------- colour extraction
def test_kmeans_separates_two_clusters():
    px = [(250, 0, 0)] * 70 + [(0, 0, 250)] * 30
    (c1, s1), (c2, s2) = kmeans(px, k=2)
    assert c1 == (250, 0, 0) and abs(s1 - 0.7) < 1e-9 and c2 == (0, 0, 250)


@pytest.mark.parametrize("cat,rgb,name", [("top", (28, 38, 84), "navy"), ("bottom", (190, 30, 40), "red"),
                                          ("shoes", (22, 22, 22), "black"), ("dress", (112, 26, 46), "burgundy")])
def test_dominant_color_ignores_white_backdrop(cat, rgb, name):
    c = dominant_color(garments.draw(cat, rgb))
    assert c["name"] == name


def test_harmony_rules():
    navy, red, green, mustard = (describe(x) for x in [(25, 35, 80), (190, 30, 40), (30, 130, 130), (200, 160, 40)])
    assert harmony(navy, red)[0] == 1.0  # neutral pairs with anything
    assert harmony(red, green)[0] >= 0.8  # complementary
    assert harmony(red, mustard)[0] < 0.5 or "compete" not in harmony(red, mustard)[1]


# ---------- outfit rules
CLOSET = [item(1, "top", (245, 245, 245)), item(2, "bottom", (60, 60, 64)), item(3, "shoes", (22, 22, 22)),
          item(4, "dress", (112, 26, 46)), item(5, "outer", (222, 206, 176)), item(6, "top", (190, 30, 40))]


def test_suggest_only_complete_outfits_on_top():
    looks = suggest(CLOSET)
    assert looks and all(o["complete"] for o in looks)
    assert all(3 in o["items"] for o in looks)  # shoes always included


def test_cold_weather_adds_outer_layer():
    assert all(5 in o["items"] for o in suggest(CLOSET, weather="cold"))
    assert all(5 not in o["items"] for o in suggest(CLOSET, weather="mild"))


def test_recently_worn_is_penalised():
    today = dt.date(2026, 12, 8)
    fresh = score_outfit([CLOSET[0], CLOSET[1], CLOSET[2]], today=today)
    worn = [dict(CLOSET[0], last_worn="2026-12-07"), CLOSET[1], CLOSET[2]]
    stale = score_outfit(worn, today=today)
    assert stale["score"] < fresh["score"] and any("worn 1 day" in w for w in stale["warnings"])


def test_clashing_colours_are_explained():
    o = score_outfit([item(1, "top", (190, 30, 40)), item(2, "bottom", (130, 50, 160)), item(3, "shoes", (22, 22, 22))])
    assert any("compete" in w for w in o["warnings"])


def test_occasion_tag_boosts():
    a = [item(1, "top", (245, 245, 245), tags=["work"]), item(2, "bottom", (60, 60, 64), tags=["work"]), item(3, "shoes", (22, 22, 22))]
    b = [dict(x, tags=[]) for x in a]
    assert score_outfit(a, occasion="work")["score"] > score_outfit(b, occasion="work")["score"]


def test_complete_the_look_counts_and_return_risk():
    cand = item(99, "top", (150, 190, 230), "Light blue shirt")
    r = complete_the_look(cand, CLOSET)
    assert r["outfits"] >= 1 and set(r["partner_ids"]) >= {2, 3} and "Return risk" not in (r["return_risk"] or "")
    lonely = complete_the_look(item(98, "top", (190, 30, 40)), [item(1, "top", (245, 245, 245))])
    assert lonely["outfits"] == 0 and "Return risk" in lonely["return_risk"]


# ---------- cache, mock client, consent, credit guard
def test_cache_key_is_order_and_content_sensitive():
    assert cache_key(b"a", b"b", "T") != cache_key(b"b", b"a", "T")
    assert cache_key(b"a", b"b", "Navy top") == cache_key(b"a", b"b", " navy TOP ")


def test_mock_client_labelled_and_cache_hits(tmp_path):
    mock = MockClient()
    svc = TryonService(mock, tmp_path)
    person, g = garments.mannequin(), garments.draw("top", (28, 38, 84))
    r1 = svc.run(person, g, "Navy top", consent=True)
    r2 = svc.run(person, g, "Navy top", consent=True)
    assert not r1["cached"] and r2["cached"] and mock.calls == 1 and r1["mock"]
    im = Image.open(tmp_path / f"{r1['key']}.png")
    assert im.size[1] == 512


@pytest.mark.parametrize("consent", [False, None, "true", 1])
def test_consent_gate(tmp_path, consent):
    mock = MockClient()
    with pytest.raises(ClothsyError) as e:
        TryonService(mock, tmp_path).run(b"p", b"g", "t", consent=consent)
    assert e.value.code == "consent_required" and mock.calls == 0


class CountingReal:
    mock = False

    def __init__(self):
        self.calls = 0

    def tryon(self, p, g, t):
        self.calls += 1
        return garments.mannequin()


def test_credit_guard_blocks_after_cap(tmp_path):
    db = DB(tmp_path / "x.db")
    c = CountingReal()
    svc = TryonService(c, tmp_path / "t", db, max_real=2)
    svc.run(b"p", b"g1", "a", True)
    svc.run(b"p", b"g2", "b", True)
    svc.run(b"p", b"g1", "a", True)  # cache hit is free even at the cap
    with pytest.raises(ClothsyError) as e:
        svc.run(b"p", b"g3", "c", True)
    assert e.value.code == "credit_guard" and c.calls == 2


def test_real_client_redacts_key_in_errors(monkeypatch):
    rc = RealClient(FAKE_KEY, base="http://127.0.0.1:9")  # closed port
    with pytest.raises(ClothsyError) as e:
        rc.account()
    assert FAKE_KEY not in str(e.value)
    assert FAKE_KEY not in repr(vars(rc).get("base"))


# ---------- HTTP API end to end (mock mode) and key-leak checks
@pytest.fixture()
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("CLOTHSY_API_KEY", FAKE_KEY)
    app = App(tmp_path, client=MockClient())
    app.seed_demo()
    srv = serve(app, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", app
    srv.shutdown()


def call(base, path, body=None, method=None):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None,
                                 method=method or ("POST" if body is not None else "GET"),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def data_url(png: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(png).decode()


def test_http_main_flow(server):
    base, app = server
    st, b = call(base, "/api/items")
    items = json.loads(b)["items"]
    assert st == 200 and len(items) == len(garments.DEMO_CLOSET)
    st, b = call(base, "/api/outfits?weather=cold&occasion=work")
    assert st == 200 and json.loads(b)["outfits"]
    st, b = call(base, f"/api/items/{items[0]['id']}/wear", {})
    assert json.loads(b)["item"]["wears"] == 1 and json.loads(b)["item"]["cost_per_wear"] == items[0]["price"]
    st, b = call(base, "/api/complete", {"title": "Olive long-sleeve top", "category": "top",
                                         "image": data_url(garments.draw("top", (110, 115, 50)))})
    r = json.loads(b)
    assert st == 200 and r["outfits"] > 0 and r["candidate"]["owned"] == 0
    # try-on is gated on consent and on a stored person photo
    st, b = call(base, "/api/tryon", {"item_id": r["candidate"]["id"], "consent": True})
    assert st == 400 and json.loads(b)["code"] == "no_person"
    st, b = call(base, "/api/person", {"image": data_url(garments.mannequin())})
    assert st == 400 and json.loads(b)["code"] == "consent_required"
    st, _ = call(base, "/api/person", {"image": data_url(garments.mannequin()), "consent": True})
    assert st == 200
    st, b = call(base, "/api/tryon", {"item_id": r["candidate"]["id"], "consent": False})
    assert st == 400
    st, b = call(base, "/api/tryon", {"item_id": r["candidate"]["id"], "consent": True})
    t = json.loads(b)
    assert st == 200 and t["mock"] and "MOCK" in t["label"]
    st, png = call(base, t["url"])
    assert st == 200 and png[:4] == b"\x89PNG"
    st, b = call(base, "/api/tryon", {"item_id": r["candidate"]["id"], "consent": True})
    assert json.loads(b)["cached"] is True


def test_bad_input_and_path_traversal(server):
    base, _ = server
    assert call(base, "/api/items", {"title": "x", "category": "hat", "image": data_url(garments.draw("top", (1, 2, 3)))})[0] == 400
    assert call(base, "/api/items", {"title": "x", "category": "top", "image": "data:text/html;base64,AAAA"})[0] == 400
    assert call(base, "/files/uploads/..%2F..%2F.env")[0] == 404


def test_served_pages_and_api_never_contain_key(server):
    base, app = server
    real_key = None
    env = ROOT / ".env"
    if env.exists():
        m = re.search(r"CLOTHSY_API_KEY=(\S+)", env.read_text())
        real_key = m.group(1).strip("'\"") if m else None
    blobs = [call(base, p)[1] for p in ["/", "/index.html", "/app.js", "/styles.css", "/api/status", "/api/items",
                                        "/api/outfits", "/.env", "/../.env"]]
    for blob in blobs:
        assert FAKE_KEY.encode() not in blob
        assert b"clothsy_live_" not in blob
        if real_key:
            assert real_key.encode() not in blob
    for f in (ROOT / "static").iterdir():
        text = f.read_text()
        assert "CLOTHSY_API_KEY" not in text and "api.clothsyai" not in text and "Bearer" not in text
