"""Smoke test: launch the server (python -m solid_edge_mcp) over stdio exactly like Claude desktop does, then list tools
and call get_session_info. Read-only."""
from __future__ import annotations

import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client



async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["-m", "solid_edge_mcp"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            print("server:", init.server_info.name)  # mcp v2: snake_case fields
            tools = await session.list_tools()
            print("tools:", [t.name for t in tools.tools])
            res = await session.call_tool("get_session_info", {})
            print("get_session_info is_error:", res.is_error)
            print(res.content[0].text[:400])


if __name__ == "__main__":
    asyncio.run(main())
