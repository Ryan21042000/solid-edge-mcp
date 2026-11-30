"""Phase 5 spike: multi-body modeling in SYNCHRONOUS mode on a new scratch part.
Logs every step with all body volumes, so we see exactly which body each operation touched.
Writes ONLY a new .par under C:\\SE_MCP_Scratch. Refuses in Teamcenter mode."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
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


def rect_profile(doc, plane, x, y, w, h, use_sketches=False):
    holder = doc.Sketches.Add() if use_sketches else doc.ProfileSets.Add()
    prof = holder.Profiles.Add(plane)
    p = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    ln = [prof.Lines2d.AddBy2Points(*p[i], *p[(i + 1) % 4]) for i in range(4)]
    for i in range(4):
        prof.Relations2d.AddKeypoint(ln[i], igLineEnd, ln[(i + 1) % 4], igLineStart)
    st = prof.End(igProfileClosed)
    if st != 0:
        raise RuntimeError(f"profile End status {st}")
    return prof


def run(app):
    require_no_teamcenter_mode(app)
    log: list[dict] = []

    def step(label, fn):
        try:
            r = fn()
            log.append({"step": label, "ok": True, "note": r, "bodies": bodies(doc)})
            return True
        except Exception as e:  # noqa: BLE001
            log.append({"step": label, "ok": False, "error": repr(e)[:300], "bodies": safe(lambda: bodies(doc))})
            return False

    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    mode = doc.ModelingMode  # expect 1 = synchronous; NOT changed
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "sync_spike", ".par")))
    top = doc.RefPlanes.Item(1)
    right = doc.RefPlanes.Item(2)

    # 1. first body: box primitive, then rename (like Add Body + name for the first body)
    def s1():
        doc.Models.AddBody(igPartType, "SIDE PANEL L")
        doc.Models.AddBoxByTwoPoints(0, 0, 0, 0.018, 0.450, 0, 0, 0.700, top, igRight, False, None, 0)
        return "AddBody + AddBoxByTwoPoints"
    step("1 SIDE PANEL L box 18x450x700", s1)

    # 2. TOP: box at z=700
    def s2():
        doc.Models.AddBody(igPartType, "TOP")
        doc.Models.AddBoxByTwoPoints(0, 0, 0.700, 0.600, 0.450, 0.700, 0, 0.018, top, igRight, False, None, 0)
        return "AddBody + box at z=700"
    step("2 TOP box 600x450x18 at z=700", s2)

    # 3. SHELF: sketch + extrude as a new body (sync)
    def s3():
        off = doc.RefPlanes.AddParallelByDistance(top, 0.300, 2)
        doc.Models.AddBody(igPartType, "SHELF")
        notes = []
        for use_sketches in (False, True):
            try:
                prof = rect_profile(doc, off, 0.018, 0.0, 0.564, 0.430, use_sketches)
                doc.Models.AddFiniteExtrudedProtrusion(1, [prof], igRight, 0.018)
                notes.append(f"ok via {'Sketches' if use_sketches else 'ProfileSets'}")
                break
            except Exception as e:  # noqa: BLE001
                notes.append(f"{'Sketches' if use_sketches else 'ProfileSets'} failed: {e!r}"[:200])
        return notes
    step("3 SHELF sketch+extrude 564x430x18 at z=300", s3)

    # 4. hole through-all, targeted at TOP only (SHELF is below it in the same XY spot)
    def s4():
        off700 = doc.RefPlanes.AddParallelByDistance(top, 0.718, 2)
        prof = doc.ProfileSets.Add().Profiles.Add(off700)
        prof.Circles2d.AddByCenterRadius(0.300, 0.225, 0.0175)
        if prof.End(igProfileClosed) != 0:
            raise RuntimeError("circle profile not closed")
        m_top = model_named(doc, "TOP")
        notes = []
        for label, arr in (("Body", [m_top.Body]), ("Model", [m_top])):
            try:
                m_top.ExtrudedCutouts.AddThroughAllMultiBody(1, [prof], igLeft, igLeft, 1, arr)
                notes.append(f"AddThroughAllMultiBody ok with {label} array")
                break
            except Exception as e:  # noqa: BLE001
                notes.append(f"{label} array failed: {e!r}"[:200])
        return notes
    step("4 hole d35 through-all, target TOP only (reverse = -Z)", s4)

    # 5. rabbet 6 x 9 in SIDE PANEL L only: sketch on right plane offset to x=18, cut 9 mm toward -X
    def s5():
        off18 = doc.RefPlanes.AddParallelByDistance(right, 0.018, 2)
        prof = rect_profile(doc, off18, 0.444, 0.0, 0.006, 0.700)
        m_side = model_named(doc, "SIDE PANEL L")
        m_side.ExtrudedCutouts.AddFiniteMultiBody(1, [prof], igLeft, igLeft, 0.009, 1, [m_side.Body])
        return "AddFiniteMultiBody target SIDE PANEL L"
    step("5 rabbet 6x9x700 in SIDE PANEL L", s5)

    # 6. round r=3 on TOP's two top edges parallel to X (z = 718)
    def s6():
        m_top = model_named(doc, "TOP")
        edges = []
        for e in items(m_top.Body.Edges(igQueryAll)):
            ends = safe(lambda: e.GetEndPoints([0.0] * 3, [0.0] * 3))
            if not ends:
                continue
            s, t = ends
            d = [t[k] - s[k] for k in range(3)]
            n = math.sqrt(sum(v * v for v in d))
            if n > 1e-9 and abs(d[0]) / n > 0.999 and abs(s[2] - 0.718) < 1e-6:
                edges.append(e)
        m_top.Rounds.Add(len(edges), edges, [0.003] * len(edges))
        return f"{len(edges)} edges rounded"
    step("6 round r=3 on TOP top edges along X", s6)

    with quiet_alerts(app):
        doc.Save()
    expected = {
        "SIDE PANEL L after 1": 18 * 450 * 700,
        "TOP after 2": 600 * 450 * 18,
        "SHELF after 3": 564 * 430 * 18,
        "TOP after 4": round(600 * 450 * 18 - math.pi * 17.5 ** 2 * 18, 2),
        "SIDE PANEL L after 5": 18 * 450 * 700 - 6 * 9 * 700,
        "TOP change in 6": round(-2 * (9 - math.pi * 9 / 4) * 600, 2),
    }
    return {"doc": doc.FullName, "modeling_mode": mode, "expected": expected, "log": log}


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1))
    finally:
        w.stop()
