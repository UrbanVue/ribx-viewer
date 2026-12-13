"""Tests voor het lezen van de waarnemingen (`ZC`)."""

from __future__ import annotations

import pytest

from helpers import ribx, write, zb_a
from ribx_viewer.core.reader import read_ribx


def _inspection(tmp_path, zcs):
    return read_ribx(write(tmp_path, ribx(zb_a(zcs=zcs)))).inspections[0]


def test_observation_fields(tmp_path):
    zc = {
        "A": "BAF",
        "B": "D",
        "C": "B",
        "D": "10",
        "E": "5",
        "F": "tekst",
        "G": "08",
        "H": "04",
        "I": "4.60",
        "J": "A2",
        "K": "A",
        "M": "x_1.jpg",
        "N": "x.ipf|00:00:30",
        "O": "A",
    }
    obs = _inspection(tmp_path, [zc]).observations[0]
    assert obs.index == 0
    assert obs.code == "BAF"
    assert (obs.char1, obs.char2, obs.char3) == ("D", "B", "A")
    assert (obs.quant1, obs.quant2) == ("10", "5")
    assert obs.remark == "tekst"
    assert (obs.clock1, obs.clock2) == ("08", "04")
    assert obs.distance == 4.6
    assert obs.continuous == "A2"
    assert obs.joint == "A"
    assert obs.photo == "x_1.jpg"
    assert obs.video == "x.ipf"
    assert obs.video_time == "00:00:30"
    assert obs.source == "inspector"


def test_measurements_counted_not_kept(tmp_path):
    zcs = [{"A": "BXA", "I": str(i)} for i in range(3)] + [{"A": "BAB", "I": "2"}]
    insp = _inspection(tmp_path, zcs)
    assert [o.code for o in insp.observations] == ["BAB"]
    assert insp.observations[0].index == 0
    assert insp.measurements == 3


def test_source_rio(tmp_path):
    zcs = [
        {"A": "BAB", "F": "Toegevoegd met RIO"},
        {"A": "BAB", "F": "Toegevoegd met RIO: memo"},
        {"A": "BAB", "F": "overzichtsfoto"},
        {"A": "BAB"},
    ]
    sources = [o.source for o in _inspection(tmp_path, zcs).observations]
    assert sources == ["rio", "rio", "inspector", "inspector"]


def test_names_without_path(tmp_path):
    zcs = [
        {"A": "BAB", "M": "..\\foto\\123.JPG", "N": "C:\\v\\a.mpg|00:01:02"},
        {"A": "BAB", "N": "a.mpg"},
    ]
    first, second = _inspection(tmp_path, zcs).observations
    assert first.photo == "123.JPG"
    assert first.video == "a.mpg"
    assert first.video_time == "00:01:02"
    assert second.video == "a.mpg"
    assert second.video_time is None


def test_lenient_distance(tmp_path):
    zcs = [{"A": "BAB", "I": value} for value in ("4,60", "abc", "1e999")]
    distances = [o.distance for o in _inspection(tmp_path, zcs).observations]
    assert distances == [4.6, None, None]


def test_continuous_until(tmp_path):
    zcs = [
        {"A": "BAF", "I": "0.40", "J": "A1"},
        {"A": "BAB", "I": "3.00", "J": "A2"},
        {"A": "BAF", "I": "14.10", "J": "B1"},
    ]
    a1, a2, b1 = _inspection(tmp_path, zcs).observations
    assert a1.until == 14.1
    assert a2.until is None
    assert b1.until is None


def test_empty_zc_field_recorded(tmp_path):
    insp = _inspection(tmp_path, [{"A": "BAB", "B": ""}])
    assert "B" in insp.empty_fields


def test_counter_only_uses_inspection_film(tmp_path):
    from helpers import DEFAULT_FIELDS

    block = zb_a(
        fields=DEFAULT_FIELDS | {"ABS": "C:\\films\\L1.mpg"},
        zcs=[{"A": "BAB", "I": "1", "N": "00:02:30"}],
    )
    obs = read_ribx(write(tmp_path, ribx(block))).inspections[0].observations[0]
    assert obs.video == "L1.mpg"
    assert obs.video_time == "00:02:30"


@pytest.mark.parametrize("counter", ["0103", "00:04:10:12", "12.5"])
def test_other_counter_forms_use_inspection_film(tmp_path, counter):
    from helpers import DEFAULT_FIELDS

    block = zb_a(
        fields=DEFAULT_FIELDS | {"ABS": "C:\\films\\L1.mpg"},
        zcs=[{"A": "BAB", "I": "1", "N": counter}],
    )
    obs = read_ribx(write(tmp_path, ribx(block))).inspections[0].observations[0]
    assert obs.video == "L1.mpg"
    assert obs.video_time == counter


def test_counter_only_without_inspection_film(tmp_path):
    obs = _inspection(tmp_path, [{"A": "BAB", "I": "1", "N": "1:43"}]).observations[0]
    assert obs.video is None
    assert obs.video_time == "1:43"


def test_film_name_without_counter_stays_film(tmp_path):
    obs = _inspection(tmp_path, [{"A": "BAB", "I": "1", "N": "x.mpg"}]).observations[0]
    assert obs.video == "x.mpg"
    assert obs.video_time is None
