"""Live test of mirror_body through the MCP tool path, on a NEW scratch part centered on X = 0 (user rule).
User's case (2026-11-24): bottom panel, an end panel at its left end, mirror -> the copy sits at the right end.
Usage: .venv\\Scripts\\python.exe tests\\live\\live_mirror.py"""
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


def close(a, b, tol=1e-3):
    return all(abs(x - y) < tol for x, y in zip(a, b))


async def refused(label: str, tool: str, **args) -> None:
    try:
        r = await call(tool, **args)
        check(label, False, f"not refused: {str(r)[:150]}")
    except ToolError as e:
        check(label, True, str(e)[:130])


async def main() -> None:
    doc = (await call("new_part", template=PART_TEMPLATE, name="mirror_test"))["document"]
    # inches, centered: 24 x 16 bottom, 3/4 end panel at the left end, 3/4 front rail
    await call("add_panels", document=doc, units="in", panels=[
        {"name": "BOTTOM", "x": -12, "y": 0, "z": 0, "width": 24, "depth": 16, "height": 0.75},
        {"name": "LEFT END", "x": -12, "y": 0, "z": 0.75, "width": 0.75, "depth": 16, "height": 28},
        {"name": "FRONT RAIL", "x": -11.25, "y": 0, "z": 25, "width": 22.5, "depth": 0.75, "height": 3.75},
    ])
    # notch in LEFT END's front-top corner (2 x 2 in), so the copy must carry it
    p = await call("sketch_rectangle", document=doc, plane="right", x=0, y=(28.75 - 2) * 25.4,
                   width=2 * 25.4, height=2 * 25.4, offset=-12 * 25.4)
    cut = await call("extrude", document=doc, profile_id=p["profile_id"], distance=0.75 * 25.4,
                     direction="normal", mode="cut", cut_bodies=["LEFT END"])
    check("notch cut in LEFT END only", list(cut["changes"]["volume_change_mm3"]) == ["LEFT END"])

    # 1) user's case: left end -> right end of the bottom panel
    r = await call("mirror_body", document=doc, body="LEFT END", new_name="RIGHT END", plane="right", units="in")
    check("RIGHT END check ok", r["check"] == "ok", f"{r['new_box']['min']} .. {r['new_box']['max']}")
    check("RIGHT END sits at the right end of BOTTOM (x 11.25..12, z 0.75..28.75)",
          close(r["new_box"]["min"], [11.25, 0, 0.75]) and close(r["new_box"]["max"], [12, 16, 28.75]))
    check("RIGHT END same volume as LEFT END (notch carried over)",
          abs(r["new_box"]["volume_mm3"] - r["source_box"]["volume_mm3"]) < 0.5, str(r["new_box"]["volume_mm3"]))
    check("no other body changed, no construction body left",
          not r["other_bodies_changed"] and r["construction_bodies_left"] == 0)

    # 2) front <-> back: FRONT RAIL mirrored about a plane at the middle of the depth (y = 8)
    r = await call("mirror_body", document=doc, body="FRONT RAIL", new_name="BACK RAIL", plane="front", at=8,
                   units="in")
    check("BACK RAIL at y 15.25..16", r["check"] == "ok" and close(r["new_box"]["min"], [-11.25, 15.25, 25])
          and close(r["new_box"]["max"], [11.25, 16, 28.75]), f"{r['new_box']['min']} .. {r['new_box']['max']}")

    # 3) off-center plane: mirror RIGHT END about x = 20 -> x 28..28.75
    r = await call("mirror_body", document=doc, body="RIGHT END", new_name="EXTRA END", plane="right", at=20,
                   units="in")
    check("off-center plane (x = 20): EXTRA END at x 28..28.75", r["check"] == "ok"
          and close([r["new_box"]["min"][0], r["new_box"]["max"][0]], [28, 28.75]))

    bodies = await call("list_bodies", document=doc, include_construction=True)
    names = sorted(b["name"] for b in bodies["design_bodies"])
    check("design bodies", names == sorted(["BOTTOM", "LEFT END", "FRONT RAIL", "RIGHT END", "BACK RAIL",
                                             "EXTRA END"]), str(names))
    check("no construction bodies", not bodies["construction_bodies"])

    # refusals
    await refused("refuses an existing name", "mirror_body", document=doc, body="LEFT END", new_name="RIGHT END")
    await refused("refuses an unknown body", "mirror_body", document=doc, body="NOPE", new_name="X")
    await refused("refuses a bad plane", "mirror_body", document=doc, body="LEFT END", new_name="X2", plane="side")

    await call("save_scratch", document=doc)
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed. Part: {doc}")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
