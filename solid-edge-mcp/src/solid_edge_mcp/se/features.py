"""Solid features (2026-12-13, explore/feat_spike.py, offline scratch; G72): slot, groove (Lip), variable round.
- Slots.AddSync(1, [ONE-LINE open profile], igRegularSlot 235, 0, width m, 0, 0, igFinite 13, side 1, depth m, 0,
  None, None, 0, 0, None, 0, 0): exact SQUARE-ended slot (120 x 10 x 5 = 6000 mm3); end condition 1 cuts the same.
  Side 2 -> E_NOINTERFACE, nothing. A multi-line path profile -> E_NOINTERFACE and NOTHING: one slot per segment
  (inner joints extended by half the width = square corners); round ends = a hole of the width at each path end.
- Lips.Add(n, [edges], side face, cap face, width m, height m, 2 = seLipTypeGroove): a groove along the edges of the
  cap face (type 1 = lip -> E_NOINTERFACE, nothing).
- Blends.AddVariable(1, [edge], 2, [start vertex, end vertex], [r1, r2], False x4): variable round on one edge.
- Ribs.Add -> E_FAIL with every extension / thickness / side tried (not offered).
All are deferred like G67: activate the body, add, then a zero move applies them.
"""
from __future__ import annotations

import math
from typing import Any

from . import part
from .design import _factor
from .faces import _activate, _commit, _faces_for, _result
from .measure import _edge_at
from ..core.safety import quiet_alerts
from ..core.util import safe

igRegularSlot, igFinite = 235, 13
SLOT_ENDS = {"square": 0, "round": 1}
LIP_GROOVE = 2


def _start(doc: Any, body: str) -> tuple[Any, str, dict]:
    from .faces import _start as fs
    return fs(doc, body)


def add_slot(doc: Any, body: str, path: list[list[float]], width: float, depth: float, plane: str = "z",
             at: float | None = None, ends: str = "round", units: str = "mm") -> dict:
    """A slot (a cut of constant width) along a polyline path drawn on a flat face. plane = "x" / "y" / "z": the face
    is square to that axis at model coordinate `at` (default: the body's top / +side face); path = [[a, b], ...] in
    the 2D axes of that plane (z: a = x, b = y; x: a = y, b = z; y: a = x, b = z)."""
    f = _factor(units)
    m, name, before = _start(doc, body)
    key = (plane or "z").strip().lower()
    if key not in ("x", "y", "z"):
        raise ValueError("plane must be x, y or z (the face is square to that axis).")
    ax = "xyz".index(key)
    if at is None:
        at_mm = before[name][1][ax]
    else:
        at_mm = float(at) * f
    if len(path or []) < 2:
        raise ValueError("path needs at least 2 points [a, b].")
    w, dpt = float(width) * f, float(depth) * f
    if w <= 0 or dpt <= 0:
        raise ValueError("width and depth must be > 0.")
    e = SLOT_ENDS.get((ends or "round").lower())
    if e is None:
        raise ValueError(f"ends must be one of {list(SLOT_ENDS)}.")
    rp = part._plane_at_world(doc, ax, at_mm)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    # the plane's 2D axes: read them from the plane frame so a / b map to model axes as documented
    frame = part.plane_frame(doc, rp)
    pts = [[float(v) * f for v in pnt] for pnt in path]
    # model (a, b) -> sketch (u, v): u = (P - origin) . sketch_x, v = (P - origin) . sketch_y
    axes2 = {"z": (0, 1), "x": (1, 2), "y": (0, 2)}[key]
    sx, sy, org = frame["sketch_x"], frame["sketch_y"], frame["origin_mm"]

    def to_uv(a: float, b: float) -> tuple[float, float]:
        P = [0.0, 0.0, 0.0]
        P[axes2[0]], P[axes2[1]], P[ax] = a, b, at_mm
        d = [p - o for p, o in zip(P, org)]
        return sum(x * y for x, y in zip(d, sx)) / 1000, sum(x * y for x, y in zip(d, sy)) / 1000
    # one straight slot per segment (a multi-segment path profile cuts nothing, G72); inner joints are extended by
    # half the width so the corners are cut square
    segs = []
    for i, (p0, p1) in enumerate(zip(pts, pts[1:])):
        L = math.dist(p0, p1)
        if L < 1e-6:
            raise ValueError(f"Two path points are the same: {p0}")
        u = [(q - p) / L for p, q in zip(p0, p1)]
        a0 = [p - (w / 2) * c for p, c in zip(p0, u)] if i > 0 else list(p0)
        a1 = [q + (w / 2) * c for q, c in zip(p1, u)] if i < len(pts) - 2 else list(p1)
        segs.append((a0, a1))
    err = None
    _activate(m)
    for a0, a1 in segs:
        prof = doc.ProfileSets.Add().Profiles.Add(rp)
        prof.Lines2d.AddBy2Points(*to_uv(*a0), *to_uv(*a1))
        if prof.End(0) != 0:
            safe(lambda: prof.Delete())
            raise RuntimeError("The slot path is not a valid open path.")
        try:
            with quiet_alerts(doc.Application):
                m.Slots.AddSync(1, [prof], igRegularSlot, 0, w / 1000, 0.0, 0.0, igFinite, 1, dpt / 1000, 0, None,
                                None, 0, 0.0, None, 0, 0.0)
        except Exception as ex:  # noqa: BLE001 - judged by the volume below
            err = ex
        _commit(doc, name)
        safe(lambda: setattr(prof, "Visible", False))
        m = part._model_named(doc, name)
        _activate(m)
    if e == 1:   # round ends: the slot itself ends square (any end condition), so a hole of the slot width at each end
        side = ("+" if abs(at_mm - before[name][1][ax]) < 1e-6 else "-" if abs(at_mm - before[name][0][ax]) < 1e-6
                else None)
        if side is None:
            raise ValueError("ends='round' works on the body's outer face along that axis (at = its min or max).")
        from .design import add_holes
        add_holes(doc, name, side + key, w / f, [[pts[0][0] / f, pts[0][1] / f], [pts[-1][0] / f, pts[-1][1] / f]],
                  dpt / f, False, units)
    length = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
    exp = length * w * dpt + (math.pi * (w / 2) ** 2 * dpt if e == 1 else 0.0)
    out = _result(doc, name, before, f, units, {"path_length": round(length / f, 4), "width": width, "depth": depth,
                                                 "ends": ends, "face": f"{key} = {round(at_mm / f, 4)}",
                                                 "expected_removed_mm3": round(exp, 2)}, "remove")
    if out["check"] == "ok" and abs(-out["volume_change_mm3"] - exp) > max(1.0, exp * 0.002) and len(pts) == 2:
        out["check"] = "MISMATCH"
    if out["check"] != "ok" and err is not None:
        out["error"] = str(err)[:200]
    return out


def add_groove(doc: Any, body: str, width: float, depth: float, side: str | None = None, at: list | None = None,
               units: str = "mm") -> dict:
    """A groove (Lip command, groove type) along ALL edges of one flat face: `width` in from the edge, `depth` down."""
    f = _factor(units)
    m, name, before = _start(doc, body)
    cap = _faces_for(m, side, at, f, units, "add_groove")[0]
    es = cap.Edges
    edges = [es.Item(i) for i in range(1, es.Count + 1)]
    # the side face: a face of the body through the first edge's middle that is not the cap
    from .steering import _faces_near
    p0, p1 = edges[0].GetEndPoints([0.0] * 3, [0.0] * 3)
    mid = [(a + b) / 2 * 1000 for a, b in zip(p0, p1)]
    cap_box = tuple(round(v, 7) for v in sum(cap.GetRange([0.0] * 3, [0.0] * 3), ()))
    others = [fc for fc in _faces_near(m, mid) + [x for x in _faces_for(m, None, mid, 1.0, "mm", "add_groove")]
              if tuple(round(v, 7) for v in sum(fc.GetRange([0.0] * 3, [0.0] * 3), ())) != cap_box]
    if not others:
        raise RuntimeError("Could not find the face next to the groove edge.")
    side_face = others[0]
    w, d = float(width) * f, float(depth) * f
    if w <= 0 or d <= 0:
        raise ValueError("width and depth must be > 0.")
    _activate(m)
    with quiet_alerts(doc.Application):
        m.Lips.Add(len(edges), edges, side_face, cap, w / 1000, d / 1000, LIP_GROOVE)
    _commit(doc, name)
    return _result(doc, name, before, f, units, {"edges": len(edges), "width": width, "depth": depth}, "remove")


def add_variable_round(doc: Any, body: str, at: list[float], start_radius: float, end_radius: float,
                       units: str = "mm") -> dict:
    """Round ONE edge (picked by a point on it) with a radius changing from start_radius (at the edge's start vertex,
    reported) to end_radius."""
    f = _factor(units)
    m, name, before = _start(doc, body)
    e = _edge_at(m, [float(v) * f for v in at])
    r1, r2 = float(start_radius) * f, float(end_radius) * f
    if r1 <= 0 or r2 <= 0:
        raise ValueError("radii must be > 0.")
    sv, ev = e.StartVertex, e.EndVertex
    ends = safe(lambda: e.GetEndPoints([0.0] * 3, [0.0] * 3))
    _activate(m)
    with quiet_alerts(doc.Application):
        m.Blends.AddVariable(1, [e], 2, [sv, ev], [r1 / 1000, r2 / 1000], False, False, False, False)
    _commit(doc, name)
    extra = {"start_radius": start_radius, "end_radius": end_radius}
    if ends:
        extra["start_point"] = [round(v * 1000 / f, 4) for v in ends[0]]
        extra["end_point"] = [round(v * 1000 / f, 4) for v in ends[1]]
    return _result(doc, name, before, f, units, extra, "remove")
