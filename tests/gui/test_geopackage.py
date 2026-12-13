"""Tests voor het schrijven van het GeoPackage."""

from __future__ import annotations

from pathlib import Path

import pytest

from ribx_viewer.core.model import Finding, Inspection, Observation, RibxFile

P1 = (100000.0, 450000.0)
P2 = (100030.0, 450040.0)


def _layer(gpkg: Path, name: str):
    from qgis.core import QgsVectorLayer

    layer = QgsVectorLayer(f"{gpkg}|layername={name}", name, "ogr")
    assert layer.isValid(), name
    return layer


def _features(gpkg: Path, name: str):
    return list(_layer(gpkg, name).getFeatures())


def _rf(tmp_path) -> RibxFile:
    first = Inspection(
        number=1,
        pipe_ref="L1",
        node1="P1",
        node2="P2",
        start_node="P1",
        node1_xy=P1,
        node2_xy=P2,
        header={"ABF": "2023-10-12"},
        observations=[
            Observation(index=0, code="BAB", distance=10.0, photo="a.jpg"),
            Observation(
                index=1, code="BBC", distance=20.0, photo="b.jpg", source="rio"
            ),
        ],
    )
    second = Inspection(
        number=2,
        pipe_ref="L2",
        node1="P3",
        node2="P4",
        start_node="P3",
        observations=[Observation(index=0, code="BAF", distance=1.0)],
    )
    return RibxFile(path=tmp_path / "x.ribx", inspections=[first, second])


def _write(tmp_path, rf=None, lines=None, sources=None, files=None, findings=None):
    from ribx_viewer.gui.geopackage import write_geopackage

    rf = rf or _rf(tmp_path)
    out = tmp_path / "x.gpkg"
    write_geopackage(
        rf,
        {1: [P1, P2], 2: None} if lines is None else lines,
        {1: "ribx"} if sources is None else sources,
        {"a.jpg": tmp_path / "a.jpg"} if files is None else files,
        findings or [],
        out,
    )
    return out


def test_layers_and_counts(qgis_app, tmp_path):
    findings = [
        Finding("fout", "Leiding zonder ligging", 2, "L2", "geen ligging"),
        Finding("melding", "Niet getoond", None, None, "1 meting niet getoond"),
    ]
    gpkg = _write(tmp_path, findings=findings)
    assert len(_features(gpkg, "leidingen")) == 1
    assert len(_features(gpkg, "putten")) == 2
    observations = _features(gpkg, "waarnemingen")
    assert len(observations) == 3
    assert sum(1 for f in observations if f.geometry().isEmpty()) == 1
    assert len(_features(gpkg, "controle")) == 2
    for name in ("leidingen", "putten", "waarnemingen"):
        assert _layer(gpkg, name).crs().authid() == "EPSG:28992"


def test_observation_position(qgis_app, tmp_path):
    gpkg = _write(tmp_path)
    point = (
        next(f for f in _features(gpkg, "waarnemingen") if f["code"] == "BAB")
        .geometry()
        .asPoint()
    )
    assert (point.x(), point.y()) == pytest.approx((100006.0, 450008.0))

    rf = _rf(tmp_path)
    rf.inspections[0].start_node = "P2"
    gpkg = _write(tmp_path, rf=rf)
    point = (
        next(f for f in _features(gpkg, "waarnemingen") if f["code"] == "BAB")
        .geometry()
        .asPoint()
    )
    assert (point.x(), point.y()) == pytest.approx((100024.0, 450032.0))


def test_status_and_source(qgis_app, tmp_path):
    findings = [Finding("fout", "Foto ontbreekt", 1, "L1", "b.jpg niet gevonden")]
    gpkg = _write(tmp_path, sources={1: "pdok"}, findings=findings)
    pipe = _features(gpkg, "leidingen")[0]
    assert pipe["status"] == "fout"
    assert pipe["location_source"] == "pdok"
    assert pipe["date"] == "2023-10-12"
    assert pipe["length_m"] == pytest.approx(50.0)
    by_code = {f["code"]: f for f in _features(gpkg, "waarnemingen")}
    assert by_code["BAB"]["photo_path"] == str(tmp_path / "a.jpg")
    assert not by_code["BBC"]["photo_path"]
    assert by_code["BBC"]["source"] == "rio"
    assert by_code["BBC"]["grp"] == "BB"


def test_overwrite(qgis_app, tmp_path):
    _write(tmp_path)
    gpkg = _write(tmp_path)
    assert len(_features(gpkg, "leidingen")) == 1
    assert len(_features(gpkg, "waarnemingen")) == 3


def test_long_text_kept(qgis_app, tmp_path):
    rf = _rf(tmp_path)
    rf.inspections[0].observations[0].remark = "x" * 300
    findings = [
        Finding("melding", "Leeg veld", 1, "L1", "y" * 500),
        Finding("fout", "Leiding zonder ligging", 2, "L2", "kort"),
    ]
    gpkg = _write(tmp_path, rf=rf, findings=findings)
    observations = _features(gpkg, "waarnemingen")
    assert len(observations) == 3
    assert max(len(f["remark"] or "") for f in observations) == 300
    assert len(_features(gpkg, "controle")) == 2
