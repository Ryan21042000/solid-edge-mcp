"""Probe: how sketch (x, y) and extrude 'normal' map to model axes for each base plane.
For each plane: new scratch part, 3 x 5 rectangle at sketch (10, 20), extrude 2 mm 'normal' as the
ONLY body, read its bbox, then close the part without saving. Scratch only."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path


from solid_edge_mcp import server  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"


async def call(_tool: str, **a):
    return json.loads((await server.mcp.call_tool(_tool, a)).content[0].text)


async def main() -> None:
    for plane in ("top", "front", "right"):
        doc = (await call("new_part", template=Company, name=f"axes_{plane}"))["document"]
        pid = (await call("sketch_rectangle", document=doc, plane=plane, x_mm=10, y_mm=20,
                          width_mm=3, height_mm=5))["profile_id"]
        b = (await call("extrude", document=doc, profile_id=pid, distance_mm=2, direction="normal"))["body"]
        print(f"{plane:6} min={b['bbox_min_mm']} max={b['bbox_max_mm']}")
        await call("close_scratch", document=doc)


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
