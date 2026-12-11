"""Open a Teamcenter document READ-ONLY by item ID (open_from_teamcenter, online only; gotchas G63).

User rules 2026-12-09: OPEN ONLY - no check-out, check-in, revise, save, delete or mode change; always a FRESH
copy from Teamcenter, never an existing cache copy ("it can be deleted anytime"); latest revision by default.

This is the ONLY module that may touch `app.SolidEdgeTCE`, and only the members in ALLOWED_TCE (a unit test greps
for it). The revision-list call crashed Solid Edge in the spike (heap corruption, G63): the latest revision is
found by probing DoesTeamCenterFileExists instead.
"""
from __future__ import annotations

import os
import time
from typing import Any, Callable

ALLOWED_TCE: tuple[str, ...] = ("GetTeamCenterMode", "GetPDMCachePath", "DoesTeamCenterFileExists",
                                "GetListOfFilesFromTeamcenterServer", "DownladDocumentsFromServerWithOptions")

_3D = (".par", ".psm", ".asm")
_DRAFT = ".dft"
_MAX_NUMERIC = 99
_MISSES = 2


def _out(v: Any) -> Any:
    """pywin32 returns a pure out-param as the value or as a 1-tuple: unwrap the tuple."""
    if isinstance(v, tuple) and len(v) == 1:
        return v[0]
    return v


def latest_revision(exists: Callable[[str], bool]) -> tuple[str, list[str]]:
    """Probe revisions 1, 2, ... then A, B, ... (each run stops after 2 misses). Latest = the highest numeric
    hit, else the last letter hit. Returns (latest, found)."""
    found: list[str] = []
    numeric: list[str] = []
    misses = 0
    for n in range(1, _MAX_NUMERIC + 1):
        r = str(n)
        if exists(r):
            numeric.append(r)
            misses = 0
        else:
            misses += 1
            if misses >= _MISSES:
                break
    letters: list[str] = []
    misses = 0
    for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        if exists(c):
            letters.append(c)
            misses = 0
        else:
            misses += 1
            if misses >= _MISSES:
                break
    found = numeric + letters
    if not found:
        raise ValueError("Item not found in Teamcenter (no revision 1, 2, ... or A, B, ... exists).")
    return (numeric[-1] if numeric else letters[-1]), found


def choose_file(names: list[str], file: str | None) -> str:
    """The dataset file to open. `file` given: it must be in the list (case and spaces ignored; the list's own
    spelling returned). Not given: the one 3D document, else the one draft; several -> refuse, listing them."""
    if file is not None and file.strip():
        want = file.strip().lower()
        for n in names:
            if n.lower() == want:
                return n
        raise ValueError(f"'{file.strip()}' is not in this revision. Its files: {', '.join(names)}.")
    for kind in (_3D, (_DRAFT,)):
        cands = [n for n in names if os.path.splitext(n)[1].lower() in kind]
        if len(cands) == 1:
            return cands[0]
        if len(cands) > 1:
            raise ValueError(f"Several documents in this revision: {', '.join(cands)}. Name one with `file`.")
    raise ValueError(f"This revision has no Solid Edge document (.par / .psm / .asm / .dft). Its files: "
                     f"{', '.join(names)}.")


def download_plan(file_name: str) -> tuple[bool, int, list[int]]:
    """(all_levels, level, read-only global keys) for a file: part / sheet metal = top level, read-only 3D (89);
    draft = first level (the linked model), read-only draft (90) + indirect files (95); assembly = all levels,
    read-only 3D (89) + indirect files (95)."""
    ext = os.path.splitext(file_name)[1].lower()
    if ext == ".asm":
        return True, 0, [89, 95]
    if ext == _DRAFT:
        return False, 1, [90, 95]
    return False, 2, [89]
