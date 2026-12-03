"""Probe (2026-12-03): Replace Face to EXTEND a body up to another face (user: "try using Replace Face when extending
body"). Model.ReplaceFaces.Add(face_to_replace, target) - both single dispatch (makepy). G29 found the volume
DEFERRED until Save when the target was a construction surface; here the target is a face of ANOTHER design body,
an angled face, and a reference plane. Online: unsaved new part (nothing saved). Offline: scratch, closed at the end.
Usage: .venv\\Scripts\\python.exe ..\\dev\\explore\\replace_face_probe.py"""
from __future__ import annotations

import asyncio
import json
import math

from solid_edge_mcp import server
from solid_edge_mcp.core.safety import quiet_alerts
from solid_edge_mcp.core.util import safe
from solid_edge_mcp.se import part
from solid_edge_mcp.se.design import _faces, _faces_at

log: dict = {}


async def call(tool: str, **args):
    r = await server.mcp.call_tool(tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


def rng(m):
    a, b = part.body_range(m.Body)
    return [round(v * 1000, 2) for v in list(a) + list(b)], round(m.Body.Volume * 1e9, 1)


def com(doc_name, fn):
    def job(app):
        doc = next(d for d in app.Documents if d.FullName == doc_name or d.Name == doc_name)
        doc.SuspendLiveRules(True)
        with quiet_alerts(app):
            return fn(doc)
    return server.worker.run(job)


def case(doc, label, shelf, face_fn, target_fn):
    m = part._model_named(doc, shelf)
    before = rng(m)
    rec = {"before": before}
    try:
        f, t = face_fn(doc), target_fn(doc)
        rf = m.ReplaceFaces.Add(f, t)
        rec["feature"] = safe(lambda: rf.Name)
        rec["mode"] = safe(lambda: rf.ModelingModeType)
        rec["status"] = safe(lambda: rf.GetStatusEx())
        rec["after_same_job"] = rng(part._model_named(doc, shelf))
    except Exception as e:  # noqa: BLE001
        rec["error"] = repr(e)[:300]
    log[label] = rec
    print(label, json.dumps(rec), flush=True)
    return rec


def face(doc, body, ax, val):
    return _faces_at(part._model_named(doc, body), ax, val)[0]


async def main() -> None:
    r = await call("new_part", template=r"Company\CompanyPart.par", name="replace_face_probe")
    doc, env = r["document"], r.get("environment")
    print("part:", doc, env, flush=True)
    await call("add_panels", document=doc, panels=[
        {"name": "SHELF", "x": 0, "y": 0, "z": 0, "width": 500, "depth": 300, "height": 18},
        {"name": "SIDE", "x": 600, "y": -50, "z": -100, "width": 18, "depth": 400, "height": 400},
        {"name": "SHELF2", "x": 0, "y": 500, "z": 0, "width": 500, "depth": 300, "height": 18},
        {"name": "WEDGE", "x": 650, "y": 450, "z": -100, "width": 100, "depth": 400, "height": 400},
        {"name": "SHELF3", "x": 0, "y": 1000, "z": 0, "width": 500, "depth": 300, "height": 18},
        {"name": "TOP", "x": 0, "y": -50, "z": 300, "width": 500, "depth": 400, "height": 18}])
    # WEDGE's -x face tilted 15 deg about its bottom edge (leans toward +x going up)
    await call("move_faces", document=doc, body="WEDGE", side="-x", angle=-15,
               axis_start=[650, 450, -100], axis_end=[650, 850, -100])

    # A: shelf +x end -> SIDE's -x face (another body, parallel, 100 mm away)
    await com(doc, lambda d: case(d, "A face of another body", "SHELF",
                                  lambda d: face(d, "SHELF", 0, 500), lambda d: face(d, "SIDE", 0, 600)))
    # B: shelf2 +x end -> WEDGE's tilted face
    def tilted(d):
        m = part._model_named(d, "WEDGE")
        for fc in _faces(m):
            lo, hi = fc.GetRange([0.0] * 3, [0.0] * 3)
            if hi[0] - lo[0] > 0.05 and hi[2] - lo[2] > 0.3:   # spans x (tilted) and full height
                return fc
        raise ValueError("no tilted face")
    await com(doc, lambda d: case(d, "B angled face", "SHELF2", lambda d: face(d, "SHELF2", 0, 500), tilted))
    # C: shelf3 +x end -> a reference plane parallel to Right at x = 700
    def plane(d):
        rp, _ = part.resolve_plane(d, "right", 700)
        return rp
    await com(doc, lambda d: case(d, "C reference plane", "SHELF3", lambda d: face(d, "SHELF3", 0, 500), plane))
    # D: shelf top face up to TOP's underside (z = 300): a vertical extend
    await com(doc, lambda d: case(d, "D up to the underside of TOP", "SHELF",
                                  lambda d: face(d, "SHELF", 2, 18), lambda d: face(d, "TOP", 2, 300)))

    # After: features / modes / does a later move still work / does SHELF follow when SIDE moves?
    def after(d):
        out = {}
        for n in ("SHELF", "SHELF2", "SHELF3", "SIDE", "WEDGE"):
            m = part._model_named(d, n)
            out[n] = {"box_vol": rng(m),
                      "features": [(safe(lambda f=f: f.Name), safe(lambda f=f: f.ModelingModeType))
                                   for f in [m.Features.Item(i) for i in range(1, m.Features.Count + 1)]]}
        out["doc_modeling_mode"] = safe(lambda: d.ModelingMode)
        return out
    log["after"] = await com(doc, after)
    print("after", json.dumps(log["after"]), flush=True)
    try:
        o = await call("move_faces", document=doc, body="SIDE", whole_body=True, direction=[1, 0, 0], distance=50)
        log["E SIDE moved +50"] = {"check": o["check"], "others": o["other_bodies_changed"]}
    except Exception as e:  # noqa: BLE001
        log["E SIDE moved +50"] = {"error": str(e)[:300]}
    try:
        o = await call("move_faces", document=doc, body="SHELF", side="-x", direction=[-1, 0, 0], distance=20)
        log["F move_faces on SHELF after replace"] = {"check": o["check"], "after": o["after"]}
    except Exception as e:  # noqa: BLE001
        log["F move_faces on SHELF after replace"] = {"error": str(e)[:300]}
    log["after2"] = await com(doc, lambda d: {n: rng(part._model_named(d, n)) for n in ("SHELF", "SIDE")})
    print(json.dumps({k: log[k] for k in ("E SIDE moved +50", "F move_faces on SHELF after replace", "after2")}),
          flush=True)
    await call("capture_view", document=doc, view="iso", fit=True) if False else None
    if env == "offline":
        await call("close_scratch", document=doc)
    else:
        print("ONLINE: part left open unsaved - close it without saving", flush=True)


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
