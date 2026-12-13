"""Live test (1.0.0): revolve_surface, copy_surface (+ split_body with a surface), OFFLINE scratch (closed at the end)."""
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
    doc = (await call("new_part", template=local_part_template(), name="surfaces2_test"))["document"]
    await call("add_panels", document=doc, panels=[{"name": "A", "x": 0, "y": 0, "z": 0, "width": 100, "depth": 50,
                                                   "height": 20},
                                                  {"name": "BLOCK", "x": 150, "y": -60, "z": 10, "width": 120,
                                                   "depth": 120, "height": 20}])
    o = await call("revolve_surface", document=doc, plane="front", points=[[200, 0], [230, 40]], axis=[[180, 0], [180, 50]])
    check("1 revolved cone surface", abs(o["area_mm2"] - 10995.6) < 0.5, json.dumps(o)[:250])
    s = await call("split_body", document=doc, body="BLOCK", surface_id=o["surface_id"], names=None)
    check("2 split a body with it", s["check"] == "ok" and len(s["pieces"]) >= 2, json.dumps({k: v for k, v in s.items() if k != "pieces"} | {"n": len(s["pieces"])})[:400])
    o = await call("copy_surface", document=doc, body="A", side="+x")
    check("3 copy a face as a surface", o["area_mm2"] == 1000 and o["surface_id"].startswith("S"), json.dumps(o)[:250])
    await call("close_scratch", document=doc)
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed.")


asyncio.run(main())
