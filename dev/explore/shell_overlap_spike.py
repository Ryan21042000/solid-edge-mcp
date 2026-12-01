"""Spike: real overlap check per piece (Body.Shells, Shell.GetExactRange / IsPointInside / IsVoid / Volume).

Setup on a NEW scratch / unsaved part (server tools): A = box, B = box touching A, LEG = two separate pieces in one
body (only touching A), C = box overlapping A by 10 mm. Then probe the shell API raw.
Usage (server venv): python dev/explore/shell_overlap_spike.py
"""
from __future__ import annotations

import asyncio
import json

from solid_edge_mcp import server
from solid_edge_mcp.app import worker


async def call(tool: str, **args):
    r = await server.mcp.call_tool(tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


def probe(doc_name: str):
    def fn(app):
        doc = next(d for d in app.Documents if d.FullName == doc_name or d.Name == doc_name)
        out = {}
        for i in range(1, doc.Models.Count + 1):
            m = doc.Models.Item(i)
            b = m.Body
            shells = b.Shells
            rows = []
            for k in range(1, shells.Count + 1):
                s = shells.Item(k)
                lo, hi = s.GetExactRange([0.0] * 3, [0.0] * 3)[:2]
                c = [(a + z) / 2 for a, z in zip(lo, hi)]
                inside = s.IsPointInside(c)
                outside = s.IsPointInside([hi[0] + 0.01, hi[1] + 0.01, hi[2] + 0.01])
                rows.append({"void": s.IsVoid, "closed": s.IsClosed, "vol_mm3": round(s.Volume * 1e9, 1),
                             "lo": [round(v * 1000, 2) for v in lo], "hi": [round(v * 1000, 2) for v in hi],
                             "center_inside": inside, "far_inside": outside})
            out[m.BodyName] = rows
        return out
    return worker.run(fn)


async def main():
    s = await call("get_session_info")
    doc = (await call("new_part", template=r"Company\CompanyPart.par", name="shell_spike"))["document"]
    print("part", doc, s["environment"])
    await call("add_panels", document=doc, units="mm", panels=[
        {"name": "A", "x": 0, "y": 0, "z": 0, "width": 100, "depth": 100, "height": 100},
        {"name": "B", "x": 100, "y": 0, "z": 0, "width": 50, "depth": 100, "height": 100},
        {"name": "C", "x": -40, "y": 0, "z": 0, "width": 50, "depth": 100, "height": 50},
        {"name": "LEG", "x": 0, "y": 0, "z": -50, "width": 20, "depth": 20, "height": 50}])
    p = await call("sketch_rectangle", document=doc, plane="top", x_mm=80, y_mm=80, width_mm=20, height_mm=20,
                   offset_mm=-50)
    await call("extrude", document=doc, profile_id=p["profile_id"], distance_mm=50, mode="add", body="LEG")
    await call("add_panels", document=doc, units="mm", panels=[
        {"name": "RAIL", "x": 20, "y": 0, "z": -30, "width": 60, "depth": 20, "height": 10}])
    cd = await call("check_design", document=doc)
    print("check_design overlaps:", cd["overlaps"], "box_only_pairs:", cd.get("box_only_pairs"))
    print(json.dumps(await probe(doc), indent=1))


if __name__ == "__main__":
    worker.start()
    try:
        asyncio.run(main())
    finally:
        worker.stop()
