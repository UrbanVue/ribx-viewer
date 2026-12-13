"""Tests voor de controles op bestanden, ligging, startpunt en lengte."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from ribx_viewer.core.checks import (
    build_file_index,
    check_files,
    check_length,
    check_location,
    check_start,
    dutch_number,
)
from ribx_viewer.core.model import Finding, Inspection, Observation, RibxFile

P1 = (100000.0, 450000.0)
P2 = (100030.0, 450040.0)
LINE = [P1, P2]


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


def _rf(*inspections) -> RibxFile:
    return RibxFile(path=Path("/tmp/x.ribx"), inspections=list(inspections))


def _checks(findings):
    return [f.check for f in findings]


def test_dutch_number():
    assert dutch_number(41.2) == "41,2"
    assert dutch_number(47.94) == "47,9"
    assert dutch_number(4739, 0) == "4.739"


def test_file_index(tmp_path):
    for rel in ("a/x.JPG", "a/sub/y.jpg", "a/sub/deeper/z.jpg", "extra/w.jpg"):
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
    index = build_file_index(tmp_path / "a", tmp_path / "extra")
    assert set(index) == {"x.jpg", "y.jpg", "w.jpg"}
    assert index["x.jpg"] == tmp_path / "a" / "x.JPG"


def test_photo_missing():
    insp = _insp(observations=[_obs(photo="a.JPG"), _obs(photo="b.jpg")])
    findings = check_files(_rf(insp), {"a.jpg": Path("/tmp/a.JPG")})
    assert findings == [
        Finding("fout", "Foto ontbreekt", 1, "L1", "b.jpg niet gevonden naast de RibX")
    ]


def test_video_missing_once():
    observations = [_obs(video="film.mpg", video_time=f"00:00:0{i}") for i in range(3)]
    insp = _insp(observations=observations, video_file="film.mpg")
    findings = check_files(_rf(insp), {})
    assert _checks(findings) == ["Film ontbreekt"]
    assert findings[0].severity == "fout"
    assert "film.mpg" in findings[0].message


def test_no_location():
    pipe = _insp(1)
    connection = _insp(2, is_connection=True)
    findings = check_location(_rf(pipe, connection), {1: None, 2: None})
    assert [(f.check, f.severity, f.inspection) for f in findings] == [
        ("Leiding zonder ligging", "fout", 1)
    ]


def test_outside_netherlands():
    insp = _insp(node1_xy=(0.0, 0.0))
    findings = check_location(_rf(insp), {1: [(0.0, 0.0), P2]})
    assert _checks(findings) == ["Coördinaat buiten Nederland"]
    assert findings[0].severity == "fout"


def test_same_place():
    insp = _insp(node2_xy=(P1[0] + 0.3, P1[1]))
    findings = check_location(_rf(insp), {1: None})
    same = [f for f in findings if f.check == "Begin- en eindput op dezelfde plek"]
    assert len(same) == 1
    assert same[0].severity == "waarschuwing"


def test_manhole_two_places():
    first = _insp(1)
    second = _insp(
        2,
        node1="P2",
        node2="P3",
        node1_xy=(P2[0] + 3.0, P2[1]),
        node2_xy=(100060.0, 450080.0),
    )
    third = _insp(
        3,
        node1="P2",
        node2="P4",
        node1_xy=(P2[0] + 3.0, P2[1]),
        node2_xy=(100090.0, 450120.0),
    )
    findings = check_location(_rf(first, second, third), {1: LINE, 2: LINE, 3: LINE})
    two = [f for f in findings if f.check == "Put op twee plekken"]
    assert len(two) == 1
    assert two[0].severity == "waarschuwing"
    assert "P2" in two[0].message


def test_start_conflict():
    bcd = _obs("BCD", quant1="P11", distance=0.0)
    insp = _insp(
        start_node="P10", node1="P10", node2="P11", observations=[bcd]
    )
    findings = check_start(_rf(insp))
    assert findings == [
        Finding(
            "waarschuwing",
            "Startpunt tegenstrijdig",
            1,
            "L1",
            "AAB = P10, beginknoop BCD noemt P11",
        )
    ]
    bcd_same = _obs("BCD", quant1="P10", distance=0.0)
    assert check_start(_rf(_insp(start_node="P10", observations=[bcd_same]))) == []


def test_length_short():
    short = _insp(expected_length=47.94, observations=[_obs(distance=41.2)])
    findings = check_length(_rf(short), {1: LINE})
    assert [(f.check, f.severity) for f in findings] == [
        ("Lengte niet gehaald", "waarschuwing")
    ]
    assert findings[0].message == "41,2 van 47,9 m (86 %), geen reden opgegeven"

    stopped = _insp(
        expected_length=47.94,
        observations=[
            _obs(distance=30.0),
            _obs("BDC", distance=41.2, remark="loopt vast"),
        ],
    )
    message = check_length(_rf(stopped), {1: LINE})[0].message
    assert message.endswith("afgebroken: loopt vast")

    enough = _insp(expected_length=47.94, observations=[_obs(distance=46.0)])
    assert check_length(_rf(enough), {1: LINE}) == []


def test_length_uses_end_node_and_line():
    insp = _insp(observations=[_obs("BCE", distance=20.0), _obs(distance=25.0)])
    findings = check_length(_rf(insp), {1: LINE})
    assert findings[0].message.startswith("20,0 van 50,0 m (40 %)")
    assert check_length(_rf(_insp(expected_length=47.94)), {1: None}) == []


def test_beyond_pipe():
    beyond = _insp(observations=[_obs(distance=52.0)])
    findings = check_length(_rf(beyond), {1: LINE})
    assert [(f.check, f.severity) for f in findings] == [
        ("Waarneming voorbij de leiding", "waarschuwing")
    ]
    near = _insp(observations=[_obs(distance=50.9)])
    assert check_length(_rf(near), {1: LINE}) == []


@pytest.mark.skipif(
    sys.platform == "win32", reason="chmod maakt een map op Windows niet onleesbaar"
)
def test_file_index_skips_unreadable_folder(tmp_path):
    import os

    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "x.jpg").write_bytes(b"")
    closed = tmp_path / "a" / "dicht"
    closed.mkdir()
    (closed / "y.jpg").write_bytes(b"")
    os.chmod(closed, 0)
    try:
        assert set(build_file_index(tmp_path / "a")) == {"x.jpg"}
    finally:
        os.chmod(closed, 0o700)


def test_photo_case_on_disk(tmp_path):
    from ribx_viewer.core.checks import build_file_index

    (tmp_path / "L04_1.jpg").write_bytes(b"")
    (tmp_path / "L04_2.JPG").write_bytes(b"")
    insp = _insp(observations=[_obs(photo="L04_1.JPG"), _obs(photo="l04_2.jpg")])
    assert check_files(_rf(insp), build_file_index(tmp_path)) == []
