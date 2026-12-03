"""Clean probe: fresh part, each case separately, trigger = zero move of the body's TOP face; reads in the same job,
the next job, and after an unrelated sync op on another body."""
import asyncio, json
from solid_edge_mcp import server
from solid_edge_mcp.core.safety import quiet_alerts
from solid_edge_mcp.core.util import safe
from solid_edge_mcp.se import part
from solid_edge_mcp.se.design import _faces, _faces_at

async def call(tool, **a):
    r = await server.mcp.call_tool(tool, a)
    return json.loads([c.text for c in r.content if getattr(c, "type", "") == "text"][-1])

def xr(d, n):
    a, b = part.body_range(part._model_named(d, n).Body); return [round(a[0] * 1000, 2), round(b[0] * 1000, 2)]

def zero(m, fc):
    m.SyncLinearMove(1, [fc], 0, 1, None, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, None, 0.0, False, False)

async def job(doc, fn):
    def j(app):
        d = next(x for x in app.Documents if x.Name == doc); d.SuspendLiveRules(True)
        with quiet_alerts(app):
            return fn(d)
    return await server.worker.run(j)

async def main():
    doc = (await call("new_part", template=r"Company\CompanyPart.par", name="rf5"))["document"]
    print("part", doc, flush=True)
    await call("add_panels", document=doc, panels=[
        {"name": "A1", "x": 100, "y": 0, "z": 100, "width": 400, "depth": 300, "height": 18},
        {"name": "B1", "x": 600, "y": -50, "z": 0, "width": 18, "depth": 400, "height": 400},
        {"name": "A2", "x": 100, "y": 500, "z": 100, "width": 400, "depth": 300, "height": 18},
        {"name": "A3", "x": 0, "y": 1000, "z": 100, "width": 400, "depth": 300, "height": 18},
        {"name": "A4", "x": 100, "y": 1500, "z": 100, "width": 400, "depth": 300, "height": 18},
        {"name": "G4", "x": -50, "y": 1450, "z": 0, "width": 50, "depth": 400, "height": 400},
        {"name": "Z", "x": -1000, "y": 0, "z": 0, "width": 50, "depth": 50, "height": 50}])
    cases = [("A1 +x -> B1 -x face (600)", "A1", 0, 500.0, lambda d: _faces_at(part._model_named(d, "B1"), 0, 600)[0]),
             ("A2 -x -> plane x=50", "A2", 0, 100.0, lambda d: part.resolve_plane(d, "right", 50.0)[0]),
             ("A3 -x (on base plane x=0) -> plane x=-100", "A3", 0, 0.0, lambda d: part.resolve_plane(d, "right", -100.0)[0]),
             ("A4 -x -> G4 +x face (0)", "A4", 0, 100.0, lambda d: _faces_at(part._model_named(d, "G4"), 0, 0)[0]),
             ("A2 +x -> plane x=700", "A2", 0, 500.0, lambda d: part.resolve_plane(d, "right", 700.0)[0])]
    for label, b, ax, val, tgt in cases:
        def add(d, b=b, ax=ax, val=val, tgt=tgt):
            m = part._model_named(d, b); f = _faces_at(m, ax, val)
            t = tgt(d)
            out = {"faces": len(f), "before": xr(d, b)}
            m.ReplaceFaces.Add(f[0], t)
            out["pending"] = part._model_named(d, b).ReplaceFaces.Count
            m = part._model_named(d, b)
            try:
                zero(m, _faces_at(m, 2, 118.0)[0]); out["trigger"] = "ok"
            except Exception as e:
                out["trigger"] = repr(e)[:120]
            out["same_job"] = xr(d, b)
            out["pending_after"] = part._model_named(d, b).ReplaceFaces.Count
            return out
        r = await job(doc, add)
        r["next_job"] = await job(doc, lambda d, b=b: xr(d, b))
        def unrelated(d, b=b):
            z = part._model_named(d, "Z"); zero(z, _faces_at(z, 2, 50.0)[0]); return xr(d, b)
        r["after_unrelated_op"] = await job(doc, unrelated)
        print(label, json.dumps(r), flush=True)
    print("ONLINE part left open:", doc)

server.worker.start()
try: asyncio.run(main())
finally: server.worker.stop()
