"""Live test (0.6.2): one units="in" build_steps covers sketch_rectangle / sketch_circle / extrude / add_round -
no inch -> mm conversion by the caller. Checks volumes against hand values.
Usage: .venv\\Scripts\\python.exe tests\\live\\live_units.py"""
from __future__ import annotations

import asyncio
import json
import math

from solid_edge_mcp import server
from _templates import tc_part_template  # noqa: E402

IN3 = 25.4 ** 3
results: list[tuple[str, bool, str]] = []


async def call(tool: str, **args):
    r = await server.mcp.call_tool(tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


async def main() -> None:
    doc = (await call("new_part", template=tc_part_template(), name="units_test"))["document"]
    out = await call("build_steps", document=doc, units="in", check=False, steps=[
        {"tool": "add_body", "name": "BLOCK"},
        {"tool": "sketch_rectangle", "plane": "top", "x": 0, "y": 0, "width": 2, "height": 3},
        {"tool": "extrude", "profile_id": "$2.profile_id", "distance": 0.75},
        {"tool": "sketch_circle", "plane": "top", "cx": 1, "cy": 1.5, "diameter": 0.5, "offset": 0.75},
        {"tool": "extrude", "profile_id": "$4.profile_id", "distance": 0.25, "direction": "reverse", "mode": "cut",
         "cut_bodies": ["BLOCK"]},
        {"tool": "add_round", "body": "BLOCK", "radius": 0.125, "parallel_to": "z", "dry_run": False},
    ])
    check("batch ran", not out["failed"], json.dumps(out["failed"]))
    bodies = (await call("list_bodies", document=doc))
    vol = next(b for b in bodies["design_bodies"] if b["name"] == "BLOCK")["volume_mm3"]
    hole = math.pi * 0.25 ** 2 * 0.25
    corner = 4 * (1 - math.pi / 4) * 0.125 ** 2 * 0.75     # 4 vertical edges rounded
    expect = (2 * 3 * 0.75 - hole - corner) * IN3
    check("volume = 2 x 3 x 3/4 in - hole - 4 rounds (inches all the way)", abs(vol - expect) < 1.0,
          f"{vol:.1f} vs {expect:.1f} mm3")
    cd = await call("check_design", document=doc, units="in", expected_size=[2, 3, 0.75])
    check("envelope 2 x 3 x 3/4 in", cd["envelope"].get("size_check") == "ok", json.dumps(cd["envelope"]["size"]))
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed. Part '{doc}'.")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
