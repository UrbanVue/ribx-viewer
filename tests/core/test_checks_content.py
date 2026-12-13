"""Tests voor de controles op codes, doorlopende waarnemingen en het bestand."""

from __future__ import annotations

from pathlib import Path

from ribx_viewer.core.checks import (
    check_codes,
    check_continuous,
    check_file,
    code_descriptions,
    known_codes,
    pipe_status,
    run_checks,
)
from ribx_viewer.core.model import Finding, Inspection, Observation, RibxFile

P1 = (100000.0, 450000.0)
P2 = (100030.0, 450040.0)


def _insp(number=1, observations=(), **kwargs) -> Inspection:
    values = {
        "pipe_ref": f"L{number}",
        "node1": "P1",
        "node2": "P2",
        "start_node": "P1",
        "node1_xy": P1,
        "node2_xy": P2,
    }
    values.update(kwargs)
    return Inspection(number=number, observations=list(observations), **values)


def _obs(code="BAB", **kwargs) -> Observation:
    return Observation(index=0, code=code, **kwargs)


def _rf(*inspections, **kwargs) -> RibxFile:
    values = {"version": "RIBX 1.5.1", "encoding": "utf-8"}
    values.update(kwargs)
    return RibxFile(path=Path("/tmp/x.ribx"), inspections=list(inspections), **values)


def _by_check(findings, check):
    return [f for f in findings if f.check == check]


def test_codes_csv():
    codes = known_codes()
    assert len(codes) == 37
    assert {"BAA", "BDG", "BXA"} <= codes


def test_code_descriptions_from_gwsw():
    names = code_descriptions()
    assert names["BAA"] == "Deformatie"
    assert names["BAD"] == "Defecte stenen of defect metselwerk"
    assert names["BBA"] == "Wortels"
    assert names["BBG"] == "Exfiltratie"
    assert names["BCA"] == "Aansluiting"
    assert names["BDG"] == "Verlies van beeld"
    assert set(names) == known_codes() - {"BXA"}
    assert all(name and "(waarneming)" not in name for name in names.values())


def test_unknown_code():
    insp = _insp(observations=[_obs("BZZ"), _obs("BAB"), _obs("BZZ")])
    findings = check_codes(_rf(insp), known_codes())
    assert [(f.check, f.severity, f.inspection) for f in findings] == [
        ("Onbekende hoofdcode", "fout", 1)
    ]
    assert "BZZ" in findings[0].message


def test_continuous_not_closed():
    insp = _insp(
        observations=[
            _obs("BAF", distance=0.4, continuous="A1"),
            _obs("BAF", distance=5.0, continuous="B1"),
            _obs("BBA", distance=8.8, continuous="A3"),
        ]
    )
    findings = check_continuous(_rf(insp))
    assert findings == [
        Finding(
            "fout",
            "Doorlopend niet afgesloten",
            1,
            "L1",
            "doorlopende waarneming 3 begint op 8,8 m en wordt niet afgesloten",
        )
    ]


def test_file_notices():
    first = _insp(1, empty_fields=["AAJ"], measurements=158)
    second = _insp(2)
    second.pipe_ref = "L1"
    rf = _rf(
        first,
        second,
        version="RIBX 1.3",
        encoding="iso-8859-1",
        srs_names={"Netherlands-RD", ""},
        other_activities={"ZB_C": 1},
    )
    findings = check_file(rf)
    assert {f.severity for f in findings} == {"melding"}
    versions = [f.message for f in _by_check(findings, "Andere versie of tekenset")]
    assert versions == [
        "RIBX 1.3; de controle volgt 1.5.1",
        "tekenset iso-8859-1; de specificatie vraagt UTF-8",
    ]
    assert len(_by_check(findings, "Leeg veld")) == 1
    assert "AAJ" in _by_check(findings, "Leeg veld")[0].message
    assert len(_by_check(findings, "Twee inspecties van één leiding")) == 1
    assert len(_by_check(findings, "Ander coördinatenstelsel")) == 1
    not_shown = _by_check(findings, "Niet getoond")
    assert [f.message for f in not_shown] == [
        "158 metingen, 1 putinspectie niet getoond"
    ]


def test_file_without_notices():
    assert check_file(_rf(_insp(), srs_names={"Netherlands-RD"})) == []


def test_rd_under_another_name_is_no_finding():
    names = {
        "EPSG:28992",
        "urn:ogc:def:crs:EPSG::28992",
        "http://www.opengis.net/def/crs/EPSG/0/28992",
        "RD_New",
        "Amersfoort / RD New",
    }
    assert check_file(_rf(_insp(), srs_names=names)) == []


def test_other_crs_is_warning():
    findings = check_file(_rf(_insp(), srs_names={"Netherlands-RD", "EPSG:4326"}))
    assert [(f.severity, f.check, f.message) for f in findings] == [
        (
            "waarschuwing",
            "Ander coördinatenstelsel",
            "srsName EPSG:4326; de coördinaten zijn gelezen als RD (EPSG:28992), "
            "kijk of de leidingen op de goede plek liggen",
        )
    ]


def test_missing_crs_name_stays_notice():
    findings = check_file(_rf(_insp(), srs_names={"Netherlands-RD", ""}))
    assert [(f.severity, f.check, f.message) for f in findings] == [
        (
            "melding",
            "Ander coördinatenstelsel",
            "srsName (leeg); de coördinaten zijn gelezen als RD (EPSG:28992)",
        )
    ]


def test_run_checks_order_and_pdok_note():
    insp = _insp(
        observations=[_obs("BZZ"), _obs("BCD", quant1="P9", distance=0.0)],
        empty_fields=["AAJ"],
    )
    findings = run_checks(
        _rf(insp), {}, {1: [P1, P2]}, pdok_note="PDOK niet bereikbaar: time-out"
    )
    order = {"fout": 0, "waarschuwing": 1, "melding": 2}
    ranks = [order[f.severity] for f in findings]
    assert ranks == sorted(ranks)
    assert {"fout", "waarschuwing", "melding"} == {f.severity for f in findings}
    notes = _by_check(findings, "PDOK niet gebruikt")
    assert [(f.severity, f.message) for f in notes] == [
        ("melding", "PDOK niet bereikbaar: time-out")
    ]


def test_pipe_status():
    findings = [
        Finding("waarschuwing", "X", 1, "L1", ""),
        Finding("fout", "Y", 1, "L1", ""),
        Finding("waarschuwing", "X", 2, "L2", ""),
        Finding("melding", "Z", 3, "L3", ""),
    ]
    assert pipe_status(findings, 1) == "fout"
    assert pipe_status(findings, 2) == "waarschuwing"
    assert pipe_status(findings, 3) == "in orde"
    assert pipe_status([], 1) == "in orde"
