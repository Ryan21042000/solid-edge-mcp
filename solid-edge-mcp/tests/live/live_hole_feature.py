"""Live test of add_hole_feature (the Solid Edge Hole command) through the MCP tool path, NEW scratch part,
centered on X = 0. Simple / V-bottom / counterbore / countersink, several faces, inch + mm, refusals.
Also re-runs add_holes once (it was refactored onto the same helpers).
Usage: .venv\\Scripts\\python.exe tests\\live\\live_hole_feature.py"""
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
IN = 25.4
T = 0.75 * IN
results: list[tuple[str, bool, str]] = []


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


def ok_vol(label: str, r: dict, n: int, exp_one: float) -> None:
    exp = n * exp_one
    check(label, r["check"] == "ok" and r["holes"] == n and abs(r["removed_mm3"] - exp) < 0.5
          and not r["other_bodies_changed"], f"{r['face']}: removed {r['removed_mm3']} / my calc {round(exp, 3)}")


async def main() -> None:
    doc = (await call("new_part", template=PART_TEMPLATE, name="hole_feature_test"))["document"]
    await call("add_panels", document=doc, units="in", panels=[
        {"name": "LEFT SIDE", "x": -12, "y": 0, "z": 0, "width": 0.75, "depth": 16, "height": 28.25},
        {"name": "TOP", "x": -12, "y": 0, "z": 28.25, "width": 24, "depth": 16, "height": 0.75},
        {"name": "BACK", "x": -11.25, "y": 15.25, "z": 0, "width": 22.5, "depth": 0.75, "height": 28.25},
    ])
    hf = "add_hole_feature"

    r = await call(hf, document=doc, body="TOP", face="top", diameter=8, positions=[[-200, 100], [200, 100]], depth=10)
    ok_vol("simple D8 x 10 flat, 2 holes, TOP from the top", r, 2, math.pi * 16 * 10)
    r = await call(hf, document=doc, body="TOP", face="top", diameter=8, positions=[[-200, 300]], depth=10,
                   bottom_angle=118)
    ok_vol("simple D8 x 10 with 118 deg drill point", r, 1,
           math.pi * 16 * 10 + math.pi * 16 * (4 / math.tan(math.radians(59))) / 3)
    r = await call(hf, document=doc, body="TOP", face="top", diameter=2, positions=[[0, 12]], through=True, units="in")
    ok_vol("simple D2in through TOP (inches)", r, 1, math.pi * IN ** 2 * T)
    r = await call(hf, document=doc, body="LEFT SIDE", face="inside", diameter=5, positions=[[100, 300], [300, 300]],
                   hole_type="counterbore", counterbore_diameter=10, counterbore_depth=5, through=True)
    ok_vol("counterbore D5 / D10 x 5 through, LEFT SIDE inside (+x)", r, 2,
           math.pi * 25 * 5 + math.pi * 6.25 * (T - 5))
    r = await call(hf, document=doc, body="BACK", face="back", diameter=5, positions=[[-200, 600], [0, 600], [200, 600]],
                   hole_type="countersink", countersink_diameter=10, countersink_angle=90, through=True)
    ok_vol("countersink D5 / D10 90 deg through, 3 holes, BACK from the back (+y)", r, 3,
           math.pi * 6.25 * T + (math.pi * 2.5 / 3 * (25 + 12.5 + 6.25) - math.pi * 6.25 * 2.5))
    r = await call(hf, document=doc, body="BACK", face="front", diameter=5, positions=[[-200, 200]],
                   hole_type="countersink", countersink_diameter=10, depth=12)
    h82 = 2.5 / math.tan(math.radians(41))
    ok_vol("countersink default 82 deg, blind 12, BACK from the front (-y)", r, 1,
           math.pi * 6.25 * 12 + (math.pi * h82 / 3 * (25 + 12.5 + 6.25) - math.pi * 6.25 * h82))

    r = await call("add_holes", document=doc, body="TOP", face="bottom", diameter=8, positions=[[0, 200]], depth=10)
    ok_vol("add_holes still exact after the refactor (TOP from below)", r, 1, math.pi * 16 * 10)

    await refused("refuses counterbore without its sizes", hf, document=doc, body="TOP", face="top", diameter=5,
                  positions=[[100, 200]], hole_type="counterbore", through=True)
    await refused("refuses countersink angle given in radians", hf, document=doc, body="TOP", face="top", diameter=5,
                  positions=[[100, 200]], hole_type="countersink", countersink_diameter=10, countersink_angle=1.5708,
                  through=True)
    await refused("refuses a counterbore that doesn't fit on the face", hf, document=doc, body="TOP", face="top",
                  diameter=5, positions=[[-300, 200]], hole_type="counterbore", counterbore_diameter=20,
                  counterbore_depth=5, through=True)
    await refused("refuses an unknown hole_type", hf, document=doc, body="TOP", face="top", diameter=5,
                  positions=[[100, 200]], hole_type="tapped", through=True)

    await call("save_scratch", document=doc)
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed. Part: {doc}")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
