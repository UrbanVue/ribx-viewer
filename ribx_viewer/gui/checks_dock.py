"""Paneel Controle: samenvatting, knoppen en de lijst met bevindingen."""

from __future__ import annotations

from qgis.gui import QgsDockWidget
from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.report import SCOPE_NOTE, not_shown_line, summary_line
from .styles import STATUS_COLORS

_LABELS = {"fout": "Fout", "waarschuwing": "Waarschuwing", "melding": "Melding"}
_INSPECTION_ROLE = Qt.ItemDataRole.UserRole


class ChecksDock(QgsDockWidget):
    """Toont de uitkomst van de controle.

    Signals:
        zoom_requested: Inspectienummer na een dubbelklik op een regel.
        report_requested: Knop *Rapport opslaan*.
        folder_requested: Knop *Map met foto's kiezen...*.
    """

    zoom_requested = pyqtSignal(int)
    report_requested = pyqtSignal()
    folder_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__("Controle", parent)
        self.setObjectName("RibxChecksDock")
        body = QWidget()
        layout = QVBoxLayout(body)
        self.summary_label = QLabel()
        self.not_shown_label = QLabel()
        self.scope_label = QLabel(SCOPE_NOTE)
        self.scope_label.setWordWrap(True)
        buttons = QHBoxLayout()
        self.report_button = QPushButton("Rapport opslaan")
        self.folder_button = QPushButton("Map met foto's kiezen...")
        self.report_button.clicked.connect(self.report_requested)
        self.folder_button.clicked.connect(self.folder_requested)
        for button in (self.report_button, self.folder_button):
            buttons.addWidget(button)
        buttons.addStretch()
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Ernst", "Leiding", "Controle", "Uitleg"])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.ResizeMode.Stretch
        )
        self.table.setToolTip("Dubbelklik op een regel om naar de leiding te gaan")
        self.table.cellDoubleClicked.connect(self._double_clicked)
        layout.addWidget(self.summary_label)
        layout.addWidget(self.not_shown_label)
        layout.addWidget(self.scope_label)
        layout.addLayout(buttons)
        layout.addWidget(self.table)
        self.setWidget(body)

    def show_result(self, result) -> None:
        """Vul het paneel met een `LoadResult`."""
        self.summary_label.setText(summary_line(result.rf))
        self.not_shown_label.setText(not_shown_line(result.rf))
        self.table.setRowCount(len(result.findings))
        for row, finding in enumerate(result.findings):
            pipe = finding.pipe_ref or (
                "(bestand)" if finding.inspection is None else f"#{finding.inspection}"
            )
            values = [
                _LABELS.get(finding.severity, finding.severity),
                pipe,
                finding.check,
                finding.message,
            ]
            for column, text in enumerate(values):
                item = QTableWidgetItem(text)
                item.setData(_INSPECTION_ROLE, finding.inspection)
                if column == 0 and finding.severity in STATUS_COLORS:
                    item.setForeground(QColor(STATUS_COLORS[finding.severity]))
                self.table.setItem(row, column, item)
        self.table.resizeColumnsToContents()

    def _double_clicked(self, row: int, column: int) -> None:
        item = self.table.item(row, column)
        inspection = item.data(_INSPECTION_ROLE) if item else None
        if inspection is not None:
            self.zoom_requested.emit(int(inspection))
