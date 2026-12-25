"""Flat B-spline curves (pure math, unit tested; mm): the exact outline of a wall whose section is a free curve.

A curve = {"degree", "poles": [[x, y], ...], "knots": [...] (with multiplicity), "weights": [...] | None}."""
from __future__ import annotations

import math
from typing import Any


def _span(c: dict, t: float) -> int:
    """Index i of the knot span that holds t: knots[i] <= t < knots[i + 1] (the last span at the end)."""
    k, p, n = c["knots"], c["degree"], len(c["poles"])
    if t >= k[n]:
        i = n - 1
        while k[i] == k[n] and i > p:
            i -= 1
        return i
    i = p
    while i < n - 1 and t >= k[i + 1]:
        i += 1
    return i


def _wide(c: dict) -> list[list[float]]:
    w = c.get("weights") or [1.0] * len(c["poles"])
    return [[p[0] * a, p[1] * a, a] for p, a in zip(c["poles"], w)]


def _blossom(c: dict, ctrl: list, span: int, args: list[float]) -> list[float]:
    """The polynomial of one span with a separate parameter for every degree (gives points and new poles)."""
    p, k = c["degree"], c["knots"]
    d = [list(ctrl[span - p + j]) for j in range(p + 1)]
    for r in range(1, p + 1):
        for j in range(p, r - 1, -1):
            i = span - p + j
            a = (args[r - 1] - k[i]) / (k[i + p - r + 1] - k[i])
            d[j] = [(1 - a) * x + a * y for x, y in zip(d[j - 1], d[j])]
    return d[p]


def point(c: dict, t: float) -> list[float]:
    x, y, w = _blossom(c, _wide(c), _span(c, t), [t] * c["degree"])
    return [x / w, y / w]


def domain(c: dict) -> tuple[float, float]:
    return c["knots"][c["degree"]], c["knots"][len(c["poles"])]


def sample(c: dict, per_span: int = 8) -> tuple[list[float], list[list[float]]]:
    """Parameters and points along the curve, evenly inside every knot span."""
    a, b = domain(c)
    ks = sorted({k for k in c["knots"] if a <= k <= b})
    n = max(1, min(per_span, 400 // max(1, len(ks) - 1)))
    ts = [p + (q - p) * i / n for p, q in zip(ks, ks[1:]) for i in range(n)] + [b]
    return ts, [point(c, t) for t in ts]


def closest(c: dict, p: Any) -> tuple[float, float]:
    """(parameter, distance) of the curve point nearest to p."""
    ts, pts = sample(c)
    i = min(range(len(ts)), key=lambda k: math.dist(pts[k], p[:2]))
    lo, hi = ts[max(0, i - 1)], ts[min(len(ts) - 1, i + 1)]
    g = (math.sqrt(5) - 1) / 2
    for _ in range(60):
        a, b = hi - g * (hi - lo), lo + g * (hi - lo)
        if math.dist(point(c, a), p[:2]) < math.dist(point(c, b), p[:2]):
            hi = b
        else:
            lo = a
    cand = [ts[i], (lo + hi) / 2, *domain(c)]
    t = min(cand, key=lambda v: math.dist(point(c, v), p[:2]))
    return t, math.dist(point(c, t), p[:2])


def trim(c: dict, t0: float, t1: float) -> dict:
    """The part of the curve between two parameters, exactly the same curve."""
    p, ctrl = c["degree"], _wide(c)
    a, b = domain(c)
    eps = 1e-9 * (b - a)
    inner = [k for k in c["knots"] if t0 + eps < k < t1 - eps]
    knots = [t0] * (p + 1) + inner + [t1] * (p + 1)
    out = []
    for j in range(len(knots) - p - 1):
        i = next(m for m in range(j, j + p + 1) if knots[m + 1] > knots[m])       # a span this pole belongs to
        out.append(_blossom(c, ctrl, _span(c, (knots[i] + knots[i + 1]) / 2), knots[j + 1:j + p + 1]))
    w = [q[2] for q in out]
    return {"degree": p, "poles": [[q[0] / q[2], q[1] / q[2]] for q in out], "knots": knots,
            "weights": w if c.get("weights") else None}


def reverse(c: dict) -> dict:
    a, b = c["knots"][0], c["knots"][-1]
    return {"degree": c["degree"], "poles": c["poles"][::-1], "knots": [a + b - k for k in reversed(c["knots"])],
            "weights": c["weights"][::-1] if c.get("weights") else None}


def between(c: dict, p: Any, q: Any, tol: float = 0.02) -> dict | None:
    """The curve from point p to point q (turned round if needed); None = the points are not on it."""
    (a, da), (b, db) = closest(c, p), closest(c, q)
    if max(da, db) > tol or abs(a - b) < 1e-12:
        return None
    lo, hi = domain(c)
    if min(a, b) - lo > 1e-9 * (hi - lo) or hi - max(a, b) > 1e-9 * (hi - lo):
        c = trim(c, min(a, b), max(a, b))
    return c if a < b else reverse(c)


def directrix(nurbs: dict, tol: float = 1e-4) -> dict | None:
    """The section curve of a surface swept straight along Z (frame coordinates); None = it isn't one."""
    nu, nv, ps, w = nurbs["nu"], nurbs["nv"], nurbs["poles"], nurbs.get("w")
    at = lambda i, j: ps[j * nu + i]                                                                    # noqa: E731
    if all(math.dist(at(i, j)[:2], at(i, 0)[:2]) < tol for j in range(1, nv) for i in range(nu)):
        return {"degree": nurbs["ou"] - 1, "poles": [list(at(i, 0)[:2]) for i in range(nu)], "knots": list(nurbs["ku"]),
                "weights": [w[i] for i in range(nu)] if w else None}
    if all(math.dist(at(i, j)[:2], at(0, j)[:2]) < tol for i in range(1, nu) for j in range(nv)):
        return {"degree": nurbs["ov"] - 1, "poles": [list(at(0, j)[:2]) for j in range(nv)], "knots": list(nurbs["kv"]),
                "weights": [w[j * nu] for j in range(nv)] if w else None}
    return None
