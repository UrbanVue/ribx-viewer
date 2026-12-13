"""Tests voor het opzoeken van putten en leidingen in PDOK, met een nep-fetch."""

from __future__ import annotations

import pytest

from ribx_viewer.core.geometry import line_length
from ribx_viewer.core.model import Inspection
from ribx_viewer.core.pdok import (
    PdokError,
    PdokPlace,
    choose_location,
    find_manholes,
    locate,
    municipality,
    pipe_between,
)

DATASET = "https://apps.gwsw.nl/item_config?dataset={}"


def _manhole(name, x, y, z, city):
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [x, y, z]},
        "properties": {"naam": name, "dataset": DATASET.format(city)},
    }


def _pipe(start, end, coords):
    return {
        "type": "Feature",
        "geometry": {"type": "LineString", "coordinates": coords},
        "properties": {"beginpunt": start, "eindpunt": end},
    }


class FakeFetch:
    """Antwoordt op het eerste stuk tekst dat in de URL voorkomt; onthoudt de URL's."""

    def __init__(self, answers: dict[str, list[dict]]):
        self.answers = answers
        self.urls: list[str] = []

    def __call__(self, url: str) -> dict:
        self.urls.append(url)
        for part, features in self.answers.items():
            if part in url:
                return {"type": "FeatureCollection", "features": features}
        return {"type": "FeatureCollection", "features": []}


def test_municipality():
    assert municipality(Inspection(number=1, authority="Gemeente Zwolle")) == "Zwolle"
    assert municipality(Inspection(number=1, authority="Zwolle")) == "Zwolle"
    assert municipality(Inspection(number=1)) is None


def test_find_manholes():
    fetch = FakeFetch({"naam=P1": [_manhole("P1", 1.0, 2.0, -1.5, "Zwolle")]})
    found = find_manholes(["P1", "P 1", "P1"], fetch)
    assert found["P1"] == [PdokPlace(1.0, 2.0, -1.5, "Zwolle")]
    assert found["P 1"] == []
    assert len(fetch.urls) == 1
    assert "beheerput" in fetch.urls[0]


def test_choose_by_municipality_then_bob():
    candidates = {
        "P1": [
            PdokPlace(1.0, 1.0, None, "Rijswijk"),
            PdokPlace(2.0, 2.0, None, "Zwolle"),
        ],
        "P2": [
            PdokPlace(10.0, 10.0, -1.64, "Zwolle"),
            PdokPlace(20.0, 20.0, -2.10, "Zwolle"),
        ],
    }
    places, _ = choose_location("P1", "P2", None, -1.64, None, candidates, "Zwolle")
    assert places == {"P1": (2.0, 2.0), "P2": (10.0, 10.0)}


def test_pipe_between_reversed():
    coords = [[30.0, 40.0], [15.0, 25.0], [0.0, 0.0]]
    fetch = FakeFetch({"beheerleiding": [_pipe("P2", "P1", coords)]})
    line = pipe_between(("P1", (0.0, 0.0)), ("P2", (30.0, 40.0)), fetch)
    assert line == [(0.0, 0.0), (15.0, 25.0), (30.0, 40.0)]
    assert "bbox-crs" in fetch.urls[0]


def test_locate_two_manholes():
    fetch = FakeFetch(
        {
            "naam=P10": [_manhole("P10", 203026.55, 503017.65, -1.64, "Zwolle")],
            "naam=P11": [_manhole("P11", 203000.0, 503000.0, -1.69, "Zwolle")],
        }
    )
    insp = Inspection(
        number=1,
        node1="P10",
        node2="P11",
        start_node="P10",
        authority="Gemeente Zwolle",
        bob1=-1.64,
        bob2=-1.69,
    )
    lines, notes = locate([insp], fetch)
    assert lines == {1: [(203026.55, 503017.65), (203000.0, 503000.0)]}
    assert line_length(lines[1]) == pytest.approx(31.88, abs=0.01)
    assert notes == []


def test_locate_pdok_error():
    def broken(url: str) -> dict:
        raise PdokError("time-out")

    insp = Inspection(number=1, node1="P1", node2="P2")
    with pytest.raises(PdokError):
        locate([insp], broken)


ZWOLLE = (203000.0, 503000.0)
AMERSFOORT = (155000.0, 463000.0)


def _place(xy, city, dx=0.0):
    return PdokPlace(xy[0] + dx, xy[1], None, city)


def test_without_municipality_places_must_share_dataset():
    candidates = {
        "P1": [_place(ZWOLLE, "Zwolle")],
        "P2": [_place(AMERSFOORT, "Amersfoort")],
    }
    places, warnings = choose_location("P1", "P2", None, None, None, candidates, None)
    assert len(places) < 2
    assert warnings


def test_without_municipality_two_cities_is_ambiguous():
    candidates = {
        "P1": [_place(ZWOLLE, "Zwolle"), _place(AMERSFOORT, "Amersfoort")],
        "P2": [_place(ZWOLLE, "Zwolle", 36.0), _place(AMERSFOORT, "Amersfoort", 31.0)],
    }
    places, _ = choose_location("P1", "P2", None, None, 30.0, candidates, None)
    assert len(places) < 2


def test_distance_must_fit_length():
    candidates = {
        "P1": [_place(ZWOLLE, "Zwolle")],
        "P2": [_place(ZWOLLE, "Zwolle", 3000.0)],
    }
    places, _ = choose_location("P1", "P2", None, None, 30.0, candidates, "Zwolle")
    assert len(places) < 2


def test_far_apart_without_length_rejected():
    candidates = {
        "P1": [_place(ZWOLLE, "Zwolle")],
        "P2": [_place(ZWOLLE, "Zwolle", 700.0)],
    }
    places, _ = choose_location("P1", "P2", None, None, None, candidates, "Zwolle")
    assert len(places) < 2
    near = {"P1": candidates["P1"], "P2": [_place(ZWOLLE, "Zwolle", 40.0)]}
    places, _ = choose_location("P1", "P2", None, None, None, near, "Zwolle")
    assert len(places) == 2


def test_locate_keeps_partial_on_error():
    answers = {
        "naam=P1": [_manhole("P1", 1000.0, 400000.0, None, "Zwolle")],
        "naam=P2": [_manhole("P2", 1030.0, 400040.0, None, "Zwolle")],
    }
    fake = FakeFetch(answers)

    def failing(url: str) -> dict:
        if "naam=P3" in url:
            raise PdokError("te veel verzoeken")
        return fake(url)

    first = Inspection(number=1, node1="P1", node2="P2")
    second = Inspection(number=2, node1="P3", node2="P4")
    with pytest.raises(PdokError) as caught:
        locate([first, second], failing)
    assert caught.value.partial == {1: [(1000.0, 400000.0), (1030.0, 400040.0)]}


def _same_names(*cities):
    """Putten G1 en G2, 50 m uit elkaar, in elk van de gegeven datasets."""
    answers = {}
    for name, dx, dy in (("G1", 0.0, 0.0), ("G2", 30.0, 40.0)):
        answers[f"naam={name}"] = [
            _manhole(name, xy[0] + dx, xy[1] + dy, None, city)
            for city, xy in (("Zwolle", ZWOLLE), ("Amersfoort", AMERSFOORT))
            if city in cities
        ]
    return FakeFetch(answers)


def test_locate_uses_aan_when_aam_is_not_a_municipality_in_pdok():
    # AAM is hier de opdrachtgever, AAN de plaats; zonder gemeente zijn er twee paren
    insp = Inspection(
        number=1,
        node1="G1",
        node2="G2",
        authority="Aannemer Voorbeeld bv",
        expected_length=50.0,
        header={"AAM": "Aannemer Voorbeeld bv", "AAN": "Zwolle"},
    )
    lines, notes = locate([insp], _same_names("Zwolle", "Amersfoort"))
    assert lines == {1: [ZWOLLE, (ZWOLLE[0] + 30.0, ZWOLLE[1] + 40.0)]}
    assert notes == [
        "AAM 'Aannemer Voorbeeld bv' komt in PDOK niet voor als gemeente; "
        "gezocht in Zwolle (AAN)"
    ]


def test_locate_never_picks_another_city_for_an_unknown_municipality():
    # Zwolle staat niet in PDOK; het enige passende paar ligt in Amersfoort
    insp = Inspection(
        number=1,
        node1="G1",
        node2="G2",
        authority="Gemeente Zwolle",
        expected_length=50.0,
        header={"AAM": "Gemeente Zwolle", "AAN": "Wijk Noord"},
    )
    lines, notes = locate([insp], _same_names("Amersfoort"))
    assert lines == {}
    assert notes == [
        "AAM 'Gemeente Zwolle' komt in PDOK niet voor als gemeente; "
        "geen putten gekozen"
    ]
