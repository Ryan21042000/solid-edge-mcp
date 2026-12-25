"""B-spline surfaces as plain numbers: points, normals, nearest point, exact continuation past the edge (pure
geometry, no Solid Edge, unit tested; mm).

A surface = {"ou", "ov" (orders = degree + 1), "nu", "nv" (pole counts), "ku", "kv" (knots, `order` equal ones at each
end), "poles": [[x, y, z], ...] with index j * nu + i (u runs fastest), "w": weights in the same order or None}.
Poles are real points: NOT multiplied by their weights. No function changes the surface it gets."""
from __future__ import annotations

import math
from bisect import bisect_right
from typing import Any

import numpy as np

from .shape_geom import cross, dot, sub


# ---- evaluation ---------------------------------------------------------------------
def domain(s: dict) -> tuple[float, float, float, float]:
    """(u0, u1, v0, v1)"""
    return s["ku"][0], s["ku"][-1], s["kv"][0], s["kv"][-1]


def _basis(t: list[float], order: int, u: float) -> tuple[int, list[float], list[float], list[float]]:
    """(first pole, values, first derivatives, second derivatives) of the `order` basis functions that count at u.
    Outside the knots the end piece simply runs on."""
    deg = order - 1
    span = min(max(bisect_right(t, u) - 1, deg), len(t) - order - 1)

    def slopes(c: list[float], d: int) -> list[float]:
        """Derivatives of the degree d functions out of the degree d - 1 numbers c."""
        out = [0.0] * (d + 1)
        for j in range(d):
            i = span - d + 1 + j
            q = d * c[j] / (t[i + d] - t[i])
            out[j] -= q
            out[j + 1] += q
        return out

    levels = [[1.0]]
    for d in range(1, order):
        new = [0.0] * (d + 1)
        for j, c in enumerate(levels[-1]):
            i = span - d + 1 + j
            q = c / (t[i + d] - t[i])
            new[j] += (t[i + d] - u) * q
            new[j + 1] += (u - t[i]) * q
        levels.append(new)
    first = slopes(levels[-2], deg)
    second = slopes(slopes(levels[-3], deg - 1), deg) if deg > 1 else [0.0] * order
    return span - deg, levels[-1], first, second


def _lift(poles: list, w: list[float] | None) -> list[tuple[float, float, float, float]]:
    """Poles as (x w, y w, z w, w)."""
    if w is None:
        return [(x, y, z, 1.0) for x, y, z in poles]
    return [(x * h, y * h, z * h, h) for (x, y, z), h in zip(poles, w)]


def _rows(s: dict, i: int, j: int) -> list[list[tuple[float, float, float, float]]]:
    """The poles that count from pole (i, j) on, row by row."""
    nu, ou, w, ready = s["nu"], s["ou"], s["w"], s.get("lifted")
    starts = range(j * nu + i, (j + s["ov"]) * nu + i, nu)
    if ready:
        return [ready[k:k + ou] for k in starts]
    return [_lift(s["poles"][k:k + ou], w and w[k:k + ou]) for k in starts]


def _mix(coefs: list[float], points: list[tuple]) -> tuple[float, float, float, float]:
    x = y = z = w = 0.0
    for c, (a, b, d, e) in zip(coefs, points):
        x += c * a
        y += c * b
        z += c * d
        w += c * e
    return x, y, z, w


def point(s: dict, u: float, v: float) -> list[float]:
    """The point at u, v. Outside the domain the end pieces run on (what extend() makes real)."""
    i, a = _basis(s["ku"], s["ou"], u)[:2]
    j, b = _basis(s["kv"], s["ov"], v)[:2]
    x, y, z, w = _mix(b, [_mix(a, r) for r in _rows(s, i, j)])
    return [x / w, y / w, z / w]


def derivatives(s: dict, u: float, v: float) -> tuple[list[float], ...]:
    """(p, pu, pv, puu, puv, pvv)"""
    i, a, a1, a2 = _basis(s["ku"], s["ou"], u)
    j, b, b1, b2 = _basis(s["kv"], s["ov"], v)
    rows = _rows(s, i, j)
    r0, r1, r2 = [_mix(a, r) for r in rows], [_mix(a1, r) for r in rows], [_mix(a2, r) for r in rows]
    h, hu, hv = _mix(b, r0), _mix(b, r1), _mix(b1, r0)
    huu, huv, hvv = _mix(b, r2), _mix(b1, r1), _mix(b2, r0)
    if s["w"] is None:
        return tuple(list(x[:3]) for x in (h, hu, hv, huu, huv, hvv))
    w, wu, wv, wuu, wuv, wvv = h[3], hu[3], hv[3], huu[3], huv[3], hvv[3]
    p = [x / w for x in h[:3]]                                    # quotient rule, term by term
    pu = [(x - wu * q) / w for x, q in zip(hu, p)]
    pv = [(x - wv * q) / w for x, q in zip(hv, p)]
    puu = [(x - 2 * wu * d - wuu * q) / w for x, d, q in zip(huu, pu, p)]
    puv = [(x - wu * e - wv * d - wuv * q) / w for x, d, e, q in zip(huv, pu, pv, p)]
    pvv = [(x - 2 * wv * e - wvv * q) / w for x, e, q in zip(hvv, pv, p)]
    return p, pu, pv, puu, puv, pvv


def normal(s: dict, u: float, v: float) -> list[float]:
    """Unit normal, along pu x pv. Where a side of the patch has shrunk to a point: the normal right beside it."""
    u0, u1, v0, v1 = domain(s)
    for k in (0.0, 1e-6, 1e-4, 1e-2):
        _, pu, pv = derivatives(s, u + k * ((u0 + u1) / 2 - u), v + k * ((v0 + v1) / 2 - v))[:3]
        n = cross(pu, pv)
        size = math.sqrt(dot(n, n))
        if size > 1e-9 * max(dot(pu, pu), dot(pv, pv)):
            return [x / size for x in n]
    return [0.0, 0.0, 0.0]


# ---- nearest point ------------------------------------------------------------------
def _stops(t: list[float], order: int) -> list[float]:
    """Grid lines: every knot, and between them as many steps as the degree needs to show each wave."""
    ks = sorted(set(t))
    steps = max(order - 1, math.ceil(8 / (len(ks) - 1)))
    out = [a + (b - a) * k / steps for a, b in zip(ks, ks[1:]) for k in range(steps)] + [ks[-1]]
    return out if len(out) <= 49 else [out[round(k * (len(out) - 1) / 48)] for k in range(49)]


def _nodes(s: dict, us: list[float], vs: list[float]) -> list[list[tuple[float, float, float]]]:
    """Points of the surface at every us x vs, one row per v."""
    at_u = [_basis(s["ku"], s["ou"], u)[:2] for u in us]
    out = []
    for v in vs:
        j, b = _basis(s["kv"], s["ov"], v)[:2]
        curve = [_mix(b, s["lifted"][j * s["nu"] + i::s["nu"]]) for i in range(s["nu"])]
        row = [_mix(a, curve[i:i + s["ou"]]) for i, a in at_u]
        out.append([(x / w, y / w, z / w) for x, y, z, w in row])
    return out


def prepare(s: dict) -> dict:
    """The surface with a grid of its points: closest() needs one, so make it once for many calls. Use the result
    like the surface itself."""
    if "grid" in s:
        return s
    s = {**s, "lifted": _lift(s["poles"], s["w"])}
    us, vs = _stops(s["ku"], s["ou"]), _stops(s["kv"], s["ov"])
    rows = _nodes(s, us, vs)
    size = max(math.dist(rows[0][0], p) for r in rows for p in r)
    for line, ends in ((us, [[r[0] for r in rows], [r[-1] for r in rows]]), (vs, [rows[0], rows[-1]])):
        for at, beside, pts in ((0, 1, ends[0]), (-1, -2, ends[1])):
            if all(math.dist(pts[0], p) < 1e-9 * size for p in pts):   # shrunk to a point: it hides the way down
                line[at] = (line[at] + line[beside]) / 2
    rows = _nodes(s, us, vs)
    cells = [max(math.dist(a[i], b[i + 1]), math.dist(a[i + 1], b[i])) for a, b in zip(rows, rows[1:])
             for i in range(len(us) - 1)]
    s["grid"] = {"us": us, "vs": vs, "nodes": [p for r in rows for p in r], "reach": 0.6 * max(cells)}
    return s


def closest(s: dict, p: Any, guess: tuple[float, float] | None = None) -> tuple[float, float, list[float], float]:
    """(u, v, q, distance): the point q of the patch nearest to p; beyond the patch that is a point of its edge.
    guess = one more place to start from, besides every valley the grid shows."""
    s = prepare(s)
    g = s["grid"]
    us, vs, reach, n = g["us"], g["vs"], g["reach"], len(g["us"])
    x0, y0, z0 = p
    d2 = [(x - x0) * (x - x0) + (y - y0) * (y - y0) + (z - z0) * (z - z0) for x, y, z in g["nodes"]]
    best = _slide(s, p, *guess) if guess else None
    limit = (math.sqrt(min(d2)) + reach) ** 2
    tries = 0
    for k in sorted((k for k, d in enumerate(d2) if d <= limit), key=d2.__getitem__):
        j, i = divmod(k, n)
        if best and (math.sqrt(d2[k]) - reach >= best[3] or tries == 8):
            break
        if any(d2[b * n + a] < d2[k] for b in range(max(j - 1, 0), min(j + 2, len(vs)))
               for a in range(max(i - 1, 0), min(i + 2, n))):
            continue                                            # no valley: a neighbour lies lower
        tries += 1
        r = _slide(s, p, us[i], vs[j])
        if best is None or r[3] < best[3]:
            best = r
    return best


def _many_basis(t: np.ndarray, order: int, u: np.ndarray) -> tuple[np.ndarray, ...]:
    """_basis for many u at once: (first poles, values, first and second derivatives), one row per u."""
    deg = order - 1
    span = np.clip(np.searchsorted(t, u, side="right") - 1, deg, len(t) - order - 1)

    def slopes(c: np.ndarray, d: int) -> np.ndarray:
        out = np.zeros((len(u), d + 1))
        for j in range(d):
            i = span - d + 1 + j
            q = d * c[:, j] / (t[i + d] - t[i])
            out[:, j] -= q
            out[:, j + 1] += q
        return out

    levels = [np.ones((len(u), 1))]
    for d in range(1, order):
        new = np.zeros((len(u), d + 1))
        for j in range(d):
            i = span - d + 1 + j
            q = levels[-1][:, j] / (t[i + d] - t[i])
            new[:, j] += (t[i + d] - u) * q
            new[:, j + 1] += (u - t[i]) * q
        levels.append(new)
    second = slopes(slopes(levels[-3], deg - 1), deg) if deg > 1 else np.zeros((len(u), order))
    return span - deg, levels[-1], slopes(levels[-2], deg), second


def _nearest(s: dict, p: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Newton for many points at once from the nearest grid points of a prepared patch: (u, v, distance there, smallest
    distance on the way)."""
    g, poles = s["grid"], np.array(s["lifted"], float).reshape(s["nv"], s["nu"], 4)
    ku, kv, nodes = np.array(s["ku"]), np.array(s["kv"]), np.array(g["nodes"])
    near = np.concatenate([np.argmin(((q[:, None] - nodes) ** 2).sum(2), axis=1) for q in np.array_split(p, len(p) // 400 + 1)])
    u, v = np.array(g["us"])[near % len(g["us"])], np.array(g["vs"])[near // len(g["us"])]
    best = np.full(len(p), np.inf)
    for _ in range(12):
        (i, a0, a1, a2), (j, b0, b1, b2) = _many_basis(ku, s["ou"], u), _many_basis(kv, s["ov"], v)
        w = poles[(j[:, None] + np.arange(s["ov"]))[:, :, None], (i[:, None] + np.arange(s["ou"]))[:, None, :]]
        h, hu, hv, huu, huv, hvv = (np.einsum("mj,mi,mjik->mk", b, a, w) for b, a in (
            (b0, a0), (b0, a1), (b1, a0), (b0, a2), (b1, a1), (b2, a0)))
        q = h[:, :3] / h[:, 3:]
        far, at = np.linalg.norm(q - p, axis=1), (u, v)
        su, sv = ((x[:, :3] - x[:, 3:] * q) / h[:, 3:] for x in (hu, hv))
        suu, svv = ((x[:, :3] - 2 * y[:, 3:] * d - x[:, 3:] * q) / h[:, 3:] for x, y, d in ((huu, hu, su), (hvv, hv, sv)))
        suv = (huv[:, :3] - hu[:, 3:] * sv - hv[:, 3:] * su - huv[:, 3:] * q) / h[:, 3:]
        r = q - p
        best = np.minimum(best, far)
        gu, gv = (r * su).sum(1), (r * sv).sum(1)
        a, b, c = (su * su).sum(1), (su * sv).sum(1), (sv * sv).sum(1)
        stop_u = (u <= ku[0]) & (gu >= 0) | (u >= ku[-1]) & (gu <= 0)
        stop_v = (v <= kv[0]) & (gv >= 0) | (v >= kv[-1]) & (gv <= 0)
        aa, bb, cc = a + (r * suu).sum(1), b + (r * suv).sum(1), c + (r * svv).sum(1)
        bowl = (aa > 0) & (aa * cc - bb * bb > 1e-12 * np.abs(aa * cc))
        aa, bb, cc = np.where(bowl, aa, a), np.where(bowl, bb, b), np.where(bowl, cc, c)
        aa, bb, gu = np.where(stop_u, 1.0, aa), np.where(stop_u | stop_v, 0.0, bb), np.where(stop_u, 0.0, gu)
        cc, gv = np.where(stop_v, 1.0, cc), np.where(stop_v, 0.0, gv)
        det = aa * cc - bb * bb
        ok = np.abs(det) > 1e-300
        du = np.where(ok, (bb * gv - cc * gu) / np.where(ok, det, 1.0), 0.0)
        dv = np.where(ok, (bb * gu - aa * gv) / np.where(ok, det, 1.0), 0.0)
        u, v = np.clip(u + du, ku[0], ku[-1]), np.clip(v + dv, kv[0], kv[-1])
        if (np.sqrt(a) * np.abs(du) + np.sqrt(c) * np.abs(dv)).max() < 1e-9:
            break
    return *at, far, best


def project(s: dict, pts: Any, enough: float = 0.01) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(u, v, distance) of the patch's nearest point to each of many points; where that is farther than `enough` closest()
    has the last word."""
    s, p = prepare(s), np.asarray(pts, float).reshape(-1, 3)
    u, v, far, _ = (x.copy() for x in _nearest(s, p))
    for k in np.flatnonzero(far > enough):
        a, b, _, d = closest(s, p[k].tolist())
        if d < far[k]:
            u[k], v[k], far[k] = a, b, d
    return u, v, far


def distances(s: dict, pts: Any, enough: float = 0.0) -> list[float]:
    """How far each of many points is from the patch. Where that is more than `enough`, closest() has the last word (until
    five such points are certain: then the rest stays an upper bound)."""
    s, p = prepare(s), np.asarray(pts, float).reshape(-1, 3)
    if not len(p):
        return []
    best = _nearest(s, p)[3]
    certain = 0
    for k in np.argsort(-best):
        if best[k] <= enough or certain == 5:
            break
        best[k] = min(best[k], closest(s, p[k].tolist())[3])
        certain += bool(best[k] > enough)
    return best.tolist()


def _solve(a: float, b: float, c: float, gu: float, gv: float, free_u: bool, free_v: bool) -> tuple[float, float] | None:
    """The step to the bottom of the bowl with slopes gu, gv; None = it is no bowl."""
    if not free_u:
        a, b, gu = 1.0, 0.0, 0.0
    if not free_v:
        c, b, gv = 1.0, 0.0, 0.0
    det = a * c - b * b
    if a <= 0 or det <= 1e-12 * a * c:
        return None
    return (b * gv - c * gu) / det, (b * gu - a * gv) / det


def _slide(s: dict, p: Any, u: float, v: float) -> tuple[float, float, list[float], float]:
    """From (u, v) down to the nearest point: Newton, with the sides of the patch as walls."""
    u0, u1, v0, v1 = domain(s)
    q, su, sv, suu, suv, svv = derivatives(s, u, v)
    r = sub(q, p)
    f = dot(r, r)
    for _ in range(40):
        gu, gv = dot(r, su), dot(r, sv)
        a, b, c = dot(su, su), dot(su, sv), dot(sv, sv)
        free_u = not (u <= u0 and gu >= 0 or u >= u1 and gu <= 0)
        free_v = not (v <= v0 and gv >= 0 or v >= v1 and gv <= 0)
        du, dv = _solve(a + dot(r, suu), b + dot(r, suv), c + dot(r, svv), gu, gv, free_u, free_v) or \
            _solve(a, b, c, gu, gv, free_u, free_v) or \
            (-gu / a if free_u and a > 0 else 0.0, -gv / c if free_v and c > 0 else 0.0)
        k = 1.0
        while True:                                             # a step that goes up is cut short
            x, y = min(max(u + k * du, u0), u1), min(max(v + k * dv, v0), v1)
            if math.sqrt(a) * abs(x - u) + math.sqrt(c) * abs(y - v) < 1e-7:
                return (u, v, q, math.sqrt(f)) if k == 1.0 else _creep(s, p, u, v)
            new = derivatives(s, x, y)
            r2 = sub(new[0], p)
            f2 = dot(r2, r2)
            if f2 <= f + 1e-13 * (1 + f):
                break
            k /= 4
        u, v, r, f = x, y, r2, f2
        q, su, sv, suu, suv, svv = new
    return _creep(s, p, u, v)


def _creep(s: dict, p: Any, u: float, v: float) -> tuple[float, float, list[float], float]:
    """For creases, where slopes lead nowhere: shorter and shorter steps along u and v."""
    u0, u1, v0, v1 = domain(s)
    q = point(s, u, v)
    d = math.dist(p, q)
    k = 1 / 16
    for _ in range(2000):
        for x, y in ((u + k * (u1 - u0), v), (u - k * (u1 - u0), v), (u, v + k * (v1 - v0)), (u, v - k * (v1 - v0))):
            x, y = min(max(x, u0), u1), min(max(y, v0), v1)
            t = point(s, x, y)
            if math.dist(p, t) < d:
                u, v, q, d = x, y, t, math.dist(p, t)
                break
        else:
            k /= 2
            if k < 1e-13:
                break
    return u, v, q, d


# ---- a new surface out of one ----------------------------------------------------------
def _blossom(row: list[tuple], t: list[float], deg: int, args: list[float], span: int | None = None) -> list[float]:
    """A polynomial piece of a curve (the last one, or the one from knot `span` on), its `deg` parameters taken apart:
    every pole is such a value."""
    span = len(row) - 1 if span is None else span
    d = [list(row[span - deg + j]) for j in range(deg + 1)]
    for r, x in enumerate(args, start=1):
        for j in range(deg, r - 1, -1):
            i = span - deg + j
            a = (x - t[i]) / (t[i + deg - r + 1] - t[i])
            d[j] = [(1 - a) * p + a * q for p, q in zip(d[j - 1], d[j])]
    return d[deg]


def _clamped(rows: list[list], t: list[float], order: int) -> tuple[list[list], list[float]]:
    """The same curves with `order` equal knots at each end (a closed surface comes with knots running past its seam)."""
    n, deg = len(t) - order, order - 1
    a, b = t[deg], t[n]
    if t[0] == a and t[-1] == b:
        return rows, t
    t2 = [a] * order + [x for x in t[order:n] if a < x < b] + [b] * order
    out: list[list] = [[] for _ in rows]
    for j in range(len(t2) - order):
        m = next(i for i in range(j, j + order) if t2[i + 1] > t2[i])                    # a real stretch this pole works on
        span = min(max(bisect_right(t, t2[m]) - 1, deg), n - 1)
        for row, new in zip(rows, out):
            new.append(_blossom(row, t, deg, t2[j + 1:j + order], span))
    return out, t2


def clamp(s: dict) -> dict:
    """The same surface in the form all functions here expect: `order` equal knots at each end, nothing outside."""
    nu, poles = s["nu"], _lift(s["poles"], s["w"])
    rows, ku = _clamped([poles[k:k + nu] for k in range(0, len(poles), nu)], list(s["ku"]), s["ou"])
    cols, kv = _clamped([list(c) for c in zip(*rows)], list(s["kv"]), s["ov"])
    if ku == list(s["ku"]) and kv == list(s["kv"]):
        return s
    new = [c[j] for j in range(len(cols[0])) for c in cols]
    return {"ou": s["ou"], "ov": s["ov"], "nu": len(cols), "nv": len(cols[0]), "ku": ku, "kv": kv,
            "poles": [[x / w, y / w, z / w] for x, y, z, w in new], "w": s["w"] and [p[3] for p in new]}


def closed(s: dict) -> tuple[bool, bool]:
    """(u, v): does the surface close up in this direction, its last side lying on its first (a leg, a tube)?"""
    nu, nv, p = s["nu"], s["nv"], s["poles"]
    size = max(math.dist(p[0], q) for q in p) or 1.0
    same = lambda a, b: math.dist(p[a], p[b]) < 1e-7 * size                                             # noqa: E731
    return (nu > 2 and all(same(j * nu, j * nu + nu - 1) for j in range(nv)),
            nv > 2 and all(same(i, (nv - 1) * nu + i) for i in range(nu)))


def _run_on(rows: list[list], t: list[float], order: int, by: float) -> tuple[list[list], list[float]]:
    """The same curves with their last piece running on to t[-1] + by."""
    if not by:
        return rows, t
    n = len(t) - order
    t2 = t[:n] + [t[-1] + by] * order
    return [row[:n - order + 1] + [_blossom(row, t, order - 1, t2[j + 1:j + order]) for j in range(n - order + 1, n)]
            for row in rows], t2


def _run_on_both(rows: list[list], t: list[float], order: int, lo: float, hi: float) -> tuple[list[list], list[float]]:
    rows, t = _run_on(rows, t, order, hi)
    rows, t = _run_on([r[::-1] for r in rows], [-x for x in reversed(t)], order, lo)
    return [r[::-1] for r in rows], [-x for x in reversed(t)]


def _amount(s: dict, side: int, mm: float) -> float:
    """How far the parameter must run on past a side (0 u0, 1 u1, 2 v0, 3 v1) so that each of its points moves by at
    least mm (straight distance), the slowest by just that."""
    if mm < 0:
        raise ValueError("A surface can only be extended, not shortened.")
    if mm == 0:
        return 0.0
    dom = domain(s)
    along = _stops(*((s["kv"], s["ov"]) if side < 2 else (s["ku"], s["ou"])))
    out = -1 if side % 2 == 0 else 1

    def at(x: float, c: float) -> list[float]:
        return point(s, x, c) if side < 2 else point(s, c, x)

    def moved(by: float) -> float:
        """The way of the slowest point of the side: the slowest grid line, then closing in between its neighbours."""
        def way(c: float) -> float:
            return math.dist(at(dom[side] + out * by, c), at(dom[side], c))
        ways = [way(c) for c in along]
        k = ways.index(min(ways))
        a, b = along[max(k - 1, 0)], along[min(k + 1, len(along) - 1)]
        for _ in range(12):
            c, d = a + (b - a) / 3, b - (b - a) / 3
            a, b = (a, d) if way(c) < way(d) else (c, b)
        return min(ways[k], way((a + b) / 2))
    lo, hi = 0.0, 1e-3 * (dom[1] - dom[0] if side < 2 else dom[3] - dom[2])
    for _ in range(40):
        if moved(hi) >= mm:
            break
        lo, hi = hi, 1.5 * hi
    else:
        raise ValueError(f"The surface can't be extended by {mm:g} mm on this side: it curls back.")
    while hi - lo > 1e-8 * hi:
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if moved(mid) >= mm else (mid, hi)
    return hi


def extend(s: dict, by_mm: float | tuple[float, float, float, float]) -> dict:
    """The same surface running on past its sides by by_mm: one number for all four, or (u0, u1, v0, v1). It is the
    exact continuation of the end pieces, unchanged inside. ValueError when a side can't get that far."""
    sides = (by_mm,) * 4 if isinstance(by_mm, (int, float)) else tuple(by_mm)
    a = [_amount(s, k, mm) for k, mm in enumerate(sides)]
    if not any(a):
        return transform(s, None, (0.0, 0.0, 0.0))
    nu, poles = s["nu"], _lift(s["poles"], s["w"])
    rows, ku = _run_on_both([poles[k:k + nu] for k in range(0, len(poles), nu)], list(s["ku"]), s["ou"], a[0], a[1])
    cols, kv = _run_on_both([list(c) for c in zip(*rows)], list(s["kv"]), s["ov"], a[2], a[3])
    new = [c[j] for j in range(s["nv"]) for c in cols]
    if s["w"] is not None and min(p[3] for p in new) <= 1e-9 * max(p[3] for p in new):
        raise ValueError("The surface can't be extended that far: it would pass a half turn (a weight reaches 0).")
    return {"ou": s["ou"], "ov": s["ov"], "nu": nu, "nv": s["nv"], "ku": ku, "kv": kv,
            "poles": [[x / w, y / w, z / w] for x, y, z, w in new], "w": s["w"] and [p[3] for p in new]}


def transform(s: dict, rows: Any, shift: Any) -> dict:
    """The surface turned or mirrored by the 3 rows of a matrix (None = not), then moved by shift."""
    poles = [[dot(r, p) for r in rows] for p in s["poles"]] if rows else s["poles"]
    return {"ou": s["ou"], "ov": s["ov"], "nu": s["nu"], "nv": s["nv"], "ku": list(s["ku"]), "kv": list(s["kv"]),
            "poles": [[x + d for x, d in zip(p, shift)] for p in poles], "w": s["w"] and list(s["w"])}
