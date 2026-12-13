"""Een film openen op de tellerstand: VLC zoeken en de tellerstand lezen.

Alleen het zoeken en de argumenten; het starten zelf gebeurt in het paneel (Qt).
"""

from __future__ import annotations

import math
import os
import platform
import shutil
from collections.abc import Mapping
from pathlib import Path

_VLC_IN_FOLDER = ("VideoLAN", "VLC", "vlc.exe")
_FLATPAK_VLC = ("flatpak", "exports", "bin", "org.videolan.VLC")
_NOT_FOR_VLC = {".ipf"}  # IBAK Panoramo: alleen de IBAK-viewer


def counter_seconds(counter: str | None) -> int | None:
    """Tellerstand als hele seconden: '00:01:43', '1:43' en '103' worden 103.

    Returns:
        De seconden, of None als de tellerstand leeg of onleesbaar is.
    """
    if not counter or not counter.strip():
        return None
    parts = counter.strip().replace(",", ".").split(":")
    if len(parts) > 3:
        return None
    try:
        values = [float(part) for part in parts]
    except ValueError:
        return None
    if any(value < 0 or not math.isfinite(value) for value in values):
        return None
    total = 0.0
    for value in values:
        total = total * 60 + value
    if not math.isfinite(total):
        return None
    return int(total)


def vlc_candidates(system: str, env: Mapping[str, str]) -> list[Path]:
    """Vaste plekken waar VLC meestal staat, per besturingssysteem.

    Args:
        system: Uitkomst van `platform.system()`: Windows, Darwin of Linux.
        env: Omgevingsvariabelen (os.environ).
    """
    found: list[Path] = []
    if system == "Windows":
        for key in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)"):
            if env.get(key):
                found.append(Path(env[key]).joinpath(*_VLC_IN_FOLDER))
        if env.get("LOCALAPPDATA"):
            local = Path(env["LOCALAPPDATA"]) / "Programs"
            found.append(local.joinpath(*_VLC_IN_FOLDER))
    elif system == "Darwin":
        app = ("Applications", "VLC.app", "Contents", "MacOS", "VLC")
        found.append(Path("/").joinpath(*app))
        if env.get("HOME"):
            found.append(Path(env["HOME"]).joinpath(*app))
    else:
        found.append(Path("/snap/bin/vlc"))
        found.append(Path("/var/lib").joinpath(*_FLATPAK_VLC))
        if env.get("HOME"):
            found.append(Path(env["HOME"], ".local", "share").joinpath(*_FLATPAK_VLC))
    return list(dict.fromkeys(found))


def _registry_vlc() -> Path | None:
    """VLC volgens het Windows-register; None op andere systemen of zonder VLC."""
    if platform.system() != "Windows":
        return None
    import winreg  # alleen op Windows aanwezig

    keys = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\VideoLAN\VLC"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\VideoLAN\VLC"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\VideoLAN\VLC"),
    ]
    for hive, name in keys:
        try:
            with winreg.OpenKey(hive, name) as key:
                program, _ = winreg.QueryValueEx(key, "")
        except OSError:
            continue
        if program and Path(program).is_file():
            return Path(program)
    return None


def find_vlc() -> Path | None:
    """Het programma VLC: eerst in het pad, dan het register, dan de vaste plekken."""
    in_path = shutil.which("vlc")
    if in_path:
        return Path(in_path)
    registered = _registry_vlc()
    if registered is not None:
        return registered
    for candidate in vlc_candidates(platform.system(), os.environ):
        if candidate.is_file():
            return candidate
    return None


def plays_in_vlc(video: Path) -> bool:
    """Waar als VLC deze film kan afspelen (een .ipf niet)."""
    return video.suffix.lower() not in _NOT_FOR_VLC


def vlc_arguments(video: Path, seconds: int) -> list[str]:
    """Argumenten voor VLC: starten op de tellerstand. Elk argument los, geen shell."""
    return [f"--start-time={seconds}", str(video)]
