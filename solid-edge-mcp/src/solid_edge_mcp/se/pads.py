"""pad_face: an even layer on a face of another body, crowned and rounded, as its own body (gotchas G93).

The layer comes from Solid Edge's Thicken (its sides stand square on the face), its top is cut with the crown's surface laid
over the same face, its rims are rounded last."""
from __future__ import annotations

import math
from typing import Any

from . import crown, dome, part, shape_copy, shape_read, surfacing
from .design import _all_boxes, _body_out, _changed_bodies, _factor
from .sheet import Sheet
from ..core.safety import quiet_alerts
from ..core.util import safe

OUTWARD, BOTH, EVERY = 2, 3, 1       # Thickens.Add side; Body.Faces / Edges query
SPARE = 3.0                          # mm the wall for an inset is taller than the pad, above and below


def _line(e: Any, n: int = 129) -> list[list[float]]:
    """An edge as many points (mm)."""
    lo, hi = e.GetParamExtents()
    ts = [lo + (hi - lo) * k / (n - 1) for k in range(n)]
    return [[v * 1000 for v in p] for p in shape_read._triples(e.GetPointAtParam(n, ts, [0.0] * 3 * n))]


def _rims(m: Any, top: list[float], bottom: list[float]) -> dict[str, list]:
    """The pad's sharp edges: {"top", "bottom", "corner"}, each a list of polylines."""
    tags = {k: int(dome.face_at(m, p)[0].Tag) for k, p in (("top", top), ("bottom", bottom))}
    out: dict[str, list] = {"top": [], "bottom": [], "corner": []}
    es = m.Body.Edges(EVERY)
    for e in (es.Item(i) for i in range(1, es.Count + 1)):
        on = {int(f.Tag) for f in safe(lambda e=e: e.GetFaces(0, [None])[1]) or []}
        kind = "top" if tags["top"] in on else "bottom" if tags["bottom"] in on else "corner"
        if (safe(lambda e=e: dome._turn(e)) or 0.0) > 3:
            out[kind].append(_line(e))
    return out


def _wall(doc: Any, body: str, name: str, faces: list, thick: float) -> tuple[Any, Any]:
    """A new body: a copy of these faces of a body, thickened `thick` mm to both sides. Returns (its model, the copy)."""
    s = surfacing._first(doc.Constructions.CopySurfaces.Add(len(faces), faces, False, False))
    try:
        fs = s.Faces(EVERY)
        part.add_body(doc, name)                             # a model fetched before the last new body gives E_NOINTERFACE
        part._model_named(doc, body).Thickens.Add(BOTH, 2 * thick / 1000, fs.Count, [fs.Item(i) for i in range(1, fs.Count + 1)])
        part._PENDING_BODY.pop(doc.FullName, None)
    except Exception:
        shape_copy.close_pending(doc)
        safe(lambda: s.Delete())
        raise
    return part._model_named(doc, name), s


def _move_in(doc: Any, name: str, base: str, fc: Any, at: list[float], way: list[float], tall: float, by: float) -> None:
    """The pad's sides `by` mm inwards; at, way: a point on the face and the direction out of it. FaceOffsets and OffsetSurfaces
    refuse every call (G93), so: the sides of a layer that reaches `tall` mm to both sides of the face, copied, thickened by
    `by` to both sides, are taken off the pad."""
    names, copies = [shape_copy.HELPER + " 1", shape_copy.HELPER + " 2"], []
    try:
        layer, s = _wall(doc, base, names[0], [fc], tall)
        copies.append(s)
        ends = {int(dome.face_at(layer, [a + s * tall * b for a, b in zip(at, way)])[0].Tag) for s in (1, -1)}
        fs = layer.Body.Faces(EVERY)
        ring, s = _wall(doc, names[0], names[1], [x for x in (fs.Item(i) for i in range(1, fs.Count + 1)) if int(x.Tag) not in ends], by)
        copies.append(s)
        pad = part._model_named(doc, name)
        v0 = part.body_volume(pad.Body)
        pad.Subtracts.Add(1, [pad.Body], 1, [ring.Body], [0], 1, 0)
        if part.body_volume(part._model_named(doc, name).Body) >= v0 - 1e-12:
            raise RuntimeError("it took nothing off")
    finally:
        shape_copy.remove(doc, names)
        for s in copies:
            safe(lambda s=s: s.Delete())


def pad_face(doc: Any, body: str, at: list, name: str, thickness: float, height: float = 0.0, edge: Any = 0.0, inset: float = 0.0,
             round_top: float = 0.0, round_bottom: float = 0.0, round_corners: float = 0.0, units: str = "mm") -> dict:
    """height: how far the top's outline lies under its middle (the crown)."""
    part._require_sync(doc)
    f = _factor(units)
    if len(at or []) != 3:
        raise ValueError("at must be a point [x, y, z] on the face.")
    t, h, by, *radii = (float(v or 0) * f for v in (thickness, height, inset, round_top, round_bottom, round_corners))
    e = crown.edge_of(edge, f)
    if not all(math.isfinite(v) for v in (t, h, by, *radii)) or t <= 0 or min(h, by, *radii) < 0:
        raise ValueError("thickness must be > 0, everything else 0 or more.")
    if h >= t:
        raise ValueError("the crown must be lower than the thickness: at the outline nothing would be left.")
    if radii[0] + radii[1] > t - h + 1e-6:                   # Solid Edge would do it and eat into the sides
        raise ValueError(f"round_top + round_bottom = {(radii[0] + radii[1]) / f:.4g} {units}, but the pad is only {(t - h) / f:.4g} "
                         "high along its outline (thickness - crown): use smaller rounds or a lower crown.")
    m = part._model_named(doc, body)
    base = m.BodyName
    fc, d = dome.face_at(m, [float(v) * f for v in at])
    lines = [_line(x) for x in _edges_of(fc)]
    sheet = Sheet(d, lines)
    q = sheet.uv([[float(v) * f for v in at]])
    foot, way = sheet.at(q)[0][0].tolist(), sheet.out(q)[0].tolist()
    near = min(math.dist(foot, p) for ln in lines for p in ln)
    if by and near < by + 1:
        raise ValueError(f"`at` is only {near / f:.4g} {units} from the face's edge, the inset is {inset:g}: give a point further inside.")
    c = crown.over(d, lines, h, e, lift=t) if h and not by else None     # refuses what can't be before anything is made
    before, marks = _all_boxes(doc), shape_copy.marks()
    part.add_body(doc, name)
    step = "the layer"
    try:
        with quiet_alerts(doc.Application):
            m.Thickens.Add(OUTWARD, (t + (1.0 if h else 0.0)) / 1000, 1, [fc])
        part._PENDING_BODY.pop(doc.FullName, None)
        if by:
            step = "the inset, which must be smaller than the tightest curve of the outline"
            _move_in(doc, name, base, fc, foot, way, t + SPARE, by)
            step = "the crown"
            low = dome.face_at(part._model_named(doc, name), foot)[0]
            c = crown.over(d, [_line(x) for x in _edges_of(low)], h, e, lift=t) if h else None
        if h:
            step = "the crown"
            v0 = part.body_volume(part._model_named(doc, name).Body)
            dome._cut(doc, name, c["surface"], c["out"])
            if part.body_volume(part._model_named(doc, name).Body) >= v0 - 1e-12:
                raise RuntimeError("it took nothing off")
    except Exception as x:
        shape_copy.close_pending(doc)
        left = shape_copy.remove(doc, [name])
        shape_copy.tidy(doc, marks)
        if isinstance(x, ValueError) and not left:           # refused by the plan, not by Solid Edge
            raise
        raise RuntimeError(f"Solid Edge refused {step} ({f'{x}'[:200]}). " + (f"The unfinished body '{name}' is still there." if left
                           else "Nothing was left behind.")) from x
    if c:
        way = c["out"](c["peak"])
        foot = [a - t * b for a, b in zip(c["peak"], way)]
    peak = [a + t * b for a, b in zip(foot, way)]
    rims = _rims(part._model_named(doc, name), peak, foot)
    todo = [(r, ln, f"{'upright' if k == 'corner' else k} edge at {[round(v / f, 3) for v in ln[len(ln) // 2]]}")
            for r, k in zip(radii, ("top", "bottom", "corner")) for ln in rims[k]]
    lost, sharp = dome.round_edges(doc, name, todo)
    shape_copy.tidy(doc, marks)
    after, m = _all_boxes(doc), part._model_named(doc, name)
    problems = [f"still sharp: {x}" for x in lost] + [f"changed: {n}" for n in _changed_bodies(before, after, "")]
    problems += [f"the {k} is not where it should be" for k, p, s in (("top", peak, 1), ("bottom", foot, -1))
                 if not dome._reaches(m, p, [s * v for v in way])]
    out = {"document": doc.FullName, "body": name, "on": base, "face": d["kind"], "units": units, "box": _body_out(name, after[name], f),
           "top_at": [round(v / f, 4) for v in peak], "sharp_edges_left": sharp, "check": "LOOK" if problems else "ok"}
    if problems:
        out["problems"] = problems
    return out


def _edges_of(fc: Any) -> list[Any]:
    """The edges of the face's outer loop."""
    lp = next(lp for lp in (fc.Loops.Item(i) for i in range(1, fc.Loops.Count + 1)) if lp.IsOuterLoop)
    return [lp.Edges.Item(i) for i in range(1, lp.Edges.Count + 1)]
