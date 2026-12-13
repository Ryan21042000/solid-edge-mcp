"""Live test (0.21.0): scale_body (Model.ScaleBodyFeatures.Add + move back to the fixed point). OFFLINE (scratch part,
closed at the end). Usage: .venv\\Scripts\\python.exe tests\\live\\live_scale.py"""
from __future__ import annotations

import asyncio
import json

from solid_edge_mcp import server
from solid_edge_mcp.app import worker
from solid_edge_mcp.core.util import safe
from solid_edge_mcp.se import part
from solid_edge_mcp.se.session import resolve_document
from _templates import local_part_template  # noqa: E402

results: list[tuple[str, bool, str]] = []


async def call(tool: str, **args):
    r = await server.mcp.call_tool(tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


async def refused(tool: str, **args) -> str:
    try:
        await call(tool, **args)
        return ""
    except Exception as e:  # noqa: BLE001
        return str(e)


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


def to_construction(doc_name: str, body: str):
    def job(app):
        doc = resolve_document(app, doc_name)
        m = part._model_named(doc, body)
        doc.Constructions.ToggleToConstructions.Add(1, [m.Body])
        return [safe(lambda: c.BodyName) for c in part.items(doc.Constructions) if safe(lambda: c.Body) is not None]
    return worker.run(job, retry_busy=False)


async def main() -> None:
    worker.start()
    r = await call("new_part", template=local_part_template(), name="scale_test")
    doc = r["document"]
    print("part:", doc, r.get("environment"))
    await call("add_panels", document=doc, panels=[
        {"name": "A", "x": 200, "y": 100, "z": 50, "width": 100, "depth": 50, "height": 20},
        {"name": "B", "x": -300, "y": 0, "z": 0, "width": 40, "depth": 40, "height": 40},
        {"name": "SINK", "x": 0, "y": -300, "z": 0, "width": 19.8, "depth": 15.6, "height": 6.7},
        {"name": "KEEP", "x": 0, "y": 300, "z": 0, "width": 10, "depth": 10, "height": 10}])

    o = await call("scale_body", document=doc, body="A", factor=2)
    check("1 uniform x2 about center", o["check"] == "ok" and o["box_after"]["size"] == [200, 100, 40]
          and o["box_after"]["min"] == [150, 75, 40] and o["other_bodies_changed"] == [], json.dumps(o)[:400])

    o = await call("scale_body", document=doc, body="B", factor=[2, 1, 0.5], about="min")
    check("2 per axis about min corner", o["check"] == "ok" and o["box_after"]["min"] == [-300, 0, 0]
          and o["box_after"]["size"] == [80, 40, 20], json.dumps(o)[:400])

    o = await call("scale_body", document=doc, body="A", factor=0.5, about=[0, 0, 0])
    check("3 about a point (origin), shrink", o["check"] == "ok" and o["box_after"]["min"] == [75, 37.5, 20]
          and o["box_after"]["size"] == [100, 50, 20], json.dumps(o)[:400])

    cons = await to_construction(doc, "SINK")
    print("construction bodies:", cons)
    o = await call("scale_body", document=doc, body="SINK", factor=25.4, about="min")
    check("4 construction body x25.4 (becomes design, same name)", o["check"] == "ok" and o["was_construction"]
          and abs(o["box_after"]["size"][0] - 502.92) < 0.01 and o["box_after"]["min"] == [0, -300, 0],
          json.dumps(o)[:400])

    e = await call("edit_body", document=doc, body="SINK", move=[0, 0, 10])
    check("5 a write after scale works", e["check"] == "ok", json.dumps(e)[:200])

    for label, kw, want in [("6a factor 0", {"body": "KEEP", "factor": 0}, "positive"),
                            ("6b factor 1", {"body": "KEEP", "factor": 1}, "changes nothing"),
                            ("6c unknown body", {"body": "NOPE", "factor": 2}, "No design body named"),
                            ("6d bad about", {"body": "KEEP", "factor": 2, "about": "top"}, "about must be")]:
        msg = await refused("scale_body", document=doc, **kw)
        check(label + " refused", want in msg, msg[:150])

    await call("close_scratch", document=doc)
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed.")


asyncio.run(main())
