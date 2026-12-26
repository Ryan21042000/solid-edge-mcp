"""Bars along a path as numbers: the path, the directions along it, the cross-sections that stand on it (numpy only, mm).

Looking along the path, a section's a axis points right and its b axis up (as near to `up` as square to the path allows); turn is
clockwise, seen the same way."""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from . import skin
from .skin import pchip
from .padding import at as _side_at
from .padding import sides_of as _outline_sides

ROUND = 24                  # points around a round section: the skin then misses the circle by 0.001 % of the radius
MISS = 0.01                 # mm the skin may lie off the true section between two stations
STEP = 10.0                 # deg of turn from one station to the next, to begin with
TWIST = 45.0                # deg the section may turn about the path from one station to the next, to begin with
WILD = 1.5                  # the curve between two points may be this many times longer than the straight line (a half circle: 1.57)
MOST = 14                   # passes: every one halves the gaps that are still too wide
TOUCH = 0.05                   # mm: two bends this close to touching run into each other
CLEAR = 0.2                 # sine of the smallest angle between the path and `up`


# ---- the path ------------------------------------------------------------------------
class Path:
    """A smooth curve through points, measured by its length: s = 0 ... 1. It runs on straight past its ends."""

    def __init__(self, points: Any, loop: bool = False) -> None:
        p = np.asarray(points, float)
        self.loop = loop
        self.t = np.linspace(0, 1, 200 * len(p) + 1)
        t = self._through(p, 1.0)
        if self._longest(p, t) > WILD:                       # a tight corner between long stretches: steps by the root tame it
            t = self._through(p, 0.5)
        self.length = float(self.run[-1])
        self.at = np.interp(t, self.t, self.run) / self.length

    def _through(self, p: np.ndarray, power: float) -> np.ndarray:
        """Lays the curve through the points, steps = chords ** power. Returns the points' parameters."""
        t = skin.params(np.concatenate([p, p[:1]]), power)[:-1] if self.loop else skin.params(p, power)
        self.knots, self.order, self.poles = skin._solved(p, t, self.loop)
        q = self._on(self.t)
        way = np.diff(q, axis=0)
        back = np.flatnonzero((way[:-1] * way[1:]).sum(1) < 0)
        if len(back):
            raise ValueError(f"the path turns straight back near {q[back[0] + 1].round(1).tolist()} mm.")
        self.run = np.concatenate([[0.0], np.cumsum(np.linalg.norm(way, axis=1))])
        return t

    def _longest(self, p: np.ndarray, t: np.ndarray) -> float:
        """How many times longer than the straight line the curve is between two neighbouring points, at the worst place."""
        q, at = (np.concatenate([p, p[:1]]), np.append(t, 1.0)) if self.loop else (p, t)
        return float((np.diff(np.interp(at, self.t, self.run)) / np.linalg.norm(np.diff(q, axis=0), axis=1)).max())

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
    b = next(e for e in np.eye(3)[::-1] if np.linalg.norm(np.cross(ways[0], e)) > CLEAR)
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
def pieces(points: list) -> list[int]:
    """Into how many pieces outline() cuts each side."""
    return [max(3, math.ceil(math.degrees(abs(s["sweep"])) / 7.5)) if "c" in s else 1 for s in _outline_sides([list(p) for p in points])]


def outline(points: list, cut: list[int] | None = None) -> tuple[np.ndarray, list[int]]:
    """An outline [[a, b] or [a, b, bulge], ...] as points and which of them are its corners. cut: pieces per side, for outlines
    that belong together."""
    pts, corners = [], []
    for s, n in zip(_outline_sides([list(p) for p in points]), cut or pieces(points)):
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
    t = np.radians(_turned_by(path, turns, s))[:, None]
    a, b = np.cos(t) * a - np.sin(t) * b, np.cos(t) * b + np.sin(t) * a
    return p[:, None] + q[..., :1] * a[:, None] + q[..., 1:] * b[:, None]


def _turned_by(path: Path, turns: np.ndarray, s: np.ndarray) -> np.ndarray:
    """The turn (degrees) at s. A ring may come with one more value, for its closing point: the first one, or full turns more."""
    if len(turns) == 1:
        return np.repeat(turns, len(s))
    full = turns[-1] - turns[0] if path.loop and len(turns) > len(path.at) else 0.0
    y, x, q = turns[:len(path.at)], path.at, np.clip(s, 0, 1)
    if not path.loop:
        return pchip(x, y, q)
    return pchip(np.concatenate([x - 1, x, x + 1]), np.concatenate([y - full, y, y + full]), q)


def along(path: Path, shapes: np.ndarray, corners: list[int], turns: np.ndarray, up: Any = None,
          run_on: tuple[float, float] = (0.0, 0.0)) -> dict:
    """The skins of a bar (skin.body) with as many stations as it takes to stay within MISS of the true sections; "sections" and
    "s" = the stations. run_on: how far (mm) the bar runs on straight past each end; < 0: how far it stops short of it."""
    s = path.at
    if not path.loop:
        lo, hi = -run_on[0] / path.length, 1 + run_on[1] / path.length
        inner = np.concatenate([path.at, [0.0, 1.0]])
        s = np.unique(np.concatenate([[lo], inner[(inner > lo + 1e-9) & (inner < hi - 1e-9)], [hi]]))
    for _ in range(3 if len(path.at) > 2 else 1):            # to begin with: no big turns from station to station
        gaps = np.append(s, 1.0) if path.loop else s
        ways = path(gaps)[1]
        turn = np.degrees(np.arccos(np.clip((ways[:-1] * ways[1:]).sum(1), -1, 1)))
        if len(turns) > 1:
            turn = np.maximum(turn, abs(np.diff(_turned_by(path, turns, gaps))) * STEP / TWIST)
        s = np.unique(np.concatenate([np.linspace(a, b, max(2, math.ceil(t / STEP) + 1)) for a, b, t in zip(gaps, gaps[1:], turn)]))
        s = s[s < 1 - 1e-12] if path.loop else s
    for go in range(MOST):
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
        if (off <= MISS).all() or go == MOST - 1:
            break
        s = np.unique(np.concatenate([s, mid[off > MISS]]))
    return {**b, "sections": rings, "s": s, "off": float(off.max())}


def meets_itself(path: Path, shapes: np.ndarray, turns: np.ndarray, up: Any = None) -> list[float] | None:
    """A place where the bar runs through another part of itself, or None. Parts closer along the path than half a turn as tight as the
    section is wide can't meet: the skin folds there first (skin.folds)."""
    reach = float(np.linalg.norm(shapes, axis=2).max())
    n = int(np.clip(math.ceil(3 * path.length / reach), 24, 400))
    s = np.arange(n) / n if path.loop else np.linspace(0, 1, n)
    p, w = path(s)
    rings = sections(path, shapes, turns, s, up)
    x = rings.reshape(-1, 3)
    past = x @ w.T - (p * w).sum(1)                          # how far every point lies past every station's plane
    j = np.arange(n if path.loop else n - 1)
    j1 = (j + 1) % n
    gap = abs(np.repeat(s, rings.shape[1])[:, None] - s[j])
    gap = np.minimum(gap, 1 - gap) if path.loop else gap
    i, k = np.nonzero((past[:, j] > 0) & (past[:, j1] <= 0) & (gap * path.length > math.pi * reach + 2 * path.length / n))
    if not len(i):
        return None
    t = (past[i, j[k]] / (past[i, j[k]] - past[i, j1[k]]))[:, None]
    mid, way = (1 - t) * p[j[k]] + t * p[j1[k]], (1 - t) * w[j[k]] + t * w[j1[k]]
    way /= np.linalg.norm(way, axis=1)[:, None]
    ring = (1 - t[:, None]) * rings[j[k]] + t[:, None] * rings[j1[k]]
    d = mid[:, None] + 0.98 * (ring - mid[:, None]) - x[i][:, None]
    d -= (d * way[:, None]).sum(2)[..., None] * way[:, None]
    e = np.roll(d, -1, 1)
    round_it = np.arctan2((np.cross(d, e) * way[:, None]).sum(2), (d * e).sum(2)).sum(1)
    hit = abs(round_it) > math.pi
    return [round(float(c), 1) for c in x[i[hit][0]]] if hit.any() else None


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


def corners_of(points: np.ndarray, loop: bool, near: float) -> list[int]:
    """The points that make the path what it is: those closer than `near` to the straight way past them are left out."""
    p, left = np.asarray(points, float), list(range(len(points)))
    gone: dict[tuple[int, int], list[int]] = {}              # what was left out between two neighbours
    k = 0
    while k < len(left) and len(left) > (3 if loop else 2):
        if not loop and k in (0, len(left) - 1):
            k += 1
            continue
        a, i, b = left[k - 1], left[k], left[(k + 1) % len(left)]
        d = p[b] - p[a]
        out = [*gone.get((a, i), []), i, *gone.get((i, b), [])]
        t = (p[out] - p[a]) @ d / max(float(d @ d), 1e-12)
        if (np.linalg.norm(p[out] - p[a] - t[:, None] * d, axis=1) < near).all() and t.min() > 0 and t.max() < 1:
            gone[a, b] = out
            left.pop(k)
            k = max(k - 1, 0)
        else:
            k += 1
    return left


def touching(points: Any, radii: list[float]) -> np.ndarray:
    """The points of an open path, moved a hair where two bends touch but for the rounding of the numbers: then they really touch.
    radii: one per inner corner."""
    p = np.array(points, float)
    way = np.diff(p, axis=0)
    leg = np.linalg.norm(way, axis=1)
    way /= np.maximum(leg, 1e-12)[:, None]
    turn = np.arccos(np.clip((way[:-1] * way[1:]).sum(1), -1, 1))
    cut = np.r_[0.0, np.asarray(radii, float) * np.tan(np.minimum(turn, 3.0) / 2), 0.0]
    for i in range(1, len(p) - 2):
        off = cut[i] + cut[i + 1] - leg[i]
        if min(cut[i], cut[i + 1]) > 1e-6 and 1e-9 < abs(off) < TOUCH:
            p[i + 1:] += off * way[i]
    return p


def bends(points: Any, radius: Any, loop: bool = False, names: list[int] | None = None) -> list[dict]:
    """The path as straight runs and round bends: {"kind": "line", "a", "b", "way"} / {"kind": "arc", "a", "b", "center", "axis",
    "radius", "angle", "way"}; a corner without a radius: {"kind": "mitre", "at", "normal", "axis", "angle"}. names: the points' numbers in messages."""
    p = np.array(points, float)
    names = names or list(range(len(p)))
    n = len(p)
    inner = range(n) if loop else range(1, n - 1)
    rs = list(radius) if isinstance(radius, (list, tuple)) else [radius] * len(inner)
    if len(rs) != len(inner):
        raise ValueError(f"bend_radius: one number, or one for each of the {len(inner)} corners of the path.")
    if not loop and n > 3:
        p = touching(p, [float(r or 0) for r in rs])
    ways = [_unit(q - a) for a, q in zip(p, np.roll(p, -1, 0))]
    legs = [float(np.linalg.norm(q - a)) for a, q in zip(p, np.roll(p, -1, 0))]
    turns, cut = {}, [0.0] * n
    for i, r in zip(inner, rs):
        d, e = ways[i - 1], ways[i]
        angle = math.acos(max(-1.0, min(1.0, float(d @ e))))
        if angle < 1e-6:
            continue
        if math.pi - angle < 1e-3:
            raise ValueError(f"the path turns straight back at point {names[i]}.")
        turns[i] = {"axis": _unit(np.cross(d, e)), "angle": angle, "radius": float(r or 0)}
        cut[i] = turns[i]["radius"] * math.tan(angle / 2)
    for i in range(n if loop else n - 1):
        if cut[i] + cut[(i + 1) % n] > legs[i] + 1e-6:
            raise ValueError(f"the bends at both ends of the run from point {names[i]} to {names[(i + 1) % n]} need {cut[i] + cut[(i + 1) % n]:.1f} "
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
