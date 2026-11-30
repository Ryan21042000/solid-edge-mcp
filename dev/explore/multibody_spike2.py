"""Spike 2: find a working way to create a SECOND design body. Each variant uses a new scratch part.
A: ordered  -> AddBody, then Models.AddFiniteExtrudedProtrusion for the new body
B: ordered  -> Models.AddFiniteExtrudedProtrusion called a second time (no AddBody)
C: sync     -> body 1 via Models.AddBoxByTwoPoints, AddBody, body 2 via AddBoxByTwoPoints
Writes ONLY new .par files under C:\\SE_MCP_Scratch. Refuses in Teamcenter mode."""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
igLeft, igRight, igProfileClosed, igLineStart, igLineEnd, igPartType = 1, 2, 1, 0, 1, 1


def rect(doc, plane, x, y, w, h):
    prof = doc.ProfileSets.Add().Profiles.Add(plane)
    p = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    ln = [prof.Lines2d.AddBy2Points(*p[i], *p[(i + 1) % 4]) for i in range(4)]
    for i in range(4):
        prof.Relations2d.AddKeypoint(ln[i], igLineEnd, ln[(i + 1) % 4], igLineStart)
    assert prof.End(igProfileClosed) == 0
    return prof


def bodies(doc):
    out = []
    for m in items(doc.Models):
        b = safe(lambda: m.Body)
        out.append({"name": safe(lambda: m.BodyName), "has_body": b is not None,
                    "active": safe(lambda: bool(m.IsBodyActive)),
                    "volume_mm3": round(b.Volume * 1e9, 1) if b is not None else None})
    return out


def new_doc(app, tag, mode):
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    doc.ModelingMode = mode
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", f"mb_{tag}", ".par")))
    return doc


def step(log, label, fn):
    try:
        r = fn()
        log.append({"step": label, "ok": True, "result": r})
        return True
    except Exception as e:  # noqa: BLE001
        log.append({"step": label, "ok": False, "error": repr(e)[:300]})
        return False


def variant_a(app):
    log = []
    doc = new_doc(app, "A_ordered_addbody", 2)
    top = doc.RefPlanes.Item(1)
    step(log, "body1 base extrude", lambda: (doc.Models.AddFiniteExtrudedProtrusion(
        1, [rect(doc, top, 0, 0, 0.018, 0.450)], igRight, 0.700), bodies(doc))[1])
    step(log, "AddBody TOP PANEL", lambda: (doc.Models.AddBody(igPartType, "TOP PANEL"), bodies(doc))[1])
    off = doc.RefPlanes.AddParallelByDistance(top, 0.700, 2)
    step(log, "Models.AddFiniteExtrudedProtrusion for body2", lambda: (doc.Models.AddFiniteExtrudedProtrusion(
        1, [rect(doc, off, 0, 0, 0.600, 0.450)], igRight, 0.018), bodies(doc))[1])
    with quiet_alerts(app):
        doc.Save()
    return {"doc": doc.FullName, "log": log}


def variant_b(app):
    log = []
    doc = new_doc(app, "B_ordered_second_base", 2)
    top = doc.RefPlanes.Item(1)
    step(log, "body1 base extrude", lambda: (doc.Models.AddFiniteExtrudedProtrusion(
        1, [rect(doc, top, 0, 0, 0.018, 0.450)], igRight, 0.700), bodies(doc))[1])
    off = doc.RefPlanes.AddParallelByDistance(top, 0.700, 2)
    step(log, "second Models.AddFiniteExtrudedProtrusion", lambda: (doc.Models.AddFiniteExtrudedProtrusion(
        1, [rect(doc, off, 0, 0, 0.600, 0.450)], igRight, 0.018), bodies(doc))[1])
    with quiet_alerts(app):
        doc.Save()
    return {"doc": doc.FullName, "log": log}


def variant_c(app):
    log = []
    doc = new_doc(app, "C_sync_boxes", 1)
    top = doc.RefPlanes.Item(1)
    # AddBoxByTwoPoints(x1,y1,z1, x2,y2,z2, angle, depth, plane, extentSide, keyPointExtent, keyPointObj, keyPointFlags)
    step(log, "body1 AddBoxByTwoPoints", lambda: (doc.Models.AddBoxByTwoPoints(
        0, 0, 0, 0.018, 0.450, 0, 0, 0.700, top, igRight, False, None, 0), bodies(doc))[1])
    step(log, "AddBody TOP PANEL", lambda: (doc.Models.AddBody(igPartType, "TOP PANEL"), bodies(doc))[1])
    step(log, "body2 AddBoxByTwoPoints", lambda: (doc.Models.AddBoxByTwoPoints(
        0, 0, 0.700, 0.600, 0.450, 0.700, 0, 0.018, top, igRight, False, None, 0), bodies(doc))[1])
    with quiet_alerts(app):
        doc.Save()
    return {"doc": doc.FullName, "log": log}


def run(app):
    require_no_teamcenter_mode(app)
    out = {}
    for name, fn in (("A", variant_a), ("B", variant_b), ("C", variant_c)):
        try:
            out[name] = fn(app)
        except Exception:  # noqa: BLE001
            out[name] = {"crashed": traceback.format_exc()[-600:]}
    return out


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=2))
    finally:
        w.stop()
