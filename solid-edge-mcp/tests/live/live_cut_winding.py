"""Live test: extruded / revolved CUTS remove the INSIDE of the profile whatever its winding (GR-100 bug 2026-11-28:
a CLOCKWISE outline cut removed the ring between the body outline and the profile and kept the core).
NEW scratch part (offline), in-process MCP tools (so the current code on disk is used).
Usage: .venv\\Scripts\\python.exe tests\\live\\live_cut_winding.py"""
from __future__ import annotations

import asyncio
import json
import math
import sys
from pathlib import Path


from solid_edge_mcp import server  # noqa: E402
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


async def main() -> None:
    doc = (await call("new_part", template=PART_TEMPLATE, name="cut_winding_test"))["document"]
    await call("add_panels", document=doc, panels=[
        {"name": "BLOCK", "x": -100, "y": -100, "z": 0, "width": 200, "depth": 200, "height": 100}])
    sq = [[-40, -40], [40, -40], [40, 40], [-40, 40]]          # CCW in the top plane
    for label, pts, x0 in (("CCW square", sq, 0), ("CW square", sq[::-1], 0)):
        # each in its own spot so the second cut doesn't land in the first pocket
        shifted = [[x + (-50 if label.startswith("CCW") else 50), y] for x, y in pts]
        shifted = [[max(min(x, 95), -95), y] for x, y in shifted]
        prof = (await call("sketch_from_points", document=doc, plane="top", offset=100, points=shifted))
        r = await call("extrude", document=doc, profile_id=prof["profile_id"], mode="cut", cut_bodies=["BLOCK"],
                       direction="reverse", distance=10)
        xs = [p[0] for p in shifted]
        area = (max(xs) - min(xs)) * 80
        removed = -r["changes"]["volume_change_mm3"].get("BLOCK", 0.0)
        check(f"extrude cut, {label}: removes the inside", abs(removed - area * 10) < 1.0,
              f"removed {round(removed, 1)} / expected {area * 10}")
    # revolve cut with a clockwise half-section (groove around a vertical axis through the block centre)
    half_cw = [[60, 30], [60, 50], [70, 50], [70, 30]][::-1]   # CW in the front plane (x, z)
    r = await call("revolve", document=doc, plane="front", points=half_cw, axis=[[0, 0], [0, 100]],
                   angle_deg=360, mode="cut", cut_bodies=["BLOCK"])
    exp = 10 * 20 * 2 * math.pi * 65
    removed = -r["changes"]["volume_change_mm3"].get("BLOCK", 0.0)
    check("revolve cut, CW half-section: removes the inside", abs(removed - exp) / exp < 0.01,
          f"removed {round(removed, 1)} / expected {round(exp, 1)}")
    await call("close_scratch", document=doc, save=True)
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
