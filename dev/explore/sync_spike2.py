"""Phase 5 spike 2 (on the newest *_sync_spike.par, synchronous):
 a) box placed on an OFFSET plane -> does it land at z=700..718?
 b) round r=3 on that box's two top edges along X
 c) ActivateBody on an existing body (SIDE PANEL L) + sketch/extrude -> does it merge into that body?
Only touches the scratch spike part."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_scratch  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

igLeft, igRight, igProfileClosed, igLineStart, igLineEnd, igPartType, igQueryAll = 1, 2, 1, 0, 1, 1, 1


def bodies(doc) -> dict:
    out = {}
    for m in items(doc.Models):
        b = safe(lambda: m.Body)
        if b is None:
            continue
        mn, mx = b.GetRange([0.0] * 3, [0.0] * 3)
        out[m.BodyName] = {"vol": round(b.Volume * 1e9, 2), "active": bool(safe(lambda: m.IsBodyActive)),
                           "min": [round(v * 1000, 2) for v in mn], "max": [round(v * 1000, 2) for v in mx]}
    return out


def model_named(doc, name):
    return next(m for m in items(doc.Models) if safe(lambda: m.BodyName) == name)


def run(app):
    target = sorted(Path(r"C:\SE_MCP_Scratch").glob("*_sync_spike.par"))[-1]
    doc = next(d for d in items(app.Documents) if d.FullName.lower() == str(target).lower())
    require_scratch(app, doc)
    top, front = doc.RefPlanes.Item(1), doc.RefPlanes.Item(3)
    log = []

    def step(label, fn):
        try:
            r = fn()
            log.append({"step": label, "ok": True, "note": r, "bodies": bodies(doc)})
        except Exception as e:  # noqa: BLE001
            log.append({"step": label, "ok": False, "error": repr(e)[:300], "bodies": safe(lambda: bodies(doc))})

    def a():
        off = doc.RefPlanes.AddParallelByDistance(top, 0.700, 2)
        doc.Models.AddBody(igPartType, "TOP2")
        doc.Models.AddBoxByTwoPoints(0, 0, 0.700, 0.600, 0.450, 0.700, 0, 0.018, off, igRight, False, None, 0)
        return "box on offset plane z=700"
    step("a TOP2 box on offset plane (expect z 700..718)", a)

    def b():
        m = model_named(doc, "TOP2")
        zmax = m.Body.GetRange([0.0] * 3, [0.0] * 3)[1][2]
        edges = []
        for e in items(m.Body.Edges(igQueryAll)):
            ends = safe(lambda: e.GetEndPoints([0.0] * 3, [0.0] * 3))
            if not ends:
                continue
            s, t = ends
            d = [t[k] - s[k] for k in range(3)]
            n = math.sqrt(sum(v * v for v in d))
            if n > 1e-9 and abs(d[0]) / n > 0.999 and abs(s[2] - zmax) < 1e-6 and abs(t[2] - zmax) < 1e-6:
                edges.append(e)
        if not edges:
            raise RuntimeError("no edges matched")
        m.Rounds.Add(len(edges), edges, [0.003] * len(edges))
        return f"{len(edges)} edges at z={zmax * 1000:.1f}; expected change {-2 * (9 - math.pi * 9 / 4) * 600:.2f}"
    step("b round r=3 on TOP2 top edges along X", b)

    def c():
        m = model_named(doc, "SIDE PANEL L")
        m.ActivateBody()
        active = bool(m.IsBodyActive)
        # 18 x 50 x 50 block on the side panel's front face: sketch on front plane (x->+X, y->+Z, normal -Y)
        prof = doc.ProfileSets.Add().Profiles.Add(front)
        p = [(0.0, 0.100), (0.018, 0.100), (0.018, 0.150), (0.0, 0.150)]
        ln = [prof.Lines2d.AddBy2Points(*p[i], *p[(i + 1) % 4]) for i in range(4)]
        for i in range(4):
            prof.Relations2d.AddKeypoint(ln[i], igLineEnd, ln[(i + 1) % 4], igLineStart)
        if prof.End(igProfileClosed) != 0:
            raise RuntimeError("profile not closed")
        doc.Models.AddFiniteExtrudedProtrusion(1, [prof], igRight, 0.050)  # normal = -Y, out of the front face
        return f"SIDE PANEL L active before extrude: {active}; expected +{18 * 50 * 50} mm3 on SIDE PANEL L"
    step("c ActivateBody(SIDE PANEL L) + extrude 18x50x50 block", c)

    with quiet_alerts(app):
        doc.Save()
    return {"doc": doc.FullName, "log": log}


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1))
    finally:
        w.stop()
