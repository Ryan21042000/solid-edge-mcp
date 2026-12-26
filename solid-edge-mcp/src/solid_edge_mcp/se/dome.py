"""dome_face, soft_block: crowned faces and padded blocks (gotchas G92, G93).

The body is cut with the crown's surface: the middle of the face stays where it is, its edges drop. [LIVE 2026-12-25] Replace
Face would take the surface too, but Solid Edge applies it later, and in two of six trials ALL bodies of the part were gone
after that (every Body call E_FAIL): not used."""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from . import crown, nurbs, padding, part, shape_copy, shape_read
from . import spline_surface as sp
from .design import _all_boxes, _body_out, _factor, _faces
from .sheet import Sheet
from .subdivision import direction
from ..core.safety import quiet_alerts
from ..core.util import safe

REACH = 0.5                 # mm: a point counts as on the face


def _gap(d: dict, p: list[float]) -> float:
    """Distance from p to the face's surface."""
    if d["kind"] == "plane":
        return abs(sum((a - b) * n for a, b, n in zip(p, d["pt"], d["n"])))
    if d["kind"] == "cylinder":
        return abs(_radius(d, p) - d["r"])
    if d.get("nurbs"):
        return nurbs.closest(d["nurbs"], p)[3]
    return min(math.dist(p, s[0]) for s in d["samples"])


def _radius(d: dict, p: list[float]) -> float:
    q = [a - b for a, b in zip(p, d["base"])]
    t = sum(a * b for a, b in zip(q, d["axis"]))
    return math.dist(q, [t * a for a in d["axis"]])


def face_at(m: Any, p: list[float]) -> tuple[Any, dict]:
    """(face, its numbers) at a point: judged by the surface itself, not by the face's box."""
    best = None
    for i, fc in enumerate(_faces(m)):
        lo, hi = ([v * 1000 for v in r] for r in fc.GetRange([0.0] * 3, [0.0] * 3)[:2])
        if any(a - REACH > x or x > b + REACH for a, x, b in zip(lo, p, hi)):
            continue
        d = shape_read._face(fc, i)
        g = _gap(d, p)
        if g <= REACH and (best is None or (round(g, 2), math.dist(lo, hi)) < best[0]):
            best = ((round(g, 2), math.dist(lo, hi)), fc, d)
    if best is None:
        raise ValueError(f"No face of '{safe(lambda: m.BodyName)}' at {[round(v, 2) for v in p]} mm. Give a point on the face.")
    return best[1], best[2]


def _outer(fc: Any) -> list[Any]:
    """The edges of the face's outer loop."""
    lp = next(lp for lp in (fc.Loops.Item(i) for i in range(1, fc.Loops.Count + 1)) if lp.IsOuterLoop)
    return [lp.Edges.Item(i) for i in range(1, lp.Edges.Count + 1)]


def _outline(fc: Any) -> list[list[list[float]]]:
    """... as polylines."""
    return [x["pts"] for x in (safe(lambda e=e: shape_read._edge(e, 0)) for e in _outer(fc)) if x]


def _above(m: Any, d: dict, outline: list) -> float:
    """How far the body reaches past the face (mm): the cut would take that off as well."""
    es = m.Body.Edges(1)
    lines = [safe(lambda i=i: shape_read._edge(es.Item(i), 0)["pts"]) or [] for i in range(1, es.Count + 1)]
    pts = [p for ln in lines for p in ln]
    if d["kind"] == "plane":
        return max(sum((a - b) * n for a, b, n in zip(p, d["pt"], d["n"])) for p in pts)
    if d["kind"] == "other":                                 # only what stands over the surface itself
        sheet, q = Sheet(d, outline), np.array(pts)
        u, v, _ = nurbs.project(d["nurbs"], q)
        (a, b), (c, e) = ((k[0], k[-1]) for k in (d["nurbs"]["ku"], d["nurbs"]["kv"]))
        over = (u > a + 1e-6 * (b - a)) & (u < b - 1e-6 * (b - a)) & (v > c + 1e-6 * (e - c)) & (v < e - 1e-6 * (e - c))
        uv = sheet.uv(q)
        return float(max((((q - sheet.at(uv)[0]) * sheet.out(uv)).sum(1))[over], default=0.0))
    out = 1 if _radius(d, [a + b for a, b in zip(d["pt"], d["n"])]) > d["r"] else -1
    return max(out * (_radius(d, p) - d["r"]) for p in pts)


def _cut(doc: Any, name: str, s: dict, out: Any) -> None:
    """Take off what lies past the surface, on its side towards `out` (a direction, or a function: point -> direction)."""
    feat = sp.make(doc, s)
    try:
        cm = doc.Constructions.Item(doc.Constructions.Count)
        fc = feat.Faces(1).Item(1)
        mid = [0.5 * sum(q) for q in zip(*fc.GetParamRange([0.0] * 2, [0.0] * 2)[:2])]
        n = shape_read._triples(fc.GetNormal(1, mid, [0.0] * 3))[0]
        if callable(out):
            out = out([v * 1000 for v in shape_read._triples(fc.GetPointAtParam(1, mid, [0.0] * 3))[0]])
        side = 1 if sum(a * b for a, b in zip(n, out)) > 0 else 2
        m = part._model_named(doc, name)
        m.Subtracts.Add(1, [m.Body], 1, [cm.Body], [side], 0, 0)
    finally:
        safe(lambda: feat.Delete())                          # nothing stays linked to it


def untouched(m: Any, v0: float) -> bool:
    """Did a cut leave the body as it was? [LIVE 2026-12-26] Body.Volume is approximate on crowned bodies (a cut that took 7 in3 off a
    long seat read 5 in3 MORE), but the same to the last digit for a body that didn't change."""
    return abs(part.body_volume(m.Body) - v0) < 1e-12


def _seamless(fc: Any) -> bool:
    """Does the face run smoothly into all its neighbours (a body from a subdivision cage)? Then it has no edges that could drop."""
    turns = [safe(lambda e=e: _turn(e)) for e in _outer(fc)]
    return bool(turns) and all(t is not None and t < 2.0 for t in turns)


def crown_face(doc: Any, body: str, p: list[float], height: float, edge: Any = 0.0) -> dict:
    """One crown (mm): {"peak", "kind"}."""
    m = part._model_named(doc, body)
    name = m.BodyName
    fc, d = face_at(m, p)
    if d["kind"] == "other" and _seamless(fc):
        raise ValueError(f"The face at {[round(v, 1) for v in p]} runs smoothly into the faces around it: there are no edges that could drop. "
                         "A body from a subdivision cage: reshape its cage (subd_move, subd_place).")
    lines = _outline(fc)
    c = crown.over(d, lines, height, edge)
    over = _above(m, d, lines)
    if over > 0.05:
        raise ValueError(f"'{name}' reaches {over:.1f} mm past the face at {[round(v, 1) for v in p]}: a crown there would cut that "
                         "off. Make this piece as its own body, crown it, then union.")
    v0 = part.body_volume(m.Body)
    _cut(doc, name, c["surface"], c["out"])
    m = part._model_named(doc, name)
    if untouched(m, v0) or face_at(m, c["peak"])[1]["kind"] != "other":
        raise RuntimeError(f"The crown at {[round(v, 1) for v in p]} took nothing off: check with capture_view.")
    return {"peak": c["peak"], "kind": d["kind"]}


def rim(m: Any, peak: list[float]) -> list[list[float]]:
    """A point in the middle of every edge around the crowned face with this top: what add_round(near=...) wants."""
    return [ln[len(ln) // 2] if len(ln) > 2 else [(a + b) / 2 for a, b in zip(*ln)] for ln in _outline(face_at(m, peak)[0])]


def dome_face(doc: Any, body: str, at: list, height: float, edge: Any = 0.0, units: str = "mm") -> dict:
    part._require_sync(doc)
    f = _factor(units)
    points = [at] if at and not isinstance(at[0], (list, tuple)) else list(at or [])
    if not points or any(len(p) != 3 for p in points):
        raise ValueError("at must be a point [x, y, z] on the face, or a list of such points.")
    if not height > 0:
        raise ValueError("height must be > 0: how far the edges drop below the middle.")
    edge = crown.edge_of(edge, f)
    name = part._model_named(doc, body).BodyName
    before = _all_boxes(doc)
    done = [crown_face(doc, name, [float(v) * f for v in p], height * f, edge) for p in points]
    after = _all_boxes(doc)
    m = part._model_named(doc, name)
    others = [n for n in before if n != name and (n not in after or abs(before[n][2] - after[n][2]) > 0.5)]
    out = lambda p: [round(v / f, 4) for v in p]
    return {"document": doc.FullName, "body": name, "units": units,
            "crowns": [{"face": d["kind"], "peak": out(d["peak"])} for d in done],
            "edges": [out(p) for d in done for p in rim(m, d["peak"])],
            "before": _body_out(name, before[name], f), "after": _body_out(name, after[name], f),
            "other_bodies_changed": others, "check": "MISMATCH" if others else "ok"}


# ---- padded blocks ----------------------------------------------------------------
def _turn(e: Any) -> float | None:
    """deg between the two faces of an edge at its middle: 0 = they run into each other."""
    lo, hi = e.GetParamExtents()
    p = shape_read._triples(e.GetPointAtParam(1, [(lo + hi) / 2], [0.0] * 3))[0]
    ns = [shape_read._triples(f.GetNormal(1, _param(f, p), [0.0] * 3))[0] for f in e.GetFaces(0, [None])[1]]
    return math.degrees(math.acos(max(-1.0, min(1.0, sum(a * b for a, b in zip(*ns)))))) if len(ns) == 2 else None


def _param(f: Any, p: Any) -> list[float]:
    """The face's parameters at a point on it (m)."""
    try:
        uv = list(f.GetParamAtPoint(1, list(p), [0.0] * 2, [0.0], [0.0] * 2, [0])[-2])
        if math.dist(shape_read._triples(f.GetPointAtParam(1, uv, [0.0] * 3))[0], p) > 5e-5:
            raise ValueError("another place")                # on faces that close in a ring it can be the opposite side
        return uv
    except Exception:  # noqa: BLE001 - E_FAIL on faces made by a round between crowned faces: look for the point instead
        low, high = f.GetParamRange([0.0] * 2, [0.0] * 2)[:2]
        lo, hi, n = low, high, 9
        for _ in range(5):
            g = [[a + (b - a) * k / (n - 1) for a, b, k in zip(lo, hi, (i, j))] for i in range(n) for j in range(n)]
            q = shape_read._triples(f.GetPointAtParam(n * n, [x for uv in g for x in uv], [0.0] * (3 * n * n)))
            best = min(zip(g, q), key=lambda x: math.dist(x[1], p))[0]
            step = [(b - a) / (n - 1) for a, b in zip(lo, hi)]
            lo, hi = ([max(a, x - s) for a, x, s in zip(low, best, step)], [min(b, x + s) for b, x, s in zip(high, best, step)])
        return best


def _edges_now(doc: Any, name: str) -> list[dict]:
    """The edges the body has now: {"e", "ends", "mid"} (mm)."""
    es, out = part._model_named(doc, name).Body.Edges(1), []
    for i in range(1, es.Count + 1):
        e = es.Item(i)
        q = safe(lambda e=e: _three(e))
        if q:
            out.append({"e": e, "ends": (q[0], q[2]), "mid": q[1]})
    return out


def _three(e: Any) -> list[list[float]]:
    """Start, middle and end of an edge (mm)."""
    lo, hi = e.GetParamExtents()
    return [[v * 1000 for v in p] for p in shape_read._triples(e.GetPointAtParam(3, [lo, (lo + hi) / 2, hi], [0.0] * 9))]


def _sharp(x: dict) -> bool:
    if "turn" not in x:
        x["turn"] = safe(lambda: _turn(x["e"])) or 0.0
    return x["turn"] > 3


def _on(p: list[float], line: list[list[float]]) -> bool:
    return any(part._gap_to(p, a, b) < 0.1 for a, b in zip(line, line[1:]))


def _touch(a: dict, b: dict) -> bool:
    return any(math.dist(p, q) < 0.05 for p in a["ends"] for q in b["ends"])


def round_edges(doc: Any, name: str, todo: list[tuple[float, list, str]]) -> tuple[list[str], int]:
    """Round the planned edges (radius or 0 = stays sharp, the sharp edge as points, its name), the largest radius first: [what
    stayed sharp], how many sharp edges nobody planned. [LIVE 2026-12-25] Smaller first, or several radii in one call: Solid Edge refuses. A larger
    round ends in new sharp arcs on the faces beside it: they belong to the next smaller round that reaches them. A call can
    also leave some of its edges out without an error, so every edge is looked at again."""
    lost, now = [], _edges_now(doc, name)
    for r in sorted({x[0] for x in todo if x[0]}, reverse=True):
        mine = [x for x in todo if x[0] == r]
        for go in ("all", "the rest", "one by one"):
            pick = [e for e in now if any(_on(e["mid"], x[1]) for x in mine)]
            if not pick:
                break
            free, grow = [e for e in now if not any(_on(e["mid"], x[1]) for x in todo)], pick
            while grow:
                grow = [e for e in free if any(_touch(e, q) for q in grow) and _sharp(e)]
                free = [e for e in free if not any(e is g for g in grow)]
                pick = pick + grow
            for es in ([pick] if go != "one by one" else [[e] for e in pick]):
                with quiet_alerts(doc.Application):
                    safe(lambda es=es: part._model_named(doc, name).Rounds.Add(len(es), [e["e"] for e in es], [r / 1000] * len(es)))
            now = _edges_now(doc, name)
        lost += [x[2] for x in mine if any(_on(e["mid"], x[1]) for e in now)]
    return lost, sum(1 for e in now if not any(_on(e["mid"], x[1]) for x in todo) and _sharp(e))


def round_rim(doc: Any, name: str, peak: list[float], sides: list[tuple[float, list, str]]) -> None:
    """One round all the way around a face, its radius changing along the corners between two sides (radius, line, name). [LIVE
    2026-12-25] Works with corner rounds smaller than the rim's radius too, where a round of its own for each radius leaves
    sharp mitres. Nothing happens when Solid Edge refuses: round_edges takes over."""
    m = part._model_named(doc, name)
    fc = face_at(m, peak)[0]
    lp = next(lp for lp in (fc.Loops.Item(i) for i in range(1, fc.Loops.Count + 1)) if lp.IsOuterLoop)
    es, verts, radii, seen = [lp.Edges.Item(i) for i in range(1, lp.Edges.Count + 1)], [], [], []
    for e in es:
        q = _three(e)
        for v, p in ((e.StartVertex, q[0]), (e.EndVertex, q[2])):
            rs = [r for r, line, _ in sides if _on(p, line)]
            if rs and not any(math.dist(p, s) < 0.01 for s in seen):
                seen.append(p)
                verts.append(v)
                radii.append(sum(rs) / len(rs) / 1000)
    with quiet_alerts(doc.Application):
        if len(set(radii)) == 1:
            m.Rounds.Add(len(es), es, [radii[0]] * len(es))
        else:
            m.Blends.AddVariable(len(es), es, len(verts), verts, radii, False, False, False, False)


def soft_block(doc: Any, name: str, corner: list, size: Any, outline: list | None = None, u_dir: Any = "x", v_dir: Any = "y",
               bow: Any = 0.0, end_height: float | None = None, units: str = "mm", **crowns: Any) -> dict:
    part._require_sync(doc)
    f = _factor(units)
    mm = lambda v: [float(x or 0) * f for x in v] if isinstance(v, (list, tuple)) else float(v or 0) * f                  # noqa: E731
    pts, height = padding.outline_of(mm(size), [[*mm(p[:2]), *p[2:]] for p in outline] if outline else None, mm(bow))
    pl = padding.plan(pts, height, None if end_height is None else mm(end_height), **{k: crown.edge_of(v, f) if k == "edge" else mm(v) for k, v in crowns.items()})
    if len(corner or []) != 3:
        raise ValueError("corner must be a point [x, y, z].")
    o, u, v = mm(corner), direction(u_dir), direction(v_dir)
    k = sum(a * b for a, b in zip(u, v))
    v = [b - k * a for a, b in zip(u, v)]
    lv = math.sqrt(sum(x * x for x in v))
    if lv < 0.05:
        raise ValueError("u_dir and v_dir must point different ways.")
    v = [x / lv for x in v]
    w = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
    turned = [list(r) for r in zip(u, v, w)]
    way = lambda d: [sum(a * b for a, b in zip(r, d)) for r in turned]                                               # noqa: E731
    place = lambda p: [a + b for a, b in zip(way(p), o)]                                                            # noqa: E731
    before, marks = _all_boxes(doc), shape_copy.marks()
    with part.only_new(doc):
        part.add_body(doc, name)
        step = "the block"
        try:
            sk = part.sketch_from_points(doc, part.add_plane_at(doc, o, w, u)["plane_id"], pl["outline"])
            part.extrude(doc, sk["profile_id"], pl["height"], "normal", "add")
            if pl["wedge"]:
                step = "the slanting top"
                us = [p[0] for s in padding.sides_of(pts) for p in padding._dense(s)]
                pid = part.add_plane_at(doc, place([min(us) - 1, 0, 0]), u, v)["plane_id"]
                sk = part.sketch_from_points(doc, pid, pl["wedge"])
                part.extrude(doc, sk["profile_id"], max(us) - min(us) + 2, "normal", "cut", cut_bodies=[name])
            for c in pl["crowns"]:
                step = f"the dome on side {c['on']}" if isinstance(c["on"], int) else f"the dome on the {c['on']}"
                v0 = part.body_volume(part._model_named(doc, name).Body)
                _cut(doc, name, nurbs.transform(c["surface"], turned, o), way(c["out"]))
                if untouched(part._model_named(doc, name), v0):
                    raise RuntimeError("it took nothing off")
        except Exception as e:
            shape_copy.close_pending(doc)
            left = shape_copy.remove(doc, [name])
            shape_copy.tidy(doc, marks)
            raise RuntimeError(f"Solid Edge refused {step} ({f'{e}'[:200]}). " + (f"The unfinished body '{name}' is still there." if left
                               else "Nothing was left behind.")) from e
        label = {"corner": "corner {}", "top": "top edge of side {}", "bottom": "bottom edge of side {}"}
        todo = {k: [(e["r"], [place(p) for p in e["line"]], label[k].format(e["side"])) for e in pl["edges"] if e["on"] == k] for k in label}
        lost, sharp = _rounds(doc, name, todo, {x["on"]: place(x["peak"]) for x in pl["faces"]})
    shape_copy.tidy(doc, marks)
    after = _all_boxes(doc)
    others = [n for n in before if n not in after or abs(before[n][2] - after[n][2]) > 0.5 + 1e-6 * before[n][2]]
    problems = [f"still sharp: {x}" for x in lost] + [f"changed: {n}" for n in others]
    problems += [f"{x['on'] if isinstance(x['on'], str) else 'side ' + str(x['on'])} is not where it should be"
                 for x in pl["faces"] if not x.get("rounded_away") and not _reaches(part._model_named(doc, name), place(x["peak"]), way(x["out"]))]
    out = {"document": doc.FullName, "body": name, "units": units, "box": _body_out(name, after[name], f), "sharp_edges_left": sharp,
           "check": "LOOK" if problems else "ok"}
    if any(max(map(abs, d)) < 0.9999 for d in (u, v, w)):
        out["note"] = "A turned block: `box` is measured along x, y, z; in its own directions the sizes are the ones given."
    if problems:
        out["problems"] = problems
    return out


def _rounds(doc: Any, name: str, todo: dict[str, list], peaks: dict) -> tuple[list[str], int]:
    """All rounds of a block: the largest radius first, or the corners first where a rim needs a changing radius."""
    every = [x for k in todo for x in todo[k]]
    mixed = [k for k in ("top", "bottom") if len({x[0] for x in todo[k]}) > 1 and all(x[0] for x in todo[k]) and
             todo["corner"] and all(x[0] for x in todo["corner"])]
    if mixed:
        lost, _ = round_edges(doc, name, [(0.0, *x[1:]) if x not in todo["corner"] else x for x in every])
        for k in (() if lost else ("top", "bottom")):
            if todo[k][0][0]:
                safe(lambda k=k: round_rim(doc, name, peaks[k], todo[k]))
    return round_edges(doc, name, every)


def _reaches(m: Any, p: list[float], out: list[float]) -> bool:
    """The body ends at p, looking along `out`: inside just before it, outside just past it."""
    sh = m.Body.Shells
    test = lambda d: any(sh.Item(i).IsPointInside([(a + d * b) / 1000 for a, b in zip(p, out)]) for i in range(1, sh.Count + 1))   # noqa: E731
    return test(-0.03) and not test(0.03)
