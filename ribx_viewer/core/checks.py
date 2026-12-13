"""Controles die de GWSW-validator aanvullen (spec §6.3).

Elke controle geeft een lijst `Finding`. Ernst: fout, waarschuwing of melding.
"""

from __future__ import annotations

import csv
import math
import re
from pathlib import Path

from .geometry import MIN_PIPE_M, in_netherlands, line_length
from .model import Finding, Inspection, Line, RibxFile

ERROR = "fout"
WARNING = "waarschuwing"
NOTICE = "melding"

_SAME_MANHOLE_M = 1.0
_LENGTH_SHARE = 0.95
_LENGTH_MARGIN_M = 1.0
_BEYOND_MARGIN_M = 1.0
_VERSION = "RIBX 1.5.1"
# Namen waaronder RD voorkomt; elke naam met 28992 (de EPSG-code) telt ook.
_RD_NAMES = {"netherlands-rd", "rd_new", "rd new", "amersfoort / rd new"}
_CONTINUOUS = re.compile(r"([ABC])(\d+)")
_SEVERITY_ORDER = {ERROR: 0, WARNING: 1, NOTICE: 2}

# Wat de plugin telt maar niet toont: enkelvoud, meervoud, soorten activiteit.
_NOT_SHOWN = [
    ("putinspectie", "putinspecties", ("ZB_C",)),
    ("reiniging", "reinigingen", ("ZB_G", "ZB_J")),
    ("kolk", "kolken", ("ZB_E",)),
]
_KNOWN_ACTIVITIES = {"ZB_C", "ZB_E", "ZB_G", "ZB_J"}


def dutch_number(value: float, decimals: int = 1) -> str:
    """Een getal op zijn Nederlands: komma voor decimalen, punt voor duizendtallen."""
    text = f"{value:,.{decimals}f}"
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def _finding(severity: str, check: str, insp: Inspection, message: str) -> Finding:
    return Finding(severity, check, insp.number, insp.pipe_ref, message)


def _entries(folder: Path) -> list[Path]:
    """Inhoud van een map; een map zonder leesrecht (zoals System Volume Information)
    telt als leeg."""
    try:
        return sorted(folder.iterdir())
    except OSError:
        return []


def _is(path: Path, kind: str) -> bool:
    try:
        return path.is_file() if kind == "file" else path.is_dir()
    except OSError:
        return False


def _add_folder(index: dict[str, Path], folder: Path) -> None:
    """Bestanden in de map en één map dieper; de eerste naam wint."""
    entries = _entries(folder)
    for path in entries:
        if _is(path, "file"):
            index.setdefault(path.name.lower(), path)
    for sub in entries:
        if _is(sub, "dir"):
            for path in _entries(sub):
                if _is(path, "file"):
                    index.setdefault(path.name.lower(), path)


def build_file_index(folder: Path, extra: Path | None = None) -> dict[str, Path]:
    """Alle bestanden naast de RibX, op naam in kleine letters.

    Args:
        folder: De map van de RibX.
        extra: Een map die de gebruiker aanwees (knop *Map met foto's kiezen...*).
    """
    index: dict[str, Path] = {}
    _add_folder(index, Path(folder))
    if extra is not None:
        _add_folder(index, Path(extra))
    return index


def check_files(rf: RibxFile, files: dict[str, Path]) -> list[Finding]:
    """Foto ontbreekt en Film ontbreekt; elke naam één keer per inspectie."""
    findings = []
    for insp in rf.inspections:
        photos = dict.fromkeys(o.photo for o in insp.observations if o.photo)
        videos = [insp.video_file] + [o.video for o in insp.observations]
        for name in photos:
            if name.lower() not in files:
                message = f"{name} niet gevonden naast de RibX"
                findings.append(_finding(ERROR, "Foto ontbreekt", insp, message))
        for name in dict.fromkeys(v for v in videos if v):
            if name.lower() not in files:
                message = f"{name} niet gevonden naast de RibX"
                findings.append(_finding(ERROR, "Film ontbreekt", insp, message))
    return findings


def _xy(xy: tuple[float, float]) -> str:
    return f"({dutch_number(xy[0], 2)}; {dutch_number(xy[1], 2)})"


def check_location(rf: RibxFile, lines: dict[int, Line | None]) -> list[Finding]:
    """Ligging: zonder ligging, buiten Nederland, putten op één plek, put op twee
    plekken."""
    findings = []
    seen: dict[str, tuple[tuple[float, float], int]] = {}
    reported: set[str] = set()
    for insp in rf.inspections:
        if lines.get(insp.number) is None and not insp.is_connection:
            message = (
                "geen bruikbare ligging in de RibX (AXY, AAE en AAG) en niet uit PDOK"
            )
            findings.append(_finding(ERROR, "Leiding zonder ligging", insp, message))
        fields = [("AAE", insp.node1_xy), ("AAG", insp.node2_xy)]
        fields += [("AXY", xy) for xy in insp.curve]
        outside = dict.fromkeys(f for f, xy in fields if xy and not in_netherlands(xy))
        if outside:
            message = f"{', '.join(outside)} buiten het bereik van RD"
            findings.append(
                _finding(ERROR, "Coördinaat buiten Nederland", insp, message)
            )
        if insp.node1_xy and insp.node2_xy:
            gap = math.dist(insp.node1_xy, insp.node2_xy)
            if gap < MIN_PIPE_M:
                message = f"AAE en AAG liggen {dutch_number(gap, 2)} m uit elkaar"
                findings.append(
                    _finding(
                        WARNING, "Begin- en eindput op dezelfde plek", insp, message
                    )
                )
        for name, xy in ((insp.node1, insp.node1_xy), (insp.node2, insp.node2_xy)):
            if not name or not xy:
                continue
            if name not in seen:
                seen[name] = (xy, insp.number)
                continue
            first_xy, first_number = seen[name]
            gap = math.dist(first_xy, xy)
            if gap > _SAME_MANHOLE_M and name not in reported:
                reported.add(name)
                message = (
                    f"{name} ligt hier {dutch_number(gap)} m van de plek in inspectie "
                    f"{first_number} {_xy(first_xy)}; de eerste geldt"
                )
                findings.append(_finding(WARNING, "Put op twee plekken", insp, message))
    return findings


def check_start(rf: RibxFile) -> list[Finding]:
    """Startpunt tegenstrijdig: AAB is een andere put dan D van de beginknoop BCD."""
    findings = []
    for insp in rf.inspections:
        for obs in insp.observations:
            if obs.code != "BCD":
                continue
            if insp.start_node and obs.quant1 and obs.quant1 != insp.start_node:
                message = f"AAB = {insp.start_node}, beginknoop BCD noemt {obs.quant1}"
                findings.append(
                    _finding(WARNING, "Startpunt tegenstrijdig", insp, message)
                )
            break
    return findings


def _inspected_length(insp: Inspection) -> float | None:
    """Afstand van de eindknoop BCE, anders de grootste afstand."""
    for obs in insp.observations:
        if obs.code == "BCE" and obs.distance is not None:
            return obs.distance
    distances = [o.distance for o in insp.observations if o.distance is not None]
    return max(distances) if distances else None


def _stop_reason(insp: Inspection) -> str:
    """Reden van afbreken uit BDC (opmerking, anders kenmerk), of 'geen reden
    opgegeven'."""
    for obs in insp.observations:
        if obs.code == "BDC":
            if obs.remark:
                return f"afgebroken: {obs.remark}"
            if obs.char1:
                return f"afgebroken: kenmerk {obs.char1}"
            return "afgebroken"
    return "geen reden opgegeven"


def check_length(rf: RibxFile, lines: dict[int, Line | None]) -> list[Finding]:
    """Lengte niet gehaald en Waarneming voorbij de leiding."""
    findings = []
    for insp in rf.inspections:
        line = lines.get(insp.number)
        pipe_m = line_length(line) if line else None
        expected = insp.expected_length or pipe_m
        inspected = _inspected_length(insp)
        if expected and inspected is not None:
            short = expected - inspected
            if inspected < _LENGTH_SHARE * expected and short > _LENGTH_MARGIN_M:
                share = round(100 * inspected / expected)
                message = (
                    f"{dutch_number(inspected)} van {dutch_number(expected)} m "
                    f"({share} %), {_stop_reason(insp)}"
                )
                findings.append(_finding(WARNING, "Lengte niet gehaald", insp, message))
        if pipe_m is not None:
            beyond = [
                o
                for o in insp.observations
                if o.distance is not None and o.distance > pipe_m + _BEYOND_MARGIN_M
            ]
            if beyond:
                far = max(beyond, key=lambda o: o.distance)
                message = (
                    f"{far.code} op {dutch_number(far.distance)} m, de leiding op de "
                    f"kaart is {dutch_number(pipe_m)} m"
                )
                findings.append(
                    _finding(WARNING, "Waarneming voorbij de leiding", insp, message)
                )
    return findings


def plural(count: int, singular: str, many: str) -> str:
    """Aantal met het juiste woord: '1 meting', '2 metingen', '4.739 metingen'."""
    return f"{dutch_number(count, 0)} {singular if count == 1 else many}"


def not_shown_counts(rf: RibxFile) -> list[tuple[int, str, str]]:
    """Aantallen van wat niet op de kaart komt, behalve metingen.

    Returns:
        (aantal, enkelvoud, meervoud) voor putinspecties, reinigingen, kolken,
        aansluitleidingen en overige activiteiten, in die volgorde.
    """
    counts = [
        (sum(rf.other_activities.get(t, 0) for t in tags), one, many)
        for one, many, tags in _NOT_SHOWN
    ]
    connections = sum(1 for insp in rf.inspections if insp.is_connection)
    counts.append((connections, "aansluitleiding", "aansluitleidingen"))
    others = sum(
        n for tag, n in rf.other_activities.items() if tag not in _KNOWN_ACTIVITIES
    )
    counts.append((others, "overige activiteit", "overige activiteiten"))
    return counts


CODE_SOURCE = "Omschrijving: GWSW 1.7.0, Stichting RIONED"


def _code_rows() -> list[dict[str, str]]:
    path = Path(__file__).with_name("codes.csv")
    with path.open(encoding="utf-8", newline="") as fh:
        return [
            {key: value.strip() for key, value in row.items()}
            for row in csv.DictReader(fh)
        ]


def known_codes() -> set[str]:
    """De bekende leidingcodes uit `codes.csv` naast deze module."""
    return {row["code"] for row in _code_rows() if row["code"]}


def code_descriptions() -> dict[str, str]:
    """Korte omschrijving per code: de conceptnaam uit het GWSW 1.7.0
    (data.gwsw.nl), zonder het achtervoegsel " (waarneming)". Codes die niet in het
    GWSW staan, ontbreken."""
    return {
        row["code"]: row["omschrijving"] for row in _code_rows() if row["omschrijving"]
    }


def check_codes(rf: RibxFile, codes: set[str]) -> list[Finding]:
    """Onbekende hoofdcode: één bevinding per code per inspectie."""
    findings = []
    for insp in rf.inspections:
        unknown: dict[str, int] = {}
        for obs in insp.observations:
            if obs.code not in codes:
                unknown[obs.code] = unknown.get(obs.code, 0) + 1
        for code, count in unknown.items():
            label = code or "(geen code)"
            message = f"{label} staat niet in de lijst van leidingcodes ({count} keer)"
            findings.append(_finding(ERROR, "Onbekende hoofdcode", insp, message))
    return findings


def check_continuous(rf: RibxFile) -> list[Finding]:
    """Doorlopend niet afgesloten: een Ann of Cnn zonder latere Bnn."""
    findings = []
    for insp in rf.inspections:
        open_: dict[str, float | None] = {}
        for obs in insp.observations:
            match = _CONTINUOUS.fullmatch(obs.continuous or "")
            if not match:
                continue
            kind, number = match.groups()
            if kind == "B":
                open_.pop(number, None)
            else:
                open_.setdefault(number, obs.distance)
        for number, distance in open_.items():
            where = (
                f"op {dutch_number(distance)} m"
                if distance is not None
                else "zonder afstand"
            )
            message = (
                f"doorlopende waarneming {int(number)} begint {where} "
                "en wordt niet afgesloten"
            )
            findings.append(
                _finding(ERROR, "Doorlopend niet afgesloten", insp, message)
            )
    return findings


def _is_rd(srs_name: str) -> bool:
    """Waar als de naam RD aanduidt, ook als EPSG-code of URN."""
    return "28992" in srs_name or srs_name.strip().lower() in _RD_NAMES


def _file_notice(check: str, message: str) -> Finding:
    return Finding(NOTICE, check, None, None, message)


def check_file(rf: RibxFile) -> list[Finding]:
    """Meldingen over het bestand: versie, tekenset, lege velden, dubbele leidingen,
    een ontbrekend coördinatenstelsel en wat niet getoond wordt. Een ander stelsel dan
    RD is een waarschuwing."""
    findings = []
    if rf.version != _VERSION:
        version = rf.version or "geen versie in de kop"
        message = f"{version}; de controle volgt 1.5.1"
        findings.append(_file_notice("Andere versie of tekenset", message))
    if rf.encoding.replace("_", "-") not in ("utf-8", "utf8"):
        message = f"tekenset {rf.encoding}; de specificatie vraagt UTF-8"
        findings.append(_file_notice("Andere versie of tekenset", message))
    seen: dict[object, int] = {}
    for insp in rf.inspections:
        if insp.empty_fields:
            fields = ", ".join(dict.fromkeys(insp.empty_fields))
            findings.append(
                _finding(NOTICE, "Leeg veld", insp, f"lege velden: {fields}")
            )
        key = insp.pipe_ref or (insp.node1, insp.node2)
        if key in seen:
            message = f"dezelfde leiding als inspectie {seen[key]}"
            findings.append(
                _finding(NOTICE, "Twee inspecties van één leiding", insp, message)
            )
        else:
            seen[key] = insp.number
    read_as = "de coördinaten zijn gelezen als RD (EPSG:28992)"
    if "" in rf.srs_names:
        message = f"srsName (leeg); {read_as}"
        findings.append(_file_notice("Ander coördinatenstelsel", message))
    others = sorted(name for name in rf.srs_names if name and not _is_rd(name))
    if others:
        message = (
            f"srsName {', '.join(others)}; {read_as}, kijk of de leidingen op de "
            "goede plek liggen"
        )
        findings.append(
            Finding(WARNING, "Ander coördinatenstelsel", None, None, message)
        )
    measurements = sum(insp.measurements for insp in rf.inspections)
    parts = [plural(measurements, "meting", "metingen")] if measurements else []
    parts += [plural(n, one, many) for n, one, many in not_shown_counts(rf) if n]
    if parts:
        findings.append(
            _file_notice("Niet getoond", f"{', '.join(parts)} niet getoond")
        )
    return findings


def run_checks(
    rf: RibxFile,
    files: dict[str, Path],
    lines: dict[int, Line | None],
    pdok_note: str | None = None,
    municipality_notes: list[str] | None = None,
) -> list[Finding]:
    """Alle controles, gesorteerd op fout, waarschuwing, melding en dan inspectie.

    Args:
        rf: Het ingelezen bestand.
        files: Bestanden naast de RibX (zie `build_file_index`).
        lines: Ligging per inspectienummer, None zonder ligging.
        pdok_note: Waarom PDOK niet gebruikt kon worden, als dat zo is.
        municipality_notes: Meldingen over een AAM die in PDOK geen gemeente is.
    """
    findings = (
        check_files(rf, files)
        + check_location(rf, lines)
        + check_start(rf)
        + check_length(rf, lines)
        + check_codes(rf, known_codes())
        + check_continuous(rf)
        + check_file(rf)
    )
    if pdok_note:
        findings.append(_file_notice("PDOK niet gebruikt", pdok_note))
    for note in municipality_notes or []:
        findings.append(_file_notice("Gemeente niet in PDOK", note))
    return sorted(
        findings,
        key=lambda f: (_SEVERITY_ORDER.get(f.severity, 3), f.inspection or 0),
    )


def pipe_status(findings: list[Finding], number: int) -> str:
    """Status van een leiding: 'fout', 'waarschuwing' of 'in orde'; meldingen tellen
    niet."""
    severities = {f.severity for f in findings if f.inspection == number}
    if ERROR in severities:
        return ERROR
    if WARNING in severities:
        return WARNING
    return "in orde"
