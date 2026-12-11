"""Problem log: every problem of a session in ONE file, <data>\\logs\\problems.log (never anywhere else).

Two writers (user 2026-12-11: "let Claude log down every problem automatically; the report button just packs the
log"):
- log_problem(): the server itself, on EVERY failed or refused tool call (app._run / app._write) - automatic, no
  tokens, nothing for Claude to remember.
- write_report(): Claude's report_issue, for problems without an error (a wrong result, a bad model state, a
  missing tool) - added to the same file.
The chat panel's "Report a problem" button zips the logs folder onto the Desktop. Plain file writes only: nothing
here touches Solid Edge, and a failure to log never fails a tool."""
from __future__ import annotations

import datetime as dt
import json
import os
import platform
import sys
from pathlib import Path

from .. import __version__
from .paths import LOG_DIR

PROBLEMS_NAME = "problems.log"
MAX_BYTES = 2_000_000            # then problems.log -> problems.1.log (one old file kept)
_MAX_VALUE_CHARS = 4000          # long args / errors are cut
_session_started: set[str] = set()   # log files this process has already written its session line to


def _clip(text: str) -> str:
    return text if len(text) <= _MAX_VALUE_CHARS else text[:_MAX_VALUE_CHARS] + " ...(cut)"


def _log_path(log_dir: Path | None) -> Path:
    return (log_dir or LOG_DIR) / PROBLEMS_NAME


def _append(lines: list[str], log_dir: Path | None) -> Path:
    path = _log_path(log_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if path.exists() and path.stat().st_size > MAX_BYTES:
            old = path.with_name("problems.1.log")
            if old.exists():
                old.unlink()
            path.rename(old)
            _session_started.discard(str(path))
    except OSError:
        pass                    # rotation is best effort (another process may hold the file)
    block = []
    if str(path) not in _session_started:
        _session_started.add(str(path))
        block.append(f"--- session: server {__version__} pid {os.getpid()}, Python {platform.python_version()}, "
                     f"{sys.platform}, started logging {dt.datetime.now().isoformat(timespec='seconds')}")
    block += lines
    with path.open("a", encoding="utf-8") as f:
        f.write("\n".join(block) + "\n\n")
    return path


def log_problem(kind: str, tool: str, error: object, args: dict | None = None, document: str | None = None,
                log_dir: Path | None = None) -> None:
    """Automatic entry for a failed call. kind: "FAILED" (error / crash) or "REFUSED" (safety rule)."""
    try:
        lines = [f"=== {dt.datetime.now().isoformat(timespec='seconds')}  {kind}  {tool}"]
        if document:
            lines.append(f"document: {document}")
        if args:
            lines.append("args: " + _clip(json.dumps(args, default=str)))
        err = json.dumps(error, default=str) if isinstance(error, dict) else str(error)
        lines.append("error: " + _clip(err.strip()))
        _append(lines, log_dir)
    except Exception:  # noqa: BLE001 - logging must never break a tool call
        pass


def write_report(summary: str, details: str = "", tool: str | None = None, document: str | None = None,
                 args: dict | None = None, error: str | None = None, session: dict | None = None,
                 log_dir: Path | None = None) -> dict:
    """Claude's report (report_issue): one entry in problems.log. `session` = what Solid Edge reported
    (version, environment), or None when Solid Edge could not be asked."""
    summary = (summary or "").strip()
    if not summary:
        raise ValueError("summary is empty: say in one line what went wrong.")
    lines = [f"=== {dt.datetime.now().isoformat(timespec='seconds')}  REPORTED  {summary}"]
    lines.append("Solid Edge: " + (f"{session.get('version')} ({session.get('environment')})" if session
                                   else "not reachable"))
    if tool:
        lines.append(f"tool: {tool}")
    if document:
        lines.append(f"document: {document}")
    if args:
        lines.append("args: " + _clip(json.dumps(args, default=str)))
    if error:
        lines.append("error: " + _clip(error.strip()))
    if details.strip():
        lines.append("what happened: " + _clip(details.strip()))
    path = _append(lines, log_dir)
    return {"logged": str(path),
            "next": "Go on with the work. The user sends the log with the panel's 'Report a problem' button."}
