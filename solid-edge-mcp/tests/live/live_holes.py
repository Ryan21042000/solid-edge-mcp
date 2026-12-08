"""Live test of add_holes (basic way: sketch circles + extruded cut) through the MCP tool path. NEW scratch part,
centered on X = 0 (user rule). Every face direction is exercised (+/-x, +/-y, +/-z, inside).
Usage: .venv\\Scripts\\python.exe tests\\live\\live_holes.py"""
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


def ok_holes(label: str, r: dict, n: int, d_mm: float, depth_mm: float) -> None:
    exp = n * math.pi * (d_mm / 2) ** 2 * depth_mm
    check(label, r["check"] == "ok" and r["holes"] == n and abs(r["removed_mm3"] - exp) < 0.5
          and not r["other_bodies_changed"], f"{r['face']}: removed {r['removed_mm3']} / expected {round(exp, 3)}")


async def main() -> None:
    doc = (await call("new_part", template=PART_TEMPLATE, name="holes_test"))["document"]
    await call("add_panels", document=doc, units="in", panels=[
        {"name": "LEFT SIDE", "x": -12, "y": 0, "z": 0, "width": 0.75, "depth": 16, "height": 28.25},
        {"name": "RIGHT SIDE", "x": 11.25, "y": 0, "z": 0, "width": 0.75, "depth": 16, "height": 28.25},
        {"name": "TOP", "x": -12, "y": 0, "z": 28.25, "width": 24, "depth": 16, "height": 0.75},
        {"name": "BACK", "x": -11.25, "y": 15.25, "z": 0, "width": 22.5, "depth": 0.75, "height": 28.25},
    ])
    t = 0.75 * IN
    pins = [[37, z] for z in (200, 232, 264, 296, 328)]

    r = await call("add_holes", document=doc, body="TOP", face="top", diameter=2, positions=[[0, 12]], through=True,
                   units="in")
    ok_holes("grommet D2 through TOP from the top (+z)", r, 1, 2 * IN, t)
    r = await call("add_holes", document=doc, body="LEFT SIDE", face="inside", diameter=5, positions=pins, depth=12)
    ok_holes("5 shelf pins D5 x 12 in LEFT SIDE inside (+x)", r, 5, 5, 12)
    check("  LEFT SIDE inside resolved to +x", r["face"].startswith("+x"), r["face"])
    r = await call("add_holes", document=doc, body="RIGHT SIDE", face="inside", diameter=5, positions=pins, depth=12)
    ok_holes("5 shelf pins D5 x 12 in RIGHT SIDE inside (-x)", r, 5, 5, 12)
    check("  RIGHT SIDE inside resolved to -x", r["face"].startswith("-x"), r["face"])
    r = await call("add_holes", document=doc, body="BACK", face="back", diameter=3, positions=[[0, 5]], through=True,
                   units="in")
    ok_holes("cord hole D3 through BACK from the back (+y)", r, 1, 3 * IN, t)
    r = await call("add_holes", document=doc, body="BACK", face="front", diameter=8, positions=[[-200, 600], [200, 600]],
                   depth=10)
    ok_holes("2 blind D8 x 10 in BACK from the front (-y)", r, 2, 8, 10)
    r = await call("add_holes", document=doc, body="TOP", face="bottom", diameter=8, positions=[[-250, 50], [250, 50]],
                   depth=10)
    ok_holes("2 blind D8 x 10 in TOP from below (-z)", r, 2, 8, 10)

    # overlapping holes -> volume check must flag it (not silently 'ok')
    r = await call("add_holes", document=doc, body="TOP", face="top", diameter=20, positions=[[0, 100], [10, 100]],
                   depth=5)
    check("overlapping holes flagged MISMATCH", r["check"] == "MISMATCH", str(r.get("note"))[:80])

    await refused("refuses a hole off the face", "add_holes", document=doc, body="TOP", face="top", diameter=10,
                  positions=[[400, 100]], depth=5)
    await refused("refuses depth deeper than the panel", "add_holes", document=doc, body="TOP", face="top",
                  diameter=10, positions=[[0, 200]], depth=30)
    await refused("refuses depth + through together", "add_holes", document=doc, body="TOP", face="top",
                  diameter=10, positions=[[0, 200]], depth=5, through=True)
    await refused("refuses a bad face", "add_holes", document=doc, body="TOP", face="upside", diameter=10,
                  positions=[[0, 200]], depth=5)

    await call("save_scratch", document=doc)
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed. Part: {doc}")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
