"""QGIS voor de tests van de schil, één keer per sessie."""

from __future__ import annotations

import pytest

# Zonder QGIS (de kale venv) worden deze tests overgeslagen in plaats van te falen.
pytest.importorskip("qgis.core")


@pytest.fixture(scope="session")
def qgis_app():
    from qgis.core import QgsApplication

    app = QgsApplication([], True)
    app.initQgis()
    yield app
    app.exitQgis()
