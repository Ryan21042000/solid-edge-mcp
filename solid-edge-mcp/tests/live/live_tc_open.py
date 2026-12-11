"""Live test (0.19.0): open_from_teamcenter = open a Teamcenter document read-only by item ID (ONLINE, user present).
Item IDs come ONLY from the command line (never written in this file: public repo). Never closes anything (online
rule: the user closes Teamcenter documents).
Usage: .venv\\Scripts\\python.exe tests\\live\\live_tc_open.py <item> [<drawing-only item>] [<assembly item>]"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time

from solid_edge_mcp import server

results: list[tuple[str, bool, str]] = []


async def call(tool: str, **args):
    r = await server.mcp.call_tool(tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


async def one(item: str) -> None:
    t0 = time.time()
    r = await call("open_from_teamcenter", item_id=item)
    print(json.dumps(r, indent=1))
    check(f"{item}: opened read-only", r.get("read_only") is True and r.get("already_open") is False, str(r)[:200])
    found = r.get("revisions_found") or []
    check(f"{item}: latest revision", bool(found) and r.get("revision") in found, f"{r.get('revision')} of {found}")
    meta = r.get("full_path", "") + ".xml"
    check(f"{item}: sidecar fresh", os.path.isfile(meta) and os.path.getmtime(meta) >= t0 - 2, meta)
    again = await call("open_from_teamcenter", item_id=item)
    check(f"{item}: second call = already open", again.get("already_open") is True, str(again)[:160])


async def main() -> None:
    items = sys.argv[1:]
    if not items:
        sys.exit("give one or more item IDs")
    info = await call("get_session_info")
    check("environment online", info.get("environment") == "online", str(info.get("environment")))
    for item in items:
        await one(item)
    passed = sum(ok for _, ok, _ in results)
    print(f"\n{passed}/{len(results)} passed  (online: the documents stay open; close them yourself)")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
