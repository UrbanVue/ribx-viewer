"""Tests voor het laden in QGIS: voorbereiden, PDOK, schrijven, lagen en stijl."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pytest

from helpers import ribx, write, zb_a
from ribx_viewer.core.pdok import PdokError
from ribx_viewer.core.reader import RibxError


def _ribx(tmp_path, *blocks) -> Path:
    zcs = [{"A": "BAB", "I": "10", "M": "a.jpg"}, {"A": "BBC", "I": "20"}]
    return write(tmp_path, ribx(*(blocks or [zb_a(zcs=zcs)])), name="x.ribx")


def _load(tmp_path):
    from ribx_viewer.gui.loader import finish, gpkg_path, prepare

    path = _ribx(tmp_path)
    rf, lines, files = prepare(path, None)
    sources = {n: "ribx" for n, line in lines.items() if line}
    return finish(rf, lines, sources, files, None, gpkg_path(path))


def test_gpkg_path():
    from ribx_viewer.gui.loader import gpkg_path

    assert gpkg_path(Path("/a/rio~G.ribx")) == Path("/a/rio~G.gpkg")


def test_prepare_and_finish(qgis_app, tmp_path):
    from qgis.core import QgsVectorLayer

    result = _load(tmp_path)
    assert result.gpkg == tmp_path / "x.gpkg"
    assert result.gpkg.exists()
    for name in ("leidingen", "putten", "waarnemingen", "controle"):
        assert QgsVectorLayer(f"{result.gpkg}|layername={name}", name, "ogr").isValid()
    assert len(result.rf.inspections) == 1


@pytest.mark.skipif(
    sys.platform == "win32", reason="chmod maakt een map op Windows niet alleen-lezen"
)
def test_output_dir_readonly(tmp_path):
    from ribx_viewer.gui.loader import output_dir

    folder = tmp_path / "alleen-lezen"
    folder.mkdir()
    other = tmp_path / "ander"
    other.mkdir()
    ribx_file = folder / "x.ribx"
    assert output_dir(ribx_file, lambda: pytest.fail("niet vragen")) == folder
    os.chmod(folder, 0o500)
    try:
        asked = []
        assert output_dir(ribx_file, lambda: asked.append(1) or other) == other
        assert asked == [1]
        assert output_dir(ribx_file, lambda: None) is None
    finally:
        os.chmod(folder, 0o700)


def test_needs_pdok_and_error_becomes_note(tmp_path):
    from ribx_viewer.gui.loader import apply_pdok, needs_pdok, prepare

    same = {"AAE": (100000.0, 450000.0), "AAG": (100000.0, 450000.0)}
    connection = {"AAA": "L2", "AAB": "P1", "AAD": "P1", "AAF": "P3", "AAT": "P1"}
    path = _ribx(tmp_path, zb_a(coords=same), zb_a(fields=connection, coords={}))
    rf, lines, _ = prepare(path, None)
    assert [i.number for i in needs_pdok(rf, lines)] == [1]

    def broken(url: str) -> dict:
        raise PdokError("time-out")

    new_lines, sources, note, _ = apply_pdok(rf, lines, broken)
    assert new_lines == lines
    assert sources == {}
    assert note == "PDOK niet bereikbaar: time-out"


def test_apply_pdok_marks_source(tmp_path):
    from ribx_viewer.gui.loader import apply_pdok, prepare

    same = {"AAE": (100000.0, 450000.0), "AAG": (100000.0, 450000.0)}
    path = _ribx(tmp_path, zb_a(coords=same))
    rf, lines, _ = prepare(path, None)

    def fetch(url: str) -> dict:
        xy = [100000.0, 450000.0] if "naam=P1" in url else [100030.0, 450040.0]
        if "beheerput" not in url:
            return {"features": []}
        return {"features": [{"geometry": {"type": "Point", "coordinates": xy}}]}

    new_lines, sources, note, _ = apply_pdok(rf, lines, fetch)
    assert new_lines[1] == [(100000.0, 450000.0), (100030.0, 450040.0)]
    assert sources == {1: "pdok"}
    assert note is None


def test_error_message():
    from ribx_viewer.gui.loader import error_message

    assert error_message(RibxError("Geen RibX: het bestand begint met <X>.")) == (
        "Geen RibX: het bestand begint met <X>."
    )
    assert error_message(OSError("schijf vol")).startswith("Openen mislukt: ")


def test_add_layers_twice(qgis_app, tmp_path):
    from qgis.core import QgsProject

    from ribx_viewer.gui.loader import add_layers

    result = _load(tmp_path)
    project = QgsProject()
    add_layers(project, result)
    group = add_layers(project, result)
    groups = [g for g in project.layerTreeRoot().children() if g.name() == "x.ribx"]
    assert groups == [group]
    assert len(group.findLayers()) == 4
    assert len(project.mapLayers()) == 4
    observations = next(
        node.layer()
        for node in group.findLayers()
        if node.layer().name() == "Waarnemingen"
    )
    assert len(observations.renderer().legendSymbolItems()) == 10


def test_styles_colors(qgis_app, tmp_path):
    from qgis.core import QgsProject

    from ribx_viewer.gui.loader import add_layers
    from ribx_viewer.gui.styles import GROUP_COLORS, STATUS_COLORS

    project = QgsProject()
    group = add_layers(project, _load(tmp_path))
    layers = {node.layer().name(): node.layer() for node in group.findLayers()}
    pipes = layers["Leidingen"].renderer()
    colors = {c.value(): c.symbol().color().name() for c in pipes.categories()}
    assert colors == STATUS_COLORS
    observations = layers["Waarnemingen"].renderer()
    shapes = {
        c.value(): (c.symbol().color().name(), c.symbol().symbolLayer(0).shape())
        for c in observations.categories()
    }
    assert shapes["BA|inspector"][0] == GROUP_COLORS["BA"]
    assert shapes["BA|inspector"][1] != shapes["BA|rio"][1]
    labels = {c.value(): c.label() for c in observations.categories()}
    assert labels["BA|inspector"] == "BA constructie (inspecteur)"
    assert labels["BA|rio"] == "BA constructie (later toegevoegd met RIO)"
    assert layers["Putten"].labelsEnabled()


def _wait(done, timeout=10.0):
    """Draai de gebeurtenissenlus tot done() waar is of de tijd op is."""
    from qgis.PyQt.QtCore import QCoreApplication

    end = time.time() + timeout
    while not done() and time.time() < end:
        QCoreApplication.processEvents()
        time.sleep(0.01)


def test_loader_open_emits_loaded(qgis_app, tmp_path):
    from ribx_viewer.gui.loader import LoadResult, RibxLoader

    loader = RibxLoader()
    loaded, failed, busy = [], [], []
    loader.loaded.connect(loaded.append)
    loader.failed.connect(failed.append)
    loader.busy_changed.connect(busy.append)
    loader.open(_ribx(tmp_path))
    assert loader.busy
    _wait(lambda: loaded or failed)
    assert failed == []
    assert isinstance(loaded[0], LoadResult)
    assert busy == [True, False]
    assert not loader.busy


def test_loader_open_bad_file_emits_failed(qgis_app, tmp_path):
    from ribx_viewer.gui.loader import RibxLoader

    loader = RibxLoader()
    failed = []
    loader.failed.connect(failed.append)
    loader.open(write(tmp_path, b"<INSPECTION/>", name="x.ribx"))
    _wait(lambda: failed)
    assert failed == ["Geen RibX: het bestand begint met <INSPECTION>."]
    assert not loader.busy


@pytest.mark.parametrize(
    "data, message",
    [
        (b"", "Het bestand is leeg."),
        (b'<?xml version="1.0"?>\n<DATA><ZB_A>', "Geen leesbare XML (regel 2"),
    ],
)
def test_loader_empty_or_broken_file(qgis_app, tmp_path, data, message):
    from ribx_viewer.gui.loader import RibxLoader

    loader = RibxLoader()
    failed = []
    loader.failed.connect(failed.append)
    loader.open(write(tmp_path, data, name="x.ribx"))
    _wait(lambda: failed)
    assert failed[0].startswith(message)
    assert not loader.busy


def test_loader_asks_pdok_and_continues_on_error(qgis_app, tmp_path):
    from ribx_viewer.gui.loader import RibxLoader

    same = {"AAE": (100000.0, 450000.0), "AAG": (100000.0, 450000.0)}
    asked = []
    loader = RibxLoader()
    loader.ask_pdok = lambda n: asked.append(n) or True

    def broken(url: str) -> dict:
        raise PdokError("time-out")

    loader.fetch = broken
    loaded = []
    loader.loaded.connect(loaded.append)
    loader.open(_ribx(tmp_path, zb_a(coords=same)))
    _wait(lambda: loaded)
    assert asked == [1]
    notes = [f for f in loaded[0].findings if f.check == "PDOK niet gebruikt"]
    assert [f.message for f in notes] == ["PDOK niet bereikbaar: time-out"]


def test_qgis_fetch_file(qgis_app, tmp_path):
    from qgis.PyQt.QtCore import QUrl

    from ribx_viewer.gui.network import qgis_fetch

    good = tmp_path / "a.json"
    good.write_text(json.dumps({"features": []}), encoding="utf-8")
    assert qgis_fetch(QUrl.fromLocalFile(str(good)).toString()) == {"features": []}
    bad = tmp_path / "b.json"
    bad.write_text("geen json", encoding="utf-8")
    with pytest.raises(PdokError):
        qgis_fetch(QUrl.fromLocalFile(str(bad)).toString())


def test_loader_removes_old_layers_before_writing(qgis_app, tmp_path):
    from qgis.core import QgsProject

    from ribx_viewer.gui.loader import RibxLoader, add_layers

    project = QgsProject()
    add_layers(project, _load(tmp_path))
    assert len(project.mapLayers()) == 4
    loader = RibxLoader(project=project)
    loaded = []
    loader.loaded.connect(loaded.append)
    loader.open(tmp_path / "x.ribx")
    _wait(lambda: loaded)
    assert loaded
    assert project.mapLayers() == {}


def test_connection_pipe_not_drawn(tmp_path):
    from ribx_viewer.gui.loader import prepare

    connection = {"AAA": "L2", "AAB": "P1", "AAD": "P1", "AAF": "P3", "AAT": "P1"}
    path = _ribx(tmp_path, zb_a(), zb_a(fields=connection))
    _, lines, _ = prepare(path, None)
    assert lines[1] is not None
    assert lines[2] is None


def test_apply_pdok_keeps_partial(tmp_path):
    from ribx_viewer.gui.loader import apply_pdok, prepare

    same = {"AAE": (100000.0, 450000.0), "AAG": (100000.0, 450000.0)}
    other = {"AAA": "L2", "AAB": "P3", "AAD": "P3", "AAF": "P4"}
    path = _ribx(tmp_path, zb_a(coords=same), zb_a(fields=other, coords=same))
    rf, lines, _ = prepare(path, None)

    def fetch(url: str) -> dict:
        if "naam=P3" in url:
            raise PdokError("te veel verzoeken")
        if "beheerput" not in url:
            return {"features": []}
        xy = [100000.0, 450000.0] if "naam=P1" in url else [100030.0, 450040.0]
        return {"features": [{"geometry": {"type": "Point", "coordinates": xy}}]}

    new_lines, sources, note, _ = apply_pdok(rf, lines, fetch)
    assert new_lines[1] == [(100000.0, 450000.0), (100030.0, 450040.0)]
    assert new_lines[2] is None
    assert sources == {1: "pdok"}
    assert note == "PDOK niet bereikbaar: te veel verzoeken"


def test_cancellable_fetch():
    from ribx_viewer.core.pdok import PdokCancelled
    from ribx_viewer.gui.loader import cancellable_fetch

    progress = []
    state = {"canceled": False}
    fetch = cancellable_fetch(
        lambda url: {"url": url}, lambda: state["canceled"], progress.append, total=4
    )
    assert fetch("a") == {"url": "a"}
    assert fetch("b") == {"url": "b"}
    assert progress == [25.0, 50.0]
    state["canceled"] = True
    with pytest.raises(PdokCancelled):
        fetch("c")


def test_apply_pdok_cancelled_note(tmp_path):
    from ribx_viewer.core.pdok import PdokCancelled
    from ribx_viewer.gui.loader import apply_pdok, prepare

    same = {"AAE": (100000.0, 450000.0), "AAG": (100000.0, 450000.0)}
    rf, lines, _ = prepare(_ribx(tmp_path, zb_a(coords=same)), None)

    def cancelled(url: str) -> dict:
        raise PdokCancelled("afgebroken")

    _, _, note, _ = apply_pdok(rf, lines, cancelled)
    assert note == "PDOK-opzoeking afgebroken door de gebruiker"


def test_is_plugin_gpkg(qgis_app, tmp_path):
    from ribx_viewer.gui.loader import is_plugin_gpkg

    result = _load(tmp_path)
    assert is_plugin_gpkg(result.gpkg)
    foreign = tmp_path / "eigen.gpkg"
    foreign.write_bytes(b"EIGEN DATA")
    assert not is_plugin_gpkg(foreign)


def test_foreign_gpkg_asks_before_overwrite(qgis_app, tmp_path):
    from ribx_viewer.gui.loader import RibxLoader

    path = _ribx(tmp_path)
    foreign = tmp_path / "x.gpkg"
    foreign.write_bytes(b"EIGEN DATA")
    asked = []
    loader = RibxLoader()
    loader.ask_overwrite = lambda p: asked.append(p) or False
    loaded = []
    loader.loaded.connect(loaded.append)
    loader.open(path)
    assert asked == [foreign]
    assert not loader.busy
    assert foreign.read_bytes() == b"EIGEN DATA"
    loader.ask_overwrite = lambda p: True
    loader.open(path)
    _wait(lambda: loaded)
    assert loaded
    asked.clear()
    loader.ask_overwrite = lambda p: asked.append(p) or False
    loaded.clear()
    loader.open(path)
    _wait(lambda: loaded)
    assert asked == []


def test_loader_reports_municipality_not_in_pdok(qgis_app, tmp_path):
    from ribx_viewer.gui.loader import RibxLoader

    fields = {"AAA": "L1", "AAB": "P1", "AAD": "P1", "AAF": "P2"}
    fields |= {"AAM": "Aannemer Voorbeeld bv", "AAN": "Zwolle"}
    loader = RibxLoader()
    loader.ask_pdok = lambda n: True

    def fetch(url: str) -> dict:
        if "beheerput" not in url:
            return {"features": []}
        xy = [100000.0, 450000.0] if "naam=P1" in url else [100030.0, 450040.0]
        dataset = "https://apps.gwsw.nl/item_config?dataset=Zwolle"
        point = {"type": "Point", "coordinates": xy}
        return {"features": [{"geometry": point, "properties": {"dataset": dataset}}]}

    loader.fetch = fetch
    loaded = []
    loader.loaded.connect(loaded.append)
    loader.open(_ribx(tmp_path, zb_a(fields=fields, coords={})))
    _wait(lambda: loaded)
    assert loaded[0].line_sources == {1: "pdok"}
    notes = [
        (f.severity, f.message)
        for f in loaded[0].findings
        if f.check == "Gemeente niet in PDOK"
    ]
    assert notes == [
        (
            "melding",
            "AAM 'Aannemer Voorbeeld bv' komt in PDOK niet voor als gemeente; "
            "gezocht in Zwolle (AAN)",
        )
    ]
