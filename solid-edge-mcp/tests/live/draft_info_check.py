"""Run get_draft_info on the open drawing(s) via the tool path. Read-only."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path


from solid_edge_mcp import server  # noqa: E402


async def main() -> None:
    s = json.loads((await server.mcp.call_tool("get_session_info", {})).content[0].text)
    drafts = [d for d in s["documents"] if d["type"] == "draft"]
    print("drafts open:", [(d["name"], d["teamcenter"]["managed"], d["dirty"]) for d in drafts])
    for d in drafts:
        r = await server.mcp.call_tool("get_draft_info", {"document": d["full_path"]})
        print(r.content[0].text[:6000])
    s2 = json.loads((await server.mcp.call_tool("get_session_info", {})).content[0].text)
    print("dirty after:", [(d["name"], d["dirty"]) for d in s2["documents"] if d["type"] == "draft"])


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
