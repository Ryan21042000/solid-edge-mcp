"""Live test of revolve through the MCP tool path, NEW scratch part (mm).
Usage: .venv\\Scripts\\python.exe tests\\live\\live_revolve.py"""
from __future__ import annotations

import asyncio
import json
import math
import sys
from pathlib import Path


from solid_edge_mcp import server  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402
from _templates import local_part_template  # noqa: E402

PART_TEMPLATE = local_part_template()
results: list[tuple[str, bool, str]] = []
LEG = [[0, 0], [25, 0], [25, 100], [15, 150], [15, 300], [0, 300]]
LEG_VOL = math.pi * 25 ** 2 * 100 + math.pi * 50 / 3 * (25 ** 2 + 25 * 15 + 15 ** 2) + math.pi * 15 ** 2 * 150


async def call(_tool: str, **args):
    r = await server.mcp.call_tool(_tool, args)
    for c in r.content:
        if getattr(c, "type", "") == "text":
            try:
                return json.loads(c.text)
            except json.JSONDecodeError:
                return c.text
    return None


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


async def refused(label: str, tool: str, **args) -> None:
    try:
        r = await call(tool, **args)
        check(label, False, f"not refused: {str(r)[:150]}")
    except ToolError as e:
        check(label, True, str(e)[:140])


async def main() -> None:
    doc = (await call("new_part", template=PART_TEMPLATE, name="revolve_test"))["document"]
    await call("add_body", document=doc, name="LEG")
    r = await call("revolve", document=doc, plane="front", points=LEG, axis=[[0, 0], [0, 100]])
    b = next(x for x in r["bodies"] if x["name"] == "LEG")
    check("turned leg (new body), volume exact", r["check"] == "ok" and abs(r["volume_mm3"] - LEG_VOL) < 0.5,
          f"{r['volume_mm3']} / {round(LEG_VOL, 3)}, box {b['bbox_min_mm']}..{b['bbox_max_mm']}")

    await call("add_body", document=doc, name="HALF")
    r = await call("revolve", document=doc, plane="front", points=[[p[0] + 100, p[1]] for p in LEG],
                   axis=[[100, 0], [100, 1]], angle_deg=180)
    check("half turn (180 deg) = half volume", r["check"] == "ok" and abs(r["volume_mm3"] - LEG_VOL / 2) < 0.5,
          str(r["volume_mm3"]))

    r = await call("revolve", document=doc, plane="front", points=[[13, 200], [15, 200], [15, 205], [13, 205]],
                   axis=[[0, 0], [0, 1]], mode="cut", cut_bodies=["LEG"])
    exp = math.pi * (15 ** 2 - 13 ** 2) * 5
    check("groove cut into LEG only", r["check"] == "ok" and abs(r["volume_mm3"] - exp) < 0.5
          and list(r["changes"]["volume_change_mm3"]) == ["LEG"], f"{r['volume_mm3']} / {round(exp, 3)}")

    await call("add_panels", document=doc, panels=[{"name": "DRAWER FRONT", "x": 200, "y": 0, "z": 0, "width": 400,
                                                    "depth": 19, "height": 200}])
    # knob on the front face (y = 0), axis along -Y through (400, 100): right plane? use top plane at z = 100:
    # top plane sketch a = X, b = Y; half profile of a D30 x 25 knob, axis = the line y.. along Y at x = 400
    r = await call("revolve", document=doc, plane="top", offset=100,
                   points=[[400, 0], [415, 0], [415, -25], [400, -25]], axis=[[400, 0], [400, -1]],
                   body="DRAWER FRONT")
    exp = math.pi * 15 ** 2 * 25
    check("knob added onto an existing body (DRAWER FRONT)", r["check"] == "ok" and abs(r["volume_mm3"] - exp) < 0.5
          and r.get("added_to_body") == "DRAWER FRONT", f"{r['volume_mm3']} / {round(exp, 3)}")

    await refused("refuses an outline crossing the axis", "revolve", document=doc, plane="front",
                  points=[[-10, 0], [10, 0], [10, 10], [-10, 10]], axis=[[0, 0], [0, 1]], body="LEG")
    await refused("refuses add without add_body / body", "revolve", document=doc, plane="front", points=LEG,
                  axis=[[0, 0], [0, 1]])
    shot = await call("capture_view", document=doc, view="iso", width=1000, height=800)
    print("capture:", shot.get("path") if isinstance(shot, dict) else shot)
    await call("save_scratch", document=doc)
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed. Part: {doc}")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
