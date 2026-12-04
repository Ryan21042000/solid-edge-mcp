"""Spike 2026-12-04 (follow-up to part_copy_probe.py): can a Part Copy body be renamed, moved and turned with the
server's tools? Works on the unsaved part the probe made (pass its name). Usage:
solid-edge-mcp\.venv\Scripts\python.exe dev\explore\part_copy_place.py Part8"""
from __future__ import annotations

import asyncio
import json
import sys

from solid_edge_mcp import server


async def call(tool: str, **args):
    try:
        r = await server.mcp.call_tool(tool, args)
    except Exception as e:  # noqa: BLE001
        return {"ERROR": f"{e!r:.400}"}
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


def short(r):
    if not isinstance(r, dict):
        return r
    keep = ("ERROR", "check", "before", "after", "result", "moved", "steps", "note", "elapsed_s", "old_name",
            "new_name", "bbox_min_mm", "bbox_max_mm", "box_after", "size_after")
    return {k: v for k, v in r.items() if k in keep} or r


async def main(doc: str) -> None:
    out = {}
    lb = await call("list_bodies", document=doc)
    body = lb["design_bodies"][-1]["name"]
    out["rename"] = short(await call("rename_body", document=doc, old_name=body, new_name="STD_PART"))
    out["edit_body_move"] = short(await call("edit_body", document=doc, body="STD_PART", units="mm",
                                             move=[200.0, 0.0, 0.0]))
    out["move_faces_whole_body"] = short(await call("move_faces", document=doc, body="STD_PART", whole_body=True,
                                                    direction=[0, 1, 0], distance=50.0, units="mm"))
    out["turn_90_about_z"] = short(await call("move_faces", document=doc, body="STD_PART", whole_body=True,
                                              angle=90.0, axis="z"))
    lb2 = await call("list_bodies", document=doc)
    out["final"] = [(b["name"], b["bbox_min_mm"], b["bbox_max_mm"], round(b["volume_mm3"]))
                    for b in lb2["design_bodies"]]
    out["features"] = await call("list_features", document=doc)
    print(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main(sys.argv[1]))
    finally:
        server.worker.stop()
