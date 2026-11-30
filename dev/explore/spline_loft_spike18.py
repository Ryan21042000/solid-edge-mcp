"""Spike 18 (2026-11-28, NEW scratch part, MCP tool path in-process): why do the DOMED cushions (front_v5) fail?
Attempts (each into a pending body; a failed loft now keeps the body reserved -> also tests that fix):
 A seat_x (front_v3, v7 data) full, split [36] with the new SMOOTH joints  (v7 lofted it with corner joints)
 B left dome only: seat_x5[0:9] (8 dome sections + the x = -9.6 base), split [36]
 C B without the 2 tiniest dome sections
 D B as closed splines (no split)
 E B without the 4 tiniest
Usage: .venv\\Scripts\\python.exe explore\\spline_loft_spike18.py"""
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
    v3 = json.loads((SP / "front_v3.json").read_text())
    v5 = json.loads((SP / "front_v5.json").read_text())
    seat_x = sorted(v3["seat_x"], key=lambda s: s["c"])
    s5 = v5["seat_x5"]
    dome = s5[0:9]
    doc = (await s14.call("new_part", template=s14.Company, name="dome_diag"))["document"]
    log: dict = {"doc": doc}
    attempts = [("A_v3_full_smooth_split", seat_x, (36,)), ("B_left_dome", dome, (36,)),
                ("C_dome_minus2", dome[2:], (36,)), ("D_dome_closed", dome, None), ("E_dome_minus4", dome[4:], (36,))]
    k = 0
    await s14.call("add_body", document=doc, name=f"TRY{k}")
    for label, secs, split in attempts:
        ok, r, t = await s14.try_loft(doc, secs, split=split)
        log[label] = {"ok": ok, "s": t, "n": len(secs), "result": s14.vol_of(r, f"TRY{k}") if ok else r[:90]}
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
