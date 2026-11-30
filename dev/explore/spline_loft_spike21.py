"""Spike 21 (2026-11-28, NEW scratch part, MCP tool path in-process), after spike 20 showed that a pending body is
spent by a FAILED loft:
 1 add_body TRY0 -> full dome loft (fails) -> add_body TRY0 AGAIN (same name) -> known-good pair -> body TRY0?
 2 every neighbouring PAIR of the left seat dome + triples, each with its OWN fresh add_body.
Usage: .venv\\Scripts\\python.exe explore\\spline_loft_spike21.py"""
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
    doc = (await s14.call("new_part", template=s14.Company, name="dome_diag4"))["document"]
    log: dict = {"doc": doc}
    await s14.call("add_body", document=doc, name="TRY0")
    ok, r, _ = await s14.try_loft(doc, dome)
    log["full_dome"] = {"ok": ok, "msg": None if ok else r[-110:]}
    await s14.call("add_body", document=doc, name="TRY0")
    ok, r, _ = await s14.try_loft(doc, [dome[7], dome[8]])
    log["same_name_re_add_then_good_pair"] = {"ok": ok, "bodies": [b["name"] for b in r["bodies"]] if ok else r[:90]}
    print(log, flush=True)
    tests = [(f"pair_{i}", [dome[i], dome[i + 1]]) for i in range(8)]
    tests += [("triple_6_7_8", dome[6:9]), ("triple_5_6_7", dome[5:8]), ("four_5_8", dome[5:9]),
              ("five_4_8", dome[4:9]), ("six_3_8", dome[3:9])]
    for k, (label, secs) in enumerate(tests, start=1):
        await s14.call("add_body", document=doc, name=f"T{k}_{label}")
        ok, r, _ = await s14.try_loft(doc, secs)
        log[label] = ok
        print(label, ok, flush=True)
    await s14.call("save_scratch", document=doc)
    print(json.dumps(log, indent=1, default=str))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
