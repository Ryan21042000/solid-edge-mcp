"""An exact B-spline surface in a part (gotchas G88).

[LIVE 2026-12-25] Constructions.BSplineSurfaces.Add(poles m, weights, knots u, knots v, nu, nv, order u, order v, False,
False, 1) takes the numbers of any free-form face and gives the same surface back (1e-9 mm). It fails with E_FAIL in a part
that has no solid feature yet or whose last feature was a surface: a tiny block made and deleted again frees it."""
from __future__ import annotations

from typing import Any

from . import nurbs, part
from . import surfacing as sf


def _add(doc: Any, s: dict) -> Any:
    flat = [c / 1000 for p in s["poles"] for c in p]
    w = [float(v) for v in s["w"]] if s["w"] else [1.0] * len(s["poles"])
    return sf._first(doc.Constructions.BSplineSurfaces.Add(flat, w, list(s["ku"]), list(s["kv"]), s["nu"], s["nv"], s["ou"],
                                                           s["ov"], False, False, 1))


def _unlock(doc: Any) -> None:
    part.tiny_block(doc, sf.KEY)
    sf.drop_key(doc)


def make(doc: Any, s: dict) -> Any:
    """The surface as a construction feature."""
    try:
        return _add(doc, s)
    except Exception:  # noqa: BLE001 - see the module text
        _unlock(doc)
        return _add(doc, s)


def spline_surface(doc: Any, s: dict, extend_mm: float = 0.0) -> dict:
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
    out = sf._reg_surface(doc, feat, doc.Constructions.Count - 1, "spline")
    if any(m.BodyName == sf.KEY for m in part._design_models(doc)):
        out["note"] = (f"Solid Edge makes no surface in a part without a body, so there is a 1 mm helper body '{sf.KEY}' far away. "
                       "surfaces_to_solid removes it; else delete_body it once the part has another body.")
    return out
