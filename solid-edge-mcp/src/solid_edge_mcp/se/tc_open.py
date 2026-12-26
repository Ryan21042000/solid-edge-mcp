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


def mode_is_on(app: Any) -> bool:
    """Solid Edge's own word on Teamcenter mode; False where Teamcenter isn't installed (the caption decides then)."""
    try:
        tce = app.SolidEdgeTCE
        return _out(tce.GetTeamCenterMode()) in (True, -1)
    except Exception:  # noqa: BLE001  no Teamcenter client
        return False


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


_LEVEL_NAMES = {2: "top", 1: "first", 0: "all"}
_FRESH_SLACK_S = 2.0


def _file_list(raw: Any) -> list[str]:
    """GetListOfFilesFromTeamcenterServer -> (names, count); names may be a tuple, a list or one string."""
    names = raw[0] if isinstance(raw, tuple) and len(raw) == 2 and not isinstance(raw[0], str) else raw
    if names is None:
        return []
    if isinstance(names, str):
        return [names]
    return [str(n) for n in names]


def _open_doc(app: Any, path: str) -> Any:
    """An open document whose FullName is `path` (case-insensitive), else None."""
    want = os.path.normcase(os.path.abspath(path))
    docs = app.Documents
    for i in range(1, docs.Count + 1):
        d = docs.Item(i)
        try:
            if os.path.normcase(os.path.abspath(str(d.FullName))) == want:
                return d
        except Exception:  # noqa: BLE001  a document without a file name
            continue
    return None


def open_from_teamcenter(app: Any, item_id: str, revision: str | None = None, file: str | None = None,
                         now: Callable[[], float] = time.time) -> dict:
    """Download a fresh copy of an item's document from Teamcenter and open it read-only (COM thread)."""
    from solid_edge_mcp.core import safety  # here: keeps this module importable without the safety layer

    t_start = now()
    safety.require_allowed(app, "open_document", "open_from_teamcenter")
    item = item_id.strip()
    if not item:
        raise ValueError("item_id is empty.")
    tce = app.SolidEdgeTCE
    if not _out(tce.GetTeamCenterMode()):
        raise ValueError("Teamcenter is not on in this Solid Edge session.")

    found: list[str] | None
    if revision is not None and revision.strip():
        rev = revision.strip()
        if not tce.DoesTeamCenterFileExists(item, rev):
            raise ValueError(f"Item '{item}' revision '{rev}' was not found in Teamcenter.")
        found = None
    else:
        rev, found = latest_revision(lambda r: bool(tce.DoesTeamCenterFileExists(item, r)))

    name = choose_file(_file_list(tce.GetListOfFilesFromTeamcenterServer(item, rev)), file)
    path = os.path.join(str(_out(tce.GetPDMCachePath())), name)
    all_levels, level, keys = download_plan(name)
    result = {"item_id": item, "revision": rev, "revisions_found": found, "file": name,
              "download_level": _LEVEL_NAMES[level]}

    doc = _open_doc(app, path)  # never download over a file an open document uses
    if doc is not None:
        result.update(document=str(doc.Name), full_path=str(doc.FullName), read_only=bool(doc.ReadOnly),
                      already_open=True, note="Already open in Solid Edge: not downloaded or reloaded.")
    else:
        t0 = now()
        tce.DownladDocumentsFromServerWithOptions(item, rev, name, "Latest Working", "", True, all_levels, level, [])
        meta = path + ".xml"
        if not (os.path.isfile(path) and os.path.isfile(meta) and os.path.getmtime(meta) >= t0 - _FRESH_SLACK_S):
            raise ValueError(f"Teamcenter did not confirm a fresh copy of '{name}' in this download: not opened "
                             "(no cached copy is ever opened).")
        old = {k: _out(app.GetGlobalParameter(k, None)) for k in keys}
        try:
            for k in keys:
                app.SetGlobalParameter(k, True)
            doc = app.Documents.Open(path)
        finally:
            for k in keys:
                app.SetGlobalParameter(k, old[k])
        result.update(document=str(doc.Name), full_path=str(doc.FullName), read_only=bool(doc.ReadOnly),
                      already_open=False)
    if not result["read_only"]:
        result["warning"] = ("The document is open read-WRITE (not read-only). Nothing was saved; treat it as "
                             "the user's document.")
    result["elapsed_s"] = round(now() - t_start, 2)
    return result
