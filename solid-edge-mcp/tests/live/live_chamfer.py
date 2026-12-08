"""Live test of add_chamfer through the MCP tool path, NEW scratch part.
Usage: .venv\\Scripts\\python.exe tests\\live\\live_chamfer.py"""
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
        check(label, True, str(e)[:150])


async def vol(doc, name):
    bs = (await call("list_bodies", document=doc))["design_bodies"]
    return next(b for b in bs if b["name"] == name)["volume_mm3"]


async def main() -> None:
    doc = (await call("new_part", template=PART_TEMPLATE, name="chamfer_test"))["document"]
    await call("add_panels", document=doc, units="in", panels=[
        {"name": "TABLE TOP", "x": -12, "y": 0, "z": 28.25, "width": 24, "depth": 16, "height": 0.75},
        {"name": "LEG", "x": -12, "y": 0, "z": 0, "width": 2, "depth": 2, "height": 28.25},
        {"name": "SHELF", "x": 0, "y": 0, "z": 10, "width": 10, "depth": 10, "height": 0.75},
        {"name": "SHELF 2", "x": 0, "y": 0, "z": 14, "width": 10, "depth": 10, "height": 0.75},
        {"name": "CUBE", "x": 20, "y": 0, "z": 0, "width": 4, "depth": 4, "height": 4},
    ])
    await call("add_body", document=doc, name="POST")
    p = await call("sketch_circle", document=doc, plane="top", cx=500, cy=0, diameter=50)
    await call("extrude", document=doc, profile_id=p["profile_id"], distance=300, direction="normal", mode="add")

    d = 0.125 * IN
    W, D = 24 * IN, 16 * IN
    v0 = await vol(doc, "TABLE TOP")
    r = await call("add_chamfer", document=doc, body="TABLE TOP", setback=0.125, on_face="top", units="in")
    check("dry run: 4 top edges listed, expected given, nothing changed", r["dry_run"] and r["edge_count"] == 4
          and abs(r["expected_removed_mm3"] - (d * d * (W + D) - 4 * d ** 3 / 3)) < 0.01
          and abs(await vol(doc, "TABLE TOP") - v0) < 1e-6, f"{r['edge_count']} edges, exp {r['expected_removed_mm3']}")
    r = await call("add_chamfer", document=doc, body="TABLE TOP", setback=0.125, on_face="top", units="in",
                   dry_run=False)
    check("table top: 1/8 chamfer around the top, corners included", r["check"] == "ok",
          f"removed {r['removed_mm3']} / {r['expected_removed_mm3']}")

    r = await call("add_chamfer", document=doc, body="LEG", setback=0.125, parallel_to="z", units="in", dry_run=False)
    exp = 4 * d * d / 2 * 28.25 * IN
    check("leg: 4 vertical edges 1/8", r["check"] == "ok" and r["edge_count"] == 4 and abs(r["removed_mm3"] - exp) < 0.01,
          f"{r['removed_mm3']} / {round(exp, 3)}")

    # SHELF is x 0..254, y 0..254, z 254..273.05 mm: the box below holds only its two FRONT edges (y = 0),
    # on_face="top" keeps the top one
    r = await call("add_chamfer", document=doc, body="SHELF", setback=5, setback2=10, on_face="top",
                   within_bbox_min=[0, -1, 250], within_bbox_max=[260, 1, 280], dry_run=False)
    check("unequal 5 (on top) / 10, front top edge only", r["check"] == "ok" and r["edge_count"] == 1
          and abs(r["removed_mm3"] - 5 * 10 / 2 * 254) < 0.01, f"{r['removed_mm3']} / {5 * 10 / 2 * 254}")
    r = await call("add_chamfer", document=doc, body="SHELF 2", setback=6, angle_deg=30, on_face="top",
                   within_bbox_min=[0, -1, 350], within_bbox_max=[260, 1, 380], dry_run=False)
    exp = 6 * 6 * math.tan(math.radians(30)) / 2 * 254
    check("setback 6 + 30 deg, front top edge", r["check"] == "ok" and abs(r["removed_mm3"] - exp) < 0.01,
          f"{r['removed_mm3']} / {round(exp, 3)}")

    r = await call("add_chamfer", document=doc, body="POST", setback=2, on_face="top", dry_run=False)
    exp = 2 * math.pi * (25 - 2 / 3) * 2 * 2 / 2   # Pappus: triangle d^2/2, centroid at r - d/3
    check("round post top rim 2 mm: predicted (Pappus, r - d/3) and exact", r["check"] == "ok"
          and abs(r["removed_mm3"] - exp) < 0.01 and r["edge_count"] == 1, f"{r['removed_mm3']} / {round(exp, 3)}")

    # panel with a D20 hole: chamfer the hole rim (Pappus r + d/3), then the panel's outer front/back top edges
    await call("add_panels", document=doc, panels=[{"name": "PANEL H", "x": 700, "y": 0, "z": 0, "width": 200,
                                                    "depth": 100, "height": 18}])
    await call("add_holes", document=doc, body="PANEL H", face="top", diameter=20, positions=[[800, 50]], through=True)
    r = await call("add_chamfer", document=doc, body="PANEL H", setback=2, on_face="top",
                   within_bbox_min=[785, 35, 0], within_bbox_max=[815, 65, 20], dry_run=False)
    exp = math.pi * 2 * 2 * (10 + 2 / 3)
    check("hole rim D20, 2 mm (Pappus, r + d/3)", r["check"] == "ok" and r["edge_count"] == 1
          and abs(r["removed_mm3"] - exp) < 0.01, f"{r['removed_mm3']} / {round(exp, 3)}")
    r = await call("add_chamfer", document=doc, body="PANEL H", setback=3, on_face="top", parallel_to="x",
                   dry_run=False)
    exp = 2 * 3 * 3 / 2 * 200
    check("outer top edges of a panel that has a hole: predicted, exact", r["check"] == "ok" and r["edge_count"] == 2
          and abs(r["removed_mm3"] - exp) < 0.01, f"{r['removed_mm3']} / {exp}")

    r = await call("add_chamfer", document=doc, body="CUBE", setback=0.125,
                   within_bbox_min=[19, -1, -1], within_bbox_max=[25, 5, 5], units="in")
    check("dry run, all 12 cube edges: 3 meet per corner -> volume not predicted (said so)",
          r["edge_count"] == 12 and "three chamfered edges" in str(r.get("expected_note")),
          f"{r['edge_count']} edges: {r.get('expected_note')}")

    await refused("refuses with no edge selector", "add_chamfer", document=doc, body="CUBE", setback=1)
    await refused("refuses setback2 + angle together", "add_chamfer", document=doc, body="CUBE", setback=1, setback2=2,
                  angle_deg=30, on_face="top")
    await refused("refuses unequal when edges are not on the reference face", "add_chamfer", document=doc, body="CUBE",
                  setback=1, setback2=2, parallel_to="z", reference_face="top")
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
