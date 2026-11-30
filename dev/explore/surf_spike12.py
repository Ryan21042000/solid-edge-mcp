"""Surfacing spike 12 - granular Trim / Extend / Project / Keypoint diagnosis (NEW scratch part). STOPS at the first
server exception (G24). NEVER Recompute (G29). Every call is its own try, and the COM interface name of each object
is logged (`_oleobj_.GetTypeInfo().GetDocumentation(-1)[0]`), because spike 11 got E_NOINTERFACE for Trim / Extend
(both via doc.Constructions.Item(i)) and Project.
 A  which interface: doc.Constructions.Item(i), feature.Parent, a sketch Curve, a feature Edge
 T  Trim a bounded planar surface (400 x 300) with a D100 circle: tools = Curve / Circle2d / Curves collection;
    collection from Constructions.Item(i) / bounded-feature.Parent
 E  Extend the top edge of an arc surface 100 tangent-continuous: collection from Constructions.Item(i) / .Parent
 P  Project a D100 circle onto the arc surface: curve = Curve / Circle2d / profile; secondary = Face
 K  Keypoint curve through 4 space points: EdgeSet [None]*4 / KeyPointTypeConstants [1]*4
View fitted after every step. Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.se import document as se_doc  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
R_ARC, CHORD, SAG, H = 925.0, 600.0, 50.0, 400.0
TH = 2 * math.asin(CHORD / 2 / R_ARC)


def iface(obj) -> str | None:
    return safe(lambda: obj._oleobj_.GetTypeInfo().GetDocumentation(-1)[0])


def faces_of(obj) -> list:
    fs = obj.Faces(1)
    return [fs.Item(i) for i in range(1, fs.Count + 1)]


def area(obj) -> float | None:
    return safe(lambda: round(sum(f.Area for f in faces_of(obj)) * 1e6, 3))


def mm_range(obj):
    r = safe(lambda: obj.GetExactRange([0.0] * 3, [0.0] * 3)) or safe(lambda: obj.GetRange([0.0] * 3, [0.0] * 3))
    return [[round(v * 1000, 2) for v in r[0]], [round(v * 1000, 2) for v in r[1]]] if r else None


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "surf_spike12", ".par")))
    log: dict = {"doc": doc.FullName}
    stop = {"flag": False}

    def attempt(bucket: dict, key: str, fn):
        """One call; records ok/result or the raw error; flags server exceptions."""
        if stop["flag"]:
            bucket[key] = "skipped (server exception earlier)"
            return None
        try:
            with quiet_alerts(app):
                out = fn()
            # plain data only: COM objects must never leave the worker thread (CLAUDE.md architecture rule)
            bucket[key] = {"ok": True, "result_iface": iface(out), "result_name": safe(lambda: out.Name)}
            return out
        except Exception as e:  # noqa: BLE001
            bucket[key] = {"ok": False, "error": repr(e)[:220]}
            if "server threw" in repr(e).lower():
                stop["flag"] = True
            return None

    def newest_cons(n0: int):
        return doc.Constructions.Item(doc.Constructions.Count) if doc.Constructions.Count > n0 else None

    top = part.resolve_plane(doc, "top")[0]

    def rect(x0, y0, w, h, rp=top):
        prof = doc.Sketches.Add().Profiles.Add(rp)
        pts = [(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)]
        ln = [prof.Lines2d.AddBy2Points(a[0] / 1000, a[1] / 1000, b[0] / 1000, b[1] / 1000)
              for a, b in zip(pts, pts[1:] + pts[:1])]
        for i, line in enumerate(ln):
            prof.Relations2d.AddKeypoint(line, part.igLineEnd, ln[(i + 1) % 4], part.igLineStart)
        assert prof.End(0) == 0
        return prof

    def curves(prof) -> list:
        cs = prof.CurveBody.Curves
        return [cs.Item(i) for i in range(1, cs.Count + 1)]

    def bounded(prof):
        res = doc.Constructions.SurfaceByBoundaries.Add(len(curves(prof)), curves(prof))
        return res[0] if isinstance(res, tuple) else res

    def circle(rp, cx, cy, r):
        prof = doc.Sketches.Add().Profiles.Add(rp)
        c2d = prof.Circles2d.AddByCenterRadius(cx, cy, r)
        assert prof.End(0) == 0
        return prof, c2d

    # ---- A + T: trim
    T: dict = {}
    n0 = doc.Constructions.Count
    bs = bounded(rect(1000, 0, 400, 300))
    cm_item = newest_cons(n0)
    cm_parent = safe(lambda: bs.Parent)
    circ, c2d = circle(top, 1.2, 0.15, 0.05)
    T["interfaces"] = {"Constructions.Item": iface(cm_item), "bounded.Parent": iface(cm_parent),
                       "sketch Curve": iface(curves(circ)[0]), "Circle2d": iface(c2d), "bounded feature": iface(bs)}
    T["area_before"] = area(cm_item.Body) if cm_item is not None else None
    for holder_name, holder in (("Constructions.Item", cm_item), ("bounded.Parent", cm_parent)):
        coll = attempt(T, f"{holder_name}.TrimSurfaces", lambda: holder.TrimSurfaces)
        if coll is None:
            continue
        T[f"{holder_name}.TrimSurfaces iface"] = iface(coll)
        line_tool = doc.Sketches.Add().Profiles.Add(top)  # open line across the surface (like the doc example tool)
        line_tool.Lines2d.AddBy2Points(1.2, -0.05, 1.2, 0.35)
        assert line_tool.End(0) == 0
        T["line tool note"] = "line x=1200 across the 400 x 300 surface: left/right half = 60000"
        for tool_name, tools in (("Curve", curves(circ)), ("Circle2d", [c2d]), ("Line Curve", curves(line_tool))):
            res = attempt(T, f"{holder_name}.TrimSurfaces.Add tools={tool_name}", lambda: coll.Add(1, tools, 1))
            if res is not None:
                T["area_after"] = area(cm_item.Body)
                T["expected_hole"] = round(120000 - math.pi * 2500, 3)
                T["expected_disc"] = round(math.pi * 2500, 3)
                break
        if "area_after" in T:
            break
    log["T_trim"] = T
    se_doc.fit_view(doc)

    # ---- E: extend
    E: dict = {}
    if not stop["flag"]:
        prof = doc.ProfileSets.Add().Profiles.Add(top)
        prof.Arcs2d.AddByCenterStartEnd(0.0, (-1000 + R_ARC - SAG) / 1000, -0.3, -1.0, 0.3, -1.0)
        assert prof.End(0) == 0
        n0 = doc.Constructions.Count
        arc = doc.Constructions.ExtrudedSurfaces.AddFinite(1, [prof], part.igRight, H / 1000, False)
        arc_cm = newest_cons(n0)
        E["interfaces"] = {"Constructions.Item": iface(arc_cm), "arc.Parent": iface(safe(lambda: arc.Parent))}
        E["area_before"] = area(arc_cm.Body)
        es = arc.Edges(1)
        edges = [es.Item(i) for i in range(1, es.Count + 1)]
        topedge = [e for e in edges if all(abs(v - 0.4) < 1e-6 for v in (e.GetRange([0.0] * 3, [0.0] * 3)[0][2],
                                                                        e.GetRange([0.0] * 3, [0.0] * 3)[1][2]))]
        E["edge iface"] = iface(topedge[0]) if topedge else None
        for holder_name, holder in (("Constructions.Item", arc_cm), ("arc.Parent", safe(lambda: arc.Parent))):
            coll = attempt(E, f"{holder_name}.ExtendSurfaces", lambda: holder.ExtendSurfaces)
            if coll is None:
                continue
            # doc: for analytic faces (planes, cylinders, cones, spheres, tori) the type must be igESNatural (1)
            res = attempt(E, f"{holder_name}.ExtendSurfaces.Add(face, natural)",
                          lambda: coll.Add(faces_of(arc)[0], 1, topedge, 0.1, 1))
            if res is None:
                res = attempt(E, f"{holder_name}.ExtendSurfaces.AddEx(tangent)", lambda: coll.AddEx(1, topedge, 0.1, 3))
            if res is not None:
                E["area_after"] = area(arc_cm.Body)
                E["expected_after"] = round(R_ARC * TH * (H + 100), 3)
                break
        log["E_extend"] = E
        se_doc.fit_view(doc)

        # ---- P: project a circle onto the arc surface (arc spans y -1050..-1000)
        P: dict = {}
        front = part.resolve_plane(doc, "front")[0]
        fr = part.plane_frame(doc, front)
        d = [(a - b) / 1000 for a, b in zip([0, 0, 200], fr["origin_mm"])]
        cx = sum(a * b for a, b in zip(d, fr["sketch_x"]))
        cy = sum(a * b for a, b in zip(d, fr["sketch_y"]))
        pcirc, pc2d = circle(front, cx, cy, 0.05)
        face = faces_of(arc_cm.Body)[0]
        for curve_name, curve in (("Curve", curves(pcirc)[0]), ("Circle2d", pc2d), ("Profile", pcirc)):
            for direction in (6, part.igRight, part.igLeft):  # 6 = igBoth (doc example)
                n1 = doc.Constructions.Count
                res = attempt(P, f"curve={curve_name} dir={direction}",
                              lambda: doc.Constructions.ProjectCurves.Add(curve, face, front, direction, 82))
                if res is not None:
                    new = newest_cons(n1)
                    P["range_mm"] = mm_range(new.Body) if new is not None else None
                    P["expected"] = "x -50..50, z 150..250, y -1050..-1048.65"
                    break
            if "range_mm" in P or stop["flag"]:
                break
        log["P_project"] = P
        se_doc.fit_view(doc)

        # ---- K: keypoint curve through 4 space points
        K: dict = {}
        flat = [c / 1000 for p in ((-300, 3000, 0), (-100, 3050, 100), (100, 3000, 200), (300, 3050, 300)) for c in p]
        for name, edges_arg, kpt in (("edges [None]*4, kptypes [0]*4", [None] * 4, [0] * 4),
                                     ("edges [None]*4, kptypes [1]*4", [None] * 4, [1] * 4),
                                     ("edges [], kptypes []", [], [])):
            n1 = doc.Constructions.Count
            res = attempt(K, name, lambda: doc.Constructions.KeyPointCurves.AddEx(4, [0] * 4, edges_arg, kpt, flat, 1, 1))
            if res is not None:
                new = newest_cons(n1)
                K["range_mm"] = mm_range(new.Body) if new is not None else None
                break
            if stop["flag"]:
                break
        log["K_keypoint"] = K
        se_doc.fit_view(doc)
    with quiet_alerts(app):
        doc.Save()
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()
