"""Live test of loft + sweep through the MCP tool path, NEW scratch part (mm).
Usage: .venv\\Scripts\\python.exe tests\\live\\live_loft_sweep.py"""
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


def vol_of(r: dict, name: str) -> float:
    return next(b for b in r["bodies"] if b["name"] == name)["volume_mm3"]


async def rect(doc, plane, x, y, w, h, offset=0.0):
    return (await call("sketch_rectangle", document=doc, plane=plane, x=x, y=y, width=w, height=h,
                       offset=offset))["profile_id"]


async def circ(doc, plane, cx, cy, d, offset=0.0):
    return (await call("sketch_circle", document=doc, plane=plane, cx=cx, cy=cy, diameter=d,
                       offset=offset))["profile_id"]


async def main() -> None:
    doc = (await call("new_part", template=PART_TEMPLATE, name="loft_sweep_test"))["document"]

    # LOFT 1: tapered square leg 60 -> 30 over 700
    await call("add_body", document=doc, name="TAPERED LEG")
    p1 = await rect(doc, "top", -30, -30, 60, 60)
    p2 = await rect(doc, "top", -15, -15, 30, 30, offset=700)
    r = await call("loft", document=doc, profile_ids=[p1, p2])
    exp = 700 / 3 * (60 ** 2 + 30 ** 2 + 60 * 30)
    v = vol_of(r, "TAPERED LEG")
    check("loft: tapered square leg = frustum exactly", abs(v - exp) < 0.5, f"{v} / {round(exp, 3)}")

    # LOFT 2: square 50 -> circle D50 over 100 (transition): between the two prisms
    await call("add_body", document=doc, name="SQ TO ROUND")
    p1 = await rect(doc, "top", 175, -25, 50, 50)
    p2 = await circ(doc, "top", 200, 0, 50, offset=100)
    r = await call("loft", document=doc, profile_ids=[p1, p2])
    v = vol_of(r, "SQ TO ROUND")
    check("loft: square -> round transition (between circle and square prisms)",
          math.pi * 25 ** 2 * 100 < v < 50 * 50 * 100, str(v))

    # LOFT 3: three sections (vase) D60 -> D100 -> D40
    await call("add_body", document=doc, name="VASE")
    ids = [await circ(doc, "top", 400, 0, d, offset=z) for d, z in ((60, 0), (100, 100), (40, 200))]
    r = await call("loft", document=doc, profile_ids=ids)
    v = vol_of(r, "VASE")
    b = next(x for x in r["bodies"] if x["name"] == "VASE")
    check("loft: 3 sections, height 0..200, width 100..101 (exact range, smooth bulge)",
          abs(b["bbox_max_mm"][2] - 200) < 1e-3 and 100 - 1e-3 <= b["size_xyz_mm"][0] <= 101 and v > 0,
          f"vol {v}, size {b['size_xyz_mm']}")

    # SWEEP 1: D20 bar along an L with R50 bend (front plane: a = X, b = Z), section on the right plane at x = 600
    await call("add_body", document=doc, name="BENT RAIL")
    s = await circ(doc, "right", 0, 0, 20, offset=600)
    r = await call("sweep", document=doc, plane="front", path=[[600, 0], [800, 0], [800, 300]], bend_radius=50,
                   section_profile_id=s)
    length = 150 + math.pi * 50 / 2 + 250
    check("sweep: bent rail, path length and volume exact", abs(r["path_length_mm"] - length) < 1e-3
          and abs(r["volume_mm3"] - math.pi * 100 * length) < 0.5, f"{r['volume_mm3']} / {round(math.pi * 100 * length, 3)}")

    # SWEEP 2: 20 x 10 rectangle along an S path (left + right turn) on the top plane, R40 bends
    await call("add_body", document=doc, name="MOULDING")
    s = await rect(doc, "right", -10, 0, 20, 10)   # right plane x = 0: a = Y (-10..10), b = Z (0..10)
    r = await call("sweep", document=doc, plane="top", path=[[0, 0], [300, 0], [300, 200], [600, 200]],
                   bend_radius=40, section_profile_id=s)
    length = 260 + math.pi * 40 / 2 + 120 + math.pi * 40 / 2 + 260
    check("sweep: S moulding (left + right bend), volume = area x length", abs(r["path_length_mm"] - length) < 1e-3
          and abs(r["volume_mm3"] - 200 * length) < 0.5, f"{r['volume_mm3']} / {round(200 * length, 3)}")
    await refused("refuses an unknown section profile", "sweep", document=doc, plane="top", path=[[0, 0], [10, 0]],
                  section_profile_id="P999", body="VASE")
    await refused("refuses a bend radius too large for the corner", "sweep", document=doc, plane="top",
                  path=[[0, 0], [30, 0], [30, 30]], bend_radius=100, section_profile_id="P999", body="VASE")
    await refused("refuses loft with one section", "loft", document=doc, profile_ids=["P1"], body="VASE")
    shot = await call("capture_view", document=doc, view="iso", width=1100, height=800)
    print("capture:", shot.get("path") if isinstance(shot, dict) else shot)
    await call("save_scratch", document=doc)
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed. Part: {doc}")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
