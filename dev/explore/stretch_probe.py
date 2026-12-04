"""Spike 2026-12-04: can ONE Model.SyncLinearMove move faces of SEVERAL design bodies (the user's way: box-select
one end of the part in the front view, Steering Wheel, drag)? Builds a small headboard-like part (unsaved, online
or scratch offline): FRONT panel with mitered ends, END = both mitered end pieces in ONE body, CLEAT with flat ends.
Then moves the faces entirely right of x=0 by -6" in one call on FRONT's model, and the left side per body.
Usage: solid-edge-mcp\\.venv\\Scripts\\python.exe dev\\explore\\stretch_probe.py"""
from __future__ import annotations

import asyncio
import json
import time

from solid_edge_mcp import server
from solid_edge_mcp.app import _scratch_doc, worker
from solid_edge_mcp.core.safety import quiet_alerts
from solid_edge_mcp.se import design, part

IN = 25.4


async def call(tool: str, **args):
    r = await server.mcp.call_tool(tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


def boxes(doc) -> dict:
    return {n: ([round(v / IN, 3) for v in mn], [round(v / IN, 3) for v in mx], round(vol))
            for n, (mn, mx, vol) in design._all_boxes(doc).items()}


def beyond(m, cut_mm: float, sign: int) -> list:
    out = []
    for fc in design._faces(m):
        lo, hi = fc.GetRange([0.0] * 3, [0.0] * 3)
        if (sign > 0 and lo[0] * 1000 > cut_mm + 0.01) or (sign < 0 and hi[0] * 1000 < cut_mm - 0.01):
            out.append(fc)
    return out


def probe(app, document: str) -> dict:
    doc = _scratch_doc(app, document)
    doc.SuspendLiveRules(True)
    models = {m.BodyName: m for m in part._design_models(doc)}
    res = {"before": boxes(doc)}
    # A: right end, ONE call on FRONT's model with the faces of all three bodies
    faces = []
    per = {}
    for n, m in models.items():
        fs = beyond(m, 0.0, +1)
        per[n] = len(fs)
        faces += fs
    res["right_faces_per_body"] = per
    t0 = time.perf_counter()
    try:
        with quiet_alerts(app):
            models["FRONT"].SyncLinearMove(len(faces), faces, 0, 1, None, 0.0, 0.0, 0.0, -1.0, 0.0, 0.0, None,
                                           6 * IN / 1000.0, False, False)
        res["A_one_call"] = f"ok {time.perf_counter() - t0:.2f}s"
    except Exception as e:  # noqa: BLE001
        res["A_one_call"] = f"ERROR {e!r:.300}"
    res["after_A"] = boxes(doc)
    # B: left end, ONE call too, on CLEAT's model this time (any body's model takes all the faces?)
    faces = [fc for m in models.values() for fc in beyond(m, 0.0, -1)]
    t0 = time.perf_counter()
    try:
        with quiet_alerts(app):
            models["CLEAT"].SyncLinearMove(len(faces), faces, 0, 1, None, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, None,
                                           6 * IN / 1000.0, False, False)
        res["B_one_call"] = f"ok {time.perf_counter() - t0:.2f}s ({len(faces)} faces)"
    except Exception as e:  # noqa: BLE001
        res["B_one_call"] = f"ERROR {e!r:.300}"
    res["after_B"] = boxes(doc)
    res["pieces"] = {n: (None if v is None else len(v["pieces"])) for n, v in design._all_pieces(doc).items()}
    return res


async def main() -> None:
    r = await call("new_part", template=r"Company\CompanyPart.par", name="stretch_probe")
    doc = r["document"]
    print("part:", doc, r.get("environment"))
    async def poly(name: str | None, pts: list, body: str | None = None):
        if name:
            await call("add_body", document=doc, name=name)
        s = await call("sketch_from_points", document=doc, plane="top", units="in", points=pts)
        e = await call("extrude", document=doc, profile_id=s["profile_id"], distance=31, units="in", body=body)
        print(name or body, e.get("changes"))

    await poly("FRONT", [[-38, -2], [38, -2], [37.25, -1.25], [-37.25, -1.25]])
    await poly("END", [[38, -2], [38, 0], [37.25, 0], [37.25, -1.25]])
    await poly(None, [[-38, -2], [-37.25, -1.25], [-37.25, 0], [-38, 0]], body="END")
    print(await call("add_panels", document=doc, units="in", panels=[
        {"name": "CLEAT", "x": -37.25, "y": -0.75, "z": 27.5, "width": 74.5, "depth": 0.75, "height": 2.75}]))
    out = await worker.run(lambda app: probe(app, doc))
    for k, v in out.items():
        if isinstance(v, dict) and all(isinstance(b, tuple) for b in v.values()):
            print(k)
            for n, (mn, mx, vol) in v.items():
                print(f"   {n:6s} min {mn} max {mx} size {[round(b - a, 3) for a, b in zip(mn, mx)]} vol {vol}")
        else:
            print(k, v)


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
