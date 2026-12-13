"""Een RibX laden in QGIS: lezen en schrijven op de achtergrond, PDOK alleen na een
ja."""

from __future__ import annotations

import logging
import sqlite3
import tempfile
import traceback
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from qgis.core import (
    Qgis,
    QgsApplication,
    QgsLayerTreeGroup,
    QgsMessageLog,
    QgsProject,
    QgsTask,
    QgsVectorLayer,
)
from qgis.PyQt.QtCore import QObject, pyqtSignal
from qgis.PyQt.QtWidgets import QFileDialog, QMessageBox, QWidget

from ..core.checks import build_file_index, plural, run_checks
from ..core.geometry import ribx_line
from ..core.model import Finding, Inspection, Line, RibxFile
from ..core.pdok import Fetch, PdokCancelled, PdokError, locate
from ..core.reader import RibxError, read_ribx
from .geopackage import (
    LAYER_MANHOLES,
    LAYER_OBSERVATIONS,
    LAYER_PIPES,
    TABLE_CHECKS,
    write_geopackage,
)
from .network import qgis_fetch
from .styles import style_manholes, style_observations, style_pipes

log = logging.getLogger(__name__)

TITLE = "RibX Viewer & Controle"

# Laagnaam in het GeoPackage, naam in QGIS, stijl. Bovenste laag eerst.
_LAYERS = [
    (LAYER_OBSERVATIONS, "Waarnemingen", style_observations),
    (LAYER_MANHOLES, "Putten", style_manholes),
    (LAYER_PIPES, "Leidingen", style_pipes),
    (TABLE_CHECKS, "Controle", None),
]


@dataclass
class LoadResult:
    """Alles wat na het laden nodig is voor kaart, panelen en rapport."""

    rf: RibxFile
    lines: dict[int, Line | None]
    line_sources: dict[int, str]
    files: dict[str, Path]
    findings: list[Finding]
    gpkg: Path


def gpkg_path(ribx: Path) -> Path:
    """`<stam>.gpkg` naast de RibX."""
    return Path(ribx).with_suffix(".gpkg")


def _writable(folder: Path) -> bool:
    """Probeer echt een bestand te maken; os.access zegt op Windows te weinig."""
    try:
        with tempfile.TemporaryFile(dir=folder):
            return True
    except OSError:
        return False


def is_plugin_gpkg(path: Path) -> bool:
    """Waar als het bestand een GeoPackage van deze plugin is (met de tabel
    `controle`)."""
    try:
        uri = Path(path).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            row = db.execute(
                "SELECT 1 FROM gpkg_contents WHERE table_name = ?", (TABLE_CHECKS,)
            ).fetchone()
    except (sqlite3.Error, OSError, ValueError):
        return False
    return row is not None


def cancellable_fetch(
    fetch: Fetch,
    is_canceled: Callable[[], bool],
    set_progress: Callable[[float], None],
    total: int,
) -> Fetch:
    """Een fetch die stopt als de taak is afgebroken en de voortgang bijhoudt."""
    done = 0

    def wrapped(url: str) -> dict:
        nonlocal done
        if is_canceled():
            raise PdokCancelled("afgebroken")
        answer = fetch(url)
        done += 1
        set_progress(min(100.0, 100.0 * done / max(total, 1)))
        return answer

    return wrapped


def output_dir(ribx: Path, ask: Callable[[], Path | None]) -> Path | None:
    """De map voor het GeoPackage: die van de RibX, of anders wat de gebruiker kiest."""
    folder = Path(ribx).parent
    return folder if _writable(folder) else ask()


def prepare(
    ribx: Path, extra: Path | None
) -> tuple[RibxFile, dict[int, Line | None], dict[str, Path]]:
    """Lees de RibX, bepaal de ligging uit het bestand zelf en zoek de bestanden
    ernaast.

    Aansluitleidingen krijgen geen lijn (spec §6.2): ze tellen mee als niet getoond.
    """
    rf = read_ribx(ribx)
    lines = {
        insp.number: None if insp.is_connection else ribx_line(insp)
        for insp in rf.inspections
    }
    return rf, lines, build_file_index(Path(ribx).parent, extra)


def needs_pdok(rf: RibxFile, lines: dict[int, Line | None]) -> list[Inspection]:
    """Leidingen zonder bruikbare ligging; aansluitleidingen tellen niet mee."""
    return [
        insp
        for insp in rf.inspections
        if lines.get(insp.number) is None and not insp.is_connection
    ]


def apply_pdok(
    rf: RibxFile, lines: dict[int, Line | None], fetch: Fetch
) -> tuple[dict[int, Line | None], dict[int, str], str | None, list[str]]:
    """Vul de ontbrekende ligging aan uit PDOK.

    Returns:
        De lijnen, de herkomst per lijn ("ribx" of "pdok"), als PDOK niet
        bereikbaar was of de gebruiker afbrak de tekst voor de melding, en de
        meldingen over een AAM die in PDOK geen gemeente is. Wat vóór de fout al
        gevonden was, blijft staan.
    """
    new_lines = dict(lines)
    sources = {number: "ribx" for number, line in lines.items() if line}
    note = None
    municipality_notes: list[str] = []
    try:
        found, municipality_notes = locate(needs_pdok(rf, lines), fetch)
    except PdokCancelled as exc:
        found, note = exc.partial, "PDOK-opzoeking afgebroken door de gebruiker"
    except PdokError as exc:
        found, note = exc.partial, f"PDOK niet bereikbaar: {exc}"
    for number, line in found.items():
        new_lines[number] = line
        sources[number] = "pdok"
    return new_lines, sources, note, municipality_notes


def finish(
    rf: RibxFile,
    lines: dict[int, Line | None],
    sources: dict[int, str],
    files: dict[str, Path],
    pdok_note: str | None,
    out: Path,
    municipality_notes: list[str] | None = None,
) -> LoadResult:
    """Controleer en schrijf het GeoPackage."""
    findings = run_checks(rf, files, lines, pdok_note, municipality_notes)
    write_geopackage(rf, lines, sources, files, findings, out)
    return LoadResult(rf, lines, sources, files, findings, out)


def error_message(exc: BaseException) -> str:
    """Tekst voor de gebruiker, nooit een traceback."""
    if isinstance(exc, RibxError):
        return str(exc)
    return f"Openen mislukt: {exc}"


def _same_file(layer, gpkg: Path) -> bool:
    source = layer.source().split("|", 1)[0]
    try:
        return Path(source).resolve() == Path(gpkg).resolve()
    except OSError:
        return False


def remove_layers(project: QgsProject, gpkg: Path) -> None:
    """Haal alle lagen uit dit GeoPackage uit het project (op Windows zit het anders op
    slot)."""
    ids = [lid for lid, layer in project.mapLayers().items() if _same_file(layer, gpkg)]
    if ids:
        project.removeMapLayers(ids)


def add_layers(project: QgsProject, result: LoadResult) -> QgsLayerTreeGroup:
    """Zet de lagen met stijl in een groep met de bestandsnaam; oude lagen eerst weg."""
    name = result.rf.path.name
    remove_layers(project, result.gpkg)
    root = project.layerTreeRoot()
    for node in list(root.children()):
        if isinstance(node, QgsLayerTreeGroup) and node.name() == name:
            root.removeChildNode(node)
    group = root.insertGroup(0, name)
    for layer_name, title, style in _LAYERS:
        layer = QgsVectorLayer(f"{result.gpkg}|layername={layer_name}", title, "ogr")
        if style is not None:
            style(layer)
        project.addMapLayer(layer, False)
        group.addLayer(layer)
    return group


class RibxLoader(QObject):
    """Laadt een RibX in twee achtergrondtaken met de PDOK-vraag ertussen.

    Signals:
        loaded: Een `LoadResult` als alles klaar is.
        failed: Een tekst voor de gebruiker als het mislukt.
        busy_changed: Waar zolang er geladen wordt.
    """

    loaded = pyqtSignal(object)
    failed = pyqtSignal(str)
    busy_changed = pyqtSignal(bool)

    def __init__(
        self, parent: QObject | None = None, project: QgsProject | None = None
    ):
        super().__init__(parent)
        self._project = project
        self._busy = False
        self._task: QgsTask | None = None
        self.ask_pdok: Callable[[int], bool] = self._ask_pdok
        self.ask_folder: Callable[[], Path | None] = self._ask_folder
        self.ask_overwrite: Callable[[Path], bool] = self._ask_overwrite
        self.fetch: Fetch = qgis_fetch

    @property
    def busy(self) -> bool:
        """Waar zolang er geladen wordt."""
        return self._busy

    def _set_busy(self, busy: bool) -> None:
        if busy != self._busy:
            self._busy = busy
            self.busy_changed.emit(busy)

    def _widget(self) -> QWidget | None:
        parent = self.parent()
        return parent if isinstance(parent, QWidget) else None

    def _ask_pdok(self, count: int) -> bool:
        text = (
            f"{plural(count, 'leiding', 'leidingen')} zonder bruikbare ligging. "
            "Putten opzoeken in PDOK (alleen de putnamen worden verstuurd)?"
        )
        answer = QMessageBox.question(
            self._widget(),
            TITLE,
            text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def _ask_folder(self) -> Path | None:
        folder = QFileDialog.getExistingDirectory(
            self._widget(),
            "De map van de RibX is alleen-lezen: kies een map voor het GeoPackage",
        )
        return Path(folder) if folder else None

    def _ask_overwrite(self, gpkg: Path) -> bool:
        text = (
            f"{gpkg.name} bestaat al en is niet door deze plugin gemaakt. "
            "Overschrijven?"
        )
        answer = QMessageBox.question(
            self._widget(),
            TITLE,
            text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def open(self, ribx: Path, extra: Path | None = None) -> None:
        """Begin met laden; doet niets zolang een vorige keer nog bezig is."""
        if self._busy:
            return
        ribx = Path(ribx)
        self._set_busy(True)
        folder = output_dir(ribx, self.ask_folder)
        if folder is None:
            self._set_busy(False)
            return
        out = folder / gpkg_path(ribx).name
        if out.exists() and not is_plugin_gpkg(out) and not self.ask_overwrite(out):
            self._set_busy(False)
            return
        self._start(
            QgsTask.fromFunction(
                f"RibX lezen: {ribx.name}",
                lambda task: prepare(ribx, extra),
                on_finished=lambda exc, result=None: self._prepared(out, exc, result),
            )
        )

    def _start(self, task: QgsTask) -> None:
        self._task = task
        QgsApplication.taskManager().addTask(task)

    def _prepared(self, out: Path, exc: BaseException | None, result) -> None:
        """Hoofdthread: oude lagen weg, PDOK vragen, dan schrijven op de achtergrond."""
        try:
            if exc is not None:
                raise exc
            rf, lines, files = result
            remove_layers(self._project or QgsProject.instance(), out)
            missing = needs_pdok(rf, lines)
            use_pdok = bool(missing) and self.ask_pdok(len(missing))
            fetch = self.fetch
            self._start(
                QgsTask.fromFunction(
                    f"RibX controleren: {rf.path.name}",
                    lambda task: self._write(
                        task, rf, lines, files, use_pdok, fetch, out
                    ),
                    on_finished=self._written,
                )
            )
        except Exception as error:  # noqa: BLE001 - elke fout naar de gebruiker
            self._fail(error)

    @staticmethod
    def _write(
        task, rf, lines, files, use_pdok: bool, fetch: Fetch, out: Path
    ) -> LoadResult:
        if use_pdok:
            missing = needs_pdok(rf, lines)
            names = {n for insp in missing for n in (insp.node1, insp.node2) if n}
            fetch = cancellable_fetch(
                fetch, task.isCanceled, task.setProgress, len(names) + len(missing)
            )
            lines, sources, note, municipality_notes = apply_pdok(rf, lines, fetch)
        else:
            sources = {number: "ribx" for number, line in lines.items() if line}
            note, municipality_notes = None, []
        return finish(rf, lines, sources, files, note, out, municipality_notes)

    def _written(self, exc: BaseException | None, result=None) -> None:
        if exc is not None:
            self._fail(exc)
            return
        self._task = None
        self._set_busy(False)
        self.loaded.emit(result)

    def _fail(self, exc: BaseException) -> None:
        if not isinstance(exc, RibxError):
            detail = "".join(
                traceback.format_exception(type(exc), exc, exc.__traceback__)
            )
            QgsMessageLog.logMessage(detail, TITLE, Qgis.MessageLevel.Critical)
        self._task = None
        self._set_busy(False)
        self.failed.emit(error_message(exc))
