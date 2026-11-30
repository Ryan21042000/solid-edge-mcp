"""Spike 20 (2026-11-28, NEW scratch part, MCP tool path in-process):
 1 does a pending body survive a FAILED loft? add_body TRY0 -> full dome loft (fails) -> known-good pair on the
   still-pending body -> is body TRY0 created?
 2 every neighbouring PAIR of the left seat dome (front_v5 seat_x5[0:9]) and a few triples, each on a fresh body
   -> which step of the dome breaks the loft?
Usage: .venv\\Scripts\\python.exe explore\\spline_loft_spike20.py"""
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
    s5 = json.loads((SP / "front_v5.json").read_text())["seat_x5"]
    dome = s5[0:9]
    doc = (await s14.call("new_part", template=s14.Company, name="dome_diag3"))["document"]
    log: dict = {"doc": doc}
    await s14.call("add_body", document=doc, name="TRY0")
    ok, r, _ = await s14.try_loft(doc, dome)
    log["full_dome"] = ok
    ok, r, _ = await s14.try_loft(doc, [dome[7], dome[8]])
    names = [b["name"] for b in r.get("bodies", [])] if ok else r
    log["good_pair_after_failure"] = {"ok": ok, "bodies": names}
    print(log, flush=True)
    k = 1
    tests = [(f"pair_{i}", [dome[i], dome[i + 1]]) for i in range(8)]
    tests += [("triple_6_7_8", dome[6:9]), ("triple_5_6_7", dome[5:8]), ("four_5_8", dome[5:9]),
              ("five_4_8", dome[4:9])]
    for label, secs in tests:
        try:
            await s14.call("add_body", document=doc, name=f"TRY{k}")
        except s14.ToolError:
            pass   # still pending from a failed attempt
        ok, r, _ = await s14.try_loft(doc, secs)
        log[label] = {"ok": ok, "c": [s["c"] for s in secs]}
        print(label, log[label], flush=True)
        if ok:
            k += 1
    await s14.call("save_scratch", document=doc)
    print(json.dumps(log, indent=1, default=str))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
