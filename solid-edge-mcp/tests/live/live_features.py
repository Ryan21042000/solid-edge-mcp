"""Live test (1.0.0): add_slot / add_groove / add_variable_round, OFFLINE scratch part (closed at the end)."""
from __future__ import annotations

import asyncio
import json
import math

from solid_edge_mcp import server
from _templates import local_part_template  # noqa: E402

results: list[tuple[str, bool, str]] = []


async def call(_tool: str, **args):
    r = await server.mcp.call_tool(_tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


async def main() -> None:
    server.worker.start()
    doc = (await call("new_part", template=local_part_template(), name="features_test"))["document"]
    P = lambda n, y: {"name": n, "x": 0, "y": y, "z": 0, "width": 200, "depth": 100, "height": 20}  # noqa
    await call("add_panels", document=doc, panels=[P("S1", 0), P("S2", 200), P("S3", 400), P("G", 600), P("V", 800)])
    o = await call("add_slot", document=doc, body="S1", path=[[40, 50], [160, 50]], width=10, depth=5, ends="square")
    check("1 straight slot, square ends", o["check"] == "ok" and abs(-o["volume_change_mm3"] - 6000) < 1,
          json.dumps(o)[:300])
    o = await call("add_slot", document=doc, body="S2", path=[[40, 250], [160, 250]], width=10, depth=5)
    check("2 straight slot, round ends", o["check"] == "ok"
          and abs(-o["volume_change_mm3"] - o["expected_removed_mm3"]) < 2, json.dumps(o)[:300])
    o = await call("add_slot", document=doc, body="S3", path=[[40, 430], [100, 430], [100, 470]], width=6, depth=4,
                   ends="square")
    check("3 L-shaped slot", o["check"] == "ok" and o["path_length"] == 100, json.dumps(o)[:300])
    o = await call("add_groove", document=doc, body="G", side="top", width=3, depth=3)
    check("4 groove around the top", o["check"] == "ok" and o["volume_change_mm3"] < 0, json.dumps(o)[:300])
    o = await call("add_variable_round", document=doc, body="V", at=[100, 800, 20], start_radius=3, end_radius=8)
    check("5 variable round 3 -> 8", o["check"] == "ok" and o["volume_change_mm3"] < 0, json.dumps(o)[:300])
    await call("close_scratch", document=doc)
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed.")


asyncio.run(main())
