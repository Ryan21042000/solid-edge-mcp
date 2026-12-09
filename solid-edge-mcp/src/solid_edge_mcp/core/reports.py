"""Problem reports: one Markdown file per report in <data>\\reports (never anywhere else).

The chat panel's "Report a problem" button zips this folder + the logs onto the Desktop, so the user can send
it to whoever maintains the server. Plain file writes only: nothing here touches Solid Edge."""
from __future__ import annotations

import datetime as dt
import json
import platform
import re
import sys
from pathlib import Path

from .. import __version__
from .paths import DATA_DIR, LOG_DIR

REPORTS_DIR = DATA_DIR / "reports"
LOG_TAIL_LINES = {"calls.log": 40, "actions.log": 30, "server.log": 60}
_MAX_TAIL_BYTES = 200_000        # read only the end of a big log


def _tail(path: Path, lines: int) -> list[str]:
    if not path.exists():
        return []
    with path.open("rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - _MAX_TAIL_BYTES))
        text = f.read().decode("utf-8", errors="replace")
    return text.splitlines()[-lines:]


def _slug(text: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_").lower()
    return s[:40] or "report"


def write_report(summary: str, details: str = "", tool: str | None = None, document: str | None = None,
                 args: dict | None = None, error: str | None = None, session: dict | None = None,
                 folder: Path | None = None) -> dict:
    """Write one report file and return its path. `session` = what Solid Edge reported (version, environment),
    or None when Solid Edge could not be asked."""
    summary = (summary or "").strip()
    if not summary:
        raise ValueError("summary is empty: say in one line what went wrong.")
    folder = folder or REPORTS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now()
    path = folder / f"{now:%Y%m%d_%H%M%S}_{_slug(summary)}.md"
    n = 2
    while path.exists():
        path = folder / f"{now:%Y%m%d_%H%M%S}_{_slug(summary)}_{n}.md"
        n += 1

    out = [f"# {summary}", "",
           f"- time: {now.isoformat(timespec='seconds')}",
           f"- server: solid-edge-mcp {__version__} (Python {platform.python_version()}, {sys.platform})"]
    if session:
        out.append(f"- Solid Edge: {session.get('version')} ({session.get('environment')})")
    else:
        out.append("- Solid Edge: not reachable when the report was written")
    if tool:
        out.append(f"- tool: {tool}")
    if document:
        out.append(f"- document: {document}")
    if args:
        out += ["", "## Arguments", "```json", json.dumps(args, indent=2, default=str), "```"]
    if error:
        out += ["", "## Error", "```", error.strip(), "```"]
    if details.strip():
        out += ["", "## What happened", details.strip()]
    for name, count in LOG_TAIL_LINES.items():
        lines = _tail(LOG_DIR / name, count)
        if lines:
            out += ["", f"## Last {len(lines)} lines of {name}", "```", *lines, "```"]
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    return {"report": str(path), "folder": str(folder),
            "next": "Tell the user: the panel's 'Report a problem' button packs the reports and logs into a "
                    "zip on the Desktop to send."}
