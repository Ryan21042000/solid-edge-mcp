"""Live test (1.0.0): measure (distance / angle / area / length), OFFLINE scratch part (closed at the end).
Usage: .venv\\Scripts\\python.exe tests\\live\\live_measure.py"""
from __future__ import annotations

import asyncio
import json

from solid_edge_mcp import server
from _templates import local_part_template  # noqa: E402

results: list[tuple[str, bool, str]] = []


async def call(_tool: str, **args):
    r = await server.mcp.call_tool(_tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


async def main() -> None:
    server.worker.start()
    doc = (await call("new_part", template=local_part_template(), name="measure_test"))["document"]
    await call("add_panels", document=doc, panels=[
        {"name": "A", "x": 0, "y": 0, "z": 0, "width": 100, "depth": 50, "height": 20},
        {"name": "B", "x": 130, "y": 10, "z": 5, "width": 40, "depth": 20, "height": 10}])
    await call("move_faces", document=doc, body="B", side="+x", angle=30, axis="z")
    o = await call("measure", document=doc, what="distance", a={"body": "A"}, b={"body": "B"})
    check("1 body-body distance 30", o["distance"] == 30 and o["dx_dy_dz"][0] == 30, json.dumps(o))
    o = await call("measure", document=doc, what="distance", a={"point": [0, 0, 0]}, b={"point": [3, 4, 0]})
    check("2 point-point 5", o["distance"] == 5, json.dumps(o))
    o = await call("measure", document=doc, what="area", a={"body": "A", "side": "top"})
    check("3 top face area 5000", o["area_mm2"] == 5000, json.dumps(o))
    o = await call("measure", document=doc, what="area", a={"body": "A"}, units="in")
    check("4 whole surface in in2", abs(o["area_in2"] - 16000 / 645.16) < 1e-3, json.dumps(o))
    o = await call("measure", document=doc, what="angle", a={"body": "A", "side": "+x"}, b={"body": "A", "side": "top"})
    check("5 angle 90", o["angle_between_normals_deg"] == 90, json.dumps(o))
    o = await call("measure", document=doc, what="angle", a={"body": "A", "side": "+x"},
                   b={"body": "B", "side": "-x"})
    check("6 angle to an untouched face 180", o["angle_between_normals_deg"] == 180, json.dumps(o))
    o = await call("measure", document=doc, what="length", a={"body": "A", "at": [50, 0, 0]})
    check("7 edge length 100", o["length"] == 100, json.dumps(o))
    await call("close_scratch", document=doc)
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed.")


asyncio.run(main())
