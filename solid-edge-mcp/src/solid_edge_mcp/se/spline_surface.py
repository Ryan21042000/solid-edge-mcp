"""An exact B-spline surface in a part (gotchas G88).

[LIVE 2026-12-25] Constructions.BSplineSurfaces.Add(poles m, weights, knots u, knots v, nu, nv, order u, order v, False,
False, 1) takes the numbers of any free-form face and gives the same surface back (1e-9 mm). It fails with E_FAIL in a part
that has no solid feature yet or after another surface, cuts and moves in between or not. Any extrusion frees it: a 0.2 mm pin
inside a body that is there already changes nothing, leaves nothing in PathFinder and takes 0.1 s; a tiny block made and
deleted again (the only way in an empty part) takes 0.4 s and more with every body.
More than about 255 poles in one direction: E_FAIL, and after a few tries Solid Edge is gone (heap corruption, 2026-12-25). So
MOST is checked before the call."""
from __future__ import annotations

from typing import Any

from . import nurbs, part, shape_read
from . import surfacing as sf
from ..core.util import safe

MOST = 250                  # poles in one direction


def _add(doc: Any, s: dict) -> Any:
    if max(s["nu"], s["nv"]) > MOST:
        raise ValueError(f"the surface has {s['nu']} x {s['nv']} poles: Solid Edge takes at most {MOST} in one direction. Split it or use "
                         "fewer points.")
    flat = [c / 1000 for p in s["poles"] for c in p]
    w = [float(v) for v in s["w"]] if s["w"] else [1.0] * len(s["poles"])
    return sf._first(doc.Constructions.BSplineSurfaces.Add(flat, w, list(s["ku"]), list(s["kv"]), s["nu"], s["nv"], s["ou"],
                                                           s["ov"], False, False, 1))


def _core(m: Any) -> list[float] | None:
    """A point (m) with solid material all around it."""
    sh = m.Body.Shells
    shells = [sh.Item(i) for i in range(1, sh.Count + 1)]
    solid, hollow = [s for s in shells if not s.IsVoid], [s for s in shells if s.IsVoid]
    fs = m.Body.Faces(1)
    for i in range(1, min(fs.Count, 12) + 1):
        f = fs.Item(i)
        mid = [0.5 * sum(q) for q in zip(*f.GetParamRange([0.0] * 2, [0.0] * 2)[:2])]
        p, n = (shape_read._triples(x)[0] for x in (f.GetPointAtParam(1, mid, [0.0] * 3), f.GetNormal(1, mid, [0.0] * 3)))
        for deep, wide in ((2e-3, 4e-4), (5e-4, 3e-4)):      # the second one fits into the 1 mm helper block too
            q = [a - deep * b for a, b in zip(p, n)]
            near = [q] + [[c + (d if j == k else 0.0) for j, c in enumerate(q)] for k in range(3) for d in (wide, -wide)]
            if any(all(s.IsPointInside(x) for x in near) for s in solid) and not any(s.IsPointInside(q) for s in hollow):
                return q
    return None


def _unlock(doc: Any) -> None:
    if doc.FullName not in part._PENDING_BODY:
        for m in part._design_models(doc) or part._design_models(doc, every=True):
            q = safe(lambda m=m: _core(m))
            if q:
                m.ActivateBody()
                prof = doc.ProfileSets.Add().Profiles.Add(part.resolve_plane(doc, "top", (q[2] - 1e-4) * 1000)[0])
                o = prof.Convert2DCoordinate(0.0, 0.0)
                prof.Circles2d.AddByCenterRadius(q[0] - o[0], q[1] - o[1], 2e-4)
                prof.End(1)
                safe(lambda: setattr(prof, "Visible", False))
                doc.Models.AddFiniteExtrudedProtrusion(1, [prof], part.SIDES["normal"], 2e-4)
                return
    part.tiny_block(doc, sf.KEY)
    sf.drop_key(doc)


def make(doc: Any, s: dict) -> Any:
    """The surface as a construction feature."""
    try:
        return _add(doc, s)
    except ValueError:
        raise
    except Exception:  # noqa: BLE001 - see the module text
        _unlock(doc)
        return _add(doc, s)


def spline_surface(doc: Any, s: dict, extend_mm: float = 0.0, kind: str = "spline") -> dict:
    n = s["nu"] * s["nv"]
    if len(s["poles"]) != n or len(s["ku"]) != s["nu"] + s["ou"] or len(s["kv"]) != s["nv"] + s["ov"] or \
            (s["w"] and len(s["w"]) != n):
        raise ValueError(f"poles must hold nu x nv = {n} points (u runs fastest), knots_u nu + order_u = {s['nu'] + s['ou']} "
                         f"values, knots_v nv + order_v = {s['nv'] + s['ov']}, weights {n} or none.")
    s = nurbs.clamp(s)                                       # knots running past the seam of a closed surface: E_FAIL
    if extend_mm:
        around, along = nurbs.closed(s)
        s = nurbs.extend(s, (0.0 if around else extend_mm,) * 2 + (0.0 if along else extend_mm,) * 2)
    feat = make(doc, s)
    out = sf._reg_surface(doc, feat, doc.Constructions.Count - 1, kind)
    if any(m.BodyName == sf.KEY for m in part._design_models(doc, every=True)):
        out["note"] = (f"Solid Edge makes no surface in a part without a body, so there is a 1 mm helper body '{sf.KEY}' far away. "
                       "surfaces_to_solid removes it; else delete_body it once the part has another body.")
    return out
