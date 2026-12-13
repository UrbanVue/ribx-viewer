"""Tests voor het menu en de knop van de plugin."""

from __future__ import annotations

from unittest.mock import MagicMock


def _iface():
    iface = MagicMock()
    iface.mainWindow.return_value = None
    return iface


def test_plugin_menu(qgis_app):
    from ribx_viewer import classFactory

    iface = _iface()
    plugin = classFactory(iface)
    plugin.initGui()
    added = {
        a.text(): (m, a)
        for m, a in (c.args for c in iface.addPluginToMenu.call_args_list)
    }
    assert set(added) == {"RibX openen...", "Waarneming bekijken", "Handleiding"}
    menu, action = added["RibX openen..."]
    assert menu == "RibX Viewer & Controle"
    iface.addToolBarIcon.assert_any_call(action)
    toolbar = [c.args[0] for c in iface.addToolBarIcon.call_args_list]
    assert added["Handleiding"][1] not in toolbar
    plugin.unload()
    iface.removePluginMenu.assert_any_call("RibX Viewer & Controle", action)
    iface.removeToolBarIcon.assert_any_call(action)


def test_busy_blocks_second_open(qgis_app):
    from ribx_viewer.plugin import RibxViewerPlugin

    plugin = RibxViewerPlugin(_iface())
    plugin.initGui()
    assert plugin.open_action.isEnabled()
    plugin.loader.busy_changed.emit(True)
    assert not plugin.open_action.isEnabled()
    plugin.loader.busy_changed.emit(False)
    assert plugin.open_action.isEnabled()
    plugin.unload()


def test_failed_goes_to_message_bar(qgis_app):
    from qgis.core import Qgis

    from ribx_viewer.plugin import RibxViewerPlugin

    iface = _iface()
    plugin = RibxViewerPlugin(iface)
    plugin.initGui()
    plugin.loader.failed.emit("Geen RibX: het bestand begint met <X>.")
    args, kwargs = iface.messageBar().pushMessage.call_args
    assert args[1] == "Geen RibX: het bestand begint met <X>."
    assert kwargs["level"] == Qgis.MessageLevel.Critical
    plugin.unload()


def test_manual_opens_pdf(qgis_app):
    from pathlib import Path

    from ribx_viewer.plugin import RibxViewerPlugin

    plugin = RibxViewerPlugin(_iface())
    opened = []
    plugin.open_url = opened.append
    plugin.initGui()
    plugin.manual_action.trigger()
    path = Path(opened[0].toLocalFile())
    assert path.name == "handleiding.pdf"
    assert path.parent.name == "ribx_viewer"
    assert path.is_file()
    plugin.unload()


def test_plugin_version_from_metadata():
    import configparser
    from pathlib import Path

    from ribx_viewer.plugin import plugin_version

    parser = configparser.ConfigParser(interpolation=None)
    metadata = Path(__file__).parents[2] / "ribx_viewer" / "metadata.txt"
    parser.read(metadata, encoding="utf-8")
    assert plugin_version() == parser.get("general", "version")


def test_report_has_plugin_version(qgis_app, tmp_path):
    from ribx_viewer.core.model import Inspection, RibxFile
    from ribx_viewer.gui.loader import LoadResult
    from ribx_viewer.plugin import RibxViewerPlugin, plugin_version

    plugin = RibxViewerPlugin(_iface())
    opened = []
    plugin.open_url = opened.append
    rf = RibxFile(path=tmp_path / "x.ribx", inspections=[Inspection(number=1)])
    plugin.result = LoadResult(rf, {}, {}, {}, [], tmp_path / "x.gpkg")
    plugin.write_report()
    text = (tmp_path / "x_controle.html").read_text(encoding="utf-8")
    assert f"versie {plugin_version()} op " in text


def test_toolbar_actions_have_icons(qgis_app):
    from ribx_viewer.plugin import RibxViewerPlugin

    plugin = RibxViewerPlugin(_iface())
    plugin.initGui()
    assert not plugin.open_action.icon().isNull()
    assert not plugin.identify_action.icon().isNull()
    assert plugin.identify_action.toolTip() == "Waarneming bekijken"
    plugin.unload()


def test_file_filter_for_linux():
    from ribx_viewer.plugin import FILE_FILTER

    for pattern in ("*.ribx", "*.RibX", "*.Ribx", "*.RIBX", "*.xml", "*.XML"):
        assert pattern in FILE_FILTER
    assert FILE_FILTER.endswith(";;Alle bestanden (*)")


def test_init_gui_makes_no_network(qgis_app, monkeypatch):
    import urllib.request

    from ribx_viewer.gui import network
    from ribx_viewer.plugin import RibxViewerPlugin

    def refuse(*args, **kwargs):
        raise AssertionError("netwerk bij het starten")

    monkeypatch.setattr(network, "QgsBlockingNetworkRequest", refuse)
    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    plugin = RibxViewerPlugin(_iface())
    plugin.initGui()
    plugin.unload()


def test_plugin_never_prints():
    from pathlib import Path

    plugin = Path(__file__).parents[2] / "ribx_viewer"
    for source in plugin.rglob("*.py"):
        assert "print(" not in source.read_text(encoding="utf-8"), source.name
