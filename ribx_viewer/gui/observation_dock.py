"""Paneel Waarneming: gegevens, foto en film van de aangeklikte waarneming."""

from __future__ import annotations

from pathlib import Path

from qgis.gui import QgsDockWidget
from qgis.PyQt.QtCore import QProcess, Qt, QUrl, pyqtSignal
from qgis.PyQt.QtGui import QDesktopServices, QPixmap
from qgis.PyQt.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from ..core.checks import CODE_SOURCE, code_descriptions, dutch_number
from ..core.player import counter_seconds, find_vlc, plays_in_vlc, vlc_arguments

PHOTO_WIDTH = 320
IPF_NOTE = "Een .ipf opent alleen als de IBAK-viewer is geïnstalleerd."
VIDEO_BUTTON = "Film openen"


class _ClickableLabel(QLabel):
    clicked = pyqtSignal()

    def mouseReleaseEvent(self, event):  # noqa: N802 - Qt-naam
        self.clicked.emit()
        super().mouseReleaseEvent(event)


def _found(path: str | None, name: str | None, folder: Path) -> Path | None:
    """Het bestand uit het GeoPackage, anders naast de RibX; None als het er niet is."""
    for candidate in (path, str(folder / name) if name else None):
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    return None


def _line(label: str, *values) -> str | None:
    shown = [str(v) for v in values if v not in (None, "")]
    return f"{label}: {' / '.join(shown)}" if shown else None


class ObservationDock(QgsDockWidget):
    """Toont één waarneming, met de korte omschrijving van de code uit het GWSW."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__("Waarneming", parent)
        self.setObjectName("RibxObservationDock")
        self._photo: Path | None = None
        self._video: Path | None = None
        self._vlc: Path | None = None
        self._seconds: int | None = None
        body = QWidget()
        layout = QVBoxLayout(body)
        self.code_label = QLabel()
        self.code_label.setStyleSheet("font-weight: bold; font-size: 14pt;")
        self._descriptions = code_descriptions()
        self.description_label = QLabel()
        self.description_label.setWordWrap(True)
        self.source_label = QLabel(CODE_SOURCE)
        self.source_label.setStyleSheet("color: gray; font-size: 8pt;")
        self.rio_label = QLabel("Toegevoegd met RIO")
        self.details_label = QLabel()
        self.details_label.setWordWrap(True)
        self.details_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.photo_label = _ClickableLabel()
        self.photo_label.setToolTip("Klik om de foto groot te openen")
        self.photo_label.clicked.connect(self._open_photo)
        self.video_label = QLabel()
        self.video_button = QPushButton(VIDEO_BUTTON)
        self.video_button.clicked.connect(self._open_video)
        self.seek_label = QLabel()
        self.ipf_label = QLabel(IPF_NOTE)
        self.ipf_label.setWordWrap(True)
        for widget in (
            self.code_label,
            self.description_label,
            self.source_label,
            self.rio_label,
            self.details_label,
            self.photo_label,
            self.video_label,
            self.seek_label,
            self.video_button,
            self.ipf_label,
        ):
            layout.addWidget(widget)
        layout.addStretch()
        self.setWidget(body)
        self.clear()

    def clear(self) -> None:
        """Leeg paneel."""
        self._photo = self._video = self._vlc = None
        self._seconds = None
        self.code_label.setText("Klik op een waarneming")
        self.details_label.clear()
        self.photo_label.clear()
        self.video_label.clear()
        self.description_label.hide()
        self.source_label.hide()
        self.rio_label.hide()
        self.ipf_label.hide()
        self.seek_label.hide()
        self.video_button.setText(VIDEO_BUTTON)
        self.video_button.setEnabled(False)

    def show_feature(self, attrs: dict, ribx_folder: Path) -> None:
        """Toon de attributen van een waarneming uit de laag Waarnemingen."""
        self.clear()
        get = attrs.get
        self.code_label.setText(f"{get('code') or '?'}  ({get('pipe_ref') or '-'})")
        description = self._descriptions.get(get("code") or "")
        self.description_label.setText(description or "")
        self.description_label.setVisible(description is not None)
        self.source_label.setVisible(description is not None)
        self.rio_label.setVisible(get("source") == "rio")
        distance = get("distance")
        where = f"{dutch_number(distance, 2)} m" if distance is not None else None
        if get("continuous"):
            until = get("until")
            end = f", tot {dutch_number(until)} m" if until is not None else ""
            where = f"{where or '?'} (doorlopend {get('continuous')}{end})"
        lines = [
            _line("Kenmerken", get("char1"), get("char2"), get("char3")),
            _line("Maten", get("quant1"), get("quant2")),
            _line("Klokstand", get("clock1"), get("clock2")),
            _line("Afstand", where),
            _line("Verbinding", get("joint")),
            _line("Opmerking", get("remark")),
        ]
        self.details_label.setText("\n".join(line for line in lines if line))
        self._photo = _found(get("photo_path"), get("photo"), ribx_folder)
        if self._photo:
            pixmap = QPixmap(str(self._photo))
            self.photo_label.setPixmap(
                pixmap.scaledToWidth(
                    PHOTO_WIDTH, Qt.TransformationMode.SmoothTransformation
                )
            )
        elif get("photo"):
            self.photo_label.setText(f"Foto {get('photo')} niet gevonden")
        video = get("video")
        self._video = _found(get("video_path"), video, ribx_folder)
        if video:
            time = f" bij {get('video_time')}" if get("video_time") else ""
            state = "" if self._video else " (niet gevonden)"
            self.video_label.setText(f"Film: {video}{time}{state}")
            self.ipf_label.setVisible(video.lower().endswith(".ipf"))
        self.video_button.setEnabled(self._video is not None)
        self._prepare_seek(get("video_time"))

    def _open_photo(self) -> None:
        if self._photo:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._photo)))

    def _prepare_seek(self, counter: str | None) -> None:
        """Met VLC: de knop opent op de tellerstand. Zonder VLC: zeg waarheen te
        spoelen."""
        if self._video is None or not plays_in_vlc(self._video):
            return
        seconds = counter_seconds(counter)
        if seconds is None:
            return
        counter = counter.strip()
        vlc = find_vlc()
        if vlc is not None:
            self._vlc, self._seconds = vlc, seconds
            self.video_button.setText(f"{VIDEO_BUTTON} op {counter}")
        else:
            self.seek_label.setText(f"Spoel in de film naar {counter}.")
            self.seek_label.show()

    def _open_video(self) -> None:
        """VLC op de tellerstand als dat kan, anders het standaardprogramma."""
        if self._video is None:
            return
        if self._vlc is not None and self._seconds is not None:
            arguments = vlc_arguments(self._video, self._seconds)
            result = QProcess.startDetached(str(self._vlc), arguments)
            # PyQt5 geeft soms een bool, PyQt6 altijd (gelukt, pid)
            started = result[0] if isinstance(result, tuple) else bool(result)
            if started:
                return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._video)))
