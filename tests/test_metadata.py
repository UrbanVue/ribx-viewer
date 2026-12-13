"""Tests voor metadata.txt: wat het QGIS-register vraagt."""

from __future__ import annotations

import configparser
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1] / "ribx_viewer"
REQUIRED = [
    "name",
    "qgisMinimumVersion",
    "qgisMaximumVersion",
    "description",
    "about",
    "version",
    "author",
    "email",
    "homepage",
    "repository",
    "tracker",
    "tags",
    "icon",
    "experimental",
    "changelog",
]


def _meta() -> configparser.SectionProxy:
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(PLUGIN / "metadata.txt", encoding="utf-8")
    return parser["general"]


def test_metadata_complete():
    meta = _meta()
    for key in REQUIRED:
        assert meta.get(key), key
    assert meta["version"] == "0.2.1"
    assert meta["qgisMinimumVersion"] == "3.34"
    assert meta["qgisMaximumVersion"] == "4.99"
    assert meta["author"] == "UrbanVue"
    assert meta["email"] == "info@urbanvue.nl"
    assert meta["homepage"] == "https://github.com/UrbanVue/ribx-viewer"
    assert meta["repository"] == "https://github.com/UrbanVue/ribx-viewer"
    assert meta["tracker"] == "https://github.com/UrbanVue/ribx-viewer/issues"
    assert not meta.getboolean("experimental")
    assert (PLUGIN / meta["icon"]).is_file()


def test_tags():
    tags = [tag.strip() for tag in _meta()["tags"].split(",")]
    assert tags == [
        "ribx",
        "riool",
        "rioolinspectie",
        "riolering",
        "gwsw",
        "nen-en 13508-2",
        "sewer",
        "inspection",
        "urbanvue",
    ]


def test_changelog_names_versions():
    changelog = _meta()["changelog"]
    assert changelog.strip().startswith("0.2.1")
    assert "0.2.0" in changelog
    assert "0.1.0" in changelog


def test_about_says_free_local_and_not_rioned():
    meta = _meta()
    english, dutch = meta["about"], meta["about[nl]"]
    for word in ("UrbanVue", "Free", "no account", "own computer", "not a product"):
        assert word in english, word
    for word in (
        "UrbanVue",
        "Gratis",
        "zonder account",
        "eigen computer",
        "geen product",
    ):
        assert word in dutch, word
    assert "Stichting RIONED" in english and "Stichting RIONED" in dutch


def test_about_names_pdok():
    meta = _meta()
    assert "PDOK" in meta["about"] and "PDOK" in meta["about[nl]"]


def test_no_em_dash():
    assert "\u2014" not in (PLUGIN / "metadata.txt").read_text(encoding="utf-8")


def test_about_describes_rio_as_detection_and_gwsw_names():
    meta = _meta()
    english, dutch = meta["about"], meta["about[nl]"]
    assert "side by side" not in english and "naast elkaar" not in dutch
    assert "AI sees, you decide" in english and "AI kijkt, jij beslist" in dutch
    assert "GWSW" in english and "GWSW" in dutch
    assert "GWSW" in meta["changelog"]


def test_readme_badges_follow_metadata():
    """De badges in de README volgen de versie en de minimale QGIS-versie."""
    meta = _meta()
    readme = (PLUGIN.parent / "README.md").read_text(encoding="utf-8")
    assert f"img.shields.io/badge/versie-{meta['version']}-" in readme
    assert f"img.shields.io/badge/QGIS-{meta['qgisMinimumVersion']}%2B" in readme
