"""Tests voor de panelen Waarneming en Controle."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from ribx_viewer.core.model import Finding, Inspection, RibxFile


def _attrs(**kwargs) -> dict:
    values = {
        "inspection": 1,
        "pipe_ref": "L1",
        "code": "BBC",
        "char1": "A",
        "char2": None,
        "char3": None,
        "quant1": "10",
        "quant2": None,
        "remark": "Toegevoegd met RIO",
        "clock1": "08",
        "clock2": "04",
        "distance": 9.85,
        "continuous": "A1",
        "until": 14.1,
        "photo": None,
        "photo_path": None,
        "video": None,
        "video_path": None,
        "video_time": None,
        "source": "inspector",
    }
    values.update(kwargs)
    return values


def test_observation_dock_rio(qgis_app, tmp_path):
    from qgis.PyQt.QtGui import QImage

    from ribx_viewer.gui.observation_dock import ObservationDock

    photo = tmp_path / "rio_1.jpg"
    assert QImage(10, 10, QImage.Format.Format_RGB32).save(str(photo))
    dock = ObservationDock()
    dock.show_feature(
        _attrs(source="rio", photo="rio_1.jpg", photo_path=str(photo)), tmp_path
    )
    assert not dock.rio_label.isHidden()
    assert dock.rio_label.text() == "Toegevoegd met RIO"
    assert not dock.photo_label.pixmap().isNull()
    assert "BBC" in dock.code_label.text()
    assert "tot 14,1 m" in dock.details_label.text()


def test_observation_dock_code_description(qgis_app, tmp_path):
    from ribx_viewer.gui.observation_dock import ObservationDock

    dock = ObservationDock()
    dock.show_feature(_attrs(code="BBA"), tmp_path)
    assert dock.description_label.text() == "Wortels"
    assert not dock.description_label.isHidden()
    assert dock.source_label.text() == "Omschrijving: GWSW 1.7.0, Stichting RIONED"
    assert not dock.source_label.isHidden()
    dock.show_feature(_attrs(code="BXA"), tmp_path)
    assert dock.description_label.isHidden()
    assert dock.source_label.isHidden()
    dock.clear()
    assert dock.description_label.isHidden()


def test_observation_dock_inspector_photo_missing(qgis_app, tmp_path):
    from ribx_viewer.gui.observation_dock import ObservationDock

    dock = ObservationDock()
    dock.show_feature(_attrs(photo="weg.jpg"), tmp_path)
    assert dock.rio_label.isHidden()
    assert "weg.jpg niet gevonden" in dock.photo_label.text()


def test_observation_dock_ipf(qgis_app, tmp_path):
    from ribx_viewer.gui.observation_dock import ObservationDock

    dock = ObservationDock()
    dock.show_feature(_attrs(video="x.ipf", video_time="00:01:04"), tmp_path)
    assert not dock.video_button.isEnabled()
    assert not dock.ipf_label.isHidden()
    assert "IBAK-viewer" in dock.ipf_label.text()
    dock.clear()
    assert dock.ipf_label.isHidden()


def test_observation_dock_film_found(qgis_app, tmp_path):
    from ribx_viewer.gui.observation_dock import ObservationDock

    film = tmp_path / "a.mpg"
    film.write_bytes(b"")
    dock = ObservationDock()
    dock.show_feature(_attrs(video="a.mpg", video_path=str(film)), tmp_path)
    assert dock.video_button.isEnabled()
    assert dock.ipf_label.isHidden()


class _Opened:
    """Vangt wat het paneel probeert te openen."""

    def __init__(self, started: bool = True):
        self.started = started
        self.detached: list[tuple[str, list[str]]] = []
        self.urls: list[Path] = []

    def start_detached(self, program, arguments):
        self.detached.append((program, list(arguments)))
        return (self.started, 1234)

    def open_url(self, url):
        # Path: Qt geeft op Windows C:/... terug, Path(film) is C:\...
        self.urls.append(Path(url.toLocalFile()))
        return True


def _film_dock(monkeypatch, tmp_path, vlc, started=True, name="L01 film één.mpg"):
    from ribx_viewer.gui import observation_dock

    film = tmp_path / name
    film.write_bytes(b"")
    opened = _Opened(started)
    monkeypatch.setattr(observation_dock, "find_vlc", lambda: vlc)
    monkeypatch.setattr(
        observation_dock.QProcess, "startDetached", opened.start_detached
    )
    monkeypatch.setattr(observation_dock.QDesktopServices, "openUrl", opened.open_url)
    dock = observation_dock.ObservationDock()
    attrs = _attrs(video=name, video_path=str(film), video_time="00:01:43")
    dock.show_feature(attrs, tmp_path)
    return dock, film, opened


def test_observation_dock_film_opens_vlc_at_counter(qgis_app, tmp_path, monkeypatch):
    vlc = tmp_path / "VideoLAN" / "VLC" / "vlc.exe"
    dock, film, opened = _film_dock(monkeypatch, tmp_path, vlc)
    assert dock.video_button.text() == "Film openen op 00:01:43"
    assert dock.seek_label.isHidden()
    dock.video_button.click()
    assert opened.detached == [(str(vlc), ["--start-time=103", str(film)])]
    assert opened.urls == []


def test_observation_dock_vlc_fails_falls_back(qgis_app, tmp_path, monkeypatch):
    vlc = tmp_path / "vlc"
    dock, film, opened = _film_dock(monkeypatch, tmp_path, vlc, started=False)
    dock.video_button.click()
    assert opened.urls == [film]


def test_observation_dock_film_without_vlc(qgis_app, tmp_path, monkeypatch):
    dock, film, opened = _film_dock(monkeypatch, tmp_path, None)
    assert dock.video_button.text() == "Film openen"
    assert not dock.seek_label.isHidden()
    assert dock.seek_label.text() == "Spoel in de film naar 00:01:43."
    dock.video_button.click()
    assert opened.detached == []
    assert opened.urls == [film]


def test_observation_dock_ipf_never_vlc(qgis_app, tmp_path, monkeypatch):
    vlc = tmp_path / "vlc"
    dock, film, opened = _film_dock(monkeypatch, tmp_path, vlc, name="x.ipf")
    assert dock.video_button.text() == "Film openen"
    assert dock.seek_label.isHidden()
    dock.video_button.click()
    assert opened.detached == []
    assert opened.urls == [film]


def _result(tmp_path):
    from ribx_viewer.gui.loader import LoadResult

    rf = RibxFile(path=tmp_path / "x.ribx", inspections=[Inspection(number=1)])
    findings = [
        Finding("fout", "Foto ontbreekt", 1, "L1", "a.jpg niet gevonden"),
        Finding("waarschuwing", "Lengte niet gehaald", 7, "L7", "41,2 van 47,9 m"),
        Finding("melding", "Niet getoond", None, None, "158 metingen niet getoond"),
    ]
    return LoadResult(rf, {}, {}, {}, findings, tmp_path / "x.gpkg")


def test_checks_dock_table(qgis_app, tmp_path):
    from ribx_viewer.core.report import not_shown_line, summary_line
    from ribx_viewer.gui.checks_dock import ChecksDock

    result = _result(tmp_path)
    dock = ChecksDock()
    dock.show_result(result)
    assert dock.table.rowCount() == 3
    assert dock.summary_label.text() == summary_line(result.rf)
    assert dock.not_shown_label.text() == not_shown_line(result.rf)
    headers = [dock.table.horizontalHeaderItem(i).text() for i in range(4)]
    assert headers == ["Ernst", "Leiding", "Controle", "Uitleg"]
    zoom = []
    dock.zoom_requested.connect(zoom.append)
    dock.table.cellDoubleClicked.emit(1, 0)
    dock.table.cellDoubleClicked.emit(2, 0)
    assert zoom == [7]


def test_checks_dock_scope(qgis_app, tmp_path):
    from ribx_viewer.core.report import SCOPE_NOTE
    from ribx_viewer.gui.checks_dock import ChecksDock

    dock = ChecksDock()
    dock.show_result(_result(tmp_path))
    assert dock.scope_label.text() == SCOPE_NOTE
    assert dock.scope_label.wordWrap()


def test_checks_dock_buttons(qgis_app, tmp_path):
    from ribx_viewer.gui.checks_dock import ChecksDock

    dock = ChecksDock()
    dock.show_result(_result(tmp_path))
    fired = []
    dock.report_requested.connect(lambda: fired.append("rapport"))
    dock.folder_requested.connect(lambda: fired.append("map"))
    texts = {}
    for button in (dock.report_button, dock.folder_button):
        texts[button.text()] = button
        button.click()
    assert list(texts) == ["Rapport opslaan", "Map met foto's kiezen..."]
    assert fired == ["rapport", "map"]
    # Geen verwijzing naar een aparte website (besluit 12-12)
    assert not hasattr(dock, "gwsw_button")


def test_plugin_loaded_fills_checks_dock(qgis_app, tmp_path):
    from helpers import ribx, write, zb_a
    from ribx_viewer.gui.loader import finish, prepare
    from ribx_viewer.plugin import RibxViewerPlugin

    path = write(tmp_path, ribx(zb_a(zcs=[{"A": "BAB", "I": "1", "M": "a.jpg"}])))
    rf, lines, files = prepare(path, None)
    result = finish(rf, lines, {1: "ribx"}, files, None, tmp_path / "test.gpkg")
    iface = MagicMock()
    iface.mainWindow.return_value = None
    plugin = RibxViewerPlugin(iface)
    plugin.initGui()
    plugin.open_url = MagicMock()
    plugin._loaded(result)
    assert plugin.checks_dock.table.rowCount() == len(result.findings)
    plugin.write_report()
    assert (tmp_path / "test_controle.html").exists()
    assert (
        plugin.open_url.call_args.args[0].toLocalFile().endswith("test_controle.html")
    )
    plugin.unload()
    assert iface.removeDockWidget.call_count == 2
    from qgis.core import QgsProject

    QgsProject.instance().removeAllMapLayers()
    QgsProject.instance().layerTreeRoot().removeAllChildren()


def test_identify_shows_observation(qgis_app, tmp_path):
    from qgis.core import QgsFeatureRequest, QgsProject
    from qgis.gui import QgsMapCanvas

    from helpers import ribx, write, zb_a
    from ribx_viewer.gui.loader import finish, prepare
    from ribx_viewer.plugin import RibxViewerPlugin

    zcs = [{"A": "BBC", "I": "9.85", "F": "Toegevoegd met RIO"}]
    path = write(tmp_path, ribx(zb_a(zcs=zcs)))
    rf, lines, files = prepare(path, None)
    result = finish(rf, lines, {1: "ribx"}, files, None, tmp_path / "test.gpkg")
    canvas = QgsMapCanvas()
    iface = MagicMock()
    iface.mainWindow.return_value = None
    iface.mapCanvas.return_value = canvas
    plugin = RibxViewerPlugin(iface)
    plugin.initGui()
    plugin._loaded(result)
    plugin.identify_action.setChecked(True)
    assert canvas.mapTool() is plugin.map_tool
    layer = plugin._layer("Waarnemingen")
    feature = next(layer.getFeatures(QgsFeatureRequest()))
    plugin.map_tool.featureIdentified.emit(feature)
    assert "BBC" in plugin.observation_dock.code_label.text()
    assert not plugin.observation_dock.rio_label.isHidden()
    plugin.unload()
    QgsProject.instance().removeAllMapLayers()
    QgsProject.instance().layerTreeRoot().removeAllChildren()


def test_map_tool_released_when_layer_removed(qgis_app, tmp_path):
    from qgis.core import QgsProject
    from qgis.gui import QgsMapCanvas

    from helpers import ribx, write, zb_a
    from ribx_viewer.gui.loader import finish, prepare
    from ribx_viewer.plugin import RibxViewerPlugin

    path = write(tmp_path, ribx(zb_a(zcs=[{"A": "BAB", "I": "1"}])))
    rf, lines, files = prepare(path, None)
    result = finish(rf, lines, {1: "ribx"}, files, None, tmp_path / "test.gpkg")
    canvas = QgsMapCanvas()
    iface = MagicMock()
    iface.mainWindow.return_value = None
    iface.mapCanvas.return_value = canvas
    plugin = RibxViewerPlugin(iface)
    plugin.initGui()
    plugin._loaded(result)
    plugin.identify_action.setChecked(True)
    assert canvas.mapTool() is plugin.map_tool
    QgsProject.instance().removeMapLayer(plugin._layer("Waarnemingen").id())
    assert canvas.mapTool() is not plugin.map_tool
    assert not plugin.identify_action.isChecked()
    plugin.unload()
    QgsProject.instance().removeAllMapLayers()
    QgsProject.instance().layerTreeRoot().removeAllChildren()
