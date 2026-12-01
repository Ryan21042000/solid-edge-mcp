"""Which volume is right: Body.Volume or the sum of Shell.Volume? Exact references:
  A one mitered U ring (sweep of a circle, bend 0): V = pi r^2 x centreline length (miter halves compensate)
  B a torus (revolve of a circle): V = 2 pi^2 R r^2
  C a box: V = w d h
Usage (server venv): python dev/explore/volume_truth_probe.py"""
from __future__ import annotations

import asyncio
import json
import math

from solid_edge_mcp import server
from solid_edge_mcp.app import worker


async def call(tool: str, **args):
    r = await server.mcp.call_tool(tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


def vols(doc_name: str):
    def fn(app):
        doc = next(d for d in app.Documents if d.FullName == doc_name or d.Name == doc_name)
        out = {}
        for i in range(1, doc.Models.Count + 1):
            m = doc.Models.Item(i)
            b = m.Body
            sh = b.Shells
            out[m.BodyName] = (b.Volume * 1e9, sum(sh.Item(k).Volume for k in range(1, sh.Count + 1)) * 1e9)
        return out
    return worker.run(fn)


async def main():
    doc = (await call("new_part", template=r"Company\CompanyPart.par", name="volume_truth"))["document"]
    r = 12.954  # mm (= 0.51 in)
    path = [[0, 0], [-400, 0], [-400, -700], [0, -700]]
    L = 400 + 700 + 400
    out = await call("build_steps", document=doc, units="mm", check=False, steps=[
        {"tool": "add_body", "name": "RING"},
        {"tool": "sketch_circle", "plane": "right", "offset": 0, "cx": 0, "cy": 0, "diameter": 2 * r},
        {"tool": "sweep", "plane": "front", "path": path, "section_profile_id": "$2.profile_id"},
        {"tool": "add_body", "name": "TORUS"},
        {"tool": "revolve", "plane": "front", "points": [[490, 300], [510, 300], [510, 320], [490, 320]],
         "axis": [[0, 0], [0, 1]]},
        {"tool": "add_panels", "panels": [{"name": "BOX", "x": 600, "y": 0, "z": 0, "width": 37.3, "depth": 21.1,
                                            "height": 13.7}]},
    ])
    print("failed:", out["failed"])
    v = await vols(doc)
    exact = {"RING": math.pi * r * r * L, "TORUS": 2 * math.pi * 500 * 20 * 20, "BOX": 37.3 * 21.1 * 13.7}
    for name, ex in exact.items():
        bv, sv = v[name]
        print(f"{name:6} exact {ex:14.2f}  Body.Volume {bv:14.2f} ({(bv / ex - 1) * 100:+.4f} %)  "
              f"shells {sv:14.2f} ({(sv / ex - 1) * 100:+.4f} %)")


if __name__ == "__main__":
    worker.start()
    try:
        asyncio.run(main())
    finally:
        worker.stop()
