"""Padded blocks as numbers: an outline run up to a height, faces crowned, edges kept for rounding.

A crowned side first moves in by the height of its crown: the crown's top then reaches the old face, the overall size is exact,
and every edge of the body is known before Solid Edge does anything. Local coordinates (mm): u, v in the plane of the outline,
w up. Side i runs from point i to point i + 1; a point is [u, v] or [u, v, bulge] (a true arc to the next point)."""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from . import crown
from . import shape_geom as G
from .crown import _down

SMOOTH = math.radians(0.5)  # two sides that meet with less of a turn run into each other
OPEN = 8.0                  # deg: faces that meet with less of a turn have no edge left


def sides_of(pts: list) -> list[dict]:
    out = []
    for i, (p, q) in enumerate(zip(pts, pts[1:] + pts[:1])):
        s = {"a": tuple(map(float, p[:2])), "b": tuple(map(float, q[:2])), "bulge": float(p[2]) if len(p) > 2 else 0.0}
        if math.dist(s["a"], s["b"]) < 1e-6:
            raise ValueError(f"points {i} and {(i + 1) % len(pts)} of the outline are the same.")
        if abs(s["bulge"]) > 1e-9:
            s["c"], s["r"], s["sweep"] = G._arc(s["a"], s["b"], s["bulge"])
        out.append(s)
    return out


def at(s: dict, t: float) -> tuple[float, float]:
    """The point at the fraction t of a side."""
    if "c" not in s:
        return tuple(a + (b - a) * t for a, b in zip(s["a"], s["b"]))
    a = math.atan2(s["a"][1] - s["c"][1], s["a"][0] - s["c"][0]) + s["sweep"] * t
    return s["c"][0] + s["r"] * math.cos(a), s["c"][1] + s["r"] * math.sin(a)


def heading(s: dict, t: float) -> tuple[float, float]:
    """The direction of travel there (unit)."""
    if "c" not in s:
        d = s["b"][0] - s["a"][0], s["b"][1] - s["a"][1]
    else:
        p, k = at(s, t), 1 if s["sweep"] > 0 else -1
        d = -k * (p[1] - s["c"][1]), k * (p[0] - s["c"][0])
    n = math.hypot(*d)
    return d[0] / n, d[1] / n


def length(s: dict) -> float:
    return s["r"] * abs(s["sweep"]) if "c" in s else math.dist(s["a"], s["b"])


def turning(pts: list) -> int:
    """+1 = counter-clockwise, -1 = clockwise."""
    area = G.outline_moments([list(p) for p in pts])[0]
    if abs(area) < 1e-6:
        raise ValueError("the outline encloses nothing.")
    return 1 if area > 0 else -1


def corner(ss: list[dict], i: int, turn: int) -> float:
    """The turn at point i (radians): > 0 an outward corner, < 0 an inward one, about 0 = the sides run into each other."""
    a, b = heading(ss[i - 1], 1), heading(ss[i], 0)
    return turn * math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1])


def _meet(a: dict, b: dict, guess: tuple[float, float]) -> tuple[float, float] | None:
    """Where two sides (run on past their ends) cross, nearest to the guess."""
    if "c" not in a and "c" not in b:
        p, q, d, e = a["a"], b["a"], heading(a, 0), heading(b, 0)
        k = d[0] * e[1] - d[1] * e[0]
        if abs(k) < 1e-9:
            return None
        t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / k
        return p[0] + t * d[0], p[1] + t * d[1]
    if "c" not in a:
        a, b = b, a
    if "c" in b:                                             # two circles: the line through their crossings
        dx, dy = b["c"][0] - a["c"][0], b["c"][1] - a["c"][1]
        d = math.hypot(dx, dy)
        if d < 1e-9:
            return None
        t = (d * d + a["r"] ** 2 - b["r"] ** 2) / (2 * d)
        p, e = (a["c"][0] + dx / d * t, a["c"][1] + dy / d * t), (-dy / d, dx / d)
    else:
        e = heading(b, 0)
        k = (a["c"][0] - b["a"][0]) * e[0] + (a["c"][1] - b["a"][1]) * e[1]
        p = b["a"][0] + k * e[0], b["a"][1] + k * e[1]
    h = a["r"] ** 2 - math.dist(p, a["c"]) ** 2
    if h < 0:
        return None
    h = math.sqrt(h)
    return min(((p[0] + k * e[0], p[1] + k * e[1]) for k in (h, -h)), key=lambda q: math.dist(q, guess))


def runs_of(ss: list[dict], turn: int, depth: list[float]) -> tuple[list[list[int]], bool]:
    """The crowned sides in groups: sides that run smoothly into each other, with the same depth, are one face. (groups, does the only
    one go all the way round?)"""
    n = len(ss)
    on = [bool(depth[i] and depth[i - 1] == depth[i] and abs(corner(ss, i, turn)) < SMOOTH) for i in range(n)]       # goes on from the side before
    if all(on):
        return [list(range(n))], True
    out = []
    for i in (i for i in range(n) if depth[i] and not on[i]):
        run = [i]
        while on[(run[-1] + 1) % n]:
            run.append((run[-1] + 1) % n)
        out.append(run)
    return out, False


def moved_in(pts: list, depth: list[float]) -> list[dict]:
    """The sides after side i has moved inwards by depth[i]: lines stay parallel, arcs keep their centre."""
    ss, turn = sides_of(pts), turning(pts)
    if not any(depth):
        return ss
    new = []
    for i, (s, d) in enumerate(zip(ss, depth)):
        if "c" in s:
            r = s["r"] - d * turn * (1 if s["sweep"] > 0 else -1)
            if r <= 0.05 * s["r"]:
                raise ValueError(f"the dome of side {i} ({d:g} mm) is too high for its radius ({s['r']:.1f} mm).")
            new.append({**s, "r": r})
        else:
            h = heading(s, 0)
            by = -turn * h[1] * d, turn * h[0] * d
            new.append({**s, "a": (s["a"][0] + by[0], s["a"][1] + by[1]), "b": (s["b"][0] + by[0], s["b"][1] + by[1])})
    points = []
    for i in range(len(ss)):
        bend = corner(ss, i, turn)
        p, dh, ds = ss[i]["a"], depth[i - 1], depth[i]
        if not (dh or ds):
            points.append(p)
            continue
        names = f"sides {(i - 1) % len(ss)} and {i}"
        if abs(bend) < SMOOTH and dh == ds:                  # one face
            t = np.add(heading(ss[i - 1], 1), heading(ss[i], 0))
            t = t / np.linalg.norm(t)
            points.append((p[0] - turn * t[1] * ds, p[1] + turn * t[0] * ds))
            continue
        if abs(bend) < SMOOTH:
            raise ValueError(f"{names} run smoothly into each other: they are one face, so give both the same number in dome_sides, or give the "
                             "outline with a corner there and round it with round_corners.")
        if bend < 0:
            raise ValueError(f"{names} meet in an inward corner: a dome on them would cut into the block.")
        t0, t1 = heading(ss[i - 1], 1), heading(ss[i], 0)
        n0, n1 = (-turn * t0[1], turn * t0[0]), (-turn * t1[1], turn * t1[0])
        k = n0[0] * n1[1] - n0[1] * n1[0]
        guess = p[0] + (dh * n1[1] - ds * n0[1]) / k, p[1] + (n0[0] * ds - n1[0] * dh) / k
        q = _meet(new[i - 1], new[i], guess)
        if q is None or math.dist(q, guess) > 3 * (dh + ds) + 1:
            raise ValueError(f"the domes of {names} are too high for the corner between them.")
        points.append(q)
    for i, s in enumerate(new):
        s["a"], s["b"] = points[i], points[(i + 1) % len(points)]
        if "c" in s:
            ang = [math.atan2(p[1] - s["c"][1], p[0] - s["c"][0]) for p in (s["a"], s["b"])]
            k = 1 if s["sweep"] > 0 else -1
            sweep = k * ((k * (ang[1] - ang[0])) % (2 * math.pi))
            bad = abs(sweep - s["sweep"]) > 1.0
            s["sweep"], s["bulge"] = sweep, math.tan(sweep / 4)
        else:
            h = heading(ss[i], 0)
            bad = (s["b"][0] - s["a"][0]) * h[0] + (s["b"][1] - s["a"][1]) * h[1] <= 0
        if bad:
            raise ValueError(f"side {i} disappears under the domes of its neighbours: make them lower.")
    return new


def _per(value: Any, n: int, what: str) -> list[float]:
    """A number for all, or one per side / corner."""
    out = [float(value or 0)] * n if not isinstance(value, (list, tuple)) else [float(v or 0) for v in value]
    if len(out) != n:
        raise ValueError(f"{what}: give one number, or one for each of the {n} {'corners' if what == 'round_corners' else 'sides'} "
                         "in the order of the outline.")
    if min(out) < 0:
        raise ValueError(f"{what} can't be negative.")
    return out


def _crossing(ss: list[dict]) -> tuple[int, int] | None:
    """Two sides that cross or touch each other away from a shared corner."""
    own = np.concatenate([[i] * (len(_dense(s)) - 1) for i, s in enumerate(ss)])
    seg = crown.segments([_dense(s) for s in ss])
    p, d = seg[:, 0], seg[:, 1] - seg[:, 0]
    turn = lambda a, b: a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]                                                # noqa: E731
    gap, k = p[None] - p[:, None], turn(d[:, None], d[None])
    with np.errstate(divide="ignore", invalid="ignore"):
        t, u = turn(gap, d[None]) / k, turn(gap, d[:, None]) / k
    n = len(seg)
    i, j = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    hit = (np.abs(k) > 1e-12) & (t > -1e-9) & (t < 1 + 1e-9) & (u > -1e-9) & (u < 1 + 1e-9) & (j > i + 1) & ~((i == 0) & (j == n - 1))
    return (int(own[i[hit][0]]), int(own[j[hit][0]])) if hit.any() else None


def _dense(s: dict) -> list[tuple[float, float]]:
    """The side as short straight pieces, 0.005 mm off the arc at most."""
    n = max(2, math.ceil(length(s) / math.sqrt(0.04 * s["r"]))) if "c" in s else 1
    return [at(s, k / n) for k in range(n + 1)]


def outline_of(size: Any, outline: list | None, bow: Any = 0.0) -> tuple[list, float]:
    """(outline, height): a box [U, V, W] with sides bowed out by `bow` inside that size (< 0: pulled in between the corners),
    or an outline with size = its height."""
    if outline:
        if isinstance(size, (list, tuple)):
            if len(size) != 1:
                raise ValueError("with an outline, size is one number: the height.")
            size = size[0]
        if any(bow if isinstance(bow, (list, tuple)) else [bow]):
            raise ValueError("bow is for a box; in an outline give the arcs themselves: [u, v, bulge].")
        return outline, float(size)
    if not isinstance(size, (list, tuple)) or len(size) != 3 or min(size) <= 0:
        raise ValueError("size must be [U, V, W], all > 0 (or give an outline and size = its height).")
    u, v, w = size
    b = [float(bow)] * 4 if not isinstance(bow, (list, tuple)) else [float(x) for x in bow]
    if len(b) != 4:
        raise ValueError("bow: one number, or four: sides v = 0, u = U, v = V, u = 0.")
    front, right, back, left = (max(x, 0.0) for x in b)
    box = [[left, front], [u - right, front], [u - right, v - back], [left, v - back]]
    for i, x in enumerate(b):
        chord = math.dist(box[i][:2], box[(i + 1) % 4][:2])
        if chord < 1 or abs(x) > chord / 2:
            raise ValueError(f"bow {x:g} is too much for this size.")
        if x:
            box[i] = [*box[i][:2], 2 * x / chord]
    return box, float(w)


def plan(pts: list, height: float, end_height: float | None = None, dome_top: float = 0.0, dome_bottom: float = 0.0,
         dome_sides: Any = 0.0, edge: Any = 0.0, round_corners: Any = 0.0, round_top: Any = 0.0, round_bottom: Any = 0.0) -> dict:
    """The block: {"outline", "height" (of the stock), "wedge" (what a slanting top takes off, an outline in v, w; or None), "crowns":
    [{"on", "surface", "out", "peak", "off"}], "edges": [{"on", "side", "line" (the sharp edge as points), "mid", "length", "turn", "r"}],
    "faces": [{"on", "peak" (its outermost point), "out"}]}. height is over all, the crowns included; end_height = the height at the
    largest v (a wedge: a crown on top then touches the slanting plane from height to end_height). edge: how far in from the edges
    the crowns fall off, 0 = one full crown, or a profile (crown.edge_of), scaled to every dome and on the sides squeezed to half their
    height."""
    n = len(pts)
    edge = crown.edge_of(edge)
    if not np.isfinite(np.concatenate([np.ravel(v if v is not None else 0.0).astype(float) for v in (
            *pts, height, end_height, dome_top, dome_bottom, *(x if isinstance(x, (int, float)) else [v or 0.0 for v in x or [0.0]]
                                                                     for x in (dome_sides, round_corners, round_top, round_bottom)))])).all():
        raise ValueError("every size must be a finite number.")
    if n < 3 and not any(len(p) > 2 and p[2] for p in pts) or n < 2:
        raise ValueError("the outline needs at least 3 points (2 with arcs).")
    ds = _per(dome_sides, n, "dome_sides")
    rt, rb = _per(round_top, n, "round_top"), _per(round_bottom, n, "round_bottom")
    end = height if end_height is None else float(end_height)
    if min(height, end) <= 0:
        raise ValueError("the height must be > 0.")
    if min(dome_top, dome_bottom) < 0:
        raise ValueError("a dome can't be negative: it says how far the edges lie below the middle.")
    old, turn = sides_of(pts), turning(pts)
    both = _crossing(old)
    if both:
        raise ValueError(f"sides {both[0]} and {both[1]} of the outline cross each other.")
    rc = _per(round_corners, n, "round_corners")
    if not isinstance(round_corners, (list, tuple)):         # one number: for the real corners
        rc = [r if abs(corner(old, i, turn)) >= SMOOTH else 0.0 for i, r in enumerate(rc)]
    new = moved_in(pts, ds)
    if any(ds) and _crossing(new):
        raise ValueError("the domes of the sides meet in the middle of the block: make them lower.")
    vs = [p[1] for s in old for p in _dense(s)]
    v0, v1 = min(vs), max(vs)
    k = (end - height) / (v1 - v0)
    top = lambda p: height + k * (p[1] - v0)                 # the plane the top reaches                       # noqa: E731
    lean = math.sqrt(1 + k * k)
    drop = dome_top * lean
    room = min(top(p) - drop - dome_bottom for s in new for p in _dense(s))
    if room < 0.5:
        raise ValueError(f"nothing is left of the sides: at the lowest place the domes ({dome_top:g} + {dome_bottom:g} mm) take all of "
                         f"the height. Leave at least 0.5 mm ({0.5 - room:.2f} mm too much).")
    crowns = []
    lid = lambda z: [[(*p, z(p)) for p in _dense(s)] for s in new]                                                  # noqa: E731
    far = max((math.dist(a["a"], b["a"]) for a, b in zip(old, new)), default=0.0)
    if dome_top:
        mid = (0.0, (v0 + v1) / 2)
        crowns.append(_crown("top", {"kind": "plane", "pt": [*mid, top(mid)], "n": [0.0, -k / lean, 1 / lean]}, lid(lambda p: top(p) - drop),
                             dome_top, edge, 1.5 * far + 3))
    if dome_bottom:
        crowns.append(_crown("bottom", {"kind": "plane", "pt": [0.0, 0.0, 0.0], "n": [0.0, 0.0, -1.0]}, lid(lambda p: dome_bottom),
                             dome_bottom, edge, 1.5 * far + 3))
    runs, ring = runs_of(old, turn, ds) if any(ds) else ([], False)
    for run in runs:
        i = run[0]
        o, s = old[i], new[i]
        m, h = at(o, 0.5), heading(o, 0.5)
        line = [p for k, j in enumerate(run) for p in _dense(new[j])[k > 0:]]
        up, low = [(*p, top(p) - drop) for p in line], [(*p, dome_bottom) for p in line]
        face = {"kind": "plane", "pt": [*m, height / 2], "n": [turn * h[1], -turn * h[0], 0.0]}
        if "c" in o:
            face.update(kind="cylinder", base=[*o["c"], 0.0], axis=[0.0, 0.0, 1.0], r=o["r"])
        if len(run) > 1:
            face.update(kind="run", sides=[old[j] for j in run], turn=turn, ring=ring)
            for what, r in (("round_top", rt), ("round_bottom", rb)):
                if len({r[j] for j in run}) > 1:
                    raise ValueError(f"{what}: sides {run} run into each other and become one crowned face: give them the same radius.")
        # just past the stock on every side: farther out it would come back into the block round the corner
        past = {"ends": 1.1 * max(math.dist(p, q) for p, q in zip((o["a"], old[run[-1]]["b"]), (s["a"], new[run[-1]]["b"]))) + 1, "down": 1.1 * dome_bottom + 1,
                "up": 1.1 * (max(top(p) for j in run for p in _dense(old[j])) - max(q[2] for q in up)) + 1}
        fall = edge
        if isinstance(edge, list):
            half = 0.499 * min(min(a[2] for a in up) - dome_bottom, sum(length(new[j]) for j in run))
            fall = [[d * min(1.0, half / edge[-1][0]), x] for d, x in edge]
        crowns.append(_crown(i, face, [low, up] if ring else [low, [low[-1], up[-1]], up[::-1], [up[0], low[0]]], ds[i], fall, past))
        crowns[-1]["sides"] = run
    edges = _edges(new, turn, lambda p: top(p) - drop, dome_bottom, rc, rt, rb)
    _judge(edges, crowns, new, turn, k / lean, [min(top(p) for p in _dense(s)) - drop - dome_bottom for s in new], bool(edge))
    big = max(height, end)
    done = {c["on"]: {"on": c["on"], "peak": c["peak"], "out": c["out"]} for c in crowns}
    for c in crowns:
        for j in c.get("sides", [0])[1:] if len(c.get("sides", [])) > 1 else ():
            p = [*at(old[j], 0.5), (top(at(old[j], 0.5)) - drop + dome_bottom) / 2]
            h = heading(old[j], 0.5)
            done[j] = {"on": j, "peak": c["at"](p), "out": [turn * h[1], -turn * h[0], 0.0]}
        if len(c.get("sides", [])) > 1:                      # the peak may lie on another side than the first
            done[c["on"]]["out"] = c["way"](c["peak"])
    q = _middle(new)
    done.setdefault("top", {"on": "top", "peak": [*q, top(q)], "out": [0.0, -k / lean, 1 / lean]})
    done.setdefault("bottom", {"on": "bottom", "peak": [*q, 0.0], "out": [0.0, 0.0, -1.0]})
    for i, s in enumerate(new):
        m, h = at(s, 0.5), heading(s, 0.5)
        done.setdefault(i, {"on": i, "peak": [*m, (top(m) - drop + dome_bottom) / 2], "out": [turn * h[1], -turn * h[0], 0.0]})
        if 2 * max(rt[i], rb[i]) > top(m) - drop - dome_bottom:     # the round goes past the middle of the side: nothing flat to look at
            done[i]["rounded_away"] = True
    wedge = None if not k or dome_top else [[v0 - 1, top((0, v0 - 1))], [v1 + 1, top((0, v1 + 1))], [v1 + 1, big + 10], [v0 - 1, big + 10]]
    return {"outline": [list(map(float, p)) for p in pts], "height": big, "wedge": wedge, "crowns": crowns, "edges": edges,
            "faces": list(done.values())}


def _middle(ss: list[dict]) -> list[float]:
    """The point of the outline farthest from its sides."""
    seg = crown.segments([_dense(s) for s in ss])
    lo, hi = seg.min((0, 1)), seg.max((0, 1))
    q = np.stack(np.meshgrid(*(np.linspace(a, b, 42)[1:-1] for a, b in zip(lo, hi)), indexing="ij"), -1).reshape(-1, 2)
    d = np.where(crown.inside(q, seg), crown.distance(q, seg), -1.0)
    return q[d.argmax()].tolist()


def _crown(on: Any, face: dict, lines: list, height: float, edge: Any, past: Any) -> dict:
    try:
        c = crown.over(face, lines, height, edge, past)
    except ValueError as e:
        raise ValueError(f"dome on {'side ' + str(on) if isinstance(on, int) else 'the ' + on}: {e}") from None
    return {**c, "on": on, "out": c["side"] if face["kind"] == "run" else face["n"], "height": height, "way": c["out"]}


def _edges(new: list[dict], turn: int, top: Any, low: float, rc: list, rt: list, rb: list) -> list[dict]:
    out = []
    for i, s in enumerate(new):
        m, n = at(s, 0.5), len(new)
        out += [{"on": "top", "side": i, "line": [[*p, top(p)] for p in _dense(s)], "mid": [*m, top(m)], "length": length(s), "r": rt[i]},
                {"on": "bottom", "side": i, "line": [[*p, low] for p in _dense(s)], "mid": [*m, low], "length": length(s), "r": rb[i]}]
        bend = corner(new, i, turn)
        if abs(bend) >= SMOOTH:
            p = s["a"]
            out.append({"on": "corner", "side": i, "line": [[*p, low], [*p, top(p)]], "mid": [*p, (top(p) + low) / 2],
                        "length": top(p) - low, "r": rc[i], "inward": bend < 0})
        elif rc[i]:
            raise ValueError(f"point {i} of the outline is no corner: sides {(i - 1) % n} and {i} run smoothly into each other.")
    return out


def _judge(edges: list[dict], crowns: list[dict], new: list[dict], turn: int, climb: float, high: list[float], leveled: bool) -> None:
    """The turn between the two faces at every edge; refuses crowns that meet without an edge and radii that don't fit.
    A crown is level along its outline, so it tilts its face straight towards the other one: the turns simply add up.
    high: the lowest height of every side between its two edges."""
    tilt = {i: c["tilt"] for c in crowns for i in c.get("sides", [c["on"]])}
    # [LIVE 2026-12-25] a round next to a crown: Solid Edge takes it up to about 0.35 of the crown's own radius of curvature
    tight = {i: (0.35 / c["bend"], c["height"]) for c in crowns for i in c.get("sides", [c["on"]])}
    n = len(new)
    for e in edges:
        i = e["side"]
        pair = [(i - 1) % n, i] if e["on"] == "corner" else [e["on"], i]
        if e["on"] == "corner":
            plain = abs(corner(new, i, turn))
        elif e["on"] == "bottom":
            plain = math.pi / 2
        else:                                                # a slanting top leans over towards the side or away from it
            h = heading(new[i], 0.5)
            plain = math.acos(max(-1.0, min(1.0, climb * turn * h[0])))
        lost = sum(tilt[q](e["mid"]) for q in pair if q in tilt)
        e["turn"] = math.degrees(plain - lost)
        name = f"corner {i}" if e["on"] == "corner" else f"the {e['on']} edge of side {i}"
        if lost and e["turn"] < OPEN and not e.get("inward"):
            left = max(0.0, math.degrees(plain) - OPEN) / math.degrees(lost)
            raise ValueError(f"the domes are too high: at {name} the two faces meet without an edge. Lower them to about "
                             f"{_down(100 * left)} % of these heights" + (", or use a larger edge." if leveled else "."))
        e["takes"] = e["r"] * math.tan(math.radians(max(e["turn"], 0)) / 2)  # how far a round reaches into both faces
        for q in pair:
            if q in tight and e["r"] > tight[q][0] * (1 + 1e-9):
                raise ValueError(f"radius {e['r']:.4g} mm at {name} is too large for the dome beside it ({tight[q][1]:.4g} mm on "
                                 f"{'side ' + str(q) if isinstance(q, int) else 'the ' + q}): at most {_down(tight[q][0])} mm with this dome, or a "
                                 f"dome of at most {_down(tight[q][1] * tight[q][0] / e['r'])} mm with this radius.")
    by = {(e["on"], e["side"]): e for e in edges}
    seg, own = crown.segments([_dense(s) for s in new]), np.concatenate([[i] * (len(_dense(s)) - 1) for i, s in enumerate(new)])
    for i in range(n):
        used = by["top", i]["takes"] + by["bottom", i]["takes"]
        if used > high[i] + 1e-6:
            raise ValueError(f"side {i} is only {high[i]:.2f} mm high between its edges: the top and bottom rounds need {used:.2f} mm. Smaller "
                             "radii or lower domes.")
        ends = [by.get(("corner", j)) for j in (i, (i + 1) % n)]
        used = sum(e["takes"] for e in ends if e)
        if used > by["top", i]["length"] + 1e-6:
            raise ValueError(f"side {i} is only {by['top', i]['length']:.2f} mm long: its corner rounds need {used:.2f} mm.")
        h = heading(new[i], 0.5)
        wide, j = _across(seg, own, i, at(new[i], 0.5), (-turn * h[1], turn * h[0]), 0.02 * length(new[i]))
        for on in ("top", "bottom"):
            used = by[on, i]["takes"] + (by[on, j]["takes"] if j is not None else 0.0)
            if by[on, i]["takes"] and used > wide + 1e-6:
                raise ValueError(f"the {on} is only {wide:.2f} mm wide between sides {i} and {j}: the rounds at their {on} edges need {used:.2f} mm.")


def _across(seg: np.ndarray, own: np.ndarray, i: int, p: tuple, way: tuple, near: float) -> tuple[float, int | None]:
    """From the middle of side i straight across: (how far to the next side, which one). near: the side's own chords, closer
    than this, are no other side."""
    d, a, b = np.array(way), seg[:, 0] - p, seg[:, 1] - p
    e = b - a
    k = d[0] * e[:, 1] - d[1] * e[:, 0]
    with np.errstate(divide="ignore", invalid="ignore"):
        t, u = (a[:, 0] * e[:, 1] - a[:, 1] * e[:, 0]) / k, (a[:, 0] * d[1] - a[:, 1] * d[0]) / k
    ok = (np.abs(k) > 1e-12) & (u > -1e-9) & (u < 1 + 1e-9) & (t > np.where(own == i, near, 1e-6))
    if not ok.any():
        return math.inf, None
    j = int(np.where(ok, t, np.inf).argmin())
    return float(t[j]), int(own[j])
