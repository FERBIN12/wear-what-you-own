"""Procedurally drawn flat-lay garments (Pillow shapes, no logos) for dev, tests and the demo closet."""
from __future__ import annotations

import io

from PIL import Image, ImageDraw

W = 512


def _shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c)


def draw(kind: str, rgb: tuple[int, int, int], size: int = W) -> bytes:
    im = Image.new("RGB", (W, W), (250, 250, 250))
    d = ImageDraw.Draw(im)
    dark = _shade(rgb, 0.75)
    if kind == "top":  # long-sleeve tee
        d.polygon([(176, 80), (336, 80), (440, 150), (470, 300), (410, 310), (370, 200), (370, 440), (142, 440),
                   (142, 200), (102, 310), (42, 300), (72, 150)], fill=rgb, outline=dark)
        d.arc([216, 60, 296, 120], 0, 180, fill=dark, width=6)
    elif kind == "bottom":  # straight trousers
        d.polygon([(160, 60), (352, 60), (380, 460), (276, 460), (256, 170), (236, 460), (132, 460)], fill=rgb, outline=dark)
        d.rectangle([160, 60, 352, 88], fill=dark)
    elif kind == "outer":  # long-sleeve jacket, open front
        d.polygon([(170, 70), (342, 70), (450, 140), (480, 330), (415, 340), (380, 210), (382, 460), (130, 460),
                   (132, 210), (97, 340), (32, 330), (62, 140)], fill=rgb, outline=dark)
        d.line([(256, 110), (256, 460)], fill=dark, width=6)
        d.polygon([(210, 70), (256, 150), (302, 70)], fill=_shade(rgb, 0.6))
        for y in (200, 270, 340, 410):
            d.ellipse([262, y, 276, y + 14], fill=_shade(rgb, 0.5))
    elif kind == "dress":  # modest long-sleeve midi dress
        d.polygon([(196, 50), (316, 50), (400, 100), (440, 260), (392, 270), (350, 150), (340, 230), (420, 480),
                   (92, 480), (172, 230), (162, 150), (120, 270), (72, 260), (112, 100)], fill=rgb, outline=dark)
        d.rectangle([172, 222, 340, 240], fill=dark)
    elif kind == "shoes":
        for x in (70, 270):
            d.rounded_rectangle([x, 220, x + 170, 300], 30, fill=rgb, outline=dark)
            d.ellipse([x + 10, 190, x + 90, 260], fill=rgb, outline=dark)
            d.rectangle([x, 290, x + 170, 310], fill=(235, 235, 235), outline=dark)
    else:
        raise ValueError(kind)
    if size != W:
        im = im.resize((size, size))
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def mannequin() -> bytes:
    """A drawn grey dress-form silhouette, used as the stand-in person in MOCK mode. Not a real person."""
    im = Image.new("RGB", (384, 640), (238, 236, 232))
    d = ImageDraw.Draw(im)
    g = (175, 172, 168)
    d.ellipse([152, 30, 232, 120], fill=g)
    d.rectangle([180, 115, 204, 145], fill=g)
    d.polygon([(110, 150), (274, 150), (300, 330), (260, 600), (124, 600), (84, 330)], fill=g)
    d.text((118, 615), "drawn mannequin (not a person)", fill=(90, 90, 90))
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


DEMO_CLOSET = [
    ("White long-sleeve tee", "top", (244, 244, 242), ["casual", "work"], 18),
    ("Navy knit top", "top", (28, 38, 84), ["work"], 35),
    ("Mustard long-sleeve top", "top", (205, 160, 40), ["casual"], 25),
    ("Charcoal trousers", "bottom", (60, 60, 64), ["work"], 55),
    ("Light blue straight jeans", "bottom", (150, 188, 228), ["casual"], 48),
    ("Burgundy midi dress", "dress", (112, 26, 46), ["church", "work"], 70),
    ("Beige wool coat", "outer", (222, 206, 176), ["work", "church"], 120),
    ("Black leather shoes", "shoes", (22, 22, 22), ["work", "church"], 80),
    ("White canvas sneakers", "shoes", (246, 246, 246), ["casual"], 40),
]
