#!/usr/bin/env python3
"""Maak de zip voor het QGIS-register: dist/ribx_viewer-<versie>.zip.

De versie komt uit ribx_viewer/metadata.txt. De zip bevat precies één map ribx_viewer/,
zonder __pycache__, .pyc, GeoPackages, systeembestanden (.DS_Store, Thumbs.db) en
kopieën van editors. Een binair bestand (.exe, .dll, .so, .pyd, .dylib) stopt het bouwen:
het register weigert die.

Exit-codes: 0 gelukt, 30 metadata.txt of versie ontbreekt, of een binair bestand.
"""

from __future__ import annotations

import configparser
import logging
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "ribx_viewer"
DIST = ROOT / "dist"

_SKIP_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}
_SKIP_SUFFIXES = {".pyc", ".gpkg", ".orig", ".rej", ".swp", ".bak"}
_BINARY_SUFFIXES = {".exe", ".dll", ".so", ".pyd", ".dylib"}

log = logging.getLogger("package")


class PackageError(Exception):
    """Het pakket kan zo niet naar het register."""


def version(plugin: Path = PLUGIN) -> str:
    """Versie uit metadata.txt."""
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(plugin / "metadata.txt", encoding="utf-8")
    return parser.get("general", "version")


def _included(path: Path) -> bool:
    """Waar als het bestand in het pakket hoort."""
    if not path.is_file() or "__pycache__" in path.parts:
        return False
    if path.name in _SKIP_NAMES or path.name.endswith("~"):
        return False
    return path.suffix.lower() not in _SKIP_SUFFIXES


def build(plugin: Path = PLUGIN, dist: Path = DIST) -> Path:
    """Schrijf de zip en geef het pad.

    Raises:
        PackageError: Er staat een binair bestand in de pluginmap.
    """
    files = [path for path in sorted(plugin.rglob("*")) if _included(path)]
    binaries = [p.name for p in files if p.suffix.lower() in _BINARY_SUFFIXES]
    if binaries:
        raise PackageError(f"binaire bestanden: {', '.join(binaries)}")
    dist.mkdir(parents=True, exist_ok=True)
    out = dist / f"ribx_viewer-{version(plugin)}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, path.relative_to(plugin.parent).as_posix())
    return out


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        out = build()
    except (OSError, configparser.Error, PackageError) as exc:
        log.error("Pakket maken mislukt: %s", exc)
        return 30
    log.info("%s", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
