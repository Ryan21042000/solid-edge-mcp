"""Where Solid Edge is installed, for any version (2025 = "Version 225", 2026 = "Version 226", ...).

Read from HKLM\\SOFTWARE\\Siemens\\Solid Edge\\Version NNN\\CurrentVersion (InstallPath, PreferencesPath, InstallDir).
The newest installed version wins; env SE_MCP_SE_VERSION ("225" or "2025") picks one when several are installed.
No COM here: plain registry and files, so it is safe to import anywhere.
"""
from __future__ import annotations

import os
import re
import winreg
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

SE_ROOT_KEY = r"SOFTWARE\Siemens\Solid Edge"
_VERSION_RE = re.compile(r"^Version (\d{3})$")


@dataclass(frozen=True)
class SolidEdgeInstall:
    version: int  # registry number, e.g. 226
    install_dir: Path  # C:\Solid Edge 2026
    program_dir: Path  # C:\Solid Edge 2026\Program (type libraries)
    preferences_dir: Path  # C:\Solid Edge 2026\Preferences (Custom.XML)

    @property
    def year(self) -> int:
        return 1800 + self.version  # 226 -> 2026, 225 -> 2025

    @property
    def version_key(self) -> str:
        """Relative key used under HKCU and HKLM, e.g. 'Software\\Siemens\\Solid Edge\\Version 225'."""
        return rf"{SE_ROOT_KEY}\Version {self.version}"


def _wanted_version() -> int | None:
    raw = os.environ.get("SE_MCP_SE_VERSION", "").strip()
    if not raw.isdigit():
        return None
    n = int(raw)
    return n - 1800 if n >= 2000 else n


def _installed_versions() -> list[int]:
    found: set[int] = set()
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(hive, SE_ROOT_KEY) as k:
                i = 0
                while True:
                    try:
                        name = winreg.EnumKey(k, i)
                    except OSError:
                        break
                    if (m := _VERSION_RE.match(name)):
                        found.add(int(m.group(1)))
                    i += 1
        except OSError:
            continue
    return sorted(found, reverse=True)


def _hklm_value(version: int, name: str) -> str | None:
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"{SE_ROOT_KEY}\Version {version}\CurrentVersion") as k:
            value, _ = winreg.QueryValueEx(k, name)
            return str(value) if value else None
    except OSError:
        return None


def _guess_dir(version: int) -> Path:
    """No registry value: the usual install folders, else the custom one this project was built on."""
    year = 1800 + version
    for candidate in (Path(rf"C:\Program Files\Siemens\Solid Edge {year}"), Path(rf"C:\Solid Edge {year}")):
        if (candidate / "Program").is_dir():
            return candidate
    return Path(rf"C:\Solid Edge {year}")


def _install_for(version: int) -> SolidEdgeInstall:
    program = _hklm_value(version, "InstallPath") or _hklm_value(version, "PathName")
    install = _hklm_value(version, "InstallDir")
    if program:
        program_dir = Path(program)
        install_dir = Path(install) if install else program_dir.parent
    else:
        install_dir = Path(install) if install else _guess_dir(version)
        program_dir = install_dir / "Program"
    prefs = _hklm_value(version, "PreferencesPath")
    return SolidEdgeInstall(version, install_dir, program_dir, Path(prefs) if prefs else install_dir / "Preferences")


@lru_cache(maxsize=1)
def current() -> SolidEdgeInstall:
    """The Solid Edge installation the server works with (see module doc). Falls back to 2026 defaults."""
    versions = _installed_versions()
    wanted = _wanted_version()
    if wanted is not None:
        return _install_for(wanted)
    for v in versions:  # newest one that is really installed (has its Program folder)
        inst = _install_for(v)
        if inst.program_dir.is_dir():
            return inst
    return _install_for(versions[0] if versions else 226)


def describe() -> dict:
    inst = current()
    return {"version": inst.version, "year": inst.year, "install_dir": str(inst.install_dir),
            "program_dir": str(inst.program_dir), "found": inst.program_dir.is_dir()}
