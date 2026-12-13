"""Tests voor het openen van een film op de tellerstand (VLC zoeken, tellerstand lezen)."""

from __future__ import annotations

from pathlib import Path, PureWindowsPath

import pytest

from ribx_viewer.core import player


@pytest.mark.parametrize(
    "counter, seconds",
    [
        ("00:01:43", 103),
        ("1:43", 103),
        ("103", 103),
        ("00:01:43.5", 103),
        ("00:01:43,5", 103),
        (" 01:00:00 ", 3600),
        ("", None),
        (None, None),
        ("abc", None),
        ("1:2:3:4", None),
        ("-5", None),
        ("nan", None),
        ("inf", None),
        ("1e400", None),
        ("1:nan", None),
    ],
)
def test_counter_seconds(counter, seconds):
    assert player.counter_seconds(counter) == seconds


def test_vlc_candidates_windows():
    env = {
        "ProgramFiles": r"C:\Program Files",
        "ProgramFiles(x86)": r"C:\Program Files (x86)",
        "LOCALAPPDATA": r"C:\Users\Anne\AppData\Local",
    }
    found = [PureWindowsPath(p) for p in player.vlc_candidates("Windows", env)]
    assert found == [
        PureWindowsPath(r"C:\Program Files\VideoLAN\VLC\vlc.exe"),
        PureWindowsPath(r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe"),
        PureWindowsPath(r"C:\Users\Anne\AppData\Local\Programs\VideoLAN\VLC\vlc.exe"),
    ]


def test_vlc_candidates_windows_without_env():
    assert player.vlc_candidates("Windows", {}) == []


def test_vlc_candidates_macos():
    found = player.vlc_candidates("Darwin", {"HOME": "/Users/anne"})
    assert Path("/Applications/VLC.app/Contents/MacOS/VLC") in found
    assert Path("/Users/anne/Applications/VLC.app/Contents/MacOS/VLC") in found


def test_vlc_candidates_linux_flatpak():
    found = player.vlc_candidates("Linux", {"HOME": "/home/anne"})
    assert Path("/var/lib/flatpak/exports/bin/org.videolan.VLC") in found
    assert Path("/home/anne/.local/share/flatpak/exports/bin/org.videolan.VLC") in found


def test_find_vlc_in_path(monkeypatch):
    monkeypatch.setattr(player.shutil, "which", lambda name: "/usr/bin/vlc")
    assert player.find_vlc() == Path("/usr/bin/vlc")


def test_find_vlc_candidate(monkeypatch, tmp_path):
    vlc = tmp_path / "vlc"
    vlc.write_bytes(b"")
    monkeypatch.setattr(player.shutil, "which", lambda name: None)
    monkeypatch.setattr(player, "_registry_vlc", lambda: None)
    monkeypatch.setattr(player, "vlc_candidates", lambda system, env: [vlc])
    assert player.find_vlc() == vlc


def test_find_vlc_registry_first(monkeypatch, tmp_path):
    vlc = tmp_path / "vlc.exe"
    vlc.write_bytes(b"")
    monkeypatch.setattr(player.shutil, "which", lambda name: None)
    monkeypatch.setattr(player, "_registry_vlc", lambda: vlc)
    monkeypatch.setattr(player, "vlc_candidates", lambda system, env: [])
    assert player.find_vlc() == vlc


def test_find_vlc_none(monkeypatch, tmp_path):
    monkeypatch.setattr(player.shutil, "which", lambda name: None)
    monkeypatch.setattr(player, "_registry_vlc", lambda: None)
    monkeypatch.setattr(
        player, "vlc_candidates", lambda system, env: [tmp_path / "weg"]
    )
    assert player.find_vlc() is None


def test_registry_vlc_off_windows_is_none(monkeypatch):
    monkeypatch.setattr(player.platform, "system", lambda: "Linux")
    assert player._registry_vlc() is None


def test_vlc_arguments_keep_spaces_in_one_argument():
    film = Path("C:/Inspecties/Kastanjelaan één/L01 film.mpg")
    assert player.vlc_arguments(film, 103) == ["--start-time=103", str(film)]


@pytest.mark.parametrize(
    "name, expected", [("a.mpg", True), ("a.MP4", True), ("a.ipf", False)]
)
def test_plays_in_vlc(name, expected):
    assert player.plays_in_vlc(Path(name)) is expected
