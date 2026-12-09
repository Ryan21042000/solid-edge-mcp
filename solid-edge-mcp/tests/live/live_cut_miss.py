"""Live test (0.17.0, gotchas G60): an extruded cut that removes no material of cut_bodies (Solid Edge E_POINTER)
gets a clear message, changes nothing, and its profile works again for a corrected cut. Online or offline.
Usage: .venv\Scripts\python.exe tests\live\live_cut_miss.py"""
from __future__ import annotations

import asyncio
import json

from solid_edge_mcp import server
from solid_edge_mcp.se.session import resolve_document
from _templates import local_part_template, tc_part_template  # noqa: E402

results: list[tuple[str, bool, str]] = []


async def call(tool: str, **args):
    r = await server.mcp.call_tool(tool, args)
    return json.loads([c.text for c in r.content if getattr(c, "type", "") == "text"][-1])


async def refused(tool: str, **args) -> str:
    try:
        await call(tool, **args)
        return ""
    except Exception as e:  # noqa: BLE001
        return str(e)


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


async def main() -> None:
    env = (await call("get_session_info"))["environment"]
    doc = (await call("new_part", template=tc_part_template() if env == "online" else local_part_template(),
                      name="cut_miss_test"))["document"]
    await call("add_panels", document=doc, panels=[
        {"name": "A", "x": 0, "y": 0, "z": 0, "width": 200, "depth": 200, "height": 20},
        {"name": "B", "x": 300, "y": 0, "z": 0, "width": 200, "depth": 200, "height": 20}])
    p = await call("sketch_rectangle", document=doc, plane="top", x=350, y=50, width=50, height=50)
    msg = await refused("extrude", document=doc, profile_id=p["profile_id"], distance=20, mode="cut", cut_bodies=["A"])
    check("1 outline over B only, cut_bodies=[A]: clear message", "removes no material from ['A']" in msg, msg[:140])
    p = await call("sketch_rectangle", document=doc, plane="top", x=50, y=50, width=50, height=50, offset=-5)
    msg = await refused("extrude", document=doc, profile_id=p["profile_id"], distance=5, mode="cut", cut_bodies=["A"])
    check("2 cut ending at A's bottom face: clear message", "removes no material" in msg, msg[:140])
    vols = {b["name"]: b["volume_mm3"] for b in (await call("list_bodies", document=doc))["design_bodies"]}
    check("3 nothing changed", vols == {"A": 800000.0, "B": 800000.0}, str(vols))
    e = await call("extrude", document=doc, profile_id=p["profile_id"], distance=15, mode="cut", cut_bodies=["A"])
    check("4 same profile, deeper: cuts 10 mm into A", e["changes"]["volume_change_mm3"] == {"A": -25000.0},
          str(e["changes"]))
    if env == "offline":
        await call("close_scratch", document=doc)
    else:
        await server.worker.run(lambda app: resolve_document(app, doc).Close(False))
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
