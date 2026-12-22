"""Inspect > Measure (2026-12-13, explore/measure_spike.py, read-only; G69).
- PartDocument.MinimumDistance(e1, e2, Point1=[0]*3, Point2=[0]*3) -> (dist m, p1, p2) for two bodies or two faces
  (out-params by KEYWORD; positional lists -> TypeError). MeasureDistance -> E_INVALIDARG (not used).
- Face.Area (m2); Edge.GetParamExtents() -> (t0, t1), Edge.GetLengthAtParam(t0, t1) -> length m;
  Edge.GetEndPoints([0]*3, [0]*3).
"""
from __future__ import annotations

import math
from typing import Any

from . import part
from .design import _factor, _faces
from .faces import _faces_for, _kind, _mid
from ..core.util import safe

WHAT = ("distance", "angle", "area", "length")


def _r(v_mm: float, f: float) -> float:
    return round(v_mm / f, 4)


def _element(doc: Any, spec: dict, f: float, units: str, who: str) -> tuple[str, Any, str]:
    """('point', [x, y, z] m, desc) / ('body', Body, desc) / ('face', [faces], desc)."""
    if not isinstance(spec, dict):
        raise ValueError(f"{who}: give {{\"point\": [x, y, z]}}, {{\"body\": NAME}} or {{\"body\": NAME, \"side\" / "
                         "\"at\": ...}} (a face).")
    if "point" in spec:
        pt = [float(v) * f / 1000 for v in spec["point"]]
        return "point", pt, f"point {spec['point']}"
    m = part._model_named(doc, spec.get("body", ""))
    name = safe(lambda: m.BodyName)
    if spec.get("side") is None and spec.get("at") is None:
        return "body", m.Body, f"body {name}"
    faces = _faces_for(m, spec.get("side"), spec.get("at"), f, units, who)
    return "face", faces, f"{name} face(s) at {spec.get('side') or spec.get('at')}"


def _min_dist(doc: Any, e1: Any, e2: Any) -> tuple[float, list[float], list[float]]:
    r = doc.MinimumDistance(e1, e2, Point1=[0.0] * 3, Point2=[0.0] * 3)
    return float(r[0]), [float(v) for v in r[1]], [float(v) for v in r[2]]


def _edge_at(m: Any, p_mm: list[float], tol_mm: float = 0.05) -> Any:
    es = m.Body.Edges(1)
    best = None
    for i in range(1, es.Count + 1):
        e = es.Item(i)
        r = safe(lambda e=e: e.GetRange([0.0] * 3, [0.0] * 3))
        if not r:
            continue
        lo, hi = [v * 1000 for v in r[0]], [v * 1000 for v in r[1]]
        gap = math.sqrt(sum(max(lo[k] - p_mm[k], 0.0, p_mm[k] - hi[k]) ** 2 for k in range(3)))
        if gap <= tol_mm:
            d = math.dist(lo, hi)
            if best is None or d < best[0]:
                best = (d, e)
    if best is None:
        raise ValueError(f"No edge at {p_mm} mm: the point must lie ON the edge (exact coordinates from list_bodies).")
    return best[1]


def measure(doc: Any, what: str, a: dict, b: dict | None = None, units: str = "mm") -> dict:
    f = _factor(units)
    w = (what or "").strip().lower()
    if w not in WHAT:
        raise ValueError(f"what must be one of {WHAT}.")
    out: dict[str, Any] = {"document": doc.FullName, "what": w, "units": units}
    if w == "distance":
        if b is None:
            raise ValueError("distance needs a and b.")
        ka, ea, da = _element(doc, a, f, units, "measure a")
        kb, eb, db = _element(doc, b, f, units, "measure b")
        if ka == "point" and kb == "point":
            p1, p2 = ea, eb
            dist = math.dist(p1, p2)
        elif "point" in (ka, kb):
            raise ValueError("distance from a point to a body / face is not possible. Name the face at that point instead: "
                             "{\"body\": NAME, \"side\": \"+z\"} or {\"body\": NAME, \"at\": [x, y, z]} (a point ON the face); or "
                             "give a point for both a and b.")
        else:
            best = None
            for x in (ea if ka == "face" else [ea]):
                for y in (eb if kb == "face" else [eb]):
                    r = _min_dist(doc, x, y)
                    if best is None or r[0] < best[0]:
                        best = r
            dist, p1, p2 = best
        d = [(q - p) * 1000 for p, q in zip(p1, p2)]
        out.update({"a": da, "b": db, "distance": _r(dist * 1000, f), "dx_dy_dz": [_r(v, f) for v in d],
                    "from_point": [_r(v * 1000, f) for v in p1], "to_point": [_r(v * 1000, f) for v in p2]})
        if dist == 0:
            out["note"] = "0 = they touch or overlap (check_design reports overlaps)."
        return out
    if w == "angle":
        if b is None:
            raise ValueError("angle needs a and b (two flat faces).")
        _, fa, da = _element(doc, a, f, units, "measure a")
        _, fb, db = _element(doc, b, f, units, "measure b")
        if not isinstance(fa, list) or not isinstance(fb, list) or _kind(fa[0]) != "plane" or _kind(fb[0]) != "plane":
            raise ValueError("angle works between two FLAT faces (body + side / at).")
        na, nb = _mid(fa[0])[1], _mid(fb[0])[1]
        c = max(-1.0, min(1.0, sum(x * y for x, y in zip(na, nb))))
        between_normals = math.degrees(math.acos(c))
        out.update({"a": da, "b": db, "angle_between_normals_deg": round(between_normals, 4),
                    "angle_between_planes_deg": round(min(between_normals, 180 - between_normals), 4)})
        return out
    if w == "area":
        k, e, da = _element(doc, a, f, units, "measure a")
        if k == "point":
            raise ValueError("area: give a body (total surface) or body + side / at (faces).")
        faces = e if k == "face" else _faces(part._model_named(doc, a["body"]))
        area_mm2 = sum(float(fc.Area) for fc in faces) * 1e6
        out.update({"a": da, "faces": len(faces), f"area_{units}2": round(area_mm2 / (f * f), 4)})
        return out
    # length of an edge at a point
    if "at" not in a or "body" not in a:
        raise ValueError("length: a = {\"body\": NAME, \"at\": [x, y, z]} (a point on the edge).")
    m = part._model_named(doc, a["body"])
    e = _edge_at(m, [float(v) * f for v in a["at"]])
    t0, t1 = e.GetParamExtents()
    length = float(e.GetLengthAtParam(t0, t1)) * 1000
    ends = safe(lambda: e.GetEndPoints([0.0] * 3, [0.0] * 3))
    out.update({"a": f"edge of {safe(lambda: m.BodyName)} at {a['at']}", "length": _r(length, f)})
    if ends:
        out["end_points"] = [[_r(v * 1000, f) for v in pnt] for pnt in ends]
    return out
