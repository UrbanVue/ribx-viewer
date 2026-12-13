"""Ophalen van JSON via QGIS, zodat de proxy-instellingen van QGIS gelden."""

from __future__ import annotations

import json

from qgis.core import QgsBlockingNetworkRequest
from qgis.PyQt.QtCore import QUrl
from qgis.PyQt.QtNetwork import QNetworkRequest

from ..core.pdok import PdokError

TIMEOUT_MS = 20_000


def qgis_fetch(url: str) -> dict:
    """Haal een URL op en geef de JSON; mag in een achtergrondtaak.

    Raises:
        PdokError: Geen antwoord, een fout van de server of geen geldige JSON.
    """
    request = QNetworkRequest(QUrl(url))
    request.setTransferTimeout(TIMEOUT_MS)
    blocking = QgsBlockingNetworkRequest()
    error = blocking.get(request, forceRefresh=True)
    if error != QgsBlockingNetworkRequest.ErrorCode.NoError:
        raise PdokError(blocking.errorMessage() or "geen antwoord")
    content = bytes(blocking.reply().content())
    try:
        answer = json.loads(content.decode("utf-8"))
    except ValueError as exc:
        raise PdokError("geen geldig antwoord") from exc
    if not isinstance(answer, dict):
        raise PdokError("geen geldig antwoord")
    return answer
