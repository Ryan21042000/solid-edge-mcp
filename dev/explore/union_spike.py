"""Union spike (2026-12-07): combine design bodies into one with Model.Unions.Add (synchronous), on a NEW part made by
the server (online: unsaved in memory, the user closes it; offline: scratch). NEVER Recompute.
Unions.Add(nTargets, [target.Body], nTools, [tool.Body...], TargetDesignBodyOption, TargetConstructionBodyOption)
SETargetDesignBodyOption: 0 multiple design bodies on non-manifold, 1 fail on non-manifold, 2 single design body.
Cases: OVERLAP (A+B), TOUCH (C+D share a face), APART (E+F gap), THREE (G+H+I in one call).
Usage: .venv\\Scripts\\python.exe ..\\dev\\explore\\union_spike.py   (from solid-edge-mcp\\)"""
from __future__ import annotations

import asyncio
import json

from solid_edge_mcp import server
from solid_edge_mcp.app import worker
from solid_edge_mcp.core.safety import quiet_alerts
from solid_edge_mcp.core.util import safe
from solid_edge_mcp.se import part
from solid_edge_mcp.se.session import resolve_document


async def call(tool: str, **args):
    r = await server.mcp.call_tool(tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


def state(doc) -> dict:
    bodies = {}
    for m in part._design_models(doc):
        b = safe(lambda: m.Body)
        bodies[safe(lambda: m.BodyName)] = (round(b.Volume * 1e9, 1) if b is not None and safe(lambda: b.Volume)
                                            is not None else "UNREADABLE")
    cons = sum(1 for i in range(1, doc.Constructions.Count + 1) if safe(lambda: doc.Constructions.Item(i).Body))
    return {"bodies": bodies, "construction_bodies": cons, "models": doc.Models.Count}


def try_union(doc_name: str, target: str, tools: list[str], options=(2, 0, 1)):
    def job(app):
        doc = resolve_document(app, doc_name)
        out = {"before": state(doc)}
        for opt in options:
            t = part._model_named(doc, target)
            tl = [part._model_named(doc, n) for n in tools]
            try:
                with quiet_alerts(app):
                    feat = t.Unions.Add(1, [t.Body], len(tl), [m.Body for m in tl], opt, 0)
                out[f"opt{opt}"] = {"ok": True, "feature": safe(lambda: feat.Name),
                                    "edgebar": safe(lambda: feat.EdgebarName), "after": state(doc)}
                break
            except Exception as e:  # noqa: BLE001
                out[f"opt{opt}"] = repr(e)[:200]
        return out
    return worker.run(job, retry_busy=False)


async def main() -> None:
    r = await call("new_part", template=r"Company\CompanyPart.par", name="union_spike")
    doc = r["document"]
    print("part:", doc, r.get("environment"), flush=True)
    P = lambda n, x, y, w=100: {"name": n, "x": x, "y": y, "z": 0, "width": w, "depth": 50, "height": 20}  # noqa
    await call("add_panels", document=doc, panels=[
        P("A", 0, 0), P("B", 80, 0),                 # overlap 20 mm -> 180000
        P("C", 0, 100), P("D", 100, 100),            # touch -> 200000
        P("E", 0, 200), P("F", 150, 200),            # 50 mm gap -> 200000, 2 pieces
        P("G", 0, 300), P("H", 90, 300), P("I", 180, 300)])  # 3 at once, overlaps 10 + 10 -> 280000
    res = {}
    for label, tgt, tools in [("OVERLAP", "A", ["B"]), ("TOUCH", "C", ["D"]), ("APART", "E", ["F"]),
                              ("THREE", "G", ["H", "I"])]:
        res[label] = await try_union(doc, tgt, tools)
        print(label, json.dumps(res[label], default=str), flush=True)
    print("final:", json.dumps(await call("list_bodies", document=doc), default=str)[:1500])


if __name__ == "__main__":
    worker.start()
    try:
        asyncio.run(main())
    finally:
        worker.stop()
