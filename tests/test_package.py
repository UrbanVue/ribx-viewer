"""Tests voor het pakket voor het QGIS-register (scripts/package.py)."""

from __future__ import annotations

import importlib.util
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _package():
    spec = importlib.util.spec_from_file_location(
        "package", ROOT / "scripts" / "package.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _fake_plugin(tmp_path: Path) -> Path:
    plugin = tmp_path / "src" / "ribx_viewer"
    (plugin / "core" / "__pycache__").mkdir(parents=True)
    (plugin / "__init__.py").write_text("")
    (plugin / "metadata.txt").write_text("[general]\nversion=9.9.9\n")
    (plugin / "icon.png").write_bytes(b"png")
    (plugin / "core" / "a.py").write_text("")
    for junk in (
        "core/__pycache__/a.cpython-312.pyc",
        "core/b.pyc",
        ".DS_Store",
        "Thumbs.db",
        "x.gpkg",
        "a.py~",
        "a.py.orig",
    ):
        (plugin / junk).write_bytes(b"")
    return plugin


def test_package_layout(tmp_path):
    package = _package()
    out = package.build(_fake_plugin(tmp_path), tmp_path / "dist")
    assert out == tmp_path / "dist" / "ribx_viewer-9.9.9.zip"
    assert sorted(zipfile.ZipFile(out).namelist()) == [
        "ribx_viewer/__init__.py",
        "ribx_viewer/core/a.py",
        "ribx_viewer/icon.png",
        "ribx_viewer/metadata.txt",
    ]


@pytest.mark.parametrize("name", ["x.dll", "x.exe", "x.so", "x.pyd", "x.dylib"])
def test_package_refuses_binaries(tmp_path, name):
    package = _package()
    plugin = _fake_plugin(tmp_path)
    (plugin / name).write_bytes(b"")
    with pytest.raises(package.PackageError, match=name):
        package.build(plugin, tmp_path / "dist")


def test_real_package(tmp_path):
    package = _package()
    out = package.build(package.PLUGIN, tmp_path)
    names = zipfile.ZipFile(out).namelist()
    assert {name.split("/")[0] for name in names} == {"ribx_viewer"}
    for needed in (
        "__init__.py",
        "metadata.txt",
        "LICENSE",
        "icon.png",
        "icons/waarneming.png",
        "handleiding.pdf",
    ):
        assert f"ribx_viewer/{needed}" in names
    assert not [n for n in names if "__pycache__" in n or n.endswith(".pyc")]
    assert out.stat().st_size < 25 * 1024 * 1024


def test_no_internal_names_in_plugin():
    internal = ("SDD", "urbanvue-rio", "uv-server", "server-1", "server-2", "/home/")
    for path in (ROOT / "ribx_viewer").rglob("*"):
        if path.suffix in {".py", ".txt", ".csv"} and "__pycache__" not in path.parts:
            text = path.read_text(encoding="utf-8")
            for name in internal:
                assert name not in text, f"{name} in {path.name}"
