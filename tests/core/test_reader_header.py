"""Tests voor het lezen van de kop van een RibX."""

from __future__ import annotations

import pytest

from helpers import DEFAULT_FIELDS, ribx, write, zb_a
from ribx_viewer.core.reader import RibxError, read_ribx


def _read(tmp_path, *blocks, **kwargs):
    return read_ribx(write(tmp_path, ribx(*blocks, **kwargs)))


def test_version_and_encoding(tmp_path):
    rf = _read(tmp_path, zb_a(), version="RIBX 1.3", encoding="iso-8859-1")
    assert rf.version == "RIBX 1.3"
    assert rf.encoding == "iso-8859-1"


def test_bom_and_missing_declaration(tmp_path):
    assert _read(tmp_path, zb_a(), bom=True).encoding == "utf-8"
    assert _read(tmp_path, zb_a(), declaration=False).encoding == "utf-8"


def test_header_fields(tmp_path):
    fields = DEFAULT_FIELDS | {
        "ABQ": "47.94",
        "ABS": "C:\\video\\x1.ipf",
        "AXG": "-1.64",
        "AAJ": "Straat",
    }
    insp = _read(tmp_path, zb_a(fields=fields)).inspections[0]
    assert insp.number == 1
    assert insp.pipe_ref == "L1"
    assert insp.header["AAA"] == "L1"
    assert insp.start_node == "P1"
    assert insp.node1 == "P1"
    assert insp.node2 == "P2"
    assert insp.expected_length == 47.94
    assert insp.video_file == "x1.ipf"
    assert insp.bob1 == -1.64
    assert insp.bob2 is None
    assert insp.header["AAJ"] == "Straat"


def test_node_coordinates(tmp_path):
    insp = _read(tmp_path, zb_a()).inspections[0]
    assert insp.node1_xy == (100000.0, 450000.0)
    assert insp.node2_xy == (100030.0, 450040.0)


def test_curve_poslist_and_pos(tmp_path):
    points = [(1.0, 2.0), (3.0, 4.0), (5.0, 6.0)]
    as_list = _read(tmp_path, zb_a(curve=points)).inspections[0]
    as_pos = _read(tmp_path, zb_a(curve=points, curve_as_pos=True)).inspections[0]
    assert as_list.curve == points
    assert as_pos.curve == points


def test_bad_numbers_ignored(tmp_path):
    coords = {"AAE": "nan 450000", "AAG": "1e999 1"}
    insp = _read(tmp_path, zb_a(coords=coords, curve="1 2 3")).inspections[0]
    assert insp.node1_xy is None
    assert insp.node2_xy is None
    assert insp.curve == []


def test_other_activities_counted(tmp_path):
    rf = _read(tmp_path, zb_a(), other={"ZB_C": 2, "ZB_G": 1})
    assert rf.other_activities == {"ZB_C": 2, "ZB_G": 1}
    assert len(rf.inspections) == 1


def test_connection_pipe(tmp_path):
    insp = _read(tmp_path, zb_a(fields=DEFAULT_FIELDS | {"AAT": "P1"})).inspections[0]
    assert insp.is_connection is True
    assert _read(tmp_path, zb_a()).inspections[0].is_connection is False


def test_empty_header_field_recorded(tmp_path):
    insp = _read(tmp_path, zb_a(extra_xml="<AAJ/>")).inspections[0]
    assert "AAJ" in insp.empty_fields


def test_srs_names(tmp_path):
    rf = _read(tmp_path, zb_a(curve=[(1, 2), (3, 4)], curve_as_pos=True))
    assert rf.srs_names == {"Netherlands-RD", ""}


def test_not_a_ribx(tmp_path):
    path = write(tmp_path, b'<?xml version="1.0"?><INSPECTION><X/></INSPECTION>')
    with pytest.raises(RibxError, match="Geen RibX"):
        read_ribx(path)


def test_malformed_xml(tmp_path):
    data = ribx(zb_a())
    path = write(tmp_path, data[: len(data) // 2])
    with pytest.raises(RibxError, match="regel"):
        read_ribx(path)


def test_missing_file(tmp_path):
    with pytest.raises(RibxError, match="niet openen"):
        read_ribx(tmp_path / "bestaat-niet.ribx")


def test_strange_dimension(tmp_path):
    axy = (
        '<AXY><gml:LineString srsDimension="1">'
        "<gml:posList>1 2 3 4</gml:posList></gml:LineString></AXY>"
    )
    insp = _read(tmp_path, zb_a(extra_xml=axy)).inspections[0]
    assert insp.curve == [(1.0, 2.0), (3.0, 4.0)]


def test_empty_file(tmp_path):
    with pytest.raises(RibxError, match="leeg"):
        read_ribx(write(tmp_path, b""))


def test_too_large(tmp_path, monkeypatch):
    from ribx_viewer.core import reader

    monkeypatch.setattr(reader, "MAX_BYTES", 10)
    with pytest.raises(RibxError, match="500 MB"):
        read_ribx(write(tmp_path, ribx(zb_a())))


def _with_prolog(prolog: bytes) -> bytes:
    data = ribx(zb_a())
    declaration, _, rest = data.partition(b"\n")
    return declaration + b"\n" + prolog + b"\n" + rest


def test_doctype_refused(tmp_path):
    data = _with_prolog(b"<!DOCTYPE DATA>")
    with pytest.raises(RibxError, match="DOCTYPE"):
        read_ribx(write(tmp_path, data))


def test_entity_refused(tmp_path):
    data = _with_prolog(b'<!DOCTYPE DATA [<!ENTITY a "x">]>')
    with pytest.raises(RibxError, match="DOCTYPE"):
        read_ribx(write(tmp_path, data))


def test_comment_before_root_still_read(tmp_path):
    data = _with_prolog(b"<!-- gemaakt door een inspectieprogramma -->")
    assert len(read_ribx(write(tmp_path, data)).inspections) == 1


@pytest.mark.parametrize(
    "prolog",
    [b'<!-- <a --><!DOCTYPE DATA [<!ENTITY a "x">]>', b"<?x <a?><!DOCTYPE DATA>"],
)
def test_doctype_after_element_like_text_refused(tmp_path, prolog):
    with pytest.raises(RibxError, match="DOCTYPE"):
        read_ribx(write(tmp_path, _with_prolog(prolog)))


def test_comment_mentioning_doctype_still_read(tmp_path):
    data = _with_prolog(b"<!-- geen <!DOCTYPE hier -->")
    assert len(read_ribx(write(tmp_path, data)).inspections) == 1


def test_utf16_file_read(tmp_path):
    zcs = [{"A": "BAB", "I": "1", "F": "scheur bij één aansluiting"}]
    rf = _read(tmp_path, zb_a(zcs=zcs), encoding="utf-16")
    assert rf.inspections[0].observations[0].remark == "scheur bij één aansluiting"


@pytest.mark.parametrize("version", ["RIBX 1.3", "RIBX 1.5.1"])
def test_whole_file_both_versions(tmp_path, version):
    zcs = [{"A": "BAB", "I": "1,5", "M": "L1_1.jpg"}, {"A": "BBA", "I": "4"}]
    rf = _read(tmp_path, zb_a(zcs=zcs), zb_a(zcs=zcs[:1]), version=version)
    assert rf.version == version
    assert [len(insp.observations) for insp in rf.inspections] == [2, 1]
    assert rf.inspections[0].observations[0].distance == 1.5


def test_not_utf8_text(tmp_path):
    zcs = [{"A": "BAB", "I": "1", "F": "scheur bij één aansluiting"}]
    rf = _read(tmp_path, zb_a(zcs=zcs), encoding="iso-8859-1")
    assert rf.encoding == "iso-8859-1"
    assert rf.inspections[0].observations[0].remark == "scheur bij één aansluiting"
