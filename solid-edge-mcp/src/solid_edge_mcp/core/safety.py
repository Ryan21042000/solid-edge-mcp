"""Safety helpers: environment guards, scratch-path enforcement, Teamcenter detection, action logging.

Two working environments (se/environment.py, user rule 2026-11-27):

OFFLINE (Teamcenter off): a write tool may only touch a document whose file is under the scratch folder
(C:\\SE_MCP_Scratch by default, env SE_MCP_SCRATCH) and NOT under the SEEC cache. Documents the server creates
are saved into the scratch folder immediately; the user "marks" a document as scratch by saving it there.

ONLINE (Teamcenter on): new_part creates the part IN MEMORY from a Teamcenter-stored template and never saves it
("saving documents is my responsibility", user). Write tools may modify such a part while it is still UNSAVED
and was created by this server process. Saving, closing, file properties and export are refused online. Once
the user saves it (into Teamcenter) it has a path under the SEEC cache and every write tool refuses it, unless
the user allowed editing saved parts (allow_editing, user decision 2026-12-02; since 2026-12-04 ONE yes per
Solid Edge session covers every checked-out part): then "modify" only, in memory; the server still never saves,
checks in / out or revises.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import re
import time
import winreg
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterator

from . import environment, se_install
from .paths import DATA_DIR, LOG_DIR

log = logging.getLogger(__name__)

SE_VERSION_KEY = se_install.current().version_key  # e.g. ...\Version 226 (2026) or ...\Version 225 (2025)
DEFAULT_SCRATCH = Path(os.environ.get("SE_MCP_SCRATCH", r"C:\SE_MCP_Scratch"))
ACTION_LOG = LOG_DIR / "actions.log"  # per-user data folder (paths.py)


class WriteRefused(PermissionError):
    """A write was blocked by a safety rule. The message says which rule and what to do."""


def _norm(p: str | os.PathLike) -> str:
    return os.path.normcase(os.path.abspath(os.fspath(p)))


@lru_cache(maxsize=1)
def seec_cache_path() -> str | None:
    """The SEEC (Teamcenter) local cache folder, from HKCU ...\\General\\'SEEC cache' of the Solid Edge version in
    use; if that version has none, any other installed version's (safer to know a cache than to miss one)."""
    keys = [SE_VERSION_KEY] + [rf"{se_install.SE_ROOT_KEY}\Version {v}" for v in se_install._installed_versions()]
    for key in keys:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key + r"\General") as k:
                value, _ = winreg.QueryValueEx(k, "SEEC cache")
                if value:
                    return str(value)
        except OSError:
            continue
    return None


def is_under(path: str, folder: str) -> bool:
    try:
        return os.path.commonpath([_norm(path), _norm(folder)]) == _norm(folder)
    except ValueError:  # different drives
        return False


def teamcenter_hints(full_path: str, app_caption: str = "") -> dict:
    """Why a document looks Teamcenter-managed. 'managed' = path under the SEEC cache."""
    cache = seec_cache_path()
    in_cache = bool(cache and full_path and is_under(full_path, cache))
    caption_says_tc = "teamcenter" in app_caption.lower()
    reasons = []
    if in_cache:
        reasons.append(f"path is under SEEC cache ({cache})")
    if caption_says_tc:
        reasons.append("Solid Edge caption shows Teamcenter mode")
    if not full_path:
        reasons.append("document has no path yet (unsaved)")
    return {"managed": in_cache, "reasons": reasons}


# ---- write guards (run on the COM thread) ------------------------------------
def teamcenter_mode(app: Any) -> bool:
    """True when Solid Edge is in Teamcenter mode = the ONLINE environment (unreadable caption -> True)."""
    return environment.current(app) == environment.ONLINE


def require_no_teamcenter_mode(app: Any) -> None:
    """For offline-only spikes and operations: refuse in the ONLINE environment."""
    if teamcenter_mode(app):
        raise WriteRefused(f"This only runs {environment.POLICY[environment.OFFLINE]['label']}; Solid Edge is "
                           f"{environment.POLICY[environment.ONLINE]['label']}.")


def require_allowed(app: Any, action: str, tool: str | None = None) -> str:
    """Raise WriteRefused if the current environment doesn't allow `action`. Returns the environment."""
    env = environment.current(app)
    if not environment.allowed(env, action):
        raise WriteRefused(environment.refusal(env, action, tool))
    return env


# COM-thread-only: parts that new_part created while Solid Edge was in Teamcenter mode, by lower-case
# document name ("part3") -> the COM document object returned by Documents.Add.
_TC_NEW_DOCS: dict[str, Any] = {}


def register_tc_new_doc(doc: Any) -> None:
    _TC_NEW_DOCS[str(doc.Name).lower()] = doc


def is_tc_new_doc(doc: Any) -> bool:
    """True if `doc` is an UNSAVED part that new_part created (in Teamcenter mode) in this server process.
    Same COM object (IUnknown identity) as the one Documents.Add returned, and still without a path."""
    try:
        if doc.Path:  # saved somewhere (e.g. into Teamcenter by the user): not ours to change any more
            return False
        key = str(doc.Name).lower()
    except Exception:  # noqa: BLE001
        return False
    stored = _TC_NEW_DOCS.get(key)
    if stored is None:
        return False
    try:
        same = stored._oleobj_ == doc._oleobj_ and not stored.Path
    except Exception:  # noqa: BLE001  (closed / disconnected)
        same = False
    if not same:
        _TC_NEW_DOCS.pop(key, None)
    return same


_UNSAVED_PART_TYPES = {1, 4, 8, 9}   # part / sheet metal (ordered + sync) - se.session.PART_TYPES


def is_unsaved_part(doc: Any) -> bool:
    """True for a part that has NEVER been saved: no path, so no file anywhere (not on disk, not in Teamcenter).
    User decision 2026-12-01: "any unsaved part" may be modified - also one the user created (e.g. the part they
    have open while chatting in the Solid Edge panel), not only new_part's. Saved files stay off-limits online."""
    try:
        return not doc.Path and not doc.FullName.count("\\") and int(doc.Type) in _UNSAVED_PART_TYPES
    except Exception:  # noqa: BLE001
        return False


_DRAFT_TYPE = 2   # se.session.DRAFT_TYPES


def is_unsaved_draft(doc: Any) -> bool:
    """True for a drawing that has NEVER been saved (no file). User decision 2026-12-08: drawings follow the parts'
    rules - never-saved drafts (new_drawing's or the user's own) may be changed."""
    try:
        return not doc.Path and not doc.FullName.count("\\") and int(doc.Type) == _DRAFT_TYPE
    except Exception:  # noqa: BLE001
        return False


def _is_unsaved_writable(doc: Any) -> bool:
    return is_tc_new_doc(doc) or is_unsaved_part(doc) or is_unsaved_draft(doc)


# ---- edit permission for saved / Teamcenter parts -------------------------------------------------------------
# User decision 2026-12-02: ONLINE, a SAVED part (a Teamcenter file the user opened and checked out) may be modified
# once the user has said yes (allow_editing). Widened 2026-12-04 ("only ask once for the current session"): ONE yes
# covers every checked-out saved part until Solid Edge closes, in every chat (each chat runs its own server
# process, so the grant lives in a file, tied to the Solid Edge process: id + start time). Only "modify" (geometry /
# bodies in memory); saving, check-in / check-out and every other Teamcenter operation stay the user's job. The
# grant ends when Solid Edge closes or with allow_editing(allow=False).
EDIT_GRANT_FILE = DATA_DIR / "edit_grant.json"
EDIT_CONFIRM = "EDIT SAVED PARTS"
_SE_STARTS: dict[int, str] = {}


def solid_edge_session_id(app: Any) -> str:
    """'<process id>@<process start time>' of the attached Solid Edge: one id per Solid Edge run."""
    import win32api
    import win32process
    pid = int(app.ProcessID)
    if pid not in _SE_STARTS:
        handle = win32api.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        try:
            _SE_STARTS[pid] = win32process.GetProcessTimes(handle)["CreationTime"].isoformat()
        finally:
            win32api.CloseHandle(handle)
    return f"{pid}@{_SE_STARTS[pid]}"


def edit_problem(app: Any, doc: Any | None = None) -> str | None:
    """Why the write tools can't edit saved `doc` under a grant (None = they can); doc None = the environment only."""
    if environment.current(app) != environment.ONLINE:
        return ("allow_editing is for Teamcenter mode (ONLINE). Offline, Save As into "
                f"{DEFAULT_SCRATCH} to work on a copy.")
    if doc is None:
        return None
    try:
        if int(doc.Type) not in _UNSAVED_PART_TYPES | {_DRAFT_TYPE}:
            return f"'{doc.Name}' is not a part or drawing document; only parts and drawings can be edited."
    except Exception:  # noqa: BLE001
        return f"'{doc.Name}': can't read the document type."
    if _is_unsaved_writable(doc):
        return None  # already editable without a grant
    try:
        if bool(doc.ReadOnly):
            return (f"'{doc.Name}' is open read-only (not checked out). The user checks it out in Teamcenter "
                    "first; the server never checks files in or out.")
    except Exception:  # noqa: BLE001
        pass
    return None


def grant_edit(app: Any, first_document: str | None = None) -> dict:
    """Record the user's yes for this Solid Edge session (every server process / chat sees it)."""
    grant = {"solid_edge_session": solid_edge_session_id(app), "granted_at": dt.datetime.now().isoformat(),
             "first_document": first_document}
    EDIT_GRANT_FILE.parent.mkdir(parents=True, exist_ok=True)
    EDIT_GRANT_FILE.write_text(json.dumps(grant), encoding="utf-8")
    return grant


def revoke_edit() -> bool:
    try:
        EDIT_GRANT_FILE.unlink()
        return True
    except FileNotFoundError:
        return False


def edit_grant(app: Any) -> dict | None:
    """The grant if the user allowed editing saved parts in THIS Solid Edge session (a grant from an earlier
    Solid Edge run doesn't count)."""
    try:
        grant = json.loads(EDIT_GRANT_FILE.read_text(encoding="utf-8"))
        return grant if grant.get("solid_edge_session") == solid_edge_session_id(app) else None
    except Exception:  # noqa: BLE001  (no file, unreadable, no Solid Edge process)
        return None


def has_edit_grant(app: Any) -> bool:
    return edit_grant(app) is not None


def _offline_doc_problem(doc: Any) -> str | None:
    """Why the OFFLINE rules don't let the server modify `doc` (None = it may)."""
    full = doc.FullName or ""
    if not full or not doc.Path:
        return (f"'{doc.Name}' has never been saved; offline, write tools only work on documents saved under "
                f"{DEFAULT_SCRATCH}.")
    cache = seec_cache_path()
    if cache and is_under(full, cache):
        return f"'{full}' is a Teamcenter-managed file (SEEC cache). Write tools never touch these."
    if not is_under(full, str(DEFAULT_SCRATCH)):
        return (f"'{full}' is not a scratch document. Offline, write tools only work on documents under "
                f"{DEFAULT_SCRATCH}. Use new_part, or Save As into that folder yourself to mark it.")
    return None


def server_may_modify(env: str, doc: Any) -> bool:
    """Whether the write tools may change `doc` in environment `env` (for reporting; guards use require_scratch)."""
    try:
        if env == environment.ONLINE and has_edit_grant(doc.Application) and edit_problem(doc.Application, doc) is None:
            return True
        return _is_unsaved_writable(doc) or (env != environment.ONLINE
                                                               and _offline_doc_problem(doc) is None)
    except Exception:  # noqa: BLE001
        return False


def require_scratch(app: Any, doc: Any, action: str = "modify", tool: str | None = None) -> str:
    """Raise WriteRefused unless the current environment lets the server do `action` on doc.
    Returns its full path (or its name if unsaved).

    ONLINE: only "modify", and only on an UNSAVED part (never saved: no file; new_part's or the user's own).
    OFFLINE: any action on scratch documents; "modify" also on an unsaved part (user decision 2026-12-01)."""
    env = require_allowed(app, action, tool)
    if env == environment.ONLINE:
        if _is_unsaved_writable(doc):
            return str(doc.Name)
        if action == "modify" and has_edit_grant(app):
            problem = edit_problem(app, doc)
            if problem:
                raise WriteRefused(problem)
            return doc.FullName or str(doc.Name)
        raise WriteRefused(f"{environment.POLICY[env]['label']}: '{doc.Name}' is a saved (Teamcenter) file. Ask the "
                           "user ONCE whether you may edit saved parts / drawings in this Solid Edge session; only after they "
                           f"say yes, call allow_editing(confirm='{EDIT_CONFIRM}', document=...). One yes covers "
                           "every checked-out part until Solid Edge closes. Or open a new part (or call new_part).")
    if action == "modify" and (is_unsaved_part(doc) or is_unsaved_draft(doc)):
        return str(doc.Name)
    problem = _offline_doc_problem(doc)
    if problem:
        raise WriteRefused(problem)
    return doc.FullName


def require_not_teamcenter_doc(app: Any, doc: Any) -> str:
    """For export (reads the doc, writes a NEW file in scratch): offline only, any non-Teamcenter document."""
    require_allowed(app, "export", "export")
    full = doc.FullName or ""
    cache = seec_cache_path()
    if cache and full and is_under(full, cache):
        raise WriteRefused(f"'{full}' is Teamcenter-managed; exporting Teamcenter files isn't enabled yet.")
    return full


_SAFE_NAME = re.compile(r"[^A-Za-z0-9 _.\-]+")


def unique_scratch_path(subdir: str, stem: str, ext: str) -> Path:
    """A NEW path under the scratch folder. Never returns an existing file (rule 2)."""
    folder = DEFAULT_SCRATCH / subdir if subdir else DEFAULT_SCRATCH
    folder.mkdir(parents=True, exist_ok=True)
    clean = _SAFE_NAME.sub("_", stem).strip(" ._") or "untitled"
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    path = folder / f"{stamp}_{clean}{ext}"
    n = 2
    while path.exists():
        path = folder / f"{stamp}_{clean}_{n}{ext}"
        n += 1
    return path


@contextmanager
def quiet_alerts(app: Any) -> Iterator[None]:
    """DisplayAlerts=False for one operation; always restored."""
    old = app.DisplayAlerts
    app.DisplayAlerts = False
    try:
        yield
    finally:
        app.DisplayAlerts = old


@contextmanager
def screen_paused(app: Any) -> Iterator[None]:
    """ScreenUpdating=False while many things are switched: the user sees one redraw, not one per item (gotchas G83).

    Always ends with the screen ON, whatever it was before: a Solid Edge left paused looks frozen. Never take a
    picture inside: wireframe / hidden-line pictures come out different."""
    try:
        app.ScreenUpdating = False
    except Exception as exc:  # noqa: BLE001 - only the looks: the work goes on, redraw by redraw
        log.warning("ScreenUpdating could not be paused: %s", exc)
    try:
        yield
    finally:
        for wait in (0, 0.2, 0.5, 1, 2):
            time.sleep(wait)
            try:
                app.ScreenUpdating = True
                break
            except Exception as exc:  # noqa: BLE001 - busy: try again
                log.warning("ScreenUpdating not back on yet: %s", exc)
        else:
            log.error("ScreenUpdating stayed off: Solid Edge does not redraw until it is turned on again")


@contextmanager
def compute_delayed(app: Any, on: bool = True) -> Iterator[None]:
    """DelayCompute while one tool works: the same bodies in half the time ([LIVE 2026-12-26], gotchas G98). on=False inside it:
    for calls that need the results at once. The outer one always ends with it OFF, Solid Edge's normal state."""
    was = _set_delay(app, on)
    try:
        yield
    finally:
        _set_delay(app, bool(was) and not on)


def _set_delay(app: Any, on: bool) -> bool | None:
    """Sets it; returns what it was (None: Solid Edge didn't let us, the work goes on without)."""
    for wait in (0,) if on else (0, 0.2, 0.5, 1, 2):         # off must succeed: on, Solid Edge would seem to ignore the user's edits
        time.sleep(wait)
        try:
            was = bool(app.DelayCompute)
            if was != on:
                app.DelayCompute = on
            return was
        except Exception as exc:  # noqa: BLE001 - busy: try again
            log.warning("DelayCompute could not be set to %s: %s", on, exc)
    return None


# ---- action log (rule 4) ---------------------------------------------------------
def log_action(tool: str, args: dict, document: str | None, outcome: str, detail: Any = None,
               duration_ms: int | None = None) -> None:
    """Append one JSON line to <data>/logs/actions.log: timestamp, tool, args, document, outcome, detail
    (+ duration_ms = time the call spent in Solid Edge, when known)."""
    ACTION_LOG.parent.mkdir(parents=True, exist_ok=True)
    rec = {
        "ts": dt.datetime.now().isoformat(timespec="milliseconds"),
        "tool": tool,
        "args": args,
        "document": document,
        "outcome": outcome,
        "detail": detail,
    }
    if duration_ms is not None:
        rec["duration_ms"] = duration_ms
    with ACTION_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, default=str) + "\n")
