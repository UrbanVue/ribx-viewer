"""De plugin in QGIS: menu, knoppen, laden, panelen en meldingen."""

from __future__ import annotations

import configparser
from pathlib import Path

from qgis.core import (
    Qgis,
    QgsCoordinateTransform,
    QgsFeatureRequest,
    QgsProject,
    QgsVectorLayer,
)
from qgis.gui import QgsMapToolIdentifyFeature
from qgis.PyQt.QtCore import Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices, QIcon
from qgis.PyQt.QtWidgets import QFileDialog

try:  # Qt6 (QGIS 4): QAction staat in QtGui
    from qgis.PyQt.QtGui import QAction
except ImportError:  # Qt5 (QGIS 3)
    from qgis.PyQt.QtWidgets import QAction

from .core import report
from .gui.checks_dock import ChecksDock
from .gui.loader import TITLE, LoadResult, RibxLoader, add_layers
from .gui.observation_dock import ObservationDock

MENU = TITLE
MANUAL = Path(__file__).with_name("handleiding.pdf")
METADATA = Path(__file__).with_name("metadata.txt")
# Linux kijkt naar hoofdletters; daarom alle gangbare schrijfwijzen en Alle bestanden
FILE_FILTER = "RibX (*.ribx *.RibX *.Ribx *.RIBX *.xml *.XML);;Alle bestanden (*)"
ICONS = Path(__file__).with_name("icons")
ZOOM_MARGIN_M = 10.0


def plugin_version() -> str:
    """Versie uit metadata.txt."""
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(METADATA, encoding="utf-8")
    return parser.get("general", "version", fallback="")


def _value(value):
    """Een attribuut als Python-waarde; NULL van QGIS wordt None."""
    is_null = getattr(value, "isNull", None)
    if value is None or (callable(is_null) and is_null()):
        return None
    return value


class RibxViewerPlugin:
    """RibX Viewer & Controle."""

    def __init__(self, iface):
        self.iface = iface
        self.open_action: QAction | None = None
        self.identify_action: QAction | None = None
        self.manual_action: QAction | None = None
        self.loader: RibxLoader | None = None
        self.observation_dock: ObservationDock | None = None
        self.checks_dock: ChecksDock | None = None
        self.map_tool: QgsMapToolIdentifyFeature | None = None
        self.result: LoadResult | None = None
        self.layer_ids: dict[str, str] = {}
        self.open_url = QDesktopServices.openUrl

    def initGui(self) -> None:  # noqa: N802 - naam uit de plugin-interface van QGIS
        """Menu, knoppen en panelen aanmaken."""
        window = self.iface.mainWindow()
        icon = QIcon(str(Path(__file__).with_name("icon.png")))
        self.open_action = QAction(icon, "RibX openen...", window)
        self.open_action.triggered.connect(self.choose_ribx)
        self.identify_action = QAction(
            QIcon(str(ICONS / "waarneming.png")), "Waarneming bekijken", window
        )
        self.identify_action.setCheckable(True)
        self.identify_action.toggled.connect(self._identify_toggled)
        for action in (self.open_action, self.identify_action):
            self.iface.addPluginToMenu(MENU, action)
            self.iface.addToolBarIcon(action)
        self.manual_action = QAction("Handleiding", window)
        self.manual_action.triggered.connect(self.open_manual)
        self.iface.addPluginToMenu(MENU, self.manual_action)
        self.loader = RibxLoader(window)
        self.loader.busy_changed.connect(self._busy_changed)
        self.loader.loaded.connect(self._loaded)
        self.loader.failed.connect(self._failed)
        self.observation_dock = ObservationDock(window)
        self.checks_dock = ChecksDock(window)
        self.checks_dock.zoom_requested.connect(self.zoom_to)
        self.checks_dock.report_requested.connect(self.write_report)
        self.checks_dock.folder_requested.connect(self.choose_folder)
        self.iface.addDockWidget(
            Qt.DockWidgetArea.RightDockWidgetArea, self.observation_dock
        )
        self.iface.addDockWidget(
            Qt.DockWidgetArea.BottomDockWidgetArea, self.checks_dock
        )
        self.observation_dock.hide()
        self.checks_dock.hide()
        QgsProject.instance().layersWillBeRemoved.connect(self._layers_removing)

    def unload(self) -> None:
        """Menu, knoppen, panelen en kaartgereedschap weghalen."""
        QgsProject.instance().layersWillBeRemoved.disconnect(self._layers_removing)
        if self.map_tool is not None:
            self.iface.mapCanvas().unsetMapTool(self.map_tool)
            self.map_tool.deleteLater()
            self.map_tool = None
        for action in (self.open_action, self.identify_action):
            self.iface.removePluginMenu(MENU, action)
            self.iface.removeToolBarIcon(action)
            action.deleteLater()
        self.iface.removePluginMenu(MENU, self.manual_action)
        self.manual_action.deleteLater()
        for dock in (self.observation_dock, self.checks_dock):
            self.iface.removeDockWidget(dock)
            dock.deleteLater()
        self.loader.busy_changed.disconnect(self._busy_changed)
        self.loader.loaded.disconnect(self._loaded)
        self.loader.failed.disconnect(self._failed)
        self.loader.deleteLater()
        self.loader = self.open_action = self.identify_action = None
        self.manual_action = None
        self.observation_dock = self.checks_dock = None

    def _layer(self, title: str) -> QgsVectorLayer | None:
        """Een laag van de laatste RibX, of None als de gebruiker hem weghaalde."""
        layer_id = self.layer_ids.get(title)
        return QgsProject.instance().mapLayer(layer_id) if layer_id else None

    def _message(self, text: str, level=Qgis.MessageLevel.Info, duration: int = 5):
        self.iface.messageBar().pushMessage(MENU, text, level=level, duration=duration)

    def choose_ribx(self) -> None:
        """Laat de gebruiker een RibX kiezen en laad hem."""
        path, _ = QFileDialog.getOpenFileName(
            self.iface.mainWindow(), "RibX openen", "", FILE_FILTER
        )
        if path:
            self.loader.open(Path(path))

    def choose_folder(self) -> None:
        """Laat een map met foto's en films kiezen en laad de RibX opnieuw."""
        if self.result is None:
            return
        folder = QFileDialog.getExistingDirectory(
            self.iface.mainWindow(), "Map met foto's en films kiezen"
        )
        if folder:
            self.loader.open(self.result.rf.path, extra=Path(folder))

    def write_report(self) -> None:
        """Schrijf het rapport naast de RibX (of naast het GeoPackage) en open het."""
        if self.result is None:
            return
        rf, findings = self.result.rf, self.result.findings
        path = report.report_path(rf.path)
        version = plugin_version()
        try:
            report.write_report(rf, findings, path, version)
        except OSError:
            path = self.result.gpkg.parent / path.name
            report.write_report(rf, findings, path, version)
        self._message(f"Rapport opgeslagen: {path}", Qgis.MessageLevel.Success)
        self.open_url(QUrl.fromLocalFile(str(path)))

    def open_manual(self) -> None:
        """Open de handleiding (PDF) die met de plugin meekomt."""
        self.open_url(QUrl.fromLocalFile(str(MANUAL)))

    def zoom_to(self, inspection: int) -> None:
        """Zoom naar de leiding van een inspectie, met wat ruimte eromheen."""
        layer = self._layer("Leidingen")
        if layer is None:
            return
        request = QgsFeatureRequest().setFilterExpression(
            f'"inspection" = {int(inspection)}'
        )
        feature = next(layer.getFeatures(request), None)
        if feature is None or not feature.hasGeometry():
            self._message(f"Inspectie {inspection} heeft geen ligging op de kaart.")
            return
        rect = feature.geometry().boundingBox()
        rect.grow(ZOOM_MARGIN_M)
        canvas = self.iface.mapCanvas()
        transform = QgsCoordinateTransform(
            layer.crs(), canvas.mapSettings().destinationCrs(), QgsProject.instance()
        )
        canvas.setExtent(transform.transformBoundingBox(rect))
        layer.selectByIds([feature.id()])
        canvas.refresh()

    def _busy_changed(self, busy: bool) -> None:
        self.open_action.setEnabled(not busy)

    def _loaded(self, result: LoadResult) -> None:
        group = add_layers(QgsProject.instance(), result)
        self.result = result
        self.layer_ids = {n.layer().name(): n.layer().id() for n in group.findLayers()}
        pipes = self._layer("Leidingen")
        if pipes is not None and pipes.featureCount():
            self.iface.setActiveLayer(pipes)
            self.iface.zoomToActiveLayer()
        if self.map_tool is not None:
            self.map_tool.setLayer(self._layer("Waarnemingen"))
        self.observation_dock.clear()
        self.checks_dock.show_result(result)
        self.checks_dock.show()
        self._message(
            report.summary_line(result.rf), Qgis.MessageLevel.Success, duration=8
        )

    def _failed(self, text: str) -> None:
        self._message(text, Qgis.MessageLevel.Critical, duration=0)

    def _layers_removing(self, layers) -> None:
        """Laat het kaartgereedschap los vóór de laag Waarnemingen verdwijnt.

        Het gereedschap houdt een kale verwijzing naar de laag; een klik erna laat
        QGIS anders crashen.
        """
        ids = {item if isinstance(item, str) else item.id() for item in layers}
        if self.layer_ids.get("Waarnemingen") not in ids:
            return
        self.identify_action.setChecked(False)
        if self.map_tool is not None:
            self.iface.mapCanvas().unsetMapTool(self.map_tool)
            self.map_tool.setLayer(None)

    def _identify_toggled(self, checked: bool) -> None:
        canvas = self.iface.mapCanvas()
        if not checked:
            if self.map_tool is not None and canvas.mapTool() == self.map_tool:
                canvas.unsetMapTool(self.map_tool)
            return
        layer = self._layer("Waarnemingen")
        if layer is None:
            self.identify_action.setChecked(False)
            self._message("Open eerst een RibX.")
            return
        if self.map_tool is None:
            self.map_tool = QgsMapToolIdentifyFeature(canvas)
            self.map_tool.featureIdentified.connect(self._identified)
            self.map_tool.setAction(self.identify_action)
        self.map_tool.setLayer(layer)
        canvas.setMapTool(self.map_tool)

    def _identified(self, feature) -> None:
        if self.result is None:
            return
        attrs = {name: _value(feature[name]) for name in feature.fields().names()}
        self.observation_dock.show_feature(attrs, self.result.rf.path.parent)
        self.observation_dock.show()
        self.observation_dock.raise_()
