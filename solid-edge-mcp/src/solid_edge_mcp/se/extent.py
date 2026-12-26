"""The box of a body, also where a crowned face reaches farthest in its middle (gotchas G97).

[LIVE 2026-12-26] Body.GetExactRange and Shell.GetExactRange are not exact there: a seat whose end domes rise to 54.10 in read
54.03, the highest place of the skin inside the face was not looked at. GetRange is too big instead (it takes in the surface past the
face). So where the two differ, points of those faces are looked at; what counts is only a point that has the body right behind
it. Bodies of flat and round faces have nothing to look at: one more call of 1 ms each. The result is kept as long as the body
reads the same."""
from __future__ import annotations

from typing import Any

import numpy as np

from ..core.util import safe

TOL = 2e-5                  # m
MOST_FACES = 300            # an imported fitting: its small faces don't matter
GRID, TRIES = 13, 60
_seen: dict[tuple, tuple[list[float], list[float]]] = {}


def _points(face: Any, us: np.ndarray, vs: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    uv = np.stack(np.meshgrid(us, vs, indexing="ij"), -1).reshape(-1, 2)
    r = face.GetPointAtParam(len(uv), uv.ravel().tolist(), [0.0] * 3 * len(uv))
    return uv, np.asarray(r[-1] if isinstance(r[0], (tuple, list)) else r, float).reshape(-1, 3)      # (parameters, points) or points


def _farthest(face: Any, shells: list[Any], ax: int, sign: int, past: float) -> float:
    """How far the body goes on this face in a direction: at least `past` (sign * coordinate)."""
    back = np.zeros(3)
    back[ax] = -sign * TOL / 2
    (u0, v0), (u1, v1) = (list(x) for x in face.GetParamRange([0.0] * 2, [0.0] * 2)[:2])
    us, vs, best = np.linspace(u0, u1, GRID), np.linspace(v0, v1, GRID), past
    for _ in range(5):
        uv, p = _points(face, us, vs)
        h = sign * p[:, ax]
        at = None
        for i in np.argsort(-h)[:TRIES]:
            if h[i] <= best:
                break
            if any(s.IsPointInside((p[i] + back).tolist()) for s in shells):
                at = i
                break
        if at is None:
            break
        gain, best = h[at] - best, float(h[at])
        du, dv = (us[1] - us[0]), (vs[1] - vs[0])
        us, vs = (np.clip(np.linspace(c - d, c + d, 9), a, b) for c, d, a, b in ((uv[at][0], du, u0, u1), (uv[at][1], dv, v0, v1)))
        if gain < 1e-8:
            break
    return best


def box(body: Any) -> tuple[list[float], list[float]]:
    """(lowest corner, highest corner) in m."""
    r = safe(lambda: body.GetExactRange([0.0] * 3, [0.0] * 3))
    wide = safe(lambda: body.GetRange([0.0] * 3, [0.0] * 3)) if r else None
    if not r:
        r = body.GetRange([0.0] * 3, [0.0] * 3)
    lo, hi = list(r[0]), list(r[1])
    if not wide:
        return lo, hi
    todo = [(ax, s) for ax in range(3) for s in (1, -1) if s * (wide[0 if s < 0 else 1][ax] - (lo if s < 0 else hi)[ax]) > TOL]
    if not todo:
        return lo, hi
    key = (*(round(v, 9) for v in (*lo, *hi, *wide[0], *wide[1])), round(safe(lambda: body.Volume) or 0.0, 12))
    if key not in _seen:
        if len(_seen) > 3000:
            _seen.clear()
        _seen[key] = safe(lambda: _wider(body, lo, hi, todo)) or (lo, hi)
    return list(_seen[key][0]), list(_seen[key][1])


def _wider(body: Any, lo: list[float], hi: list[float], todo: list[tuple[int, int]]) -> tuple[list[float], list[float]]:
    fs, sh = body.Faces(1), body.Shells
    out = [list(lo), list(hi)]
    if fs.Count > MOST_FACES:
        return lo, hi
    shells = [s for s in (sh.Item(i) for i in range(1, sh.Count + 1)) if not s.IsVoid]
    faces = [(f, f.GetRange([0.0] * 3, [0.0] * 3)) for f in (fs.Item(i) for i in range(1, fs.Count + 1))]
    for ax, s in todo:
        k = 0 if s < 0 else 1
        far = s * out[k][ax]
        for f, r in faces:
            if s * r[k][ax] > far + TOL:
                far = _farthest(f, shells, ax, s, far)
        out[k][ax] = s * far
    return out[0], out[1]
