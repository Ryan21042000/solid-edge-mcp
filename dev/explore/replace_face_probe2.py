"""Probe 2 on the open unsaved Part3: (1) how to make a ReplaceFace show WITHOUT save; (2) does it stay linked to the
target (target moved again); (3) PathFinder / feature info."""
from __future__ import annotations
import json, math, time
from solid_edge_mcp import server
from solid_edge_mcp.core.safety import quiet_alerts
from solid_edge_mcp.core.util import safe
from solid_edge_mcp.se import part
from solid_edge_mcp.se.design import _faces, _faces_at

DOC = "Part3"

def rng(d, n):
    m = part._model_named(d, n)
    a, b = part.body_range(m.Body)
    return [round(v * 1000, 2) for v in list(a) + list(b)], round(m.Body.Volume * 1e9, 1)

import asyncio
def job(fn):
    def j(app):
        d = next(x for x in app.Documents if x.Name == DOC)
        d.SuspendLiveRules(True)
        with quiet_alerts(app):
            return fn(d, app)
    return asyncio.run(server.worker.run(j))

def p(*a):
    print(*a, flush=True)

def t1(d, app):
    out = {}
    m = part._model_named(d, "TOP")
    side = _faces_at(part._model_named(d, "SIDE"), 0, 650)[0]
    rf = m.ReplaceFaces.Add(_faces_at(m, 0, 500)[0], side)
    out["0 same job"] = rng(d, "TOP")
    out["methods"] = [x for x in dir(rf) if not x.startswith("_")][:80]
    out["rf_count"] = m.ReplaceFaces.Count
    app.DoIdle()
    out["1 DoIdle"] = rng(d, "TOP")
    return out

r = None
server.worker.start()
try:
    p(json.dumps(job(t1)))
    p("2 next job", job(lambda d, a: rng(d, "TOP")))
    # trigger: zero-distance? try a tiny no-op on the SAME body: SyncLinearMove of TOP's top face 0.001 mm up then down
    def t3(d, app):
        m = part._model_named(d, "TOP")
        f = _faces_at(m, 2, 318)
        out = {"faces": len(f)}
        try:
            m.SyncLinearMove(len(f), f, 0, 1, None, 0, 0, 0, 0, 0, 1, None, 0.0, False, False)
            out["zero move"] = "ok"
        except Exception as e:
            out["zero move"] = repr(e)[:150]
        out["after zero move"] = rng(d, "TOP")
        return out
    p("3", json.dumps(job(t3)))
    # 4: does the link persist? move SIDE +50 via SyncLinearMove (direct) and read SHELF / TOP / SHELF3
    def t4(d, app):
        m = part._model_named(d, "SIDE")
        f = _faces(m)
        m.SyncLinearMove(len(f), f, 0, 1, None, 0, 0, 0, 1, 0, 0, None, 0.05, False, False)
        return {n: rng(d, n) for n in ("SIDE", "SHELF", "TOP")}
    p("4 SIDE +50 again", json.dumps(job(t4)))
    def t5(d, app):
        out = {}
        for n in ("SHELF", "TOP", "SHELF2"):
            m = part._model_named(d, n)
            out[n] = [(safe(lambda i=i: m.ReplaceFaces.Item(i).Name), safe(lambda i=i: m.ReplaceFaces.Item(i).ModelingModeType))
                      for i in range(1, m.ReplaceFaces.Count + 1)]
        return out
    p("5 replace features per body", json.dumps(job(t5)))
finally:
    server.worker.stop()
