"""Probe: mirror_body MISMATCH (+0.25 % volume) on the PARTNO tambour rings (DE run 2026-12-01).
Rebuilds DOOR 1 TAMBOUR exactly as the session did (9 overlapping swept rings, mitered U paths, back halves cut),
inspects the source body (shells, closed, faces, volume), then mirrors it and compares.
Usage (server venv): python dev/explore/tambour_mirror_probe.py [R]   (R = ring radius in inches, default 0.51)"""
from __future__ import annotations

import asyncio
import json
import sys

from solid_edge_mcp import server
from solid_edge_mcp.app import worker

R = float(sys.argv[1]) if len(sys.argv) > 1 else 0.51
IN = 25.4


async def call(tool: str, **args):
    r = await server.mcp.call_tool(tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


def inspect(doc_name: str, body: str):
    def fn(app):
        doc = next(d for d in app.Documents if d.FullName == doc_name or d.Name == doc_name)
        m = next(doc.Models.Item(i) for i in range(1, doc.Models.Count + 1) if doc.Models.Item(i).BodyName == body)
        b = m.Body
        sh = b.Shells
        shells = [(sh.Item(k).IsClosed, sh.Item(k).IsVoid, round(sh.Item(k).Volume * 1e9, 1)) for k in range(1, sh.Count + 1)]
        return {"body": body, "volume_mm3": round(b.Volume * 1e9, 1), "faces": b.Faces(1).Count,
                "edges": b.Edges(1).Count, "shells": shells}
    return worker.run(fn)


async def main():
    doc = (await call("new_part", template=r"Company\CompanyPart.par", name=f"tambour_probe_R{R}"))["document"]
    x0 = -34.8958333
    steps = [{"tool": "add_body", "name": "DOOR 1 TAMBOUR"}]
    for k in range(9):
        d = 0.51 + k * 0.9975          # the session's spacing: outer ring edge on the door edge
        z_top, z_bot = -1.635 - k * 0.9975, -29.49 + k * 0.9975
        x_out = -51.115 + k * 0.9975
        steps.append({"tool": "sketch_circle", "plane": "right", "offset": x0, "cx": -17.24, "cy": z_top,
                      "diameter": 2 * R})
        s = {"tool": "sweep", "plane": "front", "offset": 17.24,
             "path": [[x0, z_top], [x_out, z_top], [x_out, z_bot], [x0, z_bot]],
             "section_profile_id": f"${len(steps)}.profile_id"}
        if k:
            s["body"] = "DOOR 1 TAMBOUR"
        steps.append(s)
    steps.append({"tool": "sketch_rectangle", "plane": "front", "offset": 17.25, "x": -52.5, "y": -31,
                  "width": 19, "height": 31})
    steps.append({"tool": "extrude", "mode": "cut", "profile_id": f"${len(steps)}.profile_id",
                  "cut_bodies": ["DOOR 1 TAMBOUR"], "direction": "reverse", "distance": 1})
    out = await call("build_steps", document=doc, units="in", steps=steps, check=False)
    print("build failed:", out["failed"], out.get("stopped_at"))
    print("source:", await inspect(doc, "DOOR 1 TAMBOUR"))
    mb = await call("mirror_body", document=doc, body="DOOR 1 TAMBOUR", new_name="DOOR 2 TAMBOUR", plane="right",
                    at=-34.8333333, units="in")
    print("mirror check:", mb["check"], "src vol", mb["source_box"]["volume_mm3"], "new vol", mb["new_box"]["volume_mm3"],
          "src box", mb["source_box"]["size"], "new box", mb["new_box"]["size"])
    print("copy:", await inspect(doc, "DOOR 2 TAMBOUR"))
    cap = await call("capture_view", document=doc, view="front", fit=True, width=1200, height=900)
    print("capture:", cap.get("path") if isinstance(cap, dict) else cap)


if __name__ == "__main__":
    worker.start()
    try:
        asyncio.run(main())
    finally:
        worker.stop()
