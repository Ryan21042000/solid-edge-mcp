"""Spike 22 (2026-11-28, NEW scratch part, MCP tool path in-process): MODEL v9.
 SHELL  front_v4 shell_v4, smooth split joints (as v8).
 SEAT   front_v6 seat_x6: side-to-side + PILLOW sides (thickness scaled about the mid-line to a thin seam).
 BACK   front_v6 back_x6: same.
Cushion fallbacks (a failed loft spends the pending body -> add_body again before each retry):
 B main loft with f <= 0.93, then the tips (f >= 0.93) as pair lofts INTO the body; C closed splines.
Usage: .venv\\Scripts\\python.exe explore\\spline_loft_spike22.py"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from solid_edge_mcp import server  # noqa: E402
import spline_loft_spike14 as s14  # noqa: E402

SP = Path(__file__).resolve().parent / "step_sections"
log: dict = {}


async def cushion(doc, name, secs, label):
    await s14.call("add_body", document=doc, name=name)
    ok, r, t = await s14.try_loft(doc, secs)
    log[f"{label}_one_loft"] = {"ok": ok, "s": t, "n": len(secs), "volume_mm3": s14.vol_of(r, name) if ok else r[:80]}
    if ok:
        return
    await s14.call("add_body", document=doc, name=name)
    main = [s for s in secs if s.get("f", 0.0) <= 0.93 + 1e-9]
    ok, r, _ = await s14.try_loft(doc, main)
    log[f"{label}_main_f093"] = {"ok": ok, "volume_mm3": s14.vol_of(r, name) if ok else r[:80]}
    if ok:
        fails = 0
        for side in (-1, 1):
            tip = sorted([s for s in secs if s.get("f", 0.0) >= 0.93 - 1e-9 and s["c"] * side > 0],
                         key=lambda s: abs(s["c"]))
            for s0, s1 in zip(tip, tip[1:]):
                okp, _, _ = await s14.try_loft(doc, [s0, s1], body=name)
                fails += not okp
        log[f"{label}_tip_pairs_failed"] = fails
        return
    await s14.call("add_body", document=doc, name=name)
    ok, r, _ = await s14.try_loft(doc, secs, split=None)
    log[f"{label}_closed"] = {"ok": ok, "volume_mm3": s14.vol_of(r, name) if ok else r[:80]}


async def main() -> None:
    v4 = json.loads((SP / "front_v4.json").read_text())
    v6 = json.loads((SP / "front_v6.json").read_text())
    part_name = sys.argv[1] if len(sys.argv) > 1 else "smooth_chair_v9"
    back_key = sys.argv[2] if len(sys.argv) > 2 else "back_x6"   # v10: back_x6b (pillow sides stop at f 0.97)
    log["back_sections"] = back_key
    doc = (await s14.call("new_part", template=s14.Company, name=part_name))["document"]
    log["doc"] = doc
    await s14.call("add_body", document=doc, name="SHELL")
    ok, r, t = await s14.try_loft(doc, v4["shell_v4"])
    log["shell"] = {"ok": ok, "s": t, "volume_mm3": s14.vol_of(r, "SHELL") if ok else r[:80]}
    await cushion(doc, "SEAT CUSHION", v6["seat_x6"], "seat")
    await cushion(doc, "BACK CUSHION", v6[back_key], "back")
    await s14.call("save_scratch", document=doc)
    print(json.dumps(log, indent=1, default=str))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
