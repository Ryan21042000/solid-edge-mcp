"""Live test: call every Phase 2 tool in-process (same code path as Claude desktop) against the
running Solid Edge session. Read-only.

Usage:  .venv\\Scripts\\python.exe tests\\live\\live_tools.py [document]
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path


from solid_edge_mcp import server  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402

MAX_CHARS = 2500


def show(name: str, result) -> None:
    print(f"\n=== {name}  (isError={getattr(result, 'isError', None)})")
    for c in getattr(result, "content", []) or []:
        if getattr(c, "type", "") == "text":
            txt = c.text
            print(txt if len(txt) <= MAX_CHARS else txt[:MAX_CHARS] + f"\n... [{len(txt)} chars total]")
        else:
            print(f"<{c.type} content, mimeType={getattr(c, 'mimeType', None)}, "
                  f"{len(getattr(c, 'data', '') or '')} base64 chars>")


async def main(doc: str | None) -> None:
    tools = await server.mcp.list_tools()
    print("Registered tools:", [t.name for t in tools])
    args = {"document": doc} if doc else {}
    calls = [
        ("get_session_info", {}),
        ("get_active_document", args),
        ("list_variables", args),
        ("list_variables", {**args, "include_dimensions": True, "name_filter": "*"}),
        ("get_file_properties", args),
        ("get_mass_properties", args),
        ("list_features", args),
        ("list_occurrences", args),
        ("capture_view", {**args, "view": "iso"}),
        ("list_templates", {"kind": "part"}),
        ("get_active_document", {"document": "does-not-exist.par"}),
    ]
    for name, a in calls:
        try:
            show(f"{name}({a})", await server.mcp.call_tool(name, a))
        except ToolError as e:  # in-process call_tool raises; over stdio it becomes isError=true
            print(f"\n=== {name}({a})  -> ToolError (expected for bad input)\n{e}")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else None))
    finally:
        server.worker.stop()
