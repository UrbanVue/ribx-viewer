"""Lezer van RibX 1.3 en 1.5.1: van bestand naar model, streamend."""

from __future__ import annotations

import logging
import math
import re

# ElementTree haalt geen externe entiteiten op. Een DTD verwerken we niet:
# _check_prolog laat expat het begin lezen tot het eerste element en weigert elke
# DOCTYPE (en dus elke ENTITY), ook na commentaar; daarnaast een te groot of leeg
# bestand. defusedxml zou een nieuwe afhankelijkheid zijn; QXmlStreamReader kan niet,
# want de kern importeert geen Qt. Daarom de gerichte uitzondering voor bandit (B405
# en B314).
import xml.etree.ElementTree as ET  # nosec B405
from pathlib import Path
from xml.parsers import expat

from .model import Inspection, Line, Observation, RibxFile

log = logging.getLogger(__name__)

_ENCODING = re.compile(rb"""encoding=["']([^"']+)""")
_BOM = b"\xef\xbb\xbf"
MAX_BYTES = 500 * 1024 * 1024
# Alleen een tellerstand in N, zonder bestandsnaam: '00:02:30', '1:43', '0103' of
# '00:04:10:12' (met beeldjes). Een film met zo'n naam bestaat niet.
_COUNTER_ONLY = re.compile(r"^\d[\d:.,]*$")
_PROLOG_BYTES = 64 * 1024
_GEOMETRY = {"Point", "LineString"}
_CONTINUOUS = re.compile(r"([ABC])(\d+)")
_RIO_MARK = "Toegevoegd met RIO"
_MEASUREMENT = "BXA"


class RibxError(Exception):
    """Het bestand is geen leesbare RibX; het bericht is voor de gebruiker."""


class _FirstElement(Exception):
    """Het eerste element is bereikt: het begin van het bestand is in orde."""


def _local(tag: str) -> str:
    """Tag zonder namespace: '{http://www.opengis.net/gml}pos' wordt 'pos'."""
    return tag.rsplit("}", 1)[-1]


def _number(text: str | None) -> float | None:
    """Een getal, soepel gelezen (komma of punt); alleen eindige getallen tellen."""
    if text is None:
        return None
    try:
        value = float(text.strip().replace(",", "."))
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _file_name(text: str | None) -> str | None:
    """Alleen de bestandsnaam, na de laatste / of \\."""
    if text is None:
        return None
    name = re.split(r"[\\/]", text.strip())[-1]
    return name or None


def _text(elem: ET.Element) -> str | None:
    text = (elem.text or "").strip()
    return text or None


def _points(text: str | None, dim: int) -> Line:
    """Punten uit een reeks getallen; een onvolledige reeks telt als leeg."""
    tokens = (text or "").split()
    if not tokens or len(tokens) % dim:
        return []
    numbers = [_number(t) for t in tokens]
    points = []
    for i in range(0, len(numbers), dim):
        x, y = numbers[i], numbers[i + 1]
        if x is not None and y is not None:
            points.append((x, y))
    return points


def _dimension(text: str | None, default: int) -> int:
    """Aantal getallen per punt; minder dan 2 of onleesbaar wordt de standaard."""
    value = _number(text)
    return int(value) if value is not None and value >= 2 else default


def _geometry(elem: ET.Element) -> Line:
    """Alle punten in een veld met GML (Point of LineString, posList of losse pos)."""
    points: Line = []
    for geom in elem.iter():
        if _local(geom.tag) not in _GEOMETRY:
            continue
        dim = _dimension(geom.get("srsDimension"), 2)
        for child in geom:
            name = _local(child.tag)
            if name == "posList":
                points += _points(
                    child.text, _dimension(child.get("srsDimension"), dim)
                )
            elif name == "pos":
                tokens = (child.text or "").split()
                points += _points(" ".join(tokens[:2]), 2) if len(tokens) >= 2 else []
    return points


def _point(elem: ET.Element) -> tuple[float, float] | None:
    points = _geometry(elem)
    return points[0] if points else None


def _read_observation(elem: ET.Element, insp: Inspection) -> None:
    """Lees één `ZC`; een meting (BXA) wordt alleen geteld."""
    fields: dict[str, str] = {}
    empty: list[str] = []
    for child in elem:
        tag = _local(child.tag)
        text = _text(child)
        if text is None:
            empty.append(tag)
        else:
            fields[tag] = text
    insp.empty_fields += empty
    code = fields.get("A", "")
    if code == _MEASUREMENT:
        insp.measurements += 1
        return
    video, bar, video_time = fields.get("N", "").partition("|")
    if not bar and _COUNTER_ONLY.match(video.strip()):
        video, video_time = "", video  # film van de leiding, zie _read_inspection
    remark = fields.get("F")
    insp.observations.append(
        Observation(
            index=len(insp.observations),
            code=code,
            char1=fields.get("B"),
            char2=fields.get("C"),
            char3=fields.get("O"),
            quant1=fields.get("D"),
            quant2=fields.get("E"),
            remark=remark,
            clock1=fields.get("G"),
            clock2=fields.get("H"),
            distance=_number(fields.get("I")),
            continuous=fields.get("J"),
            joint=fields.get("K"),
            photo=_file_name(fields.get("M")),
            video=_file_name(video) if video else None,
            video_time=video_time.strip() or None,
            source="rio" if remark and remark.startswith(_RIO_MARK) else "inspector",
        )
    )


def _set_until(observations: list[Observation]) -> None:
    """Zet bij elk begin (Ann) en elke wijziging (Cnn) de afstand van de eerste latere
    Bnn."""
    for i, obs in enumerate(observations):
        match = _CONTINUOUS.fullmatch(obs.continuous or "")
        if not match or match.group(1) == "B":
            continue
        end = f"B{match.group(2)}"
        for later in observations[i + 1 :]:
            if later.continuous == end:
                obs.until = later.distance
                break


def _read_inspection(elem: ET.Element, number: int, rf: RibxFile) -> Inspection:
    """Lees één `ZB_A`: de kop en de waarnemingen."""
    insp = Inspection(number=number)
    for child in elem:
        tag = _local(child.tag)
        if tag == "ZC":
            _read_observation(child, insp)
            continue
        for geom in child.iter():
            if _local(geom.tag) in _GEOMETRY:
                rf.srs_names.add(geom.get("srsName", ""))
        if len(child):
            if tag == "AAE":
                insp.node1_xy = _point(child)
            elif tag == "AAG":
                insp.node2_xy = _point(child)
            elif tag == "AXY":
                insp.curve = _geometry(child)
            continue
        text = _text(child)
        if text is None:
            insp.empty_fields.append(tag)
            continue
        insp.header[tag] = text
    h = insp.header
    insp.pipe_ref = h.get("AAA")
    insp.start_node = h.get("AAB")
    insp.node1 = h.get("AAD")
    insp.node2 = h.get("AAF")
    insp.expected_length = _number(h.get("ABQ"))
    insp.video_file = _file_name(h.get("ABS"))
    insp.bob1 = _number(h.get("AXG"))
    insp.bob2 = _number(h.get("AXH"))
    insp.authority = h.get("AAM")
    insp.is_connection = "AAT" in h or "AAV" in h
    for obs in insp.observations:
        if obs.video is None and obs.video_time:
            obs.video = insp.video_file
    _set_until(insp.observations)
    return insp


def _check_prolog(path: Path) -> None:
    """Weiger een leeg of te groot bestand, en een DTD vóór het eerste element.

    Raises:
        RibxError: Leeg, groter dan 500 MB, een DOCTYPE of ENTITY, of geen element
            in het begin van het bestand.
    """
    size = path.stat().st_size
    if size == 0:
        raise RibxError("Het bestand is leeg.")
    if size > MAX_BYTES:
        raise RibxError("Het bestand is groter dan 500 MB; zo groot is een RibX niet.")
    with path.open("rb") as fh:
        head = fh.read(_PROLOG_BYTES)
    # expat leest het begin zoals iterparse straks: commentaar, tekenset en UTF-16
    # gaan dus goed. Een XML-fout melden we hier niet, die meldt iterparse met regel
    # en kolom.
    parser = expat.ParserCreate()
    parser.StartDoctypeDeclHandler = _refuse_doctype
    parser.StartElementHandler = _stop_at_element
    try:
        parser.Parse(head, False)
    except _FirstElement:
        return
    except expat.ExpatError:
        return
    raise RibxError("Geen RibX: geen XML-element in het begin van het bestand.")


def _refuse_doctype(*_args: object) -> None:
    raise RibxError(
        "Geen RibX: het bestand bevat een DOCTYPE, dat leest de plugin niet."
    )


def _stop_at_element(*_args: object) -> None:
    raise _FirstElement


def _encoding(path: Path) -> str:
    """Tekenset uit de XML-declaratie; zonder declaratie UTF-8."""
    with path.open("rb") as fh:
        head = fh.read(200 + len(_BOM))
    if head.startswith(_BOM):
        head = head[len(_BOM) :]
    match = _ENCODING.search(head[:200])
    return match.group(1).decode("ascii", "replace").lower() if match else "utf-8"


def read_ribx(path: Path) -> RibxFile:
    """Lees een RibX-bestand.

    Args:
        path: Pad naar het bestand.

    Returns:
        Het ingelezen bestand.

    Raises:
        RibxError: Het bestand is niet te openen, geen XML of geen RibX.
    """
    path = Path(path)
    try:
        _check_prolog(path)
        rf = RibxFile(path=path, encoding=_encoding(path))
        depth = 0
        root: ET.Element | None = None
        # Het bestand is eerst door _check_prolog gegaan (zie de import van ET)
        events = ET.iterparse(path, events=("start", "end"))  # nosec B314
        for event, elem in events:
            if event == "start":
                if root is None:
                    root = elem
                    if _local(elem.tag) != "DATA":
                        raise RibxError(
                            f"Geen RibX: het bestand begint met <{_local(elem.tag)}>."
                        )
                depth += 1
                continue
            depth -= 1
            if depth != 1:
                continue
            tag = _local(elem.tag)
            if tag == "ZA":
                for child in elem:
                    if _local(child.tag) == "A6":
                        rf.version = _text(child)
            elif tag == "ZB_A":
                rf.inspections.append(
                    _read_inspection(elem, len(rf.inspections) + 1, rf)
                )
            else:
                rf.other_activities[tag] = rf.other_activities.get(tag, 0) + 1
            root.clear()
    except ET.ParseError as exc:
        line, column = exc.position
        raise RibxError(f"Geen leesbare XML (regel {line}, kolom {column}).") from exc
    except OSError as exc:
        raise RibxError(f"Kan het bestand niet openen: {exc.strerror or exc}.") from exc
    log.debug("%s: %d inspecties gelezen", path.name, len(rf.inspections))
    return rf
