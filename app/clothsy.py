"""Clothsy try-on client (real + MOCK), with a content-hash cache and a credit guard.

The API key is read from the environment / .env on the server only. It is never
logged, returned in a response, or written to disk by this module.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from PIL import Image, ImageDraw

BASE = "https://api.clothsyai.fabricvton.com/api/v1"
ROOT = Path(__file__).resolve().parent.parent


class ClothsyError(Exception):
    def __init__(self, message: str, code: str = "error", status: int = 0):
        super().__init__(message)
        self.code, self.status = code, status


def load_env(path: Path = ROOT / ".env") -> None:
    if path.exists():
        for line in path.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def cache_key(person: bytes, garment: bytes, title: str) -> str:
    h = hashlib.sha256()
    h.update(person); h.update(b"\x00"); h.update(garment); h.update(b"\x00"); h.update(title.strip().lower().encode())
    return h.hexdigest()


def _redact(text: str, key: str | None) -> str:
    return text.replace(key, "[redacted]") if key else text


class RealClient:
    mock = False

    def __init__(self, api_key: str, base: str = BASE, poll_s: float = 2.5, timeout_s: float = 120):
        if not api_key:
            raise ClothsyError("CLOTHSY_API_KEY missing", "no_key")
        self._key, self.base, self.poll_s, self.timeout_s = api_key, base, poll_s, timeout_s

    def _req(self, method: str, path: str, body: bytes | None = None, ctype: str | None = None) -> dict:
        req = urllib.request.Request(self.base + path, data=body, method=method)
        req.add_header("Authorization", f"Bearer {self._key}")
        req.add_header("Accept", "application/json")
        req.add_header("User-Agent", "wear-what-you-own/0.1")
        if ctype:
            req.add_header("Content-Type", ctype)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            raw = _redact(e.read().decode("utf-8", "replace"), self._key)
            try:
                j = json.loads(raw)
                raise ClothsyError(j.get("error", raw[:200]), j.get("code", "http_error"), e.code) from None
            except ValueError:
                raise ClothsyError(raw[:200] or str(e.code), "http_error", e.code) from None
        except urllib.error.URLError as e:
            raise ClothsyError(f"network: {e.reason}", "network") from None

    def account(self) -> dict:
        return self._req("GET", "/account")

    def upload(self, data: bytes) -> str:
        if len(data) > 4 * 1024 * 1024:
            raise ClothsyError("image over 4 MB", "too_large")
        ctype = "image/png" if data[:4] == b"\x89PNG" else "image/jpeg"
        boundary = uuid.uuid4().hex
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"img\"\r\n"
                f"Content-Type: {ctype}\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
        return self._req("POST", "/images", body, f"multipart/form-data; boundary={boundary}")["id"]

    def tryon(self, person: bytes, garment: bytes, title: str) -> bytes:
        pid, gid = self.upload(person), self.upload(garment)
        payload = {"person": {"imageId": pid}, "garment": {"imageId": gid}, "title": title, "consent": True}
        job = self._req("POST", "/tryons", json.dumps(payload).encode(), "application/json")
        deadline = time.time() + self.timeout_s
        while True:
            st = job.get("status")
            if st == "success":
                url = job.get("resultUrl") or job.get("result_url")
                with urllib.request.urlopen(url, timeout=60) as r:  # public 24 h URL, no key sent
                    return r.read()
            if st == "failed":
                raise ClothsyError(job.get("error") or "try-on failed (credit refunded)", job.get("code", "failed"))
            if time.time() > deadline:
                raise ClothsyError("try-on timed out", "timeout")
            time.sleep(self.poll_s)
            job = self._req("GET", f"/tryons/{job['id']}")


class MockClient:
    """Offline stand-in: a labelled side-by-side composite watermarked MOCK. Costs nothing."""
    mock = True

    def __init__(self):
        self.calls = 0

    def account(self) -> dict:
        return {"credits": None, "mock": True}

    def tryon(self, person: bytes, garment: bytes, title: str) -> bytes:
        self.calls += 1
        p = Image.open(io.BytesIO(person)).convert("RGB")
        g = Image.open(io.BytesIO(garment)).convert("RGB")
        h = 512
        p = p.resize((max(1, p.width * h // p.height), h))
        g.thumbnail((h // 2, h // 2))
        canvas = p.copy()
        canvas.paste(g, ((canvas.width - g.width) // 2, h // 3))
        d = ImageDraw.Draw(canvas, "RGBA")
        d.rectangle([0, 0, canvas.width, 34], fill=(0, 0, 0, 170))
        d.text((10, 10), f"MOCK try-on (not AI): {title[:40]}", fill=(255, 255, 255))
        for y in range(60, h, 90):
            d.text((canvas.width // 2 - 20, y), "MOCK", fill=(255, 0, 0, 140))
        out = io.BytesIO()
        canvas.save(out, "PNG")
        return out.getvalue()


class TryonService:
    """Cache-first try-on. A real call only happens on a cache miss AND under the credit cap."""

    def __init__(self, client, cache_dir: Path, db=None, max_real: int | None = None):
        self.client, self.cache_dir, self.db = client, Path(cache_dir), db
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.max_real = max_real

    def path_for(self, key: str) -> Path:
        return self.cache_dir / f"{key}.png"

    def run(self, person: bytes, garment: bytes, title: str, consent: bool) -> dict:
        if consent is not True:
            raise ClothsyError("consent required: the person must be an adult and agree to photo processing", "consent_required", 400)
        key = cache_key(person, garment, title) + ("-mock" if self.client.mock else "")
        path = self.path_for(key)
        if path.exists():
            return {"key": key, "cached": True, "mock": self.client.mock, "ms": 0}
        if not self.client.mock and self.max_real is not None and self.db is not None:
            if self.db.real_tryons_spent() >= self.max_real:
                raise ClothsyError(f"credit guard: {self.max_real} real try-ons already spent this budget", "credit_guard", 429)
        t0 = time.time()
        img = self.client.tryon(person, garment, title)
        ms = int((time.time() - t0) * 1000)
        path.write_bytes(img)
        if self.db is not None:
            self.db.log_tryon(key, title, self.client.mock, ms)
        return {"key": key, "cached": False, "mock": self.client.mock, "ms": ms}


def make_client():
    load_env()
    if os.environ.get("CLOTHSY_MOCK", "1") == "1":
        return MockClient()
    return RealClient(os.environ.get("CLOTHSY_API_KEY", ""))
