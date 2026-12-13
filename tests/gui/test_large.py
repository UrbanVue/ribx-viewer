"""Een groot verzonnen bestand: 2.000 leidingen met elk 10 waarnemingen.

Meet de laadtijd per stap; draai met `-o log_cli=true` om de tijden te zien.
"""

from __future__ import annotations

import logging
import time

from helpers import DEFAULT_FIELDS, ribx, write, zb_a

PIPES = 2000
OBSERVATIONS = 10
BUDGET_S = 60.0

log = logging.getLogger("test_large")


def _large_ribx() -> bytes:
    blocks = []
    for i in range(PIPES):
        x, y = 100000.0 + (i % 50) * 40, 450000.0 + (i // 50) * 40
        fields = DEFAULT_FIELDS | {
            "AAA": f"L{i}",
            "AAD": f"P{i}",
            "AAF": f"P{i + 1}",
            "AAB": f"P{i}",
        }
        zcs = [
            {"A": "BAB" if j % 2 else "BBA", "I": f"{j * 3},0", "M": f"L{i}_{j}.jpg"}
            for j in range(OBSERVATIONS)
        ]
        coords = {"AAE": (x, y), "AAG": (x + 30.0, y + 2.0)}
        blocks.append(zb_a(fields=fields, coords=coords, zcs=zcs))
    return ribx(*blocks)


def test_large_file_load_time(qgis_app, tmp_path):
    from ribx_viewer.gui.loader import finish, prepare

    path = write(tmp_path, _large_ribx(), name="groot.ribx")
    start = time.perf_counter()
    rf, lines, files = prepare(path, None)
    read_s = time.perf_counter() - start
    sources = {number: "ribx" for number, line in lines.items() if line}
    result = finish(rf, lines, sources, files, None, tmp_path / "groot.gpkg")
    total_s = time.perf_counter() - start
    log.info(
        "%d leidingen, %d waarnemingen, %.1f MB: lezen %.2f s, controle en "
        "GeoPackage %.2f s, totaal %.2f s",
        PIPES,
        PIPES * OBSERVATIONS,
        path.stat().st_size / 1e6,
        read_s,
        total_s - read_s,
        total_s,
    )
    assert len(result.rf.inspections) == PIPES
    assert sum(len(i.observations) for i in result.rf.inspections) == 20000
    assert result.gpkg.exists()
    assert total_s < BUDGET_S
