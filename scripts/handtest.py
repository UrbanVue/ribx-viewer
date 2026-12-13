"""Handtest van RibX Viewer & Controle in een echte QGIS, stap voor stap.

Stap voor stap, in je eigen QGIS: open Plugins > Python-console en voer uit

    exec(open("<repo>/scripts/handtest.py").read())

Er verschijnt een venster met per stap wat je doet en wat je hoort te zien. Doe de stap
zelf, of laat het script hem doen met *Doe het voor mij*, en klik dan op *Controleer*:
het script toetst wat het kan en zegt per punt OK of FOUT.

Automatisch, zonder venster: alle stappen achter elkaar, met een schermafdruk per stap en
de uitkomst in `uitkomst.txt`; daarna sluit QGIS (exitcode 0 als alles OK is):

    HANDTEST_AUTO=1 HANDTEST_RIBX=<ribx> HANDTEST_UIT=<map> qgis --code scripts/handtest.py

In de automatische test zegt het script ja op de PDOK-vraag en opent het geen browser.
"""

import os
import time
import traceback
from pathlib import Path

import qgis.utils
from qgis.core import (
    Qgis,
    QgsApplication,
    QgsCoordinateTransform,
    QgsExpressionContextUtils,
    QgsLayerTreeGroup,
    QgsPointXY,
    QgsProject,
    QgsRectangle,
    QgsRenderContext,
    QgsSimpleMarkerSymbolLayer,
    QgsSimpleMarkerSymbolLayerBase,
)
from qgis.PyQt.QtCore import QCoreApplication, QPoint, QSettings, Qt, QTimer, QUrl
from qgis.PyQt.QtTest import QTest
from qgis.PyQt.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

PLUGIN = "ribx_viewer"
AUTO = os.environ.get("HANDTEST_AUTO") == "1"
STATE = {"ribx": os.environ.get("HANDTEST_RIBX") or None}


def _iface():
    return qgis.utils.iface


def _plugin():
    return qgis.utils.plugins.get(PLUGIN)


def _wait(done, timeout: float = 180.0) -> bool:
    """Draai de gebeurtenissenlus tot done() waar is of de tijd op is."""
    end = time.time() + timeout
    while not done() and time.time() < end:
        QCoreApplication.processEvents()
        time.sleep(0.02)
    return bool(done())


def _settle() -> None:
    """Laat de kaart klaar tekenen."""
    canvas = _iface().mapCanvas()
    canvas.refresh()
    _wait(lambda: not canvas.isDrawing(), 30.0)
    QCoreApplication.processEvents()


def _record_urls(plugin) -> None:
    """Onthoud welke adressen de plugin opent; alleen buiten de automatische test echt openen."""
    if hasattr(plugin, "handtest_urls"):
        return
    original = plugin.open_url
    plugin.handtest_urls = []

    def record(url):
        plugin.handtest_urls.append(url.toString())
        return True if AUTO else original(url)

    plugin.open_url = record


def _ribx_path():
    if not STATE["ribx"]:
        path, _ = QFileDialog.getOpenFileName(
            _iface().mainWindow(), "RibX voor de handtest", "", "RibX (*.ribx *.xml)"
        )
        STATE["ribx"] = path or None
    return Path(STATE["ribx"]) if STATE["ribx"] else None


def _open_ribx(plugin) -> None:
    """Wat *RibX openen...* doet, zonder het bestandsvenster; in de automatische test ja op PDOK."""
    path = _ribx_path()
    if path is None:
        return
    original = plugin.loader.ask_pdok
    if AUTO:
        plugin.loader.ask_pdok = lambda count: True
    try:
        plugin.loader.open(path)
        _wait(lambda: not plugin.loader.busy)
    finally:
        plugin.loader.ask_pdok = original


def _click_map(point_xy, layer) -> None:
    """Klik met de muis op een kaartpunt (in de CRS van de laag)."""
    canvas = _iface().mapCanvas()
    transform = QgsCoordinateTransform(
        layer.crs(), canvas.mapSettings().destinationCrs(), QgsProject.instance()
    )
    pixel = canvas.getCoordinateTransform().transform(transform.transform(point_xy))
    QTest.mouseClick(
        canvas.viewport(),
        Qt.MouseButton.LeftButton,
        pos=QPoint(round(pixel.x()), round(pixel.y())),
    )
    QCoreApplication.processEvents()


def _groups(name: str) -> list:
    root = QgsProject.instance().layerTreeRoot()
    return [
        node
        for node in root.children()
        if isinstance(node, QgsLayerTreeGroup) and node.name() == name
    ]


def _layers_from(gpkg: Path) -> list:
    """Alle lagen in het project die uit dit GeoPackage komen."""
    found = []
    for layer in QgsProject.instance().mapLayers().values():
        source = layer.source().split("|", 1)[0]
        try:
            if Path(source).resolve() == Path(gpkg).resolve():
                found.append(layer)
        except OSError:
            continue
    return found


def _loaded_check(plugin):
    """Gemeenschappelijk begin van een controle: is er een RibX geladen?"""
    if plugin is None:
        return None, [(False, "de plugin staat niet aan (stap 1)")]
    if plugin.loader.busy:
        return None, [
            (False, "nog bezig met laden; wacht op de melding en controleer opnieuw")
        ]
    if plugin.result is None:
        return None, [(False, "nog geen RibX geladen (stap 2)")]
    return plugin.result, []


# Stap 1 -------------------------------------------------------------------


def do_enable() -> None:
    if PLUGIN not in qgis.utils.active_plugins:
        qgis.utils.loadPlugin(PLUGIN)
        qgis.utils.startPlugin(PLUGIN)
        QSettings().setValue(f"PythonPlugins/{PLUGIN}", True)


def check_enable():
    plugin = _plugin()
    if PLUGIN not in qgis.utils.active_plugins or plugin is None:
        return [(False, "de plugin staat niet aan")]
    _record_urls(plugin)
    iface = _iface()
    in_menu = any(
        action.menu() is not None and plugin.open_action in action.menu().actions()
        for action in iface.pluginMenu().actions()
    )
    in_toolbar = plugin.open_action in iface.pluginToolBar().actions()
    manual = getattr(plugin, "manual_action", None)
    manual_in_menu = manual is not None and any(
        action.menu() is not None and manual in action.menu().actions()
        for action in iface.pluginMenu().actions()
    )
    from ribx_viewer.plugin import MANUAL

    return [
        (True, "de plugin staat aan"),
        (in_menu, "menu Plugins > RibX Viewer & Controle > RibX openen..."),
        (in_toolbar, "knop RibX openen op de werkbalk Plugins"),
        (plugin.open_action.isEnabled(), "RibX openen is te kiezen"),
        (manual_in_menu, "menu Plugins > RibX Viewer & Controle > Handleiding"),
        (MANUAL.is_file(), f"handleiding aanwezig: {MANUAL.name}"),
    ]


# Stap 2 -------------------------------------------------------------------


def do_open() -> None:
    _open_ribx(_plugin())


def check_open():
    plugin = _plugin()
    result, problems = _loaded_check(plugin)
    if result is None:
        return problems
    STATE["ribx"] = str(result.rf.path)
    groups = _groups(result.rf.path.name)
    titles = sorted(n.layer().name() for g in groups for n in g.findLayers())
    pipes = plugin._layer("Leidingen")
    checks = [
        (len(groups) == 1, f"groep {result.rf.path.name} in het lagenpaneel"),
        (
            titles == ["Controle", "Leidingen", "Putten", "Waarnemingen"],
            "lagen: " + ", ".join(titles),
        ),
        (pipes is not None and pipes.featureCount() > 0, "leidingen op de kaart"),
    ]
    if pipes is not None:
        for f in pipes.getFeatures():
            length = f["length_m"]
            checks.append(
                (
                    f.hasGeometry() and not f.geometry().isEmpty(),
                    f"leiding {f['pipe_ref']}: {f['node1']} naar {f['node2']}, "
                    f"{length:.2f} m, ligging uit {f['location_source']}, "
                    f"status {f['status']}",
                )
            )
    notes = [f.message for f in result.findings if f.check == "PDOK niet gebruikt"]
    checks += [(False, f"PDOK: {text}") for text in notes]
    return checks


# Stap 3 -------------------------------------------------------------------


def do_symbols() -> None:
    plugin = _plugin()
    layer = plugin._layer("Waarnemingen") if plugin else None
    if layer is not None:
        _iface().mapCanvas().setExtent(_grown(layer.extent(), 5.0))
        _settle()


def _grown(rect: QgsRectangle, margin: float) -> QgsRectangle:
    grown = QgsRectangle(rect)
    grown.grow(margin)
    return grown


def _shapes(layer) -> dict:
    """Vorm van het symbool per herkomst ('rio' of 'inspecteur'), met aantallen."""
    canvas = _iface().mapCanvas()
    context = QgsRenderContext.fromMapSettings(canvas.mapSettings())
    context.expressionContext().appendScopes(
        QgsExpressionContextUtils.globalProjectLayerScopes(layer)
    )
    renderer = layer.renderer().clone()
    renderer.startRender(context, layer.fields())
    shapes: dict = {"rio": {}, "inspecteur": {}}
    for f in layer.getFeatures():
        if not f.hasGeometry() or f.geometry().isEmpty():
            continue
        context.expressionContext().setFeature(f)
        who = "rio" if f["source"] == "rio" else "inspecteur"
        for symbol in renderer.symbolsForFeature(f, context):
            for symbol_layer in symbol.symbolLayers():
                if isinstance(symbol_layer, QgsSimpleMarkerSymbolLayer):
                    name = QgsSimpleMarkerSymbolLayerBase.encodeShape(
                        symbol_layer.shape()
                    )
                    shapes[who][name] = shapes[who].get(name, 0) + 1
    renderer.stopRender(context)
    return shapes


def check_symbols():
    plugin = _plugin()
    result, problems = _loaded_check(plugin)
    if result is None:
        return problems
    layer = plugin._layer("Waarnemingen")
    if layer is None:
        return [(False, "laag Waarnemingen niet gevonden")]
    shapes = _shapes(layer)

    def text(found: dict) -> str:
        return ", ".join(f"{n} {shape}" for shape, n in found.items()) or "geen"

    checks = []
    if shapes["rio"]:
        checks.append(
            (
                set(shapes["rio"]) == {"diamond"},
                f"RIO-waarnemingen: {text(shapes['rio'])}",
            )
        )
    else:
        checks.append((True, "geen RIO-waarnemingen met een plek in dit bestand"))
    checks.append(
        (
            set(shapes["inspecteur"]) <= {"circle"},
            f"waarnemingen van de inspecteur: {text(shapes['inspecteur'])}",
        )
    )
    return checks


# Stap 4 -------------------------------------------------------------------


def _isolated_rio_feature(layer):
    """Een RIO-waarneming met foto die zo ver mogelijk van de andere waarnemingen ligt."""
    points = [
        (f, f.geometry().asPoint())
        for f in layer.getFeatures()
        if f.hasGeometry() and not f.geometry().isEmpty()
    ]
    best, best_gap = None, -1.0
    for f, p in points:
        if f["source"] != "rio" or not f["photo_path"]:
            continue
        gap = min((p.distance(q) for g, q in points if g.id() != f.id()), default=1e9)
        if gap > best_gap:
            best, best_gap = (f, p), gap
    return best


def do_identify() -> None:
    plugin = _plugin()
    layer = plugin._layer("Waarnemingen") if plugin else None
    if layer is None:
        return
    chosen = _isolated_rio_feature(layer)
    if chosen is None:
        return
    _, point = chosen
    if not plugin.identify_action.isChecked():
        plugin.identify_action.setChecked(True)
    canvas = _iface().mapCanvas()
    canvas.setExtent(
        QgsRectangle(point.x() - 2, point.y() - 2, point.x() + 2, point.y() + 2)
    )
    _settle()
    _click_map(QgsPointXY(point), layer)
    _settle()


def _has_pixmap(label) -> bool:
    pixmap = label.pixmap()
    return pixmap is not None and not pixmap.isNull()


def check_identify():
    plugin = _plugin()
    result, problems = _loaded_check(plugin)
    if result is None:
        return problems
    dock = plugin.observation_dock
    shown = dock.code_label.text()
    return [
        (plugin.identify_action.isChecked(), "Waarneming bekijken staat aan"),
        (dock.isVisible(), f"paneel Waarneming open: {shown}"),
        (dock.rio_label.isVisibleTo(dock), "regel 'Toegevoegd met RIO' te zien"),
        (_has_pixmap(dock.photo_label), "foto te zien"),
    ]


# Stap 5 -------------------------------------------------------------------


def do_checks_dock() -> None:
    plugin = _plugin()
    if plugin is None or plugin.result is None:
        return
    from ribx_viewer.gui.checks_dock import _INSPECTION_ROLE

    pipes = plugin._layer("Leidingen")
    placed = {f["inspection"] for f in pipes.getFeatures()} if pipes else set()
    table = plugin.checks_dock.table
    for row in range(table.rowCount()):
        item = table.item(row, 1)
        if item is not None and item.data(_INSPECTION_ROLE) in placed:
            break
    else:
        row = None
    if row is not None:
        table.scrollToItem(table.item(row, 1))
        center = table.visualItemRect(table.item(row, 1)).center()
        # Qt5 stuurt bij mouseDClick geen eerste klik; zonder die klik negeert de tabel hem
        QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=center)
        QTest.mouseDClick(table.viewport(), Qt.MouseButton.LeftButton, pos=center)
        _settle()
    QTest.mouseClick(plugin.checks_dock.report_button, Qt.MouseButton.LeftButton)
    QCoreApplication.processEvents()


def check_checks_dock():
    plugin = _plugin()
    result, problems = _loaded_check(plugin)
    if result is None:
        return problems
    pipes = plugin._layer("Leidingen")
    selected = pipes.selectedFeatures() if pipes else []
    extent = _iface().mapCanvas().extent()
    zoomed = bool(selected) and extent.contains(selected[0].geometry().boundingBox())
    urls = getattr(plugin, "handtest_urls", [])
    reports = [u for u in urls if u.startswith("file:") and u.endswith(".html")]
    # toLocalFile: op Windows is file:///C:/x geen /C:/x maar C:/x
    report_file = Path(QUrl(reports[-1]).toLocalFile()) if reports else None
    return [
        (plugin.checks_dock.isVisible(), "paneel Controle open"),
        (plugin.checks_dock.table.rowCount() > 0, "bevindingen in de tabel"),
        (
            zoomed,
            "dubbelklik zoomde naar leiding "
            + (str(selected[0]["pipe_ref"]) if selected else "(geen geselecteerd)")
            + f", kaart {extent.width():.0f} m breed",
        ),
        (
            report_file is not None and report_file.exists(),
            f"rapport opgeslagen en geopend: {report_file or 'niet gezien'}",
        ),
        (
            not any(u.startswith("http") for u in urls),
            "geen website geopend (geen verwijzing naar GWSW)",
        ),
    ]


# Stap 6 -------------------------------------------------------------------


def do_reopen() -> None:
    plugin = _plugin()
    if plugin is None:
        return
    if not plugin.identify_action.isChecked() and plugin._layer("Waarnemingen"):
        plugin.identify_action.setChecked(True)
    _open_ribx(plugin)
    _settle()
    canvas = _iface().mapCanvas()
    QTest.mouseClick(
        canvas.viewport(), Qt.MouseButton.LeftButton, pos=canvas.rect().center()
    )
    _settle()


def check_reopen():
    plugin = _plugin()
    result, problems = _loaded_check(plugin)
    if result is None:
        return problems
    groups = _groups(result.rf.path.name)
    layers = _layers_from(result.gpkg)
    return [
        (len(groups) == 1, f"{len(groups)} groep met de naam {result.rf.path.name}"),
        (len(layers) == 4, f"{len(layers)} lagen uit {result.gpkg.name}"),
        (True, "QGIS draait nog na een klik op de kaart"),
    ]


STEPS = [
    (
        "Plugin aanzetten",
        "Plugins > Plugins beheren en installeren > Geïnstalleerd: vink "
        "'RibX Viewer & Controle' aan.",
        "Een knop en een menu-item 'RibX openen...', en in het menu 'Handleiding'.",
        do_enable,
        check_enable,
    ),
    (
        "RibX openen met PDOK",
        "Klik op 'RibX openen...', kies de RibX en zeg Ja op de PDOK-vraag.",
        "De groep met vier lagen; bij de RIO-export ligt de leiding tussen de twee "
        "putten uit PDOK.",
        do_open,
        check_open,
    ),
    (
        "Ruiten en cirkels",
        "Kijk naar de waarnemingen op de kaart (inzoomen mag).",
        "RIO-waarnemingen als ruit, die van de inspecteur als cirkel.",
        do_symbols,
        check_symbols,
    ),
    (
        "Waarneming bekijken",
        "Zet 'Waarneming bekijken' aan en klik op een ruit.",
        "Het paneel Waarneming met 'Toegevoegd met RIO' en de foto.",
        do_identify,
        check_identify,
    ),
    (
        "Paneel Controle",
        "Dubbelklik een regel met een leiding en klik 'Rapport opslaan'.",
        "De kaart zoomt naar de leiding; het rapport opent in de browser. Er is geen "
        "knop naar een website.",
        do_checks_dock,
        check_checks_dock,
    ),
    (
        "Opnieuw openen",
        "Laat 'Waarneming bekijken' aan, open dezelfde RibX nog eens (Ja op PDOK) en "
        "klik daarna op de kaart.",
        "Geen dubbele lagen, en QGIS crasht niet bij de klik. 'Waarneming bekijken' "
        "staat daarna uit: de plugin zet hem uit zodra de oude lagen weggaan.",
        do_reopen,
        check_reopen,
    ),
]


def _format(results) -> str:
    return "\n".join(f"{'OK  ' if ok else 'FOUT'}  {text}" for ok, text in results)


def _safe(fn):
    try:
        return fn()
    except Exception:  # noqa: BLE001 - een fout in de test is ook een uitkomst
        return [(False, "fout in de test:\n" + traceback.format_exc())]


class HandTestDialog(QDialog):
    """Venster dat de handtest stap voor stap begeleidt."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Handtest RibX Viewer & Controle")
        self.setMinimumWidth(520)
        self.index = 0
        self.title = QLabel()
        self.todo = QLabel()
        self.look = QLabel()
        self.outcome = QLabel()
        for label in (self.todo, self.look, self.outcome):
            label.setWordWrap(True)
        self.outcome.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.do_button = QPushButton("Doe het voor mij")
        self.check_button = QPushButton("Controleer")
        self.next_button = QPushButton("Volgende stap")
        self.do_button.clicked.connect(self._do)
        self.check_button.clicked.connect(self._check)
        self.next_button.clicked.connect(self._next)
        buttons = QHBoxLayout()
        for button in (self.do_button, self.check_button, self.next_button):
            buttons.addWidget(button)
        layout = QVBoxLayout(self)
        for widget in (self.title, self.todo, self.look, self.outcome):
            layout.addWidget(widget)
        layout.addLayout(buttons)
        self._show_step()

    def _show_step(self) -> None:
        if _plugin() is not None:
            _record_urls(_plugin())
        title, todo, look, _, _ = STEPS[self.index]
        self.title.setText(f"<b>Stap {self.index + 1} van {len(STEPS)}: {title}</b>")
        self.todo.setText(f"Doe: {todo}")
        self.look.setText(f"Je hoort te zien: {look}")
        self.outcome.setText("")
        self.next_button.setEnabled(self.index + 1 < len(STEPS))

    def _do(self) -> None:
        _safe(STEPS[self.index][3])
        self._check()

    def _check(self) -> None:
        self.outcome.setText(_format(_safe(STEPS[self.index][4])))

    def _next(self) -> None:
        self.index += 1
        self._show_step()


def run_auto() -> None:
    """Alle stappen achter elkaar, met schermafdrukken; daarna QGIS sluiten."""
    out = Path(os.environ.get("HANDTEST_UIT") or ".")
    out.mkdir(parents=True, exist_ok=True)
    window = _iface().mainWindow()
    window.resize(1600, 1000)
    lines, all_ok = [], True
    for number, (title, _, look, do, check) in enumerate(STEPS, start=1):
        error = _safe(lambda: do() or [])
        results = error + _safe(check)
        _settle()
        window.grab().save(str(out / f"stap{number}.png"))
        all_ok = all_ok and all(ok for ok, _ in results)
        lines += [f"Stap {number}: {title}", f"  te zien: {look}", _format(results), ""]
    lines.append("ALLES OK" if all_ok else "NIET ALLES OK")
    (out / "uitkomst.txt").write_text("\n".join(lines), encoding="utf-8")
    # Eerst het project sluiten, zoals QGIS dat bij Afsluiten zelf doet; met lagen in
    # het project crasht QGIS 3.34 anders bij het opruimen van het lagenpaneel
    QgsProject.instance().setDirty(False)
    _iface().newProject(False)
    QgsApplication.exit(0 if all_ok else 1)


if AUTO:
    QTimer.singleShot(2000, run_auto)
else:
    handtest_dialog = HandTestDialog(qgis.utils.iface.mainWindow())
    handtest_dialog.show()
