"""Bouwstenen voor synthetische RibX-bestanden in de tests."""

from __future__ import annotations

from pathlib import Path

GML = "http://www.opengis.net/gml"

DEFAULT_FIELDS = {"AAA": "L1", "AAB": "P1", "AAD": "P1", "AAF": "P2"}
DEFAULT_COORDS = {"AAE": (100000.0, 450000.0), "AAG": (100030.0, 450040.0)}


def _pos_text(value) -> str:
    """Een punt als tekst: een tuple wordt 'x y', tekst blijft tekst."""
    if isinstance(value, str):
        return value
    return " ".join(str(v) for v in value)


def _element(tag: str, text: str) -> str:
    """Een element; lege tekst geeft een leeg element."""
    if text == "":
        return f"<{tag}/>"
    return f"<{tag}>{text}</{tag}>"


def _point(tag: str, value) -> str:
    return (
        f'<{tag}><gml:Point srsName="Netherlands-RD" srsDimension="2">'
        f"<gml:pos>{_pos_text(value)}</gml:pos></gml:Point></{tag}>"
    )


def _curve(curve, as_pos: bool) -> str:
    """AXY als posList (met srsName) of als losse pos (zonder, zoals in de praktijk)."""
    if as_pos:
        points = "".join(f"<gml:pos>{_pos_text(p)}</gml:pos>" for p in curve)
        return f"<AXY><gml:LineString>{points}</gml:LineString></AXY>"
    if isinstance(curve, str):
        text = curve
    else:
        text = " ".join(_pos_text(p) for p in curve)
    return (
        '<AXY><gml:LineString srsName="Netherlands-RD" srsDimension="2">'
        f"<gml:posList>{text}</gml:posList></gml:LineString></AXY>"
    )


def zb_a(
    fields=None,
    coords=None,
    curve=None,
    curve_as_pos=False,
    zcs=None,
    extra_xml="",
) -> str:
    """Een leidinginspectie <ZB_A> als tekst."""
    fields = DEFAULT_FIELDS if fields is None else fields
    coords = DEFAULT_COORDS if coords is None else coords
    parts = [_element(tag, text) for tag, text in fields.items()]
    parts += [_point(tag, value) for tag, value in coords.items()]
    if curve is not None:
        parts.append(_curve(curve, curve_as_pos))
    parts.append(extra_xml)
    for zc in zcs or []:
        inner = "".join(_element(tag, text) for tag, text in zc.items())
        parts.append(f"<ZC>{inner}</ZC>")
    return "<ZB_A>" + "".join(parts) + "</ZB_A>"


def ribx(
    *blocks,
    version="RIBX 1.5.1",
    encoding="utf-8",
    bom=False,
    declaration=True,
    other=None,
) -> bytes:
    """Een heel RibX-bestand als bytes in de gevraagde tekenset."""
    head = f'<?xml version="1.0" encoding="{encoding}"?>\n' if declaration else ""
    body = [f'<DATA xmlns:gml="{GML}">', f"<ZA><A2>nl</A2><A6>{version}</A6></ZA>"]
    body += list(blocks)
    for tag, count in (other or {}).items():
        body += [f"<{tag}><CAA>X{i}</CAA></{tag}>" for i in range(count)]
    body.append("</DATA>")
    data = (head + "\n".join(body)).encode(encoding)
    return b"\xef\xbb\xbf" + data if bom else data


def write(tmp_path: Path, data: bytes, name: str = "test.ribx") -> Path:
    """Schrijf de bytes naar een bestand in tmp_path en geef het pad."""
    path = tmp_path / name
    path.write_bytes(data)
    return path
