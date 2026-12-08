"""Live test of thin_wall (user's Thin Wall: activate body, pick faces to leave open) through the MCP tool path,
NEW scratch part, inches, centered. Safe method: Thin Wall without open faces + one cut per open face (G24).
BOX is built FIRST so it is not the active body when thin_wall runs (checks the activation step).
Usage: .venv\\Scripts\\python.exe tests\\live\\live_thin_wall.py"""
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
IN3 = IN ** 3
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


def ok_tw(label: str, r: dict, exp_in3: float) -> None:
    exp = exp_in3 * IN3
    check(label, r["check"] == "ok" and abs(r["volume_after_mm3"] - exp) < 1 and r["outer_size_unchanged"]
          and not r["other_bodies_changed"],
          f"{r['shape']}, open {r['open_faces']}: {r['volume_after_mm3']} / my calc {round(exp, 3)}")


async def main() -> None:
    doc = (await call("new_part", template=PART_TEMPLATE, name="thin_wall_test"))["document"]
    await call("add_panels", document=doc, units="in", panels=[
        {"name": "BOX", "x": -30, "y": 0, "z": 0, "width": 12, "depth": 16, "height": 20},
        {"name": "BOX 2", "x": -14, "y": 0, "z": 0, "width": 12, "depth": 16, "height": 20},
        {"name": "SHELL", "x": 2, "y": 0, "z": 0, "width": 10, "depth": 10, "height": 10},
        {"name": "NEIGHBOR", "x": 30, "y": 0, "z": 0, "width": 4, "depth": 4, "height": 4},
    ])
    await call("add_body", document=doc, name="POST")
    p = await call("sketch_circle", document=doc, plane="top", cx=20 * IN, cy=8 * IN, diameter=4 * IN)
    await call("extrude", document=doc, profile_id=p["profile_id"], distance=20 * IN, direction="normal", mode="add")

    t = 0.75
    r = await call("thin_wall", document=doc, body="BOX", thickness=t, open_faces=["top"], units="in")
    ok_tw("BOX 12x16x20, 3/4 wall, top open (your picture 1)", r,
          12 * 16 * 20 - (12 - 2 * t) * (16 - 2 * t) * (20 - t))
    r = await call("thin_wall", document=doc, body="BOX 2", thickness=t, open_faces=["top", "right"], units="in")
    ok_tw("BOX 2, top + right open, corner open too (your picture 2)", r,
          12 * 16 * 20 - (12 - t) * (16 - 2 * t) * (20 - t))
    r = await call("thin_wall", document=doc, body="POST", thickness=0.25, open_faces=["top", "bottom"], units="in")
    ok_tw("round POST D4 x 20, 1/4 wall, both ends open -> tube", r, math.pi / 4 * (4 ** 2 - 3.5 ** 2) * 20)
    r = await call("thin_wall", document=doc, body="SHELL", thickness=0.5, open_faces=[], units="in")
    ok_tw("closed shell 10 cube, 1/2 wall", r, 10 ** 3 - 9 ** 3)

    await call("add_body", document=doc, name="ROD")
    p = await call("sketch_circle", document=doc, plane="top", cx=40 * IN, cy=8 * IN, diameter=2 * IN)
    await call("extrude", document=doc, profile_id=p["profile_id"], distance=10 * IN, direction="normal", mode="add")
    await refused("refuses opening a round post's side face", "thin_wall", document=doc, body="ROD", thickness=0.25,
                  open_faces=["right"], units="in")
    await refused("refuses a wall thicker than half the body", "thin_wall", document=doc, body="NEIGHBOR",
                  thickness=2.5, units="in")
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
