"""Bars along a path as numbers: the path, the directions along it, the cross-sections that stand on it (numpy only, mm).

Looking along the path, a section's a axis points right and its b axis up (as near to `up` as square to the path allows); turn is
clockwise, seen the same way."""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from . import skin
from .padding import at as _side_at
from .padding import sides_of as _outline_sides

ROUND = 24                  # points around a round section: the skin then misses the circle by 0.001 % of the radius
MISS = 0.01                 # mm the skin may lie off the true section between two stations
STEP = 10.0                 # deg of turn from one station to the next, to begin with
CLEAR = 0.2                 # sine of the smallest angle between the path and `up`


# ---- values along the path ---------------------------------------------------------
def pchip(x: np.ndarray, y: np.ndarray, at: np.ndarray, loop: bool = False) -> np.ndarray:
    """Smooth in-between values that never pass the given ones (Fritsch-Carlson): y (n, ...) at x, wanted at `at`."""
    if loop:                                                 # the period is 1
        x, y = np.concatenate([x - 1, x, x + 1]), np.concatenate([y, y, y])
    flat = y.reshape(len(x), -1)
    h = np.diff(x)[:, None]
    d = np.diff(flat, axis=0) / h
    m = np.zeros_like(flat)
    if len(x) == 2:
        m[:] = d
    else:
        w1, w2 = 2 * h[1:] + h[:-1], h[1:] + 2 * h[:-1]
        same = d[:-1] * d[1:] > 0
        with np.errstate(divide="ignore", invalid="ignore"):
            m[1:-1] = np.where(same, (w1 + w2) / (w1 / d[:-1] + w2 / d[1:]), 0.0)
        for i, h0, h1, d0, d1 in ((0, h[0], h[1], d[0], d[1]), (-1, h[-1], h[-2], d[-1], d[-2])):
            e = ((2 * h0 + h1) * d0 - h0 * d1) / (h0 + h1)
            e = np.where(e * d0 <= 0, 0.0, e)
            m[i] = np.where((d0 * d1 <= 0) & (abs(e) > 3 * abs(d0)), 3 * d0, e)
    i = np.clip(np.searchsorted(x, at, side="right") - 1, 0, len(x) - 2)
    q = ((at - x[i]) / h[i, 0])[:, None]
    out = (1 + 2 * q) * (1 - q) ** 2 * flat[i] + q * (1 - q) ** 2 * h[i] * m[i] + q * q * (3 - 2 * q) * flat[i + 1] \
        + q * q * (q - 1) * h[i] * m[i + 1]
    return out.reshape(len(at), *y.shape[1:])


# ---- the path ------------------------------------------------------------------------
class Path:
    """A smooth curve through points, measured by its length: s = 0 ... 1. It runs on straight past its ends."""

    def __init__(self, points: Any, loop: bool = False) -> None:
        p = np.asarray(points, float)
        self.loop = loop
        t = skin.params(np.concatenate([p, p[:1]]))[:-1] if loop else skin.params(p)
        self.knots, self.order, self.poles = skin._solved(p, t, loop)
        self.t = np.linspace(0, 1, 200 * len(p) + 1)
        run = np.linalg.norm(np.diff(self._on(self.t), axis=0), axis=1)
        self.run = np.concatenate([[0.0], np.cumsum(run)])
        self.length = float(self.run[-1])
        self.at = np.interp(t, self.t, self.run) / self.length

    def _on(self, t: np.ndarray, d: int = 0) -> np.ndarray:
        return skin.basis(self.knots, self.order, np.minimum(t, 1 - 1e-12) if self.loop else t, d) @ self.poles

    def __call__(self, s: Any) -> tuple[np.ndarray, np.ndarray]:
        """(points, unit directions) at s."""
        s = np.asarray(s, float)
        q = s % 1.0 if self.loop else np.clip(s, 0, 1)
        t = np.interp(q * self.length, self.run, self.t)
        way = self._on(t, 1)
        way = way / np.linalg.norm(way, axis=1)[:, None]
        return self._on(t) + ((s - q) * (0 if self.loop else self.length))[:, None] * way, way


def directions(path: Path, s: np.ndarray, up: Any = None) -> tuple[np.ndarray, np.ndarray]:
    """(right, up) of the sections at s. Without `up`: z, else y, else x, whichever stays clear of the path; if none does, the
    sections are carried along the path without turning."""
    _, all_ways = path(np.linspace(0, 1, 201))
    tries = [np.asarray(up, float) / np.linalg.norm(up)] if up is not None else [np.eye(3)[i] for i in (2, 1, 0)]
    _, w = path(s)
    for u in tries:
        if np.linalg.norm(np.cross(all_ways, u), axis=1).min() > CLEAR:
            a = np.cross(w, u)
            a /= np.linalg.norm(a, axis=1)[:, None]
            return a, np.cross(a, w)
    if up is not None:
        raise ValueError("`up` runs along the path somewhere: give a direction that stays off it.")
    if path.loop:
        raise ValueError("this closed path turns every way: give `up`, a direction that is never along the path.")
    dense = np.linspace(0, 1, 2001)
    _, ways = path(dense)
    b = np.eye(3)[int(np.argmin(abs(ways[0])))]
    held = []
    for x in ways:
        b = b - (b @ x) * x
        b = b / np.linalg.norm(b)
        held.append(b)
    b = np.array(held)[np.clip(np.rint(s * 2000).astype(int), 0, 2000)]
    b = b - (b * w).sum(1)[:, None] * w
    b /= np.linalg.norm(b, axis=1)[:, None]
    return np.cross(w, b), b


# ---- cross-sections ------------------------------------------------------------------
def outline(points: list) -> tuple[np.ndarray, list[int]]:
    """An outline [[a, b] or [a, b, bulge], ...] as points and which of them are its corners."""
    pts, corners = [], []
    for s in _outline_sides([list(p) for p in points]):
        n = max(3, math.ceil(math.degrees(abs(s["sweep"])) / 7.5)) if "c" in s else 1
        corners.append(len(pts))
        pts += [_side_at(s, k / n) for k in range(n)]
    return np.array(pts), corners


def shape(section: Any, size: Any) -> tuple[np.ndarray, list[int]]:
    """The points of one section around the path."""
    if not isinstance(section, str):
        return outline(section)
    w, h = (float(x) for x in (size if isinstance(size, (list, tuple)) else (size, size)))
    if min(w, h) <= 0:
        raise ValueError("a section's width and height must be > 0.")
    if section == "rect":
        return np.array([[-w, -h], [w, -h], [w, h], [-w, h]]) / 2, [0, 1, 2, 3]
    a = np.arange(ROUND) * 2 * math.pi / ROUND
    return np.c_[w * np.cos(a), h * np.sin(a)] / 2, []


def sections(path: Path, shapes: np.ndarray, turns: np.ndarray, s: np.ndarray, up: Any = None) -> np.ndarray:
    """(len(s), n, 3): the sections standing at s. shapes (1 or path points, n, 2), turns (1 or path points,) in degrees."""
    p, _ = path(s)
    a, b = directions(path, s, up)
    q = np.repeat(shapes, len(s), 0) if len(shapes) == 1 else pchip(path.at, shapes, np.clip(s, 0, 1), path.loop)
    t = np.radians(np.repeat(turns, len(s)) if len(turns) == 1 else pchip(path.at, turns, np.clip(s, 0, 1), path.loop))[:, None]
    a, b = np.cos(t) * a - np.sin(t) * b, np.cos(t) * b + np.sin(t) * a
    return p[:, None] + q[..., :1] * a[:, None] + q[..., 1:] * b[:, None]


def along(path: Path, shapes: np.ndarray, corners: list[int], turns: np.ndarray, up: Any = None,
          run_on: tuple[float, float] = (0.0, 0.0)) -> dict:
    """The skins of a bar (skin.body) with as many stations as it takes to stay within MISS of the true sections; "sections" and
    "s" = the stations. run_on: how far (mm) the bar runs on straight past each end."""
    ends = [-run_on[0] / path.length] * (run_on[0] > 0) + [1 + run_on[1] / path.length] * (run_on[1] > 0)
    s = np.unique(np.concatenate([path.at, [] if path.loop else [0.0, 1.0], ends]))
    for _ in range(3 if len(path.at) > 2 else 1):            # to begin with: no big turns from station to station
        gaps = np.append(s, 1.0) if path.loop else s
        ways = path(gaps)[1]
        turn = np.degrees(np.arccos(np.clip((ways[:-1] * ways[1:]).sum(1), -1, 1)))
        s = np.unique(np.concatenate([np.linspace(a, b, max(2, math.ceil(t / STEP) + 1)) for a, b, t in zip(gaps, gaps[1:], turn)]))
        s = s[s < 1 - 1e-12] if path.loop else s
    for go in range(7):
        rings = sections(path, shapes, turns, s, up)
        if len(s) < (3 if path.loop else 2):
            s = np.linspace(0, 1, 5)[:4]
            continue
        lo, hi = (0.0, 1.0) if path.loop else (s[0], s[-1])
        b = skin.body(rings, corners, path.loop, (s - lo) / (hi - lo))
        gaps = np.append(s, 1.0) if path.loop else s
        mid = (gaps[:-1] + gaps[1:]) / 2
        want, have = sections(path, shapes, turns, mid, up), _at_points(b, corners, len(rings[0]), (mid - lo) / (hi - lo))
        off = np.linalg.norm(want - have, axis=2).max(1)
        if (off <= MISS).all():
            break
        s = np.unique(np.concatenate([s, mid[off > MISS]]))
    return {**b, "sections": rings, "s": s, "off": float(off.max())}


def _at_points(b: dict, corners: list[int], n: int, v: np.ndarray) -> np.ndarray:
    """(len(v), n, 3): where the outline's own points lie on the sides at v."""
    out = np.zeros((len(v), n, 3))
    if not corners:
        out[:] = skin.sampled(b["sides"][0], b["tu"][0], v)
    for j, (s, tu) in enumerate(zip(b["sides"], b["tu"])) if corners else ():
        out[:, [(corners[j] + i) % n for i in range(len(tu) - 1)]] = skin.sampled(s, tu[:-1], v)
    return out


# ---- straight runs with bends ----------------------------------------------------------
def _unit(v: np.ndarray) -> np.ndarray:
    return v / np.linalg.norm(v)


def bends(points: Any, radius: Any, loop: bool = False) -> list[dict]:
    """The path as straight runs and round bends: {"kind": "line", "a", "b", "way"} / {"kind": "arc", "a", "b", "center", "axis",
    "radius", "angle", "way"}; a corner without a radius: {"kind": "mitre", "at", "normal", "axis", "angle"}."""
    p = np.asarray(points, float)
    n = len(p)
    inner = range(n) if loop else range(1, n - 1)
    rs = list(radius) if isinstance(radius, (list, tuple)) else [radius] * len(inner)
    if len(rs) != len(inner):
        raise ValueError(f"bend_radius: one number, or one for each of the {len(inner)} corners of the path.")
    ways = [_unit(q - a) for a, q in zip(p, np.roll(p, -1, 0))]
    legs = [float(np.linalg.norm(q - a)) for a, q in zip(p, np.roll(p, -1, 0))]
    turns, cut = {}, [0.0] * n
    for i, r in zip(inner, rs):
        d, e = ways[i - 1], ways[i]
        angle = math.acos(max(-1.0, min(1.0, float(d @ e))))
        if angle < 1e-6:
            continue
        if math.pi - angle < 1e-3:
            raise ValueError(f"the path turns straight back at point {i}.")
        turns[i] = {"axis": _unit(np.cross(d, e)), "angle": angle, "radius": float(r or 0)}
        cut[i] = turns[i]["radius"] * math.tan(angle / 2)
    for i in range(n if loop else n - 1):
        if cut[i] + cut[(i + 1) % n] > legs[i] + 1e-6:
            raise ValueError(f"the bends at both ends of the run from point {i} to {(i + 1) % n} need {cut[i] + cut[(i + 1) % n]:.1f} "
                             f"mm, it is {legs[i]:.1f} mm long: a smaller bend_radius, or points farther apart.")
    out = []
    for i in range(n if loop else n - 1):
        j = (i + 1) % n
        a, b = p[i] + cut[i] * ways[i], p[j] - cut[j] * ways[i]
        if np.linalg.norm(b - a) > 1e-6:
            if out and out[-1]["kind"] == "line":            # a point on a straight run
                out[-1]["b"] = b
            else:
                out.append({"kind": "line", "a": a, "b": b, "way": ways[i]})
        t = turns.get(j)
        if t and t["radius"]:
            side = _unit(np.cross(t["axis"], ways[i]))
            out.append({"kind": "arc", "a": b, "b": p[j] + cut[j] * ways[j], "center": b + t["radius"] * side, "way": ways[i], **t})
        elif t:
            out.append({"kind": "mitre", "at": p[j], "normal": _unit(ways[i] + ways[j]), "axis": t["axis"], "angle": t["angle"]})
    return out


def turned(v: np.ndarray, axis: np.ndarray, angle: float) -> np.ndarray:
    """v turned about the axis (right-handed, radians)."""
    return v * math.cos(angle) + np.cross(axis, v) * math.sin(angle) + axis * float(axis @ v) * (1 - math.cos(angle))


def first_directions(way: np.ndarray, up: Any = None, turn: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """(right, up) of the section at the start of a run."""
    tries = [np.asarray(up, float) / np.linalg.norm(up)] if up is not None else [np.eye(3)[i] for i in (2, 1, 0)]
    for u in tries:
        a = np.cross(way, u)
        if np.linalg.norm(a) > CLEAR:
            a = _unit(a)
            b, t = np.cross(a, way), math.radians(turn)
            return math.cos(t) * a - math.sin(t) * b, math.cos(t) * b + math.sin(t) * a
    raise ValueError("`up` runs along the path: give another direction.")
