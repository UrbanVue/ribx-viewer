#!/usr/bin/env python3
"""Teken de iconen van de plugin: ribx_viewer/icon.png en icons/waarneming.png.

Getekend op 512 px en verkleind, zodat ze ook op 24 px in de werkbalk scherp blijven.
Draaien met de venv (Pillow): ~/dev/venv/bin/python scripts/maak_iconen.py

Exit-codes: 0 gelukt, 30 schrijven mislukt.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "ribx_viewer"
SIZE = 512
OUTLINE = (38, 50, 56, 255)  # bijna zwart, contrast op een grijze werkbalk
PIPE = (158, 158, 158, 255)
PIPE_LIGHT = (207, 207, 207, 255)
PIPE_INSIDE = (97, 97, 97, 255)
TEAL = (0, 121, 107, 255)  # donker UrbanVue-groen
RED = (211, 47, 47, 255)

log = logging.getLogger("maak_iconen")


def _pipe() -> Image.Image:
    """Een leiding, schuin van linksonder naar rechtsboven."""
    layer = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    top, bottom, left, right = 269, 381, 24, 470
    draw.rounded_rectangle(
        (left, top, right, bottom), radius=60, fill=PIPE, outline=OUTLINE, width=14
    )
    draw.rectangle((left + 60, top + 22, right - 50, top + 44), fill=PIPE_LIGHT)
    draw.ellipse(
        (left, top, left + 70, bottom), fill=PIPE_INSIDE, outline=OUTLINE, width=14
    )
    return layer.rotate(30, resample=Image.BICUBIC, center=(SIZE / 2, SIZE / 2))


def ribx_icon() -> Image.Image:
    """Leiding met een vergrootglas en een rode waarneming."""
    image = _pipe()
    draw = ImageDraw.Draw(image)
    cx, cy, r = 318, 300, 98
    draw.line((cx + 60, cy + 60, 486, 470), fill=OUTLINE, width=66)
    draw.line((cx + 64, cy + 64, 478, 462), fill=TEAL, width=42)
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255, 170))
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=OUTLINE, width=42)
    draw.ellipse(
        (cx - r + 6, cy - r + 6, cx + r - 6, cy + r - 6), outline=TEAL, width=28
    )
    draw.ellipse(
        (cx - 34, cy - 34, cx + 34, cy + 34), fill=RED, outline=OUTLINE, width=10
    )
    return image


def observation_icon() -> Image.Image:
    """Een wijzer die op een rode waarneming klikt."""
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    cx, cy, r = 190, 190, 120
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=RED, outline=OUTLINE, width=16)
    tip = (cx, cy)
    shape = [
        (0, 0),
        (0, 270),
        (68, 206),
        (116, 306),
        (164, 284),
        (116, 186),
        (200, 186),
    ]
    arrow = [(tip[0] + x, tip[1] + y) for x, y in shape]
    draw.polygon(arrow, fill=(255, 255, 255, 255), outline=OUTLINE, width=18)
    return image


def save(image: Image.Image, out: Path, size: int) -> None:
    """Verklein en schrijf als PNG."""
    out.parent.mkdir(parents=True, exist_ok=True)
    image.resize((size, size), Image.LANCZOS).save(out, optimize=True)
    log.info("%s (%d px)", out.relative_to(ROOT), size)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        save(ribx_icon(), PLUGIN / "icon.png", 128)
        save(observation_icon(), PLUGIN / "icons" / "waarneming.png", 64)
    except OSError as exc:
        log.error("Iconen schrijven mislukt: %s", exc)
        return 30
    return 0


if __name__ == "__main__":
    sys.exit(main())
