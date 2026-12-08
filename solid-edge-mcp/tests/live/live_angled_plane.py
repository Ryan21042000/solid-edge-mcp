"""Live test of add_plane (angled / tilted reference planes) + sketch on it + extrude, MCP tool path, NEW scratch
part centered on X = 0.
 1) BACK leaning BACK 10 deg: plane = front plane at y = 380 tilted about X, hinged at z = 0; 600 x 700 x 18.
 2) SIDE splayed 15 deg: plane = right plane at x = -300 tilted about Z, hinged at y = 0; 400 x 700 x 18.
Corner points are given in MODEL mm and converted to sketch 2D with the frame add_plane returns.
Usage: .venv\\Scripts\\python.exe tests\\live\\live_angled_plane.py"""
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


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def to2d(fr: dict, p: list[float]) -> list[float]:
    d = [a - b for a, b in zip(p, fr["origin_mm"])]
    return [dot(d, fr["sketch_x"]), dot(d, fr["sketch_y"])]


def in_plane_dir(fr: dict, world_axis: int) -> list[float]:
    """The in-plane unit direction perpendicular to the hinge, pointing toward +world_axis."""
    for v in (fr["sketch_x"], fr["sketch_y"]):
        if abs(v[world_axis]) > 0.5:
            return v if v[world_axis] > 0 else [-c for c in v]
    raise AssertionError("no in-plane axis along that world axis")


async def panel_on_plane(doc, name, fr, plane_id, corners):
    await call("add_body", document=doc, name=name)
    p = await call("sketch_from_points", document=doc, plane=plane_id, points=[to2d(fr, c) for c in corners])
    for direction in ("normal", "reverse"):
        pass
    return await call("extrude", document=doc, profile_id=p["profile_id"], distance=18, direction="normal",
                      mode="add")


async def main() -> None:
    doc = (await call("new_part", template=PART_TEMPLATE, name="angled_plane_test"))["document"]
    t10 = math.radians(10)

    # 1) BACK leaning back 10 deg
    for sign in (1, -1):
        fr = await call("add_plane", document=doc, base="front", offset=380, tilt_deg=10 * sign, tilt_axis="x", hinge=0)
        up = in_plane_dir(fr, 2)
        if up[1] > 0:  # top goes toward +Y = backwards
            break
    check("plane leaning back found", up[1] > 0 and abs(up[2] - math.cos(t10)) < 1e-6 and abs(up[1] - math.sin(t10))
          < 1e-6, f"{fr['plane_id']} tilt {10 * sign} deg about x: up {up}, normal {fr['normal']}")
    check("hinge line on the plane (origin at y 380, z 0)", abs(fr["origin_mm"][1] - 380) < 1e-3
          and abs(fr["origin_mm"][2]) < 1e-3, str(fr["origin_mm"]))
    p0, p1 = [-300, 380, 0], [300, 380, 0]
    top = [[c + 700 * u for c, u in zip(p, up)] for p in (p1, p0)]
    r = await panel_on_plane(doc, "BACK", fr, fr["plane_id"], [p0, p1] + top)
    b = next(x for x in r["bodies"] if x["name"] == "BACK")
    check("BACK volume exact 600 x 700 x 18", abs(b["volume_mm3"] - 600 * 700 * 18) < 1, str(b["volume_mm3"]))
    exp_dy = 700 * math.sin(t10) + 18 * math.cos(t10)
    check("BACK leans back: y depth = 700 sin10 + 18 cos10", abs(b["size_xyz_mm"][1] - exp_dy) < 0.01,
          f"y {b['bbox_min_mm'][1]}..{b['bbox_max_mm'][1]} (size {b['size_xyz_mm'][1]}, expected {round(exp_dy, 3)})")
    check("BACK x -300..300, bottom edge on z 0..", abs(b["bbox_min_mm"][0] + 300) < 1e-3
          and abs(b["bbox_max_mm"][0] - 300) < 1e-3 and b["bbox_min_mm"][2] > -18.01, str(b["bbox_min_mm"]))

    # 2) SIDE splayed 15 deg about Z, hinged at its front edge (x -300, y 0)
    t15 = math.radians(15)
    fr2 = await call("add_plane", document=doc, base="right", offset=-300, tilt_deg=15, tilt_axis="z", hinge=0)
    back_dir = in_plane_dir(fr2, 1)
    check("splayed plane: in-plane direction turned 15 deg from +Y", abs(abs(back_dir[0]) - math.sin(t15)) < 1e-6
          and abs(back_dir[1] - math.cos(t15)) < 1e-6, f"{fr2['plane_id']} dir {back_dir}, normal {fr2['normal']}")
    q0, q1 = [-300, 0, 0], [-300, 0, 700]
    far = [[c + 400 * u for c, u in zip(q, back_dir)] for q in (q1, q0)]
    r = await panel_on_plane(doc, "SIDE", fr2, fr2["plane_id"], [q0, q1] + far)
    s = next(x for x in r["bodies"] if x["name"] == "SIDE")
    check("SIDE volume exact 400 x 700 x 18", abs(s["volume_mm3"] - 400 * 700 * 18) < 1, str(s["volume_mm3"]))
    check("SIDE height 0..700", abs(s["bbox_min_mm"][2]) < 1e-3 and abs(s["bbox_max_mm"][2] - 700) < 1e-3)

    # offset from a plane_id, and refusals
    fr3 = await call("add_plane", document=doc, base="top", offset=750)
    check("plain offset plane (top at z 750)", abs(fr3["origin_mm"][2] - 750) < 1e-3 and fr3["normal"][2] > 0.999,
          str(fr3["origin_mm"]))
    for label, kw in (("refuses tilt_axis = the plane normal", dict(base="top", tilt_deg=10, tilt_axis="z")),
                      ("refuses tilt beyond 89 deg", dict(base="top", tilt_deg=95, tilt_axis="x")),
                      ("refuses a bad base", dict(base="side"))):
        try:
            await call("add_plane", document=doc, **kw)
            check(label, False)
        except ToolError as e:
            check(label, True, str(e)[:120])

    shot = await call("capture_view", document=doc, view="iso", width=1000, height=800)
    print("capture:", shot if isinstance(shot, str) else shot.get("path"))
    await call("save_scratch", document=doc)
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed. Part: {doc}")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
