"""Ontbrekende ligging opzoeken in PDOK (GWSW Beheer Stedelijk Watersystemen).

Alleen putnamen gaan naar PDOK, en alleen na een ja van de gebruiker (dat regelt de
schil). Een putnaam kan in Nederland vaker voorkomen; de keuze filtert eerst op de
gemeente (de dataset in PDOK), dan op de b.o.b. en ten slotte op de strenglengte.
Nooit op leidingnaam: die wijst in de praktijk vaak een andere leiding aan.
"""

from __future__ import annotations

import math
import re
import urllib.parse
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from itertools import product

from .geometry import MIN_PIPE_M, line_length
from .model import Inspection, Line

BASE = "https://api.pdok.nl/rioned/beheer-stedelijk-watersystemen-gwsw/ogc/v1"
RD_CRS = "http://www.opengis.net/def/crs/EPSG/0/28992"

Fetch = Callable[[str], dict]
"""Haalt een URL op en geeft de JSON; gooit `PdokError` bij elke fout."""

_NAME = re.compile(r"[\w./-]{1,40}")
_BOB_MARGIN_M = 0.05
_BBOX_MARGIN_M = 5.0
_MAX_WITHOUT_LENGTH_M = 500.0
_PREFIX = "gemeente "


class PdokError(Exception):
    """PDOK gaf geen (bruikbaar) antwoord.

    Attributes:
        partial: De lijnen die vóór de fout al gevonden waren, per inspectienummer.
    """

    def __init__(self, message: str = "", partial: dict[int, Line] | None = None):
        super().__init__(message)
        self.partial: dict[int, Line] = partial or {}


class PdokCancelled(PdokError):
    """De gebruiker brak de opzoeking af."""


@dataclass(frozen=True)
class PdokPlace:
    """Een plek van een put volgens PDOK."""

    x: float
    y: float
    z: float | None
    dataset: str


def municipality(insp: Inspection) -> str | None:
    """De gemeente uit de bevoegde instantie (AAM), zonder het woord 'Gemeente'."""
    if not insp.authority:
        return None
    name = insp.authority.strip()
    if name.lower().startswith(_PREFIX):
        name = name[len(_PREFIX) :].strip()
    return name or None


def _places(answer: dict) -> list[PdokPlace]:
    """De plekken in de features van een PDOK-antwoord."""
    places = []
    for feature in answer.get("features") or []:
        source = (feature.get("properties") or {}).get("dataset") or ""
        query = urllib.parse.parse_qs(urllib.parse.urlparse(source).query)
        dataset = query.get("dataset", [""])[0]
        geometry = feature.get("geometry") or {}
        points = geometry.get("coordinates") or []
        if geometry.get("type") == "Point":
            points = [points]
        for point in points:
            try:
                x, y = float(point[0]), float(point[1])
                z = float(point[2]) if len(point) > 2 and point[2] is not None else None
            except (TypeError, ValueError, IndexError):
                continue
            places.append(PdokPlace(x, y, z, dataset))
    return places


def find_manholes(names: Iterable[str], fetch: Fetch) -> dict[str, list[PdokPlace]]:
    """De plekken die PDOK per putnaam kent.

    Namen die niet op een putnaam lijken, gaan niet naar PDOK en krijgen een lege lijst.

    Raises:
        PdokError: PDOK gaf geen antwoord.
    """
    found: dict[str, list[PdokPlace]] = {}
    for name in dict.fromkeys(names):
        if not _NAME.fullmatch(name):
            found[name] = []
            continue
        query = urllib.parse.urlencode(
            {"f": "json", "naam": name, "crs": RD_CRS, "limit": 50}
        )
        found[name] = _places(fetch(f"{BASE}/collections/beheerput/items?{query}"))
    return found


def _per_manhole(
    places: list[PdokPlace], bob: float | None, city: str | None
) -> list[PdokPlace]:
    """Plekken van één put in de gemeente; bij meer dan één die met de b.o.b."""
    inside = [p for p in places if city is None or p.dataset.lower() == city.lower()]
    if len(inside) > 1 and bob is not None:
        close = [
            p for p in inside if p.z is not None and abs(p.z - bob) <= _BOB_MARGIN_M
        ]
        if close:
            return close
    return inside


def _distance(a: PdokPlace, b: PdokPlace) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def choose_location(
    node1: str,
    node2: str,
    bob1: float | None,
    bob2: float | None,
    length_m: float | None,
    candidates: dict[str, list[PdokPlace]],
    municipality: str | None,
) -> tuple[dict[str, tuple[float, float]], list[str]]:
    """Kies voor beide putten één plek, alleen als dat aannemelijk is.

    Een paar telt alleen als de afstand past: met een verwachte lengte binnen 25 % plus
    1 m, zonder lengte hooguit 500 m. Zonder gemeente moeten beide putten in dezelfde
    dataset liggen en mag er maar één paar passen; anders is de keuze een gok.

    Returns:
        Beide plekken (putnaam naar x, y) of een lege dict, en de waarschuwingen.
    """
    p1 = _per_manhole(candidates.get(node1, []), bob1, municipality)
    p2 = _per_manhole(candidates.get(node2, []), bob2, municipality)
    missing = [
        f"{name}: niet in PDOK"
        for name, found in ((node1, p1), (node2, p2))
        if not found
    ]
    if missing:
        return {}, missing
    limit = 0.25 * length_m + 1.0 if length_m else None

    def fits(a: PdokPlace, b: PdokPlace) -> bool:
        if municipality is None and a.dataset != b.dataset:
            return False
        gap = _distance(a, b)
        if limit is None:
            return gap <= _MAX_WITHOUT_LENGTH_M
        return abs(gap - length_m) <= limit

    pairs = [(a, b) for a, b in product(p1, p2) if fits(a, b)]
    if not pairs:
        return {}, ["geen paar putten op een passende afstand"]
    if len(pairs) > 1 and (municipality is None or limit is None):
        return {}, [f"{len(pairs)} mogelijke paren putten"]
    a, b = min(pairs, key=lambda ab: abs(_distance(*ab) - (length_m or 0.0)))
    return {node1: (a.x, a.y), node2: (b.x, b.y)}, []


def _lines(geometry: dict) -> list[Line]:
    parts = geometry.get("coordinates") or []
    if geometry.get("type") == "LineString":
        parts = [parts]
    lines = []
    for part in parts:
        try:
            lines.append([(float(p[0]), float(p[1])) for p in part])
        except (TypeError, ValueError, IndexError):
            continue
    return lines


def pipe_between(
    a: tuple[str, tuple[float, float]],
    b: tuple[str, tuple[float, float]],
    fetch: Fetch,
) -> Line | None:
    """De vorm van de PDOK-leiding die put a met put b verbindt, vanaf a.

    Returns:
        De lijn, of None als PDOK er geen kent.

    Raises:
        PdokError: PDOK gaf geen antwoord.
    """
    (name_a, xy_a), (name_b, xy_b) = a, b
    m = _BBOX_MARGIN_M
    box = (
        min(xy_a[0], xy_b[0]) - m,
        min(xy_a[1], xy_b[1]) - m,
        max(xy_a[0], xy_b[0]) + m,
        max(xy_a[1], xy_b[1]) + m,
    )
    query = urllib.parse.urlencode(
        {
            "f": "json",
            "crs": RD_CRS,
            "limit": 200,
            "bbox": ",".join(str(round(v, 2)) for v in box),
            "bbox-crs": RD_CRS,
        }
    )
    answer = fetch(f"{BASE}/collections/beheerleiding/items?{query}")
    for feature in answer.get("features") or []:
        props = feature.get("properties") or {}
        start, end = props.get("beginpunt") or "", props.get("eindpunt") or ""
        lines = _lines(feature.get("geometry") or {})
        if {start, end} != {name_a, name_b} or not lines or len(lines[0]) < 2:
            continue
        line = lines[0]
        return line if start == name_a else line[::-1]
    return None


def _datasets(candidates: dict[str, list[PdokPlace]]) -> set[str]:
    """De datasets (gemeenten) in de antwoorden van PDOK, in kleine letters."""
    return {p.dataset.lower() for places in candidates.values() for p in places}


def _city(insp: Inspection, datasets: set[str]) -> tuple[str | None, str | None]:
    """De gemeente voor de keuze, en een melding als AAM geen gemeente in PDOK is.

    AAM bevat soms de opdrachtgever in plaats van de gemeente. Komt AAM niet voor als
    dataset in de antwoorden, dan telt de plaats (AAN), maar alleen als die er wel in
    voorkomt. Anders blijft AAM staan en valt er niets te kiezen: zonder gemeente kan
    een put met dezelfde naam in een andere gemeente winnen.
    """
    city = municipality(insp)
    if city is None or not datasets or city.lower() in datasets:
        return city, None
    note = f"AAM '{insp.authority}' komt in PDOK niet voor als gemeente; "
    place = (insp.header.get("AAN") or "").strip()
    if place and place.lower() in datasets:
        return place, note + f"gezocht in {place} (AAN)"
    return city, note + "geen putten gekozen"


def _locate_one(
    insp: Inspection,
    candidates: dict[str, list[PdokPlace]],
    fetch: Fetch | None,
    city: str | None,
) -> Line | None:
    """De lijn van één inspectie; zonder fetch alleen een rechte lijn."""
    if not insp.node1 or not insp.node2:
        return None
    places, _ = choose_location(
        insp.node1,
        insp.node2,
        insp.bob1,
        insp.bob2,
        insp.expected_length,
        candidates,
        city,
    )
    if len(places) < 2:
        return None
    a = (insp.node1, places[insp.node1])
    b = (insp.node2, places[insp.node2])
    line = (pipe_between(a, b, fetch) if fetch else None) or [a[1], b[1]]
    return line if line_length(line) >= MIN_PIPE_M else None


def locate(
    inspections: list[Inspection], fetch: Fetch
) -> tuple[dict[int, Line], list[str]]:
    """Zoek de ligging van leidingen via hun putten (AAD en AAF) in PDOK.

    Returns:
        Per inspectienummer de gevonden lijn, van AAD naar AAF; leidingen zonder
        bruikbare uitkomst ontbreken. Daarnaast de meldingen over een AAM die in
        PDOK geen gemeente is (zie `_city`).

    Raises:
        PdokError: PDOK gaf geen antwoord (of `PdokCancelled`); `partial` bevat de
            lijnen van de putten die al gevonden waren, als rechte lijn.
    """
    names = [n for insp in inspections for n in (insp.node1, insp.node2) if n]
    candidates: dict[str, list[PdokPlace]] = {}
    lines: dict[int, Line] = {}
    notes: list[str] = []
    try:
        for name in dict.fromkeys(names):
            candidates.update(find_manholes([name], fetch))
        datasets = _datasets(candidates)
        for insp in inspections:
            city, note = _city(insp, datasets)
            if note:
                notes.append(note)
            line = _locate_one(insp, candidates, fetch, city)
            if line:
                lines[insp.number] = line
    except PdokError as exc:
        datasets = _datasets(candidates)
        for insp in inspections:
            if insp.number not in lines:
                city, _ = _city(insp, datasets)
                line = _locate_one(insp, candidates, None, city)
                if line:
                    lines[insp.number] = line
        raise type(exc)(str(exc), partial=lines) from exc
    return lines, list(dict.fromkeys(notes))
