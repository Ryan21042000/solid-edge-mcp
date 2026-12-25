"""An exact B-spline surface in a part (gotchas G88).

[LIVE 2026-12-25] Constructions.BSplineSurfaces.Add(poles m, weights, knots u, knots v, nu, nv, order u, order v, False,
False, 1) takes the numbers of any free-form face and gives the same surface back (1e-9 mm). It fails with E_FAIL in a part
that has no solid feature yet or whose last feature was a surface: a tiny block made and deleted again frees it."""
from __future__ import annotations

from typing import Any

from . import design, nurbs, part
from . import surfacing as sf


def _add(doc: Any, s: dict) -> Any:
    flat = [c / 1000 for p in s["poles"] for c in p]
    w = [float(v) for v in s["w"]] if s["w"] else [1.0] * len(s["poles"])
    return sf._first(doc.Constructions.BSplineSurfaces.Add(flat, w, list(s["ku"]), list(s["kv"]), s["nu"], s["nv"], s["ou"],
                                                           s["ov"], False, False, 1))


def _unlock(doc: Any) -> None:
    name = "SURFACE KEY"
    part.add_body(doc, name)
    sk = part.sketch_rectangle(doc, "top", 50000.0, 50000.0, 1.0, 1.0)
    part.extrude(doc, sk["profile_id"], 1.0, "normal", "add")
    if len(part._design_models(doc)) > 1:
        design.delete_body(doc, name, False)


def spline_surface(doc: Any, s: dict, extend_mm: float = 0.0) -> dict:
    n = s["nu"] * s["nv"]
    if len(s["poles"]) != n or len(s["ku"]) != s["nu"] + s["ou"] or len(s["kv"]) != s["nv"] + s["ov"] or \
            (s["w"] and len(s["w"]) != n):
        raise ValueError(f"poles must hold nu x nv = {n} points (u runs fastest), knots_u nu + order_u = {s['nu'] + s['ou']} "
                         f"values, knots_v nv + order_v = {s['nv'] + s['ov']}, weights {n} or none.")
    if extend_mm:
        s = nurbs.extend(s, extend_mm)
    n0 = doc.Constructions.Count
    try:
        feat = _add(doc, s)
    except Exception:  # noqa: BLE001 - see the module text
        _unlock(doc)
        n0 = doc.Constructions.Count
        feat = _add(doc, s)
    return sf._reg_surface(doc, feat, n0, "spline")
