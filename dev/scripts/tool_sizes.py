"""Size of every tool definition the server sends to Claude (description + input schema), largest first.

Characters / 4 ~ tokens. Also prints the server INSTRUCTIONS size. No Solid Edge needed.
Usage: solid-edge-mcp\\.venv\\Scripts\\python.exe dev\\scripts\\tool_sizes.py [--top N]
"""
from __future__ import annotations

import argparse
import asyncio
import json

from solid_edge_mcp import server
from solid_edge_mcp.app import INSTRUCTIONS


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=25)
    a = ap.parse_args()
    tools = asyncio.run(server.mcp.list_tools())
    rows = []
    for t in tools:
        desc = len(t.description or "")
        schema = len(json.dumps(t.input_schema, separators=(",", ":")))
        rows.append((desc + schema, desc, schema, t.name))
    rows.sort(reverse=True)
    total = sum(r[0] for r in rows)
    print(f"{len(rows)} tools, {total} chars (~{total // 4} tokens); descriptions {sum(r[1] for r in rows)}, "
          f"schemas {sum(r[2] for r in rows)}; INSTRUCTIONS {len(INSTRUCTIONS)} chars")
    print(f"{'total':>6} {'desc':>6} {'schema':>6}  tool")
    for tot, d, s, n in rows[:a.top]:
        print(f"{tot:6} {d:6} {s:6}  {n}")


if __name__ == "__main__":
    main()
