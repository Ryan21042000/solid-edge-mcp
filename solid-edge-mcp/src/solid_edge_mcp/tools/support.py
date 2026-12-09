"""Support tools: problem reports (files in the server's data folder; Solid Edge is only read)."""
from __future__ import annotations

from typing import Any

from mcp.types import ToolAnnotations

from ..core import environment
from ..core.reports import write_report
from ..app import mcp, worker

REPORT = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False,
                         open_world_hint=False)


@mcp.tool(annotations=REPORT)
async def report_issue(summary: str, details: str = "", tool: str | None = None, document: str | None = None,
                       args: dict | None = None, error: str | None = None) -> dict:
    """Save a problem report about THIS server for its maintainer: a tool that failed, gave a wrong result,
    left the model in a bad state, or is missing. Call it whenever you hit such a problem (no need to ask
    first), once per problem; the user does not have to describe it again. Never write reports anywhere else.
    summary: one line. details: what you did, what you expected, what happened, any workaround used.
    tool / args / error: the failing call, its arguments and the raw error text (HRESULT included).
    document: the document name or path. The report adds the server and Solid Edge versions and the last
    lines of the server's logs, and is saved in the server's data folder (reports). Returns its path."""
    session = None
    try:
        def ask(app: Any) -> dict:
            caption = str(getattr(app, "Caption", "") or "")
            return {"version": app.Version, "environment": environment.from_caption(caption)}
        session = await worker.run(ask)
    except Exception:  # noqa: BLE001 - a report must be written even when Solid Edge is gone
        session = None
    return write_report(summary, details, tool, document, args, error, session)
