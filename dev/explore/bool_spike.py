"""Boolean spike (NEW scratch part, synchronous): Model.Subtracts / Intersects / Unions with BODY tools and a
SURFACE tool (Subtract one side of a surface = split + discard in one step). NEVER Recompute.
 SB subtract box B (200^3 at z 200..400) from box A (600x400x300)      -> A = 72e6 - 4e6 = 68e6
 SS subtract an arc surface from box C, DirectionArray [1] and [2]       -> C keeps the bottom or the top
 IN intersect box D with box E (overlap 200x200x100)                     -> 4e6
 UN unite box F with box G (overlapping)                                  -> one body, union volume
Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.se import document as se_doc  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    safe(lambda: doc.SuspendLiveRules(True))
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "bool_spike", ".par")))
    log: dict = {"doc": doc.FullName}

    def bodies() -> dict:
        out = {}
        for m in items(doc.Models):
            b = safe(lambda: m.Body)
            out[safe(lambda: m.BodyName) or "?"] = round(b.Volume * 1e9, 1) if b is not None else None
        return out

    def box(name, x, y, z, w, d, h):
        design.add_panels(doc, [{"name": name, "x": x, "y": y, "z": z, "width": w, "depth": d, "height": h}])
        return part._model_named(doc, name)

    def arc_surface(x0):
        r = (400 ** 2 + 50 ** 2) / (2 * 50)
        zc = 150 + 50 - r
        prof = doc.ProfileSets.Add().Profiles.Add(part.resolve_plane(doc, "front")[0])
        prof.Arcs2d.AddByCenterStartEnd(x0 / 1000, zc / 1000, (x0 + 400) / 1000, 0.15, (x0 - 400) / 1000, 0.15)
        assert prof.End(0) == 0
        n0 = doc.Constructions.Count
        doc.Constructions.ExtrudedSurfaces.AddFinite(1, [prof], part.igSymmetric, 1.0, False)
        cm = doc.Constructions.Item(doc.Constructions.Count) if doc.Constructions.Count > n0 else None
        r_ = r

        def F(x):
            return (x * math.sqrt(r_ * r_ - x * x) + r_ * r_ * math.asin(x / r_)) / 2
        bottom = 400 * (F(300) - F(-300) + zc * 600)
        return cm, round(bottom, 1)

    def step(label, fn):
        try:
            with quiet_alerts(app):
                rec = {"ok": True, **(fn() or {})}
        except Exception as e:  # noqa: BLE001
            rec = {"ok": False, "error": repr(e)[:300]}
        rec["bodies"] = bodies()
        log[label] = rec

    def sb():
        a = box("A", -300, 0, 0, 600, 400, 300)
        b = box("B", -100, 100, 200, 200, 200, 200)
        res = None
        tries = {}
        for dirs in ([0], [1], []):
            try:
                res = a.Subtracts.Add(1, [a.Body], 1, [b.Body], dirs, 0, 0)
                tries[str(dirs)] = "ok"
                break
            except Exception as e:  # noqa: BLE001
                tries[str(dirs)] = repr(e)[:120]
        return {"tries": tries, "feature": safe(lambda: res.Name), "mode": safe(lambda: res.ModelingModeType),
                "expect_A": 68e6}

    def ss():
        out = {}
        for k, dirs in enumerate(([1], [2])):
            x0 = 1500 + 1000 * k
            c = box(f"C{k + 1}", x0 - 300, -200, 0, 600, 400, 300)
            cm, bottom = arc_surface(x0)
            try:
                res = c.Subtracts.Add(1, [c.Body], 1, [cm.Body], dirs, 0, 0)
                out[f"dir{dirs}"] = {"ok": True, "feature": safe(lambda: res.Name),
                                     "mode": safe(lambda: res.ModelingModeType)}
            except Exception as e:  # noqa: BLE001
                out[f"dir{dirs}"] = {"ok": False, "error": repr(e)[:160]}
            out[f"dir{dirs}"]["expect_bottom"] = bottom
            out[f"dir{dirs}"]["expect_top"] = round(72e6 - bottom, 1)
            safe(lambda: setattr(cm, "Visible", False))
        return out

    def inn():
        d = box("D", -300, 1000, 0, 600, 400, 300)
        e = box("E", -100, 1100, 200, 200, 200, 200)
        res = d.Intersects.Add(1, [d.Body], 1, [e.Body], 0, 0)
        return {"feature": safe(lambda: res.Name), "mode": safe(lambda: res.ModelingModeType), "expect_D": 4e6}

    def un():
        f = box("F", -300, 2000, 0, 600, 400, 300)
        g = box("G", -100, 2100, 200, 200, 200, 200)
        res = f.Unions.Add(1, [f.Body], 1, [g.Body], 0, 0)
        return {"feature": safe(lambda: res.Name), "mode": safe(lambda: res.ModelingModeType),
                "expect_F": 72e6 + 8e6 - 4e6}

    for label, fn in (("SB_subtract_body", sb), ("SS_subtract_surface", ss), ("IN_intersect", inn),
                      ("UN_union", un)):
        step(label, fn)
    se_doc.fit_view(doc)
    with quiet_alerts(app):
        doc.Save()
    log["after_save"] = bodies()
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()
