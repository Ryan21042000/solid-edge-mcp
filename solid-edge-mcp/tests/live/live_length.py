"""Live test of set_length (the user's lengthen workflow) through the MCP tool path, NEW scratch part, inches.
POST       = hollow round D14 / D12.5 (3/4 wall) x 20, along Z, centered on X/Y = 0
TOP CAP    = D12.5 x 3/4 fitted INSIDE the ring at the top    (z 19.25..20)
BOTTOM CAP = D12.5 x 3/4 fitted INSIDE the ring at the bottom (z 0..0.75)
ROD        = solid D1.25 x 30 along X (closet rod), centered: x -15..15
PANEL      = 18 x 3/4 x 30 box
Usage: .venv\\Scripts\\python.exe tests\\live\\live_length.py"""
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


def close(a, b, tol=1e-3):
    return all(abs(x - y) < tol for x, y in zip(a, b))


async def refused(label: str, tool: str, **args) -> None:
    try:
        r = await call(tool, **args)
        check(label, False, f"not refused: {str(r)[:150]}")
    except ToolError as e:
        check(label, True, str(e)[:130])


async def body(doc: str, name: str) -> dict:
    bs = (await call("list_bodies", document=doc))["design_bodies"]
    return next(b for b in bs if b["name"] == name)


async def round_body(doc, name, plane, cx, cy, d, length, offset=0.0, inner=None):
    await call("add_body", document=doc, name=name)
    p = await call("sketch_circle", document=doc, plane=plane, cx=cx * IN, cy=cy * IN, diameter=d * IN,
                   offset=offset * IN)
    await call("extrude", document=doc, profile_id=p["profile_id"], distance=length * IN, direction="normal",
               mode="add")
    if inner:
        p = await call("sketch_circle", document=doc, plane=plane, cx=cx * IN, cy=cy * IN,
                       diameter=inner * IN, offset=offset * IN)
        await call("extrude", document=doc, profile_id=p["profile_id"], distance=None, direction="normal",
                   mode="cut", through_all=True, cut_bodies=[name])


async def main() -> None:
    doc = (await call("new_part", template=PART_TEMPLATE, name="length_test"))["document"]
    await round_body(doc, "POST", "top", 0, 0, 14, 20, inner=12.5)
    await round_body(doc, "BOTTOM CAP", "top", 0, 0, 12.5, 0.75)
    await round_body(doc, "TOP CAP", "top", 0, 0, 12.5, 0.75, offset=19.25)
    await round_body(doc, "ROD", "right", 6, 40, 1.25, 30, offset=-15)   # right plane: sketch x->Y, y->Z
    await call("add_panels", document=doc, units="in", panels=[
        {"name": "PANEL", "x": 20, "y": 0, "z": 0, "width": 18, "depth": 0.75, "height": 30}])
    post0 = await body(doc, "POST")
    ring_area = math.pi / 4 * (14 ** 2 - 12.5 ** 2) * IN ** 2

    # 1) your earlier failure case: grow the hollow post's TOP end 20 -> 22 (caps inside must not move)
    r = await call("set_length", document=doc, body="POST", length=22, units="in", grow="end")
    check("POST 20 -> 22 at the top end (hollow round)", r["check"] == "ok" and r["axis"] == "z"
          and close(r["after"]["min"][2:], [0]) and close(r["after"]["max"][2:], [22]),
          f"{r['length_before']} -> {r['length_after']}, z {r['after']['min'][2]}..{r['after']['max'][2]}")
    check("POST volume grew by exactly 2 in of ring",
          abs(r["after"]["volume_mm3"] - post0["volume_mm3"] - ring_area * 2 * IN) < 1.0)
    check("caps did not follow (other_bodies_changed empty)", r["other_bodies_changed"] == [])

    # 2) grow at the START (bottom) end: 22 -> 24, bottom goes to z -2
    r = await call("set_length", document=doc, body="POST", length=24, units="in", grow="start")
    check("POST 22 -> 24 at the bottom end", r["check"] == "ok" and close([r["after"]["min"][2], r["after"]["max"][2]],
                                                                         [-2, 22]))

    # 3) symmetric shrink back to 20: z -2..22 -> 0..20
    r = await call("set_length", document=doc, body="POST", length=20, units="in", grow="symmetric")
    check("POST 24 -> 20 symmetric (back to z 0..20)", r["check"] == "ok"
          and close([r["after"]["min"][2], r["after"]["max"][2]], [0, 20]))
    check("POST volume back to the start", abs(r["after"]["volume_mm3"] - post0["volume_mm3"]) < 1.0)

    # 4) solid rod along X (longest axis auto-detected), symmetric 30 -> 36
    r = await call("set_length", document=doc, body="ROD", length=36, units="in", grow="symmetric")
    check("ROD 30 -> 36 symmetric along X (auto axis)", r["check"] == "ok" and r["axis"] == "x"
          and close([r["after"]["min"][0], r["after"]["max"][0]], [-18, 18]))

    # 5) panel: explicit axis, shorten at the end 30 -> 28.5
    r = await call("set_length", document=doc, body="PANEL", length=28.5, units="in", axis="z", grow="end")
    check("PANEL 30 -> 28.5 tall (shorten top end)", r["check"] == "ok"
          and close([r["after"]["min"][2], r["after"]["max"][2]], [0, 28.5]))

    # 6) edit_body on a round body now works too (gotchas G20 said growing failed)
    r = await call("edit_body", document=doc, body="ROD", units="in", new_max=[20, None, None])
    check("edit_body grows a round body's end face", r["check"] == "ok" and close([r["after"]["max"][0]], [20]))

    check_all = await call("check_design", document=doc, units="in")
    check("no overlaps between bodies", not check_all["overlaps"], str(check_all["overlaps"])[:200])

    await refused("refuses a bad grow", "set_length", document=doc, body="POST", length=21, grow="up")
    await refused("refuses length <= 0", "set_length", document=doc, body="POST", length=0)
    await refused("refuses a bad axis", "set_length", document=doc, body="POST", length=21, axis="w")

    await call("save_scratch", document=doc)
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed. Part: {doc}")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
