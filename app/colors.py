"""Dominant colour extraction (Pillow + a tiny k-means) and colour naming/harmony."""
from __future__ import annotations

import colorsys
import io
import random

from PIL import Image

NAMED = {
    "black": (20, 20, 20), "white": (245, 245, 245), "grey": (128, 128, 128),
    "navy": (25, 35, 80), "blue": (50, 100, 200), "light blue": (150, 190, 230),
    "red": (190, 30, 40), "burgundy": (110, 25, 45), "pink": (230, 150, 170),
    "orange": (230, 120, 40), "yellow": (235, 200, 50), "mustard": (200, 160, 40),
    "green": (50, 140, 70), "olive": (110, 115, 50), "teal": (30, 130, 130),
    "purple": (110, 60, 150), "brown": (110, 70, 40), "tan": (200, 165, 120),
    "beige": (225, 210, 180), "cream": (240, 230, 205),
}
NEUTRALS = {"black", "white", "grey", "navy", "beige", "cream", "tan", "brown"}


def _is_background(px: tuple[int, int, int]) -> bool:
    # Flat-lay photos usually sit on a near-white backdrop.
    return min(px) > 235 and max(px) - min(px) < 12


def kmeans(pixels: list[tuple[int, int, int]], k: int = 3, iters: int = 10, seed: int = 0):
    """Plain k-means on RGB tuples. Returns [(centroid, share)] sorted by share."""
    if not pixels:
        return []
    rnd = random.Random(seed)
    uniq = list(dict.fromkeys(pixels))
    k = max(1, min(k, len(uniq)))
    cents = [tuple(map(float, c)) for c in rnd.sample(uniq, k)]
    assign = [0] * len(pixels)
    for _ in range(iters):
        for i, p in enumerate(pixels):
            assign[i] = min(range(k), key=lambda j: (p[0] - cents[j][0]) ** 2 + (p[1] - cents[j][1]) ** 2 + (p[2] - cents[j][2]) ** 2)
        sums = [[0.0, 0.0, 0.0, 0] for _ in range(k)]
        for p, a in zip(pixels, assign):
            s = sums[a]
            s[0] += p[0]; s[1] += p[1]; s[2] += p[2]; s[3] += 1
        new = [(s[0] / s[3], s[1] / s[3], s[2] / s[3]) if s[3] else cents[j] for j, s in enumerate(sums)]
        if new == cents:
            break
        cents = new
    counts = [0] * k
    for a in assign:
        counts[a] += 1
    out = [(tuple(int(round(v)) for v in cents[j]), counts[j] / len(pixels)) for j in range(k) if counts[j]]
    return sorted(out, key=lambda t: -t[1])


def dominant_color(data: bytes, k: int = 3) -> dict:
    """Return {'hex','rgb','name','family'} of the main garment colour, ignoring a white backdrop."""
    img = Image.open(io.BytesIO(data)).convert("RGB")
    img.thumbnail((64, 64))
    px = list(img.get_flattened_data() if hasattr(img, "get_flattened_data") else img.getdata())
    fg = [p for p in px if not _is_background(p)] or px
    (rgb, _share), *_ = kmeans(fg, k=k)
    return describe(rgb)


def describe(rgb) -> dict:
    name = nearest_name(rgb)
    return {"hex": "#%02x%02x%02x" % tuple(rgb), "rgb": list(rgb), "name": name,
            "family": "neutral" if name in NEUTRALS else "colour"}


def nearest_name(rgb) -> str:
    return min(NAMED, key=lambda n: sum((a - b) ** 2 for a, b in zip(NAMED[n], rgb)))


def hue(rgb) -> float:
    h, _l, _s = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    return h * 360


def harmony(a: dict, b: dict) -> tuple[float, str]:
    """Score 0..1 for two colours worn together, plus a human-readable reason."""
    if a["family"] == "neutral" or b["family"] == "neutral":
        return 1.0, f"{a['name']} + {b['name']}: a neutral goes with anything"
    d = abs(hue(a["rgb"]) - hue(b["rgb"])) % 360
    d = min(d, 360 - d)
    if d < 30:
        return 0.85, f"{a['name']} + {b['name']}: tonal (similar hues)"
    if 150 <= d <= 210:
        return 0.8, f"{a['name']} + {b['name']}: complementary"
    if 100 <= d < 150:
        return 0.6, f"{a['name']} + {b['name']}: split contrast"
    return 0.25, f"{a['name']} + {b['name']}: hues compete"
