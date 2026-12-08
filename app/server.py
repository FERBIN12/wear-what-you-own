"""Wear What You Own: stdlib HTTP server (JSON API + static single-page app).

Run:  .venv/bin/python -m app.server [--port 8000] [--seed-demo]
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import time
import traceback
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import garments
from .clothsy import ClothsyError, TryonService, make_client
from .colors import dominant_color
from .db import DB
from .outfits import CATEGORIES, complete_the_look, suggest

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
MAX_BODY = 6 * 1024 * 1024
AI_LABEL = "AI-generated try-on (Clothsy AI). Not a photograph."


class App:
    def __init__(self, data_dir: Path, client=None, max_real: int | None = None):
        self.data = Path(data_dir)
        self.uploads = self.data / "uploads"
        self.uploads.mkdir(parents=True, exist_ok=True)
        self.db = DB(self.data / "closet.sqlite3")
        self.client = client or make_client()
        if max_real is None:
            max_real = int(os.environ.get("CLOTHSY_MAX_REAL_TRYONS", "2"))
        self.tryons = TryonService(self.client, self.data / "tryons", self.db, max_real)
        self._acct = (0.0, None)

    # ---- helpers
    def save_image(self, data: bytes, stem: str) -> str:
        ext = "png" if data[:4] == b"\x89PNG" else "jpg"
        name = f"{stem}.{ext}"
        (self.uploads / name).write_bytes(data)
        return name

    def person_bytes(self) -> bytes | None:
        name = self.db.get("person_image")
        return (self.uploads / name).read_bytes() if name else None

    def seed_demo(self):
        if self.db.items(True):
            return
        for title, cat, rgb, tags, price in garments.DEMO_CLOSET:
            self.add_item(title, cat, garments.draw(cat, rgb), tags, price)

    def add_item(self, title, category, img: bytes, tags=(), price=None, owned=True) -> dict:
        if category not in CATEGORIES:
            raise ValueError(f"category must be one of {', '.join(CATEGORIES)}")
        if not title.strip():
            raise ValueError("title required")
        color = dominant_color(img)
        stem = f"item-{int(time.time() * 1000)}"
        iid = self.db.add_item(title.strip()[:80], category, color, self.save_image(img, stem), tags, price, owned)
        return self.db.item(iid)

    def account(self) -> dict:
        if self.client.mock:
            return {"credits": None}
        t, val = self._acct
        if time.time() - t > 60:
            try:
                val = {"credits": self.client.account().get("credits")}
            except ClothsyError as e:
                val = {"credits": None, "error": e.code}
            self._acct = (time.time(), val)
        return val


def decode_image(s: str) -> bytes:
    if not s:
        raise ValueError("image required")
    m = re.match(r"data:image/(png|jpeg|jpg);base64,(.*)", s, re.S)
    if not m:
        raise ValueError("image must be a PNG or JPEG data URL")
    data = base64.b64decode(m.group(2))
    if len(data) > 4 * 1024 * 1024:
        raise ValueError("image must be 4 MB or smaller")
    return data


class Handler(SimpleHTTPRequestHandler):
    app: App = None  # set by serve()

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(STATIC), **kw)

    def log_message(self, fmt, *args):  # quiet, and never echo headers
        pass

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _json(self, obj, status=200):
        body = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("request too large")
        return json.loads(self.rfile.read(n) or b"{}")

    def _file(self, path: Path):
        if not path.is_file():
            return self._json({"error": "not found", "code": "not_found"}, 404)
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "image/png" if path.suffix == ".png" else "image/jpeg")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _route(self, method):
        u = urlparse(self.path)
        p, q = u.path, {k: v[0] for k, v in parse_qs(u.query).items()}
        a = self.app
        try:
            if method == "GET" and p.startswith("/files/"):
                name = Path(p).name
                sub = a.data / "tryons" if p.startswith("/files/tryons/") else a.uploads
                return self._file(sub / name)
            if not p.startswith("/api/"):
                if method != "GET":
                    return self._json({"error": "method not allowed", "code": "method"}, 405)
                return super().do_GET()
            if method == "GET" and p == "/api/status":
                return self._json({"mock": a.client.mock, "has_person": bool(a.db.get("person_image")),
                                   "real_spent": a.db.real_tryons_spent(), "max_real": a.tryons.max_real,
                                   "ai_label": AI_LABEL, **a.account()})
            if method == "GET" and p == "/api/items":
                return self._json({"items": a.db.items(q.get("owned", "1") == "1")})
            if method == "POST" and p == "/api/items":
                b = self._body()
                price = float(b["price"]) if b.get("price") not in (None, "") else None
                tags = [t.strip().lower() for t in (b.get("tags") or []) if t.strip()][:6]
                return self._json({"item": a.add_item(b.get("title", ""), b.get("category", ""),
                                                      decode_image(b.get("image", "")), tags, price)}, 201)
            m = re.fullmatch(r"/api/items/(\d+)(/wear|/own)?", p)
            if m:
                iid = int(m.group(1))
                if not a.db.item(iid):
                    return self._json({"error": "no such item", "code": "not_found"}, 404)
                if method == "DELETE" and not m.group(2):
                    a.db.delete_item(iid)
                    return self._json({"ok": True})
                if method == "POST" and m.group(2) == "/wear":
                    a.db.log_wear(iid, self._body().get("day"))
                    return self._json({"item": a.db.item(iid)})
                if method == "POST" and m.group(2) == "/own":
                    a.db._x("UPDATE items SET owned=1 WHERE id=?", (iid,))
                    return self._json({"item": a.db.item(iid)})
            if method == "GET" and p == "/api/outfits":
                items = a.db.items(True)
                looks = suggest(items, q.get("weather", "mild"), q.get("occasion") or None)
                return self._json({"outfits": looks})
            if method == "POST" and p == "/api/complete":
                b = self._body()
                cand = a.add_item(b.get("title", ""), b.get("category", ""), decode_image(b.get("image", "")),
                                  price=float(b["price"]) if b.get("price") else None, owned=False)
                res = complete_the_look(cand, a.db.items(True), b.get("weather", "mild"))
                return self._json({"candidate": cand, **res})
            if method == "POST" and p == "/api/person":
                b = self._body()
                if b.get("consent") is not True:
                    return self._json({"error": "Tick the consent box first: you are an adult and agree to photo processing.",
                                       "code": "consent_required"}, 400)
                name = a.save_image(decode_image(b.get("image", "")), f"person-{int(time.time())}")
                a.db.set("person_image", name)
                return self._json({"ok": True, "image": f"/files/uploads/{name}"})
            if method == "POST" and p == "/api/person/mannequin":
                a.db.set("person_image", a.save_image(garments.mannequin(), "mannequin"))
                return self._json({"ok": True})
            if method == "POST" and p == "/api/tryon":
                b = self._body()
                if b.get("consent") is not True:
                    return self._json({"error": "Consent is required before any try-on.", "code": "consent_required"}, 400)
                person = a.person_bytes()
                if person is None:
                    return self._json({"error": "Add your photo first.", "code": "no_person"}, 400)
                it = a.db.item(int(b.get("item_id", 0)))
                if not it:
                    return self._json({"error": "no such item", "code": "not_found"}, 404)
                garment = (a.uploads / it["image"]).read_bytes()
                r = a.tryons.run(person, garment, it["title"], True)
                label = "MOCK preview: not a real try-on" if r["mock"] else AI_LABEL
                return self._json({**r, "item_id": it["id"], "url": f"/files/tryons/{r['key']}.png", "label": label})
            return self._json({"error": "not found", "code": "not_found"}, 404)
        except ClothsyError as e:
            return self._json({"error": str(e), "code": e.code}, e.status if 400 <= e.status < 600 else 502)
        except (ValueError, KeyError, json.JSONDecodeError) as e:
            return self._json({"error": str(e), "code": "bad_request"}, 400)
        except Exception:
            traceback.print_exc()
            return self._json({"error": "server error", "code": "server"}, 500)

    def do_GET(self):
        self._route("GET")

    def do_POST(self):
        self._route("POST")

    def do_DELETE(self):
        self._route("DELETE")


def serve(app: App, host="127.0.0.1", port=8000) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (Handler,), {"app": app})
    return ThreadingHTTPServer((host, port), handler)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--data", default=str(ROOT / "data"))
    ap.add_argument("--seed-demo", action="store_true", help="fill an empty closet with drawn demo garments")
    args = ap.parse_args()
    app = App(Path(args.data))
    if args.seed_demo:
        app.seed_demo()
    srv = serve(app, args.host, args.port)
    print(f"Wear What You Own on http://{args.host}:{args.port}  (mode: {'MOCK' if app.client.mock else 'LIVE Clothsy'})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
