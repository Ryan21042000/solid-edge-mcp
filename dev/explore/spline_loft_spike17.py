"""Spike 17 (2026-11-28, NEW scratch part, MCP tool path in-process = logged; no camera changes): MODEL v8.
 SHELL  front_v4 shell_v4 (35 sections), split at the deck centre -> SMOOTH joints (server: one closed spline
        split with SplitAtPoints, spike 16) -> no crease line on the lip.
 SEAT   front_v5 seat_x5: side-to-side x-sections + DOMED sides (no flat end caps), split at the back-most point.
 BACK   front_v5 back_x5: same.
Fallbacks per body as in spike 14 (closed splines, then without the seam-groove sections).
Usage: .venv\\Scripts\\python.exe explore\\spline_loft_spike17.py"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from solid_edge_mcp import server  # noqa: E402
import spline_loft_spike14 as s14  # noqa: E402

SP = Path(__file__).resolve().parent / "step_sections"


async def main() -> None:
    v4 = json.loads((SP / "front_v4.json").read_text())
    v5 = json.loads((SP / "front_v5.json").read_text())
    doc = (await s14.call("new_part", template=s14.Company, name="smooth_chair_v8"))["document"]
    s14.log["doc"] = doc
    shell = v4["shell_v4"]
    await s14.call("add_body", document=doc, name="SHELL")
    first = await s14.call("sketch_from_points", document=doc, plane=shell[0]["plane"], points_mm=shell[0]["points_mm"],
                           offset_mm=shell[0]["offset_mm"], smooth=True, split_at=[36])
    s14.log["shell_section_curve"] = first.get("curve")
    ids = [first["profile_id"]] + await s14.sections(doc, shell[1:])
    try:
        r = await s14.call("loft", document=doc, profile_ids=ids)
        s14.log["shell_one_loft"] = {"ok": True, "volume_mm3": s14.vol_of(r, "SHELL")}
    except s14.ToolError as e:
        s14.log["shell_one_loft"] = {"ok": False, "error": str(e)[:160]}
    await s14.cushion(doc, "SEAT CUSHION", v5["seat_x5"], "seat")
    await s14.cushion(doc, "BACK CUSHION", v5["back_x5"], "back")
    await s14.call("save_scratch", document=doc)
    print(json.dumps(s14.log, indent=1, default=str))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
