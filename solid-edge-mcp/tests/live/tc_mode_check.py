"""Check Teamcenter detection + write guard with Teamcenter mode ON.
Read-only, plus one new_part call that must be REFUSED before touching Solid Edge."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path


from solid_edge_mcp import server  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402
from _templates import local_part_template  # noqa: E402

PART_TEMPLATE = local_part_template()


async def main() -> None:
    s = json.loads((await server.mcp.call_tool("get_session_info", {})).content[0].text)
    print("caption:", s["caption"])
    for d in s["documents"]:
        tc = d["teamcenter"]
        print(f"  {d['name']:45} managed={tc['managed']}  path={d['full_path']}")
        for r in tc["reasons"]:
            print(f"      - {r}")
    try:
        await server.mcp.call_tool("new_part", {"template": PART_TEMPLATE, "name": "tc_guard_test"})
        print("new_part: NOT REFUSED  <-- problem")
    except ToolError as e:
        print("new_part refused:", str(e)[:220])


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
