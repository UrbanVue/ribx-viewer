"""Het model van een RibX-bestand: inspecties, waarnemingen en bevindingen."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

Line = list[tuple[float, float]]


@dataclass
class Observation:
    """Een waarneming (`ZC`) in een leidinginspectie.

    Attributes:
        index: Volgnummer binnen de inspectie, vanaf 0, metingen (BXA) niet meegeteld.
        code: Hoofdcode (veld A).
        char1, char2, char3: Kenmerk 1 t/m 3 (velden B, C, O).
        quant1, quant2: Maat 1 en 2 (velden D, E), als ruwe tekst.
        remark: Opmerking (veld F).
        clock1, clock2: Klokstand (velden G, H).
        distance: Afstand in meters (veld I), vanaf het startpunt AAB.
        continuous: Doorlopend (veld J), bijvoorbeeld A1, B1 of C1.
        joint: Verbinding (veld K).
        photo: Fotobestand (veld M), alleen de naam.
        video: Filmbestand uit veld N, alleen de naam; staat in N alleen een
            tellerstand, dan de film van de leiding (ABS).
        video_time: Tellerstand uit veld N.
        source: "rio" als RIO de waarneming toevoegde, anders "inspector".
        until: Afstand waar een doorlopende waarneming eindigt.
    """

    index: int
    code: str
    char1: str | None = None
    char2: str | None = None
    char3: str | None = None
    quant1: str | None = None
    quant2: str | None = None
    remark: str | None = None
    clock1: str | None = None
    clock2: str | None = None
    distance: float | None = None
    continuous: str | None = None
    joint: str | None = None
    photo: str | None = None
    video: str | None = None
    video_time: str | None = None
    source: str = "inspector"
    until: float | None = None


@dataclass
class Inspection:
    """Een leidinginspectie (`ZB_A`).

    Attributes:
        number: Volgorde van de `ZB_A` in het bestand, vanaf 1.
        pipe_ref: Leiding (AAA).
        start_node: Startpunt van de inspectie (AAB); daar is de afstand 0.
        node1, node2: Begin- en eindput (AAD, AAF).
        node1_xy, node2_xy: Coördinaten van de putten (AAE, AAG).
        curve: Ligging van de leiding (AXY); mag leeg zijn of één punt hebben.
        expected_length: Verwachte lengte (ABQ).
        video_file: Filmbestand (ABS), alleen de naam.
        bob1, bob2: Binnenonderkant buis bij begin en eind (AXG, AXH).
        authority: Bevoegde instantie (AAM).
        is_connection: Waar bij een aansluitleiding (AAT of AAV aanwezig).
        header: Alle kopvelden met tekst.
        observations: Waarnemingen, zonder metingen.
        measurements: Aantal metingen (BXA).
        empty_fields: Lege velden in kop en waarnemingen.
    """

    number: int
    pipe_ref: str | None = None
    start_node: str | None = None
    node1: str | None = None
    node2: str | None = None
    node1_xy: tuple[float, float] | None = None
    node2_xy: tuple[float, float] | None = None
    curve: Line = field(default_factory=list)
    expected_length: float | None = None
    video_file: str | None = None
    bob1: float | None = None
    bob2: float | None = None
    authority: str | None = None
    is_connection: bool = False
    header: dict[str, str] = field(default_factory=dict)
    observations: list[Observation] = field(default_factory=list)
    measurements: int = 0
    empty_fields: list[str] = field(default_factory=list)


@dataclass
class RibxFile:
    """Een ingelezen RibX-bestand.

    Attributes:
        path: Pad van het bestand.
        version: Versie uit de kop (A6), bijvoorbeeld "RIBX 1.5.1".
        encoding: Tekenset uit de XML-declaratie, in kleine letters.
        inspections: De leidinginspecties.
        other_activities: Aantal andere activiteiten per soort, bijvoorbeeld
            {"ZB_C": 2}.
        srs_names: Elk gezien `srsName`, "" voor een geometrie zonder.
    """

    path: Path
    version: str | None = None
    encoding: str = "utf-8"
    inspections: list[Inspection] = field(default_factory=list)
    other_activities: dict[str, int] = field(default_factory=dict)
    srs_names: set[str] = field(default_factory=set)


@dataclass(frozen=True)
class Finding:
    """Een bevinding van de controle.

    Attributes:
        severity: "fout", "waarschuwing" of "melding".
        check: Naam van de controle.
        inspection: Nummer van de inspectie, None voor het hele bestand.
        pipe_ref: Leiding, None voor het hele bestand.
        message: Uitleg voor de gebruiker.
    """

    severity: str
    check: str
    inspection: int | None
    pipe_ref: str | None
    message: str
