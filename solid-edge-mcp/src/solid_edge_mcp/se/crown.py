"""Crowns: the shape a skin takes over an outline when it is padded evenly, as an exact B-spline surface.

Numbers only (numpy, mm). field() solves the membrane F over a closed outline on a face's surface (sheet.py): 0 along the
outline, 1 at its highest point, and a calm continuation past the outline, so that the walls around can be trimmed or extended
to it. over() lays `height` * F on the face and returns the surface as nurbs.py has it."""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from . import skin
from .nurbs import _many_basis
from .sheet import Sheet

ORDER = 5                   # degree 4: curvature stays smooth across the knots
SPANS = 8                   # knot spans over the widest place of the outline
MOST = 2400                 # poles of one field
FINE = 0.02                 # mm: a surface missing its outline by more is solved again with smaller spans
CLOSE = 0.004               # mm: a crown on a curved face may lie this far off between the points it was made through
LONGEST = 240               # poles in one direction: Solid Edge breaks above 255 (spline_surface.MOST)
_solved: dict[tuple, dict] = {}                              # the fields of the last flat faces: a block has each of them twice


# ---- how the height falls off towards the outline -----------------------------------
class Even:
    """The height as the membrane has it: `height` in the middle, 0 along the outline."""

    def __init__(self, height: float) -> None:
        self.height, self.steepest = height, height

    def up(self, f: np.ndarray) -> np.ndarray:
        """The height where the membrane is f."""
        return self.height * f

    def slope(self, f: np.ndarray) -> np.ndarray:
        """Its derivative by f."""
        return np.full(np.shape(f), self.height)


class Fall:
    """The height by a given profile [[distance from the outline, drop], ...], scaled to `height`. The membrane tells the distance: over a
    strip as wide as the face its value belongs to one distance exactly, and in corners it goes round them softly."""

    def __init__(self, profile: list, height: float, width: float) -> None:
        x, y = np.array(profile, float).T
        self.x, self.y, self.height, self.far = x, y / y[0], height, float(x[-1])
        self.half = max(width / 2, self.far)
        self.k = math.log(10) / self.far
        self.c = math.cosh(min(self.k * self.half, 300.0))
        self.m = self._slopes()
        self.steepest = float(self.slope(np.zeros(1))[0])

    def _slopes(self) -> np.ndarray:
        """The slopes at the points: of the curve with even curvature, level at its end; where that one would swing, of a calmer one."""
        x, y = self.x, self.y
        h, d = np.diff(x), np.diff(y) / np.diff(x)
        first = d[0] if len(d) == 1 else min(0.0, ((2 * h[0] + h[1]) * d[0] - h[0] * d[1]) / (h[0] + h[1]))
        n = len(x)
        a, b = np.eye(n), np.zeros(n)
        b[0] = first
        for i in range(1, n - 1):
            a[i, i - 1:i + 2] = h[i], 2 * (h[i - 1] + h[i]), h[i - 1]
            b[i] = 3 * (h[i] * d[i - 1] + h[i - 1] * d[i])
        m = np.linalg.solve(a, b)
        t = np.linspace(0, self.far, 400)
        if (self._curve(t, m)[1] > 1e-9).any():
            e = 1e-6 * self.far
            m = np.array([(skin.pchip(x, y, np.array([min(v + e, self.far)])) - skin.pchip(x, y, np.array([max(v - e, 0.0)])))[0] / (min(v + e, self.far) - max(v - e, 0.0))
                          for v in x])
            m[-1] = 0.0
        return m

    def _curve(self, d: np.ndarray, m: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(drop, slope, bend) at the distances d, for a height of 1."""
        i = np.clip(np.searchsorted(self.x, d, side="right") - 1, 0, len(self.x) - 2)
        h = self.x[i + 1] - self.x[i]
        t, y0, y1, a, b = np.clip((d - self.x[i]) / h, 0, 1), self.y[i], self.y[i + 1], m[i] * h, m[i + 1] * h
        c2, c3 = 3 * (y1 - y0) - 2 * a - b, 2 * (y0 - y1) + a + b
        past = np.minimum(d, 0.0)                            # past the outline it falls on straight
        return y0 + t * (a + t * (c2 + t * c3)) + past * m[0], np.where(d >= self.far, 0.0, (a + t * (2 * c2 + 3 * t * c3)) / h), (2 * c2 + 6 * t * c3) / h ** 2

    def _distance(self, f: np.ndarray) -> np.ndarray:
        return self.half - np.arccosh(np.maximum(self.c - np.asarray(f, float) * (self.c - 1), 1.0)) / self.k

    def up(self, f: np.ndarray) -> np.ndarray:
        return self.height * (1 - self._curve(self._distance(f), self.m)[0])

    def slope(self, f: np.ndarray) -> np.ndarray:
        d = self._distance(f)
        return -self.height * self._curve(d, self.m)[1] * (self.c - 1) / (self.k * np.sinh(np.maximum(self.k * (self.half - d), 1e-9)))

    def bend(self) -> float:
        """Its strongest curvature, 1/mm."""
        _, s, b = self._curve(np.linspace(0, self.far * 0.999, 400), self.m)
        return float((abs(b) * self.height / (1 + (s * self.height) ** 2) ** 1.5).max())


def edge_of(edge: Any, f: float = 1.0) -> Any:
    """`edge` in mm: a distance, or a profile [[distance from the edge, drop below the middle], ...]."""
    if not isinstance(edge, (list, tuple)):
        e = float(edge or 0) * f
        if not math.isfinite(e):
            raise ValueError("every size must be a finite number.")
        if e < 0:
            raise ValueError("edge can't be negative: it says how far in from the edges a dome falls off, 0 = one full crown.")
        return e
    try:
        p = [[float(a) * f, float(b) * f] for a, b in edge]
    except (TypeError, ValueError):
        p = []
    if len(p) < 2 or p[0][0] or p[-1][1] or not all(math.isfinite(v) for q in p for v in q) or \
            any(b[0] <= a[0] or b[1] >= a[1] for a, b in zip(p, p[1:])):
        raise ValueError("edge as a profile: [[0, drop at the edge], [distance from the edge, drop below the middle], ..., [distance, 0]], the "
                         "distances growing, the drops falling to 0.")
    return p


def basis(t: Any, k: int, xs: Any, d: int = 0) -> np.ndarray:
    """Values (or d-th derivatives) at xs of all B-splines of order k over the clamped knots t: (len(xs), len(t) - k)."""
    t, xs = np.asarray(t, float), np.asarray(xs, float)
    n = len(t) - k
    if d:
        a = basis(t, k - 1, xs, d - 1)
        lo, hi = t[k - 1:k - 1 + n] - t[:n], t[k:k + n] - t[1:1 + n]
        left = np.divide(k - 1, lo, out=np.zeros(n), where=lo > 0)
        right = np.divide(k - 1, hi, out=np.zeros(n), where=hi > 0)
        return a[:, :n] * left - a[:, 1:n + 1] * right
    span = np.clip(np.searchsorted(t, xs, side="right") - 1, k - 1, n - 1)
    b = np.zeros((len(xs), len(t) - 1))
    b[np.arange(len(xs)), span] = 1.0
    x = xs[:, None]
    for m in range(2, k + 1):
        c = len(t) - m
        lo, hi = t[m - 1:m - 1 + c] - t[:c], t[m:m + c] - t[1:1 + c]
        left = np.divide(1.0, lo, out=np.zeros(c), where=lo > 0)
        right = np.divide(1.0, hi, out=np.zeros(c), where=hi > 0)
        b = (x - t[None, :c]) * left * b[:, :c] + (t[None, m:m + c] - x) * right * b[:, 1:c + 1]
    return b


def segments(edges: list[list[list[float]]]) -> np.ndarray:
    """Polylines (one per edge of the outline, in any order) -> its straight pieces, (n, 2, 2)."""
    return np.concatenate([np.stack([np.asarray(e, float)[:-1], np.asarray(e, float)[1:]], 1) for e in edges])


def inside(q: np.ndarray, seg: np.ndarray) -> np.ndarray:
    out = np.zeros(len(q), bool)
    for a, b in seg:
        if a[1] != b[1]:
            cross = (a[1] > q[:, 1]) != (b[1] > q[:, 1])
            out ^= cross & (q[:, 0] < (b[0] - a[0]) * (q[:, 1] - a[1]) / (b[1] - a[1]) + a[0])
    return out


def distance(q: np.ndarray, seg: np.ndarray) -> np.ndarray:
    """Distance of every point to the outline."""
    best = np.full(len(q), np.inf)
    for a, b in seg:
        d = b - a
        ln = float(d @ d)
        if ln > 1e-18:
            t = np.clip(((q - a) @ d) / ln, 0, 1)
            best = np.minimum(best, np.linalg.norm(q - a - t[:, None] * d, axis=1))
    return best


def _knots(lo: float, hi: float, a: float, b: float, h: float, wide: float, most: int) -> np.ndarray:
    """Clamped knots from lo to hi around an outline from a to b, with spans of h; where that makes more than `most`, longer ones
    past the outline, where the surface runs on straight, and deeper than `wide` inside its ends (nothing changes along the
    middle of a long face, or where a crown is level)."""
    n = max(8, math.ceil((hi - lo) / h - 1e-9))
    if n <= most:
        inner = np.linspace(lo, hi, n + 1)[1:-1]
    else:
        x = np.linspace(lo, hi, 4001)
        past, deep = np.maximum(np.maximum(a - x, x - b), 0), np.maximum(np.minimum(x - a, b - x) - wide, 0)
        for slow in np.geomspace(1, 0.02, 60):
            dense = np.maximum(np.exp(-deep / wide), slow) / (1 + past / (2 * h))
            run = np.concatenate([[0.0], np.cumsum((dense[1:] + dense[:-1]) / 2 * np.diff(x))]) / h
            if run[-1] <= most:
                break
        else:
            raise ValueError("too many spans")
        inner = np.interp(np.linspace(0, run[-1], math.ceil(run[-1]) + 1)[1:-1], run, x)
    return np.concatenate([[lo] * ORDER, inner, [hi] * ORDER])


def greville(t: Any) -> np.ndarray:
    """The parameter each pole stands for: a height field's poles lie exactly there."""
    t = np.asarray(t, float)
    return np.array([t[i + 1:i + ORDER].mean() for i in range(len(t) - ORDER)])


def best_field(edges: list, edge: float, margin: Any, height: float, terms: Any = None) -> dict:
    """field(), as fine as a crown of this height needs it."""
    ways = [sorted((tuple(a), tuple(b))) for a, b in (segments(edges).round(4) + 0.0).tolist()]
    key = (repr(sorted(ways)), round(edge, 6), repr(np.round(margin, 3).tolist()))
    fld = _solved.get(key) if terms is None else None
    tried = fld["tried"] if fld else 0
    while tried < 3 and (fld is None or fld["off"] * height > FINE):
        tried += 1
        try:
            new = field(edges, edge, margin, SPANS * (1 + tried) // 2, terms)
        except ValueError:
            if fld is None:
                raise
            tried = 3                                        # no room for finer ones: the first is good enough
            new = fld
        fld = new if fld is None or new["off"] < fld["off"] else fld
        fld["tried"] = tried
    if fld["off"] > 0.02:
        raise _no_way(edge)
    if terms is None:
        while len(_solved) > 30:
            _solved.pop(next(iter(_solved)))
        _solved[key] = fld
    return fld


def _no_way(edge: float) -> ValueError:
    return ValueError(f"an edge of {edge:.4g} mm is too small for a face of this size: try {1.6 * edge:.2g} mm or more" if edge else
                      "no smooth crown fits this outline: it is too long and narrow, or its corners are too tight. Split the face")


class _Fit:
    """Least squares over B-spline poles: every row touches only a few of them."""

    def __init__(self, n: int) -> None:
        self.n, self.m, self.r = n, np.zeros(n * n), np.zeros(n)

    def add(self, where: np.ndarray, what: np.ndarray, want: float, weight: float) -> None:
        """Rows: poles `where` (rows, k) times `what` = want, each row with this weight."""
        for s in range(0, len(where), 4000):
            i, v = where[s:s + 4000], what[s:s + 4000] * weight
            at = (i[:, :, None] * self.n + i[:, None, :]).ravel()
            self.m += np.bincount(at, (v[:, :, None] * v[:, None, :]).ravel(), self.n ** 2)
            if want:
                self.r += np.bincount(i.ravel(), (v * want * weight).ravel(), self.n)

    def solve(self) -> np.ndarray:
        m = self.m.reshape(self.n, self.n)
        return np.linalg.solve(m + np.eye(self.n) * 1e-12 * np.trace(m) / self.n, self.r)


def _local(t: np.ndarray, xs: np.ndarray) -> tuple[np.ndarray, list[np.ndarray]]:
    """(the ORDER poles that count at each x, [values, first, second derivatives])."""
    i, b0, b1, b2 = _many_basis(t, ORDER, xs)
    return i[:, None] + np.arange(ORDER), [b0, b1, b2]


def _between(t: np.ndarray) -> np.ndarray:
    """Three points to a knot span, and the last one."""
    k = np.unique(t)
    return np.concatenate([a + (b - a) * np.arange(3) / 3 for a, b in zip(k, k[1:])] + [k[-1:]])


def _just_inside(seg: np.ndarray, h: float, step: float) -> np.ndarray:
    """Points close to the outline on both sides of it. Without them a knot span that the outline cuts may hold no point of the
    grid at all, and the crown is free to do there what it likes."""
    d = seg[:, 1] - seg[:, 0]
    ln = np.linalg.norm(d, axis=1)
    side = np.stack([-d[:, 1], d[:, 0]], 1) / np.maximum(ln, 1e-12)[:, None]
    n = np.maximum(1, np.ceil(ln / step)).astype(int)
    k = np.repeat(np.arange(len(seg)), n)
    t = (np.arange(len(k)) - np.repeat(np.cumsum(n) - n, n) + 0.5) / n[k]
    on = seg[k, 0] + d[k] * t[:, None]
    return np.concatenate([on + side[k] * x * h for x in (0.05, -0.05, 0.2, -0.2)])


def _width(seg: np.ndarray) -> float:
    """Of the widest place of an outline: the largest circle that fits in."""
    lo, hi = seg.min((0, 1)), seg.max((0, 1))
    for _ in range(3):
        g = np.stack(np.meshgrid(*(np.linspace(a, b, 41) for a, b in zip(lo, hi)), indexing="ij"), -1).reshape(-1, 2)
        d = np.where(inside(g, seg), distance(g, seg), -1.0)
        p, step = g[d.argmax()], (hi - lo) / 40
        lo, hi = p - 2 * step, p + 2 * step
    return 2 * float(d.max())


def _down(x: float) -> str:
    """A limit as text, never rounded up."""
    step = 10.0 ** (math.floor(math.log10(x)) - 3) if x > 0 else 1.0
    return f"{math.floor(x / step + 1e-9) * step:.4g}"


def field(edges: list, edge: float = 0.0, margin: Any = 40.0, spans: int = SPANS, terms: Any = None) -> dict:
    """The membrane over a closed outline (its edges as polylines [[u, v], ...] in any order). edge: 0 = one full crown, else how
    far in from the outline 90 % of the height is reached, level beyond. margin: how far the surface runs on past the outline, one
    number or [u0, u1, v0, v1]. terms: Sheet.terms of a surface that u and v don't measure exactly."""
    seg = segments(edges)
    lo, hi = seg.min((0, 1)), seg.max((0, 1))
    n = [2 * int(np.clip(30 * math.sqrt(x / y), 12, 300)) + 1 for x, y in ((hi - lo), (hi - lo)[::-1])] if min(hi - lo) > 0 else [61, 61]
    g = np.stack(np.meshgrid(*(np.linspace(a, b, k + 2)[1:-1] for a, b, k in zip(lo, hi, n)), indexing="ij"), -1).reshape(-1, 2)
    inn = inside(g, seg)
    if inn.sum() < 40:
        raise ValueError("the outline is too narrow for a crown")
    width = 2 * float(distance(g[inn], seg).max())           # of the widest place: the largest circle that fits in
    past = np.broadcast_to(np.asarray(margin, float), (4,)) if np.ndim(margin) else np.full(4, float(margin))
    box = lo, hi
    lo, hi = lo - past[[0, 2]], hi + past[[1, 3]]
    h = min(width, 4 * edge if edge else math.inf) / spans
    size, long = hi - lo, int((hi - lo)[1] > (hi - lo)[0])
    short = int(min(max(8, math.ceil(size[1 - long] / h - 1e-9)), math.sqrt(MOST) - ORDER))
    most = [0, 0]
    most[1 - long], most[long] = short, int(MOST / (short + ORDER)) - ORDER
    reach = min(width, 3 * edge) if edge else width          # the crown is level deeper inside
    try:
        ku, kv = (_knots(*x, h, reach, n) for *x, n in zip(lo, hi, *box, most))
    except ValueError:
        raise _no_way(edge) from None
    nu, nv = len(ku) - ORDER, len(kv) - ORDER
    step = float(np.linalg.norm(seg[:, 1] - seg[:, 0], axis=1).sum()) / max(400, 6 * (nu + nv))
    q = np.concatenate([np.stack(np.meshgrid(_between(ku), _between(kv), indexing="ij"), -1).reshape(-1, 2), _just_inside(seg, h, 2 * step)])
    q = q[inside(q, seg)]
    (iu, bu), (iv, bv) = _local(ku, q[:, 0]), _local(kv, q[:, 1])
    fit = _Fit(nu * nv)
    poles = lambda a, b: (a[:, :, None] * nv + b[:, None, :]).reshape(len(a), -1)                                    # noqa: E731
    cell = lambda a, b: (a[:, :, None] * b[:, None, :]).reshape(len(a), -1)                                          # noqa: E731
    part = lambda a, b: cell(bu[a], bv[b])                                                                           # noqa: E731
    t = [x[:, None] for x in terms(q)] if terms else None
    bend = part(2, 0) + part(0, 2) if t is None else t[0] * part(2, 0) + t[1] * part(1, 1) + t[2] * part(0, 2) + t[3] * part(1, 0) + t[4] * part(0, 1)
    bend -= ((math.log(10) / edge) ** 2 if edge else 0.0) * part(0, 0)
    fit.add(poles(iu, iv), bend * width ** 2, -1.0, 1 / math.sqrt(len(q)))
    fine = np.array([np.diff(np.unique(k)).min() for k in (ku, kv)])
    rim = np.concatenate([a + (b - a) * np.linspace(0, 1, max(2, int(np.linalg.norm(b - a) / step) + 1, int(4 * (abs(b - a) / fine).max()) + 2))[:, None]
                          for a, b in seg])
    (ru, cu), (rv, cv) = _local(ku, rim[:, 0]), _local(kv, rim[:, 1])
    fit.add(poles(ru, rv), cell(cu[0], cv[0]), 0.0, 30000 / math.sqrt(len(rim)))
    every, pu, pv = np.arange(nu * nv).reshape(nu, nv), greville(ku), greville(kv)
    out = ~inside(np.stack(np.meshgrid(pu, pv, indexing="ij"), -1).reshape(-1, 2), seg)
    for a, g in ((every, pu), (every.T, pv)):                # past the outline it runs on straight
        three = np.stack([a[k:len(a) - 2 + k] for k in range(3)], -1)
        one, two = 1 / np.diff(g)[:-1], 1 / np.diff(g)[1:]
        what = np.broadcast_to((np.stack([one, -one - two, two], -1) / (one + two)[:, None])[:, None], three.shape).reshape(-1, 3)
        three = three.reshape(-1, 3)
        inn = out[three].all(1)
        fit.add(three[inn], what[inn], 0.0, 0.1)
    c = fit.solve().reshape(nu, nv)
    out = {"ku": ku, "kv": kv, "c": c, "width": width, "edge": edge}
    p, top = _peak(out, q[values(out, q).argmax()])
    if not top > 0:
        raise _no_way(edge)
    out.update(c=c / top, peak=[float(x) for x in p], off=float(np.abs(values(out, rim)).max() / top))
    return out


def values(fld: dict, q: Any, du: int = 0, dv: int = 0) -> np.ndarray:
    q = np.atleast_2d(np.asarray(q, float))
    (i, a), (j, b) = _local(fld["ku"], q[:, 0]), _local(fld["kv"], q[:, 1])
    return np.einsum("ia,iab,ib->i", a[du], fld["c"][i[:, :, None], j[:, None, :]], b[dv])


def _peak(fld: dict, p: np.ndarray) -> tuple[np.ndarray, float]:
    """Newton from the best grid point: the box of the finished body is exact only with the true top."""
    val = lambda a, b, x: float(values(fld, x, a, b)[0])
    for _ in range(12):
        g = np.array([val(1, 0, p), val(0, 1, p)])
        h = np.array([[val(2, 0, p), val(1, 1, p)], [val(1, 1, p), val(0, 2, p)]])
        if np.linalg.det(h) <= 0 or h[0, 0] >= 0:
            break
        s = np.linalg.solve(h, g)
        p = p - s * min(1.0, fld["width"] / 20 / max(1e-12, float(np.linalg.norm(s))))
        if np.linalg.norm(s) < 1e-9:
            break
    return p, val(0, 0, p)


def _bend(fld: dict, height: float) -> float:
    """The strongest curvature over the middle of the widest place: 8 h / w^2 for a full crown, more near the edges of a level one."""
    k = min(50.0, math.log(10) * fld["width"] / (2 * fld["edge"])) if fld["edge"] else 0.0
    return height / fld["width"] ** 2 * max(8.0, 4 * k * k / (1 - 1 / math.cosh(k)) if k else 0.0)


def _calm(t: np.ndarray, joints: list, scale: float = 1.0) -> np.ndarray:
    """Shorter spans near places (at, jump of the curvature): a smooth surface then stays close to one whose curvature jumps."""
    if not joints:
        return t
    at, h0 = np.array([j[0] for j in joints]), scale * np.sqrt(0.2 / np.array([j[1] for j in joints]))
    k, out = list(np.unique(t))[::-1], []
    while len(k) > 1:
        a, b = k[-1], k[-2]
        gap = np.maximum(np.maximum(a - at, at - b), 0)
        if b - a > float((h0 + 0.6 * gap).min()):
            k.insert(-1, (a + b) / 2)
        else:
            out.append(k.pop())
    return np.concatenate([[t[0]] * (ORDER - 1), out, [t[-1]] * ORDER])


def _finer(t: np.ndarray, k: int) -> np.ndarray:
    """Every span in k pieces."""
    u = np.unique(t)
    inner = np.concatenate([a + (b - a) * np.arange(k) / k for a, b in zip(u, u[1:])])[1:]
    return np.concatenate([[u[0]] * ORDER, inner, [u[-1]] * ORDER])


def _band(sheet: Sheet, two: list, edge: float, margin: list, height: float) -> dict:
    """field() for a wall that runs all the way round between two level edges: the same everywhere along it."""
    v = np.concatenate(two)[:, 1]
    lo, hi = float(v.min()), float(v.max())
    wide = hi - lo
    if np.minimum(v - lo, hi - v).max() > 0.01:
        raise ValueError("sides that run into each other all the way round need a level top and bottom")
    k = min(50.0, math.log(10) * wide / (2 * edge)) if edge else 0.0

    def true(x: np.ndarray) -> np.ndarray:
        s = abs(x - (lo + hi) / 2) * 2 / wide                # 1 at the edges, past them on with the same bend
        q = np.minimum(s, 1.0)
        f = (math.cosh(k) - np.cosh(k * q)) / (math.cosh(k) - 1) if k else 1 - q * q
        past, c = np.maximum(s - 1, 0), math.cosh(k) - 1
        return f - past * (k * math.sinh(k) / c if k else 2.0) - past ** 2 * (k * k * math.cosh(k) / c / 2 if k else 1.0)
    jump = height * 4 / wide ** 2 * (k * k * math.cosh(k) / (math.cosh(k) - 1) if k else 2.0)
    kv = _calm(np.concatenate([[lo - margin[2]] * ORDER, np.linspace(lo, hi, 9), [hi + margin[3]] * ORDER]), [(lo, jump), (hi, jump)])
    g = greville(kv)
    c = np.linalg.solve(basis(kv, ORDER, g), true(g))
    return {"ku": np.array([0.0] * ORDER + [sheet.around] * ORDER), "kv": kv, "c": np.tile(c, (ORDER, 1)), "width": wide, "edge": edge,
            "peak": [0.0, (lo + hi) / 2], "off": abs(float((basis(kv, ORDER, [lo]) @ c)[0]))}


def _round_about(fld: dict, sheet: Sheet, low: float, rise: Any) -> tuple[dict, float]:
    """_laid() for a wall that closes in a ring: a surface that closes in a ring too, without a seam to see."""
    around = sheet.around
    most = min([around / 24] + [r / 2 for r, _ in sheet.bows])
    best = None
    for scale in (1.0, 0.7, 0.5, 0.35, 0.25):
        t = np.concatenate([[0.0] * ORDER, np.linspace(0, around, math.ceil(around / (most * scale)) + 1)[1:-1], [around] * ORDER])
        us = np.unique(_calm(t, sheet.joints, scale))[:-1]
        if len(us) > LONGEST - ORDER:
            break
        kv = fld["kv"] if isinstance(rise, Even) else _finer(fld["kv"], min(4, (LONGEST - ORDER) // len(np.unique(fld["kv"]))))
        vs = greville(kv)

        def true(u: np.ndarray, v: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
            q = np.stack(np.meshgrid(v, u, indexing="ij")[::-1], -1).reshape(-1, 2)
            n = sheet.out(q)
            return (sheet.at(q)[0] + n * (low + rise.up(values(fld, q)))[:, None]).reshape(len(v), len(u), 3), n.reshape(len(v), len(u), 3)
        tv = (vs - vs[0]) / (vs[-1] - vs[0])
        s = skin.through(true(us, vs)[0], us / around, tv, True)
        mu, mv = (us + np.append(us[1:], around)) / 2, (vs[1:] + vs[:-1]) / 2
        miss = 0.0
        for u, v in ((mu, vs), (us, mv)):
            p, n = true(u, v)
            miss = max(miss, float(abs(((skin.sampled(s, u / around, (v - vs[0]) / (vs[-1] - vs[0])) - p) * n).sum(2)).max()))
        if best is None or miss < best[1]:
            best = s, miss
        if miss < CLOSE:
            break
    if best is None:
        raise ValueError("the sides that run into each other have too many tight curves for one smooth crown")
    return best


def _laid(fld: dict, sheet: Sheet, low: float, rise: Any, seg: np.ndarray) -> tuple[dict, float]:
    """The face's surface moved out along its normals by low + the height over the membrane: exact over a flat face, else through many points of it,
    more of them in the direction that needs it until it stays within CLOSE between them. Returns it with that distance."""
    if sheet.ring:
        return _round_about(fld, sheet, low, rise)
    ku, kv, c = fld["ku"], fld["kv"], fld["c"]
    ways, here, free = [None], [None], isinstance(rise, Fall)    # a run: only what it misses square to the wall counts

    def true(gu: np.ndarray, gv: np.ndarray) -> np.ndarray:
        q = np.stack(np.meshgrid(gu, gv, indexing="ij"), -1).reshape(-1, 2)
        f = basis(ku, ORDER, gu) @ c @ basis(kv, ORDER, gv).T
        up = low + rise.up(f)
        if free:                                             # past a corner the membrane rises again: there straight on, and nobody looks
            here[0] = inside(q, seg).reshape(f.shape)
            up = np.where((f > 0) & ~here[0], low + rise.steepest * f, up)
        n = sheet.out(q)
        ways[0] = n.reshape(len(gu), len(gv), 3)
        return (sheet.at(q)[0] + n * up.reshape(-1, 1)).reshape(len(gu), len(gv), 3)

    def off(d: np.ndarray) -> float:
        miss = abs((d * ways[0]).sum(2)) if sheet.kind == "run" else np.linalg.norm(d, axis=2)
        return float((miss * here[0] if free else miss).max())
    bu, close = _calm(ku, sheet.joints), FINE / 2 if free else CLOSE
    spans = [len(np.unique(t)) - 1 for t in (bu, kv)]
    k, best = [1, 1], None
    for _ in range(4):
        tu, tv = _finer(bu, k[0]), _finer(kv, k[1])
        gu, gv = greville(tu), greville(tv)
        p = true(gu, gv)
        x = np.linalg.solve(basis(tu, ORDER, gu), p.reshape(len(gu), -1)).reshape(p.shape)
        poles = np.linalg.solve(basis(tv, ORDER, gv), x.transpose(1, 0, 2).reshape(len(gv), -1)).reshape(len(gv), len(gu), 3)
        s = {"ou": ORDER, "ov": ORDER, "nu": len(gu), "nv": len(gv), "ku": tu.tolist(), "kv": tv.tolist(), "w": None, "poles": poles.reshape(-1, 3).tolist()}
        if sheet.kind == "plane" and isinstance(rise, Even):
            return s, 0.0
        mu, mv = (gu[1:] + gu[:-1]) / 2, (gv[1:] + gv[:-1]) / 2
        miss = [off(np.einsum("ij,kl,ljm->ikm", basis(tu, ORDER, u), basis(tv, ORDER, v), poles) - true(u, v)) for u, v in ((mu, gv), (gu, mv))]
        if best is None or sum(miss) < best[1]:
            best = s, sum(miss)
        want = [max(i, math.ceil(i * (m / close) ** 0.25)) if m > close / 2 else i for i, m in zip(k, miss)]
        want = [min(w, max(1, (LONGEST - ORDER) // n)) for w, n in zip(want, spans)]
        while want[0] * spans[0] * want[1] * spans[1] > 12000 and max(want) > 1:
            want[int(want[1] > want[0])] -= 1
        if sum(miss) < close or want == k:
            break
        k = want
    return best


def _margins(sheet: Sheet, two: list, margin: Any) -> list[float]:
    """[u0, u1, v0, v1]: how far the surface runs on past each side of the outline."""
    if not isinstance(margin, dict):
        return [float(margin)] * 4
    q = np.concatenate(two)
    _, a, b = sheet.at((q.min(0) + q.max(0))[None] / 2)
    ups = [d[2] / np.linalg.norm(d) for d in (-a[0], a[0], -b[0], b[0])]
    return [margin["up"] if z > 0.5 else margin["down"] if z < -0.5 else margin["ends"] for z in ups]


def over(face: dict, lines: list, height: float, edge: Any = 0.0, margin: Any = None, lift: float = 0.0) -> dict:
    """The crown on a face as shape_read gives it (kind, pt, n ...), the edges of its outer loop as polylines in space: the
    highest point lies `lift` above the face, the outline `height` under that. margin: how far the surface runs on past the
    outline, one number or {"up", "down", "ends"} for an upright face. edge: a distance, or a profile (edge_of) scaled to the height.
    Returns {"surface", "peak" (that point), "off" (how far the surface misses the outline, mm), "at" (point of the face -> the crown's point
    over it), "side" (the direction out of the face at the middle of the surface's parameters), "tilt" (point on the outline -> how much steeper the crown is there than the face, radians), "bend" (its strongest curvature, 1/mm), "out"
    (point -> the direction out of the face there)}."""
    sheet = Sheet(face, lines)
    two = sheet.outline(lines)
    margin = _margins(sheet, two, (25.0 + 2 * height if sheet.plain else 3.0) if margin is None else margin)
    low = lift - height
    if sheet.kind == "cylinder":
        far = sheet.r + (low if not sheet.hollow else -low)  # the radius along the outline
        if min(far, sheet.r - lift if sheet.hollow else sheet.r) < 0.1 * sheet.r:
            raise ValueError(f"a crown of {height:g} mm reaches the axis of the face (radius {sheet.r:g} mm)")
    for r, hollow in sheet.bows if sheet.kind == "run" else ():
        if min(r - low if hollow else r + low, r - lift if hollow else r) < 0.1 * r:
            raise ValueError(f"a crown of {height:g} mm reaches the axis of a curve of the face (radius {r:g} mm)")
    if sheet.around and not sheet.ring:
        us = np.concatenate([t[:, 0] for t in two])
        margin[:2] = [min(m, (sheet.around * 350 / 360 - float(np.ptp(us))) / 2) for m in margin[:2]]
    profile = edge if isinstance(edge, (list, tuple)) else None
    edge = profile[-1][0] if profile else edge
    seg = segments(two)
    wide = float(np.ptp(np.concatenate(two)[:, 1])) if sheet.ring else _width(seg) if profile else 0.0
    if profile and edge > 0.51 * wide:
        raise ValueError(f"the profile in edge reaches {edge:.4g} mm in from the edges, the middle of the face is only {_down(wide / 2)} mm away from them")
    rise = Fall(profile, height, wide) if profile else Even(height)
    if sheet.ring:
        fld = _band(sheet, two, edge, margin, rise.steepest)
    else:
        fld = best_field(two, edge, margin, rise.steepest, None if sheet.plain else sheet.terms)
    s, miss = _laid(fld, sheet, low, rise, seg)

    def steep(q: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(normals of the crown, normals of the face) at (u, v)."""
        n, d = sheet.out(q), 1e-3 * max(1.0, fld["width"] / 100)
        _, a, b = sheet.at(q)
        f = values(fld, q)
        up, grow = low + rise.up(f), rise.slope(f)
        for x, du, dv in ((a, 1, 0), (b, 0, 1)):
            step = np.array([du, dv]) * d
            x += (sheet.out(q + step) - sheet.out(q - step)) / (2 * d) * up[:, None] + n * (grow * values(fld, q, du, dv))[:, None]
        t = np.cross(a, b)
        t /= np.linalg.norm(t, axis=1)[:, None]
        way = np.sign((np.cross(*sheet.at(q)[1:]) * n).sum(1))
        return t * way[:, None], n
    if not sheet.plain:                                      # a face hollowed tighter than the pad is thick
        rim = np.concatenate(two)
        g = np.concatenate([rim, rim + (np.array(fld["peak"]) - rim) * 0.5])
        t, n = steep(g)
        if ((t * n).sum(1) < 0.3).any():
            raise ValueError("the face bends too tightly for a crown this high" + (f" {lift:g} mm above it" if lift else ""))

    def tilt(p: Any) -> float:
        t, n = steep(sheet.uv(np.asarray(p, float)[None]))
        return math.acos(max(-1.0, min(1.0, float((t * n).sum()))))

    def on_it(p: Any) -> list[float]:
        q = sheet.uv(np.asarray(p, float)[None])
        return (sheet.at(q)[0] + sheet.out(q) * (low + rise.up(values(fld, q)))[:, None])[0].tolist()
    top = np.array([fld["peak"]])
    mid = np.array([[sheet.around / 2 if sheet.ring else (fld["ku"][0] + fld["ku"][-1]) / 2, (fld["kv"][0] + fld["kv"][-1]) / 2]])
    return {"surface": s, "peak": (sheet.at(top)[0] + sheet.out(top) * lift)[0].tolist(), "off": fld["off"] * rise.steepest + miss, "tilt": tilt,
            "bend": rise.bend() if profile else _bend(fld, height), "at": on_it, "side": sheet.out(mid)[0].tolist(), "out": lambda p: sheet.out(sheet.uv(np.asarray(p, float)[None]))[0].tolist()}
