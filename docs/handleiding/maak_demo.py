#!/usr/bin/env python3
"""Maak de verzonnen voorbeelddata voor de handleiding: een RibX, foto's en films.

Alles is verzonnen: putnamen, leidingen, waarnemingen en beelden. De leidingen liggen
langs een gewone woonstraat, zodat de PDOK-achtergrondkaart er iets onder laat zien.
De foto's zijn getekend (een betonbuis met een gebrek), geen echte opnames.

Elke leiding laat iets anders zien:

    L01  in orde, met een foto en een film
    L02  doorlopende waarneming en een waarneming toegevoegd met RIO (ruit op de kaart)
    L03  afgebroken: lengte niet gehaald (oranje)
    L04  foto ontbreekt (rood)
    L05  onbekende code en film ontbreekt (rood)
    L06  zonder coördinaten: de plugin vraagt naar PDOK
    L07  in orde

Gebruik: python maak_demo.py [uitvoermap]   (standaard build/handleiding/demo)

Exit-codes: 0 gelukt, 30 schrijven mislukt.
"""

from __future__ import annotations

import logging
import math
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "build" / "handleiding" / "demo"
FONT = Path.home() / ".fonts/extras/ttf/Inter-Bold.ttf"

# Hartlijn van de straat in RD (EPSG:28992), uit de PDOK Locatieserver
STREET = [(194374, 470460), (194500, 470453), (194568, 470407), (194658, 470403)]
# Putten op afstand langs de straat (m); de knikken van de straat zijn putten
CHAINAGE = [0.0, 45.0, 90.0, 126.2, 167.0, 208.3, 253.0, 298.4]

W, H = 640, 480
RIO = "Toegevoegd met RIO"

log = logging.getLogger("maak_demo")


def _point_at(distance: float) -> tuple[float, float]:
    """Punt op de hartlijn op de gegeven afstand vanaf het begin."""
    for (x1, y1), (x2, y2) in zip(STREET, STREET[1:]):
        length = math.hypot(x2 - x1, y2 - y1)
        if distance <= length + 1e-6:
            t = distance / length
            return round(x1 + t * (x2 - x1), 2), round(y1 + t * (y2 - y1), 2)
        distance -= length
    return STREET[-1]


# Waarnemingen per leiding: (code, afstand, velden, foto-soort of None)
PIPES = [
    {
        "film": "L01.mp4",
        "obs": [
            ("BCD", 0.0, {}, None),
            ("BAB", 8.3, {"B": "A", "C": "A", "G": "11", "H": "01"}, "scheur"),
            ("BCA", 21.4, {"B": "A", "D": "150", "G": "03"}, "aansluiting"),
            ("BCE", 45.0, {}, None),
        ],
    },
    {
        "film": "L02.mp4",
        "obs": [
            ("BCD", 0.0, {}, None),
            ("BBA", 12.4, {"B": "B", "C": "A", "G": "12", "J": "A1"}, "wortels"),
            ("BBA", 16.9, {"B": "B", "C": "A", "G": "12", "J": "B1"}, None),
            ("BAF", 30.2, {"B": "A", "C": "E", "G": "09", "F": RIO}, "aantasting"),
            ("BCE", 45.0, {}, None),
        ],
    },
    {
        "film": "L03.mp4",
        "obs": [
            ("BCD", 0.0, {}, None),
            ("BBC", 9.5, {"B": "A", "D": "10", "G": "06"}, "afzetting"),
            ("BDC", 15.0, {"F": "obstakel in de leiding"}, None),
        ],
    },
    {
        "film": "L04.mp4",
        "obs": [
            ("BCD", 0.0, {}, None),
            ("BAB", 18.0, {"B": "B", "C": "A", "G": "02"}, "ontbreekt"),
            ("BCE", 40.8, {}, None),
        ],
    },
    {
        "film": "L05.mp4",
        "obs": [
            ("BCD", 0.0, {}, None),
            ("BXX", 22.6, {"G": "04"}, "buis"),
            ("BCE", 41.3, {}, None),
        ],
        "film_missing": True,
    },
    {
        "film": "L06.mp4",
        "obs": [
            ("BCD", 0.0, {}, None),
            ("BAJ", 2.4, {"B": "A", "D": "20"}, None),
            ("BCE", 44.7, {}, None),
        ],
        "no_coords": True,
    },
    {
        "film": "L07.mp4",
        "obs": [
            ("BCD", 0.0, {}, None),
            ("BAJ", 24.0, {"B": "A", "D": "15"}, "verbinding"),
            ("BCE", 45.4, {}, None),
        ],
    },
]


def _xml(tag: str, text: object) -> str:
    return f"<{tag}>{text}</{tag}>"


def _pos(tag: str, xy: tuple[float, float]) -> str:
    return (
        f'<{tag}><gml:Point srsName="Netherlands-RD" srsDimension="2">'
        f"<gml:pos>{xy[0]:.2f} {xy[1]:.2f}</gml:pos></gml:Point></{tag}>"
    )


def _distance_text(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")


def build_ribx() -> tuple[str, list[tuple[str, str, str, float]]]:
    """De RibX als tekst plus de foto's die erbij horen: (naam, soort, leiding, afstand)."""
    blocks = []
    photos = []
    for i, pipe in enumerate(PIPES):
        ref = f"L{i + 1:02d}"
        node1, node2 = f"P{i + 1:02d}", f"P{i + 2:02d}"
        xy1, xy2 = _point_at(CHAINAGE[i]), _point_at(CHAINAGE[i + 1])
        length = math.hypot(xy2[0] - xy1[0], xy2[1] - xy1[1])
        parts = [
            _xml("AAA", ref),
            _xml("AAB", node1),
            _xml("AAD", node1),
            _xml("AAF", node2),
            _xml("ABQ", f"{length:.1f}"),
            _xml("ABS", pipe["film"]),
        ]
        if not pipe.get("no_coords"):
            parts += [_pos("AAE", xy1), _pos("AAG", xy2)]
        number = 0
        for code, distance, fields, kind in pipe["obs"]:
            if code == "BCE":
                distance = round(length, 1)
            zc = [_xml("A", code)]
            values = dict(fields)
            if code == "BCD":
                values["D"] = node1
            if code == "BCE":
                values["D"] = node2
            for tag in "BCDEFGHJK":
                if tag in values:
                    zc.append(_xml(tag, values[tag]))
            zc.append(_xml("I", f"{distance:.2f}"))
            if kind:
                number += 1
                suffix = "_rio" if values.get("F") == RIO else ""
                name = f"{ref}{suffix}_{number}.jpg"
                zc.append(_xml("M", name))
                photos.append((name, kind, f"{ref}  {node1} > {node2}", distance))
            seconds = int(distance * 3)
            zc.append(
                _xml("N", f"{pipe['film']}|00:{seconds // 60:02d}:{seconds % 60:02d}")
            )
            parts.append("<ZC>" + "".join(zc) + "</ZC>")
        blocks.append("<ZB_A>" + "".join(parts) + "</ZB_A>")
    text = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<DATA xmlns:gml="http://www.opengis.net/gml">\n'
        "<ZA><A2>nl</A2><A6>RIBX 1.5.1</A6></ZA>\n" + "\n".join(blocks) + "\n</DATA>\n"
    )
    return text, photos


def _noise(rng: np.random.Generator, shape: tuple[int, int], blur: float) -> np.ndarray:
    """Vlekkerig betonpatroon tussen 0 en 1 dat rondom doorloopt (geen naad)."""
    spectrum = np.fft.fft2(rng.random(shape))
    fy = np.fft.fftfreq(shape[0])[:, None]
    fx = np.fft.fftfreq(shape[1])[None, :]
    smooth = np.exp(-2 * (np.pi * blur) ** 2 * (fx**2 + fy**2))
    arr = np.real(np.fft.ifft2(spectrum * smooth)).astype(np.float32)
    return (arr - arr.min()) / max(1e-6, arr.max() - arr.min())


def draw_pipe(kind: str, seed: int) -> Image.Image:
    """Een getekende blik in een betonbuis, met het gebrek van `kind`."""
    rng = np.random.default_rng(seed)
    cx, cy, radius = W / 2, H / 2 + 10, 340.0
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float32)
    dx, dy = xs - cx, ys - cy
    r = np.maximum(np.hypot(dx, dy) / radius, 0.03)
    depth = 1.0 / r
    theta = np.arctan2(dy, dx)
    coarse = _noise(rng, (128, 512), 3)
    fine = _noise(rng, (256, 1024), 1)
    ui = (((theta + np.pi) / (2 * np.pi)) * 127).astype(int) % 128
    vi = (depth * 40).astype(int) % 512
    ui2 = (((theta + np.pi) / (2 * np.pi)) * 255).astype(int) % 256
    vi2 = (depth * 90).astype(int) % 1024
    texture = 0.7 + 0.35 * (coarse[ui, vi] - 0.5) + 0.25 * (fine[ui2, vi2] - 0.5)
    light = np.exp(-0.2 * (depth - 1.0))
    base = np.array([158, 150, 138], dtype=np.float32)
    rgb = base[None, None, :] * (texture * light)[..., None]
    joint = np.abs(((depth + 1.0) % 2.0) - 1.0)
    rgb *= (1 - 0.6 * np.exp(-((joint / 0.05) ** 2)))[..., None]
    water = np.clip(1 - np.abs(theta - np.pi / 2) / 0.6, 0, 1) ** 0.6
    water_rgb = (
        np.array([62, 72, 64], dtype=np.float32)[None, None, :]
        * (light * (0.85 + 0.3 * fine[ui2, vi2]) + 0.05)[..., None]
    )
    rgb = rgb * (1 - water[..., None]) + water_rgb * water[..., None]
    img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(img, "RGBA")

    def at(angle: float, dep: float) -> tuple[float, float]:
        rr = radius / dep
        return cx + rr * math.cos(angle), cy + rr * math.sin(angle)

    if kind in ("scheur", "ontbreekt"):
        angle = -2.0
        points = []
        for step in range(28):
            dep = 1.6 + step * 0.075
            points.append(at(angle + rng.normal(0, 0.025), dep))
        draw.line(points, fill=(28, 24, 22, 255), width=4, joint="curve")
        branch = [at(angle + 0.02 * k, 2.1) for k in range(0, 14)]
        draw.line(branch, fill=(34, 30, 27, 255), width=3)
    elif kind == "aansluiting":
        x, y = at(0.0, 2.4)
        draw.ellipse((x - 20, y - 46, x + 20, y + 46), fill=(105, 100, 92, 255))
        draw.ellipse((x - 15, y - 39, x + 15, y + 39), fill=(18, 16, 15, 255))
    elif kind == "wortels":
        top = at(-np.pi / 2, 3.0)
        for _ in range(70):
            x0 = top[0] + rng.normal(0, 30)
            points = [(x0, top[1] + rng.normal(0, 4))]
            for _step in range(12):
                x, y = points[-1]
                points.append((x + rng.normal(0, 4), y + rng.uniform(5, 13)))
            shade = int(rng.uniform(120, 190))
            color = (shade, int(shade * 0.8), int(shade * 0.55), 230)
            draw.line(points, fill=color, width=int(rng.integers(1, 4)))
    elif kind == "aantasting":
        for _ in range(260):
            angle = np.pi + rng.normal(0, 0.28)
            dep = rng.uniform(1.5, 2.6)
            x, y = at(angle, dep)
            size = rng.uniform(2, 7) / dep * 1.6
            tone = int(rng.uniform(40, 95))
            draw.ellipse(
                (x - size, y - size, x + size, y + size),
                fill=(tone, tone - 4, tone - 8, 220),
            )
    elif kind == "afzetting":
        points = [
            at(np.pi / 2 + a, 1.25 + 0.5 * abs(a)) for a in np.linspace(-0.9, 0.9, 30)
        ]
        points += [at(np.pi / 2 + a, 4.5) for a in np.linspace(0.5, -0.5, 12)]
        draw.polygon(points, fill=(125, 104, 72, 235))
        for _ in range(140):
            x, y = at(np.pi / 2 + rng.normal(0, 0.4), rng.uniform(1.3, 4.0))
            s = rng.uniform(1, 4)
            draw.ellipse((x - s, y - s, x + s, y + s), fill=(95, 78, 52, 200))
    elif kind == "verbinding":
        rr = radius / 4.0
        draw.ellipse(
            (cx - rr + 7, cy - rr - 4, cx + rr + 7, cy + rr - 4),
            outline=(225, 220, 205, 200),
            width=3,
        )
        draw.ellipse(
            (cx - rr, cy - rr, cx + rr, cy + rr), outline=(20, 18, 16, 255), width=4
        )
    return img


def add_overlay(img: Image.Image, top: str, distance: float, code: str) -> Image.Image:
    """Tekst in het beeld, zoals een inspectiecamera die zet."""
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype(str(FONT), 17)
        small = ImageFont.truetype(str(FONT), 13)
    except OSError:
        font = small = ImageFont.load_default()
    lines = [
        (12, 10, top, font),
        (12, H - 30, f"{_distance_text(distance)} m   {code}", font),
    ]
    lines.append((W - 112, 12, "voorbeeldbeeld", small))
    for x, y, text, f in lines:
        draw.text((x + 1, y + 1), text, fill=(0, 0, 0), font=f)
        draw.text((x, y), text, fill=(255, 255, 255), font=f)
    return img


def write_film(photo: Path, out: Path) -> None:
    """Een korte film van drie seconden uit een foto (alleen om iets te kunnen openen)."""
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-loop",
            "1",
            "-i",
            str(photo),
            "-t",
            "3",
            "-r",
            "10",
            "-pix_fmt",
            "yuv420p",
            "-vf",
            "scale=320:240",
            str(out),
        ],
        check=True,
    )


def build(out: Path) -> Path:
    """Schrijf RibX, foto's en films naar `out` en geef het pad van de RibX."""
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    text, photos = build_ribx()
    ribx = out / "voorbeeld.ribx"
    ribx.write_text(text, encoding="utf-8")
    codes = {}
    for pipe_no, pipe in enumerate(PIPES, start=1):
        for code, _d, _f, kind in pipe["obs"]:
            if kind:
                codes.setdefault(f"L{pipe_no:02d}", []).append(code)
    for seed, (name, kind, top, distance) in enumerate(photos):
        if kind == "ontbreekt":
            continue
        code = codes[top[:3]].pop(0)
        img = add_overlay(draw_pipe(kind, seed), top, distance, code)
        img.save(out / name, quality=88)
    first_photo = out / photos[0][0]
    for pipe in PIPES:
        if not pipe.get("film_missing"):
            write_film(first_photo, out / pipe["film"])
    return ribx


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT
    try:
        ribx = build(out)
    except (OSError, subprocess.CalledProcessError) as exc:
        log.error("Voorbeelddata maken mislukt: %s", exc)
        return 30
    log.info("%s", ribx)
    return 0


if __name__ == "__main__":
    sys.exit(main())
