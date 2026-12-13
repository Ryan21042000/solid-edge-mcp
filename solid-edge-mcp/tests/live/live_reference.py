"""Live test (1.0.0): add_coordinate_system, set_attributes / get_attributes, OFFLINE scratch (closed at the end)."""
from __future__ import annotations

import asyncio
import json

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
    doc = (await call("new_part", template=local_part_template(), name="reference_test"))["document"]
    await call("add_panels", document=doc, panels=[{"name": "A", "x": 0, "y": 0, "z": 0, "width": 100, "depth": 50,
                                                   "height": 20}])
    o = await call("add_coordinate_system", document=doc, origin=[100, 50, 20], rotation_deg=[0, 0, 30])
    check("1 coordinate system", (o["coordinate_system"] or "").startswith("CoordinateSystem") and o["count"] >= 2,
          json.dumps(o)[:200])
    o = await call("set_attributes", document=doc, body="A", values={"Finish": "Oak", "Qty": 4, "Weight": 1.5,
                                                                     "Paint": True})
    check("2 set attributes", o["attributes"] == {"Finish": "Oak", "Qty": 4, "Weight": 1.5, "Paint": True},
          json.dumps(o)[:250])
    o = await call("set_attributes", document=doc, body="A", values={"Finish": "Walnut"})
    check("3 overwrite one", o["attributes"]["Finish"] == "Walnut" and o["attributes"]["Qty"] == 4, json.dumps(o)[:250])
    o = await call("get_attributes", document=doc)
    check("4 get attributes", o["bodies"]["A"]["Attributes"]["Finish"] == "Walnut", json.dumps(o)[:250])
    await call("close_scratch", document=doc)
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed.")


asyncio.run(main())
