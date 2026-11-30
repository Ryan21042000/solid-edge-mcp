"""Spike 19 (2026-11-28, NEW scratch part, MCP tool path in-process): pin down the dome loft failure (spike 18:
every loft with front_v5 dome sections fails, the v3 sections loft fine).
 P1 [v3 -9.6, v3 -9.0]                      known-good neighbours
 P2 [dome f.25, base -9.6]                  smallest dome step
 P3 [dome f.25 (regenerated through the same buffer pipeline with o = 0.01), base regenerated likewise]
 P4 [dome f.25, base] as POLYGONS (smooth=false) -> spline problem or data problem?
 P5 [dome f.99 .. base] as POLYGONS
Usage: .venv\\Scripts\\python.exe explore\\spline_loft_spike19.py"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from solid_edge_mcp import server  # noqa: E402
import spline_loft_spike14 as s14  # noqa: E402

SP = Path(__file__).resolve().parent / "step_sections"


async def poly_loft(doc, secs):
    ids = []
    for s in secs:
        pts = []
        for p in s["points_mm"]:
            if not pts or p != pts[-1]:
                pts.append(p)
        r = await s14.call("sketch_from_points", document=doc, plane=s["plane"], points_mm=pts,
                           offset_mm=s["offset_mm"], smooth=False)
        ids.append(r["profile_id"])
    try:
        r = await s14.call("loft", document=doc, profile_ids=ids)
        return True, r
    except s14.ToolError as e:
        return False, str(e)[:90]


async def main() -> None:
    v3 = sorted(json.loads((SP / "front_v3.json").read_text())["seat_x"], key=lambda s: s["c"])
    s5 = json.loads((SP / "front_v5.json").read_text())["seat_x5"]
    extra = json.loads((SP / "dome_regen.json").read_text())
    base = s5[8]
    v3_96 = next(s for s in v3 if abs(s["c"] + 9.6) < 1e-9)
    v3_90 = next(s for s in v3 if abs(s["c"] + 9.0) < 1e-9)
    doc = (await s14.call("new_part", template=s14.Company, name="dome_diag2"))["document"]
    log: dict = {"doc": doc, "base_is_v3": base["points_mm"] == v3_96["points_mm"]}
    k = 0
    await s14.call("add_body", document=doc, name=f"TRY{k}")
    tests = [("P1_v3_neighbours", "spline", [v3_96, v3_90]), ("P2_dome25_base", "spline", [s5[7], base]),
             ("P3_regenerated", "spline", extra["pair"]), ("P4_poly_dome25_base", "poly", [s5[7], base]),
             ("P5_poly_full_dome", "poly", s5[0:9])]
    for label, kind, secs in tests:
        if kind == "spline":
            ok, r, _ = await s14.try_loft(doc, secs)
        else:
            ok, r = await poly_loft(doc, secs)
        log[label] = {"ok": ok, "result": s14.vol_of(r, f"TRY{k}") if ok else r}
        print(label, log[label], flush=True)
        if ok:
            k += 1
            await s14.call("add_body", document=doc, name=f"TRY{k}")
    await s14.call("save_scratch", document=doc)
    print(json.dumps(log, indent=1, default=str))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
