"""Live test of pattern_features + pattern_body through the MCP tool path, NEW scratch part (mm), centered.
Usage: .venv\\Scripts\\python.exe tests\\live\\live_pattern.py"""
from __future__ import annotations

import asyncio
import json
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
        check(label, True, str(e)[:150])


async def main() -> None:
    doc = (await call("new_part", template=PART_TEMPLATE, name="pattern_test"))["document"]
    await call("add_panels", document=doc, panels=[
        {"name": "LEFT SIDE", "x": -300, "y": 0, "z": 0, "width": 18, "depth": 400, "height": 700},
        {"name": "TOP", "x": -300, "y": 0, "z": 700, "width": 600, "depth": 400, "height": 18},
        {"name": "SLAT", "x": 400, "y": 0, "z": 0, "width": 600, "depth": 50, "height": 18},
        {"name": "LEG", "x": -300, "y": 600, "z": 0, "width": 40, "depth": 40, "height": 700},
        {"name": "SHELF", "x": 400, "y": 600, "z": 100, "width": 600, "depth": 300, "height": 18},
    ])

    # 1) shelf-pin grid: one D5 x 12 hole on LEFT SIDE's inside face, then 5 up (z) x 2 columns (y)
    h = await call("add_holes", document=doc, body="LEFT SIDE", face="inside", diameter=5, positions=[[37, 200]],
                   depth=12)
    one = h["removed_mm3"]
    r = await call("pattern_features", document=doc, body="LEFT SIDE", features=h["features_created"], axis1="z",
                   count1=5, spacing1=32, axis2="y", count2=2, spacing2=300)
    check("shelf-pin grid 5 x 2 from one hole", r["instances"] == 10 and abs(-r["volume_change_mm3"] - 9 * one) < 0.01
          and not r["other_bodies_changed"], f"{r['features']} change {r['volume_change_mm3']} / {-9 * one:.3f}")

    # 2) Hole feature row on TOP: 3 along x at 100
    h = await call("add_hole_feature", document=doc, body="TOP", face="top", diameter=8, positions=[[-200, 200]],
                   depth=10)
    r = await call("pattern_features", document=doc, body="TOP", features=h["features_created"], axis1="x", count1=3,
                   spacing1=100)
    check("Hole feature row 3 along x", r["instances"] == 3 and abs(-r["volume_change_mm3"] - 2 * h["removed_mm3"]) < 0.01,
          f"{r['features']} change {r['volume_change_mm3']}")

    # 3) circle of 8 holes in a round table top
    await call("add_body", document=doc, name="ROUND TOP")
    p = await call("sketch_circle", document=doc, plane="top", cx=0, cy=-800, diameter=600, offset=0)
    await call("extrude", document=doc, profile_id=p["profile_id"], distance=18, direction="normal", mode="add")
    h = await call("add_holes", document=doc, body="ROUND TOP", face="top", diameter=8, positions=[[200, -800]],
                   depth=10)
    r = await call("pattern_features", document=doc, body="ROUND TOP", features=h["features_created"],
                   kind="circular", center=[0, -800, 0], axis="z", count=8)
    check("circular: 8 holes around the round top's centre", r["instances"] == 8
          and abs(-r["volume_change_mm3"] - 7 * h["removed_mm3"]) < 0.01, f"change {r['volume_change_mm3']}")

    # 4) whole bodies: SLAT (with a hole) x5 along y, spacing 90
    await call("add_holes", document=doc, body="SLAT", face="top", diameter=10, positions=[[700, 25]], through=True)
    r = await call("pattern_body", document=doc, body="SLAT", axis="y", count=5, spacing=90)
    ys = [c["min"][1] for c in r["copies"]]
    check("pattern_body: SLAT x5 along y (hole carried), named SLAT 2..5", r["check"] == "ok"
          and [c["name"] for c in r["copies"]] == ["SLAT 2", "SLAT 3", "SLAT 4", "SLAT 5"] and ys == [90, 180, 270, 360],
          f"y {ys}, constructions left {r['construction_bodies_left']}")
    r = await call("pattern_body", document=doc, body="LEG", axis="x", count=3, spacing=280,
                   names=["LEG B", "LEG C"])
    check("pattern_body: LEG x3 along +x with names", r["check"] == "ok"
          and [c["min"][0] for c in r["copies"]] == [-20, 260], str([(c["name"], c["min"][0]) for c in r["copies"]]))
    r = await call("pattern_body", document=doc, body="SHELF", axis="z", count=3, spacing=300)
    check("pattern_body: SHELF x3 up the z axis", r["check"] == "ok"
          and [c["min"][2] for c in r["copies"]] == [400, 700], str([c["min"][2] for c in r["copies"]]))
    bodies = sorted(b["name"] for b in (await call("list_bodies", document=doc))["design_bodies"])
    # 5 panels + ROUND TOP + 4 slat copies + 2 leg copies + 2 shelf copies = 14
    check("14 design bodies, all named", len(bodies) == 14, str(bodies))

    await refused("refuses spacing smaller than the body", "pattern_body", document=doc, body="TOP", axis="y",
                  count=2, spacing=100)
    await refused("refuses a name already used", "pattern_body", document=doc, body="LEG", axis="y", count=2,
                  spacing=100, names=["SLAT 2"])
    await refused("refuses an unknown feature", "pattern_features", document=doc, body="TOP", features=["Nope_9"],
                  axis1="x", count1=2, spacing1=50)
    await refused("refuses a feature of another body", "pattern_features", document=doc, body="TOP",
                  features=h["features_created"], axis1="x", count1=2, spacing1=50)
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
