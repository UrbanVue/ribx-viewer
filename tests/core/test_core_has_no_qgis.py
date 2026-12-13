"""De kern moet zonder QGIS te gebruiken zijn."""

from __future__ import annotations

import ast
from pathlib import Path

CORE = Path(__file__).resolve().parents[2] / "ribx_viewer" / "core"


def test_core_has_no_qgis():
    modules = sorted(CORE.glob("*.py"))
    assert modules, "geen modules gevonden in ribx_viewer/core"
    for module in modules:
        tree = ast.parse(module.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            for name in names:
                assert not name.startswith("qgis"), f"{module.name} importeert {name}"
