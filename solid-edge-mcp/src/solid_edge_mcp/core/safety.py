"""Safety helpers: environment guards, scratch-path enforcement, Teamcenter detection, action logging.

Two working environments (se/environment.py, user rule 2026-11-27):

OFFLINE (Teamcenter off): a write tool may only touch a document whose file is under the scratch folder
(C:\\SE_MCP_Scratch by default, env SE_MCP_SCRATCH) and NOT under the SEEC cache. Documents the server creates
are saved into the scratch folder immediately; the user "marks" a document as scratch by saving it there.

ONLINE (Teamcenter on): new_part creates the part IN MEMORY from a Teamcenter-stored template and never saves it
("saving documents is my responsibility", user). Write tools may modify such a part while it is still UNSAVED
and was created by this server process. Saving, closing, file properties and export are refused online. Once
the user saves it (into Teamcenter) it has a path under the SEEC cache and every write tool refuses it.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import winreg
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterator

from . import environment
from .paths import LOG_DIR

SE_VERSION_KEY = r"Software\Siemens\Solid Edge\Version 226"
DEFAULT_SCRATCH = Path(os.environ.get("SE_MCP_SCRATCH", r"C:\SE_MCP_Scratch"))
ACTION_LOG = LOG_DIR / "actions.log"  # per-user data folder (paths.py)


class WriteRefused(PermissionError):
    """A write was blocked by a safety rule. The message says which rule and what to do."""


def _norm(p: str | os.PathLike) -> str:
    return os.path.normcase(os.path.abspath(os.fspath(p)))


@lru_cache(maxsize=1)
def seec_cache_path() -> str | None:
    """The SEEC (Teamcenter) local cache folder, from HKCU ...\\General\\'SEEC cache'."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, SE_VERSION_KEY + r"\General") as k:
            value, _ = winreg.QueryValueEx(k, "SEEC cache")
            return str(value) if value else None
    except OSError:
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
        return is_tc_new_doc(doc) or is_unsaved_part(doc) or (env != environment.ONLINE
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
        if is_tc_new_doc(doc) or is_unsaved_part(doc):
            return str(doc.Name)
        raise WriteRefused(f"{environment.POLICY[env]['label']}: write tools only change parts that have never "
                           f"been saved; '{doc.Name}' is a saved file. Teamcenter files and saved documents are never "
                           "changed. Open a new part (or call new_part) to work in.")
    if action == "modify" and is_unsaved_part(doc):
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
