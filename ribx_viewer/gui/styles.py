"""Vaste stijl van de lagen. In code in plaats van QML, zodat de stijl te testen is."""

from __future__ import annotations

from qgis.core import (
    QgsCategorizedSymbolRenderer,
    QgsLineSymbol,
    QgsMarkerSymbol,
    QgsPalLayerSettings,
    QgsRendererCategory,
    QgsTextBufferSettings,
    QgsTextFormat,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
)
from qgis.PyQt.QtGui import QColor

# Groepen uit de opbouw van de codes in EN 13508-2, niet de RIONED-classificatie.
GROUP_COLORS = {"BA": "#7b3294", "BB": "#008837", "BC": "#2166ac", "BD": "#737373"}
UNKNOWN_COLOR = "#000000"
STATUS_COLORS = {"in orde": "#9e9e9e", "waarschuwing": "#f39c12", "fout": "#d62728"}

_GROUP_LABELS = {
    "BA": "BA constructie",
    "BB": "BB werking",
    "BC": "BC inventarisatie",
    "BD": "BD overig",
    "onbekend": "onbekende code",
}
_SOURCES = {
    "inspector": ("circle", "inspecteur"),
    "rio": ("diamond", "later toegevoegd met RIO"),
}

_GROUP_EXPRESSION = (
    "CASE WHEN \"grp\" IN ('BA', 'BB', 'BC', 'BD') THEN \"grp\" ELSE 'onbekend' END"
    " || '|' || coalesce(\"source\", 'inspector')"
)


def style_pipes(layer: QgsVectorLayer) -> None:
    """Grijs; oranje bij een waarschuwing en rood bij een fout uit de controle."""
    categories = []
    for status, color in STATUS_COLORS.items():
        symbol = QgsLineSymbol.createSimple(
            {"line_color": color, "line_width": "0.8", "capstyle": "round"}
        )
        categories.append(QgsRendererCategory(status, symbol, status))
    layer.setRenderer(QgsCategorizedSymbolRenderer("status", categories))
    layer.triggerRepaint()


def style_manholes(layer: QgsVectorLayer) -> None:
    """Witte cirkel met zwarte rand en de putnaam als label."""
    symbol = QgsMarkerSymbol.createSimple(
        {
            "name": "circle",
            "color": "#ffffff",
            "outline_color": "#000000",
            "size": "2.2",
        }
    )
    layer.renderer().setSymbol(symbol)
    text = QgsTextFormat()
    text.setSize(8)
    buffer = QgsTextBufferSettings()
    buffer.setEnabled(True)
    buffer.setColor(QColor("#ffffff"))
    text.setBuffer(buffer)
    settings = QgsPalLayerSettings()
    settings.fieldName = "name"
    settings.setFormat(text)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
    layer.setLabelsEnabled(True)
    layer.triggerRepaint()


def style_observations(layer: QgsVectorLayer) -> None:
    """Kleur per groep (BA, BB, BC, BD); cirkel voor de inspecteur, ruit voor RIO."""
    categories = []
    colors = dict(GROUP_COLORS, onbekend=UNKNOWN_COLOR)
    for source, (shape, source_label) in _SOURCES.items():
        for group, color in colors.items():
            symbol = QgsMarkerSymbol.createSimple(
                {
                    "name": shape,
                    "color": color,
                    "outline_color": "#ffffff",
                    "size": "3" if shape == "circle" else "3.6",
                }
            )
            label = f"{_GROUP_LABELS[group]} ({source_label})"
            categories.append(QgsRendererCategory(f"{group}|{source}", symbol, label))
    layer.setRenderer(QgsCategorizedSymbolRenderer(_GROUP_EXPRESSION, categories))
    layer.triggerRepaint()
