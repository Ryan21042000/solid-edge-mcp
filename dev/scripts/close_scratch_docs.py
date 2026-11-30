"""Close all scratch documents (without saving), optionally keeping ones whose name contains --keep TEXT.
Only ever touches documents under C:\\SE_MCP_Scratch (close_scratch enforces it)."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path


from solid_edge_mcp import server  # noqa: E402


async def main(keep: str | None) -> None:
    s = json.loads((await server.mcp.call_tool("get_session_info", {})).content[0].text)
    for d in s["documents"]:
        if d["in_scratch_folder"] and not (keep and keep.lower() in d["name"].lower()):
            await server.mcp.call_tool("close_scratch", {"document": d["full_path"]})
            print("closed", d["name"])
    s = json.loads((await server.mcp.call_tool("get_session_info", {})).content[0].text)
    print("still open:", [d["name"] for d in s["documents"]])


if __name__ == "__main__":
    keep = sys.argv[sys.argv.index("--keep") + 1] if "--keep" in sys.argv else None
    server.worker.start()
    try:
        asyncio.run(main(keep))
    finally:
        server.worker.stop()
