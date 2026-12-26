"""Are two bodies the same shape? Measured surface by surface and edge by edge (pure geometry, no Solid Edge, mm).

A body = {faces, edges, box} as in shape_geom. The two are lined up by their boxes (min corner), as they are first,
then in the quarter turns and mirror images that fit the sizes. In each position, both ways:
  surfaces  a flat or round surface looks for its twin (same kind, size, place); every other one is measured: all its
            points must lie within tol of the other body, on a face that turns the same way
  edges     where two different surfaces meet there must be an edge on the other body too. This catches what
            surfaces can't: the same planes trimmed another way
  areas     surfaces that belong together have the same area.
  skins     when all that fits, every free-form face is measured once more at points between all its knots ("dense"): the
            7 x 7 sample points can miss a dent in a large skin
A free-form face without spline data (nurbs) is known by its sample points only: it matches where those coincide, else
its distance is unknown (None), never guessed."""
from __future__ import annotations

import math
from typing import Any

from . import nurbs
from . import shape_geom as G
from .shape_geom import dot, sub

NOISE = 1e-6                                # mm: rounding, no distance
SAME_WAY = 0.5                              # outward normals of one surface on both bodies agree within 60 degrees
SMOOTH = math.cos(math.radians(10))         # flatter than this, an edge is a seam in the skin, no corner
REACH = 12.0                                # x tol: two surfaces 10 degrees apart fix their edge only that well


# ---- one body, ready to be measured ------------------------------------------------------
def _box(pts: list, grow: float = 0.0) -> tuple[list[float], list[float]]:
    return [min(p[k] for p in pts) - grow for k in range(3)], [max(p[k] for p in pts) + grow for k in range(3)]


def _box_gap(x: dict, p: Any) -> float:
    s = 0.0
    for lo, hi, c in zip(x["lo"], x["hi"], p):
        d = lo - c if c < lo else c - hi if c > hi else 0.0
        s += d * d
    return math.sqrt(s)


def _edge(e: dict) -> dict:
    """An edge with 9 points to check (a free curve: all it has), its middle, its box, and how far its chords may be off the
    real curve."""
    pts = e["pts"]
    n = len(pts)
    if e["kind"] == "line":
        pts, off = [pts[0], pts[-1]], 0.0
        nine = [[a + (b - a) * k / 8 for a, b in zip(*pts)] for k in range(9)]
    else:
        nine = [pts[round(k * (n - 1) / 8)] for k in range(9)]
        off = max((math.dist(b, [(i + j) / 2 for i, j in zip(a, c)]) for a, b, c in zip(pts, pts[1:], pts[2:])), default=0.0)
    lo, hi = _box(pts)
    return {"pts": pts, "closed": e["closed"], "check": pts if e["kind"] == "other" and n > 9 else nine, "mid": nine[4],
            "chord": 1.5 * off / 4, "lo": lo, "hi": hi, "faces": [], "size": math.dist(lo, hi),
            "length": sum(map(math.dist, pts, pts[1:]))}


def _face(f: dict, edges: list[dict]) -> dict:
    """A face with its points on the real face, its box, and the side its material is on."""
    on = f.get("on") or [True] * len(f["samples"])
    own = [s for s, ok in zip(f["samples"], on) if ok]
    pts = [s[0] for s in own] + [p for e in edges for p in e["pts"]] or [f["pt"]]
    lo, hi = _box(pts)
    grow = 0.06 * math.dist(lo, hi) if f["kind"] != "plane" else max((e["chord"] for e in edges), default=0.0)
    out = {"kind": f["kind"], "f": f, "own": own, "edges": edges, "side": 1.0, "patch": f.get("nurbs"),
           "lo": [v - grow for v in lo], "hi": [v + grow for v in hi]}
    out["rough"] = f["kind"] == "other" and not out["patch"]
    if f["kind"] == "cone":                                 # its straight side, through two exact points
        rt = sorted((dot(sub(p, f["base"]), f["axis"]), G._line_gap(p, f["base"], f["axis"])) for p, _ in f["samples"])
        (t0, r0), (t1, r1) = rt[0], rt[-1]
        k = math.hypot(t1 - t0, r1 - r0)
        out["line"] = (t0, r0, (t1 - t0) / k, (r1 - r0) / k)
    if f["kind"] not in ("plane", "other"):
        for p, n in [(f["pt"], f["n"]), *f["samples"]]:
            m = _gap(out, p)[1]
            if m:
                out["side"] = 1.0 if dot(m, n) >= 0 else -1.0
                break
    return out


def _index(body: dict) -> dict:
    """Faces, surfaces (faces of one plane, cylinder, ... together) and the edges between different surfaces."""
    edges = {k: _edge(body["edges"][k]) for f in body["faces"] for k in f["edges"]}
    surfaces: list[dict] = []
    for f in body["faces"]:
        x = _face(f, [edges[k] for k in f["edges"]])
        s = G.surfaces([f])[0]
        for i, o in enumerate(surfaces):
            e = o["entry"]
            if e["kind"] == s["kind"] and e["outer"] == s["outer"] and (
                    f.get("nurbs") and f["nurbs"] == o["faces"][0]["patch"] if s["kind"] == "other" else G._near(e, s, 1e-3)):
                e["area"] += s["area"]
                o["faces"].append(x)
                break
        else:
            i = len(surfaces)
            surfaces.append({"entry": s, "faces": [x]})
        x["surface"] = i
        for k in f["edges"]:
            edges[k]["faces"].append(x)
    for s in surfaces:
        lo = [min(f["lo"][k] for f in s["faces"]) for k in range(3)]
        s["size"] = math.dist(lo, [max(f["hi"][k] for f in s["faces"]) for k in range(3)])
    return {"surfaces": surfaces, "faces": [f for s in surfaces for f in s["faces"]],
            "edges": [e for e in edges.values() if len({f["surface"] for f in e["faces"]}) > 1]}


# ---- distances ----------------------------------------------------------------------------
def _gap(f: dict, p: Any) -> tuple[float, Any, Any]:
    """(distance, outward normal there, nearest point) from p to the whole surface behind a face. Normal None = it has
    no direction there (on an axis, a cone tip)."""
    g, kind = f["f"], f["kind"]
    if kind == "plane":
        n = g["n"]
        h = dot(sub(p, g["pt"]), n)
        return abs(h), n, G.add(p, n, -h)
    if kind == "other":
        return _free_gap(f, p)
    v = sub(p, g["base"])
    h = 0.0 if kind == "sphere" else dot(v, g["axis"])
    e = v if kind == "sphere" else G.add(v, g["axis"], -h)
    rad = math.sqrt(dot(e, e))
    if kind == "torus":                                     # rad, h = p in the half plane; the tube may cross the axis
        ways = []
        for c in (g["r"], -g["r"]):
            k = math.hypot(rad - c, h)
            ways.append((k - g["r2"], (rad - c) / k, h / k) if k > 1e-9 else (-g["r2"], 1.0, 0.0))
        d, a, b = min(ways, key=lambda w: abs(w[0]))
    elif kind == "cone":
        t0, r0, c, s = f["line"]
        d, a, b = (rad - r0) * c - (h - t0) * s, c, -s
    else:
        d, a, b = rad - g["r"], 1.0, 0.0
    if rad < 1e-9:
        return abs(d), None, p
    n = [a * x / rad for x in e]
    if b:
        n = G.add(n, g["axis"], b)
    return abs(d), [f["side"] * x for x in n], G.add(p, n, -d)


def _free_gap(f: dict, p: Any) -> tuple[float, Any, Any]:
    """To a free-form face: its own sample points are exact, else the spline is searched. Without spline data the
    distance to the nearest sample point is all there is (too big rather than too small)."""
    x0, y0, z0 = p
    d2 = [(x - x0) * (x - x0) + (y - y0) * (y - y0) + (z - z0) * (z - z0) for (x, y, z), _ in f["own"]]
    low = min(d2, default=math.inf)
    if low <= NOISE ** 2 or f["rough"]:
        if not d2:
            return math.inf, None, p
        q, n = f["own"][d2.index(low)]
        return math.sqrt(low), n, q
    if "grid" not in f["patch"]:
        f["patch"] = nurbs.prepare(f["patch"])
        u, v = nurbs.closest(f["patch"], f["f"]["pt"])[:2]
        f["side"] = 1.0 if dot(nurbs.normal(f["patch"], u, v), f["f"]["n"]) >= 0 else -1.0
    u, v, q, d = nurbs.closest(f["patch"], p)
    return d, [f["side"] * c for c in nurbs.normal(f["patch"], u, v)], q


def _agree(m: Any, n: Any) -> bool:
    return m is None or n is None or dot(m, n) > SAME_WAY


def _hit(y: dict, p: Any, n: Any, tol: float, last: dict | None) -> tuple[float, dict] | None:
    """(distance, face) when p with outward normal n lies on body y; last = the face to try first."""
    for f in ([last] if last else []) + [f for f in y["faces"] if f is not last]:
        if _box_gap(f, p) <= tol:
            d, m, _ = _gap(f, p)
            if d <= tol and _agree(m, n):
                return d, f
    return None


def _far(y: dict, p: Any, n: Any) -> float | None:
    """Distance to the nearest face of y that turns the same way (inf = there is none, None = can't be told)."""
    best = math.inf
    for low, _, f in sorted((_box_gap(f, p), k, f) for k, f in enumerate(y["faces"])):
        if low >= best:
            break
        d, m, _ = _gap(f, p)
        if _agree(m, n):
            if f["rough"] and low == 0:
                return None
            best = min(best, max(d, low))
    return best


def _curve_gap(e: dict, p: Any) -> tuple[float, float]:
    """(distance to the nearest point of an edge we know exactly, distance to its chords)"""
    pts, n = e["pts"], len(e["pts"])
    ds = [math.dist(p, q) for q in pts]
    k = ds.index(min(ds))
    pairs = [(k - 1, k), (k, k + 1)]
    if e["closed"]:
        pairs += [(n - 2, n - 1), (0, 1)]
    best = ds[k]
    for i, j in pairs:
        if i >= 0 and j < n:
            a, d = pts[i], sub(pts[j], pts[i])
            size = dot(d, d)
            if size:
                t = min(max(dot(sub(p, a), d) / size, 0.0), 1.0)
                best = min(best, math.dist(p, G.add(a, d, t)))
    return ds[k], best


def _to_edge(e: dict, p: Any, tol: float) -> tuple[float | None, bool]:
    """(distance, True when p is on edge e). The chords only tell WHERE along the edge p is: exact is that p lies on
    both surfaces that meet there."""
    exact, chords = _curve_gap(e, p)
    if exact <= NOISE:
        return exact, True
    if not e["chord"] and chords <= tol:
        return chords, True
    beside = chords - e["chord"]
    if beside > REACH * tol:
        return beside, False
    if any(f["rough"] for f in e["faces"]):
        return (chords + e["chord"], True) if chords + e["chord"] <= tol else (None, False)
    d = max(_gap(f, p)[0] for f in e["faces"])
    return (d, True) if d <= tol else (max(d, beside), False)


# ---- checks: (fine?, distance or None, where on x, surfaces of y it lies on) ------------------
def _inner_points(f: dict) -> list[list[float]]:
    """Points inside a flat face: a few lines across it, where they run over material."""
    n = f["f"]["n"]
    u = G.unit(G.cross(n, (0, 0, 1) if abs(n[2]) < 0.9 else (1, 0, 0)))
    v = G.cross(n, u)
    h = dot(f["f"]["pt"], n)
    segs = [((dot(a, u), dot(a, v)), (dot(b, u), dot(b, v))) for e in f["edges"] for a, b in zip(e["pts"], e["pts"][1:])]
    if not segs:
        return []
    lo, hi = min(c[1] for s in segs for c in s), max(c[1] for s in segs for c in s)
    out = []
    for k in range(7):
        y = lo + (hi - lo) * (k + 0.503) / 7
        xs = sorted(a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) for a, b in segs if (a[1] > y) != (b[1] > y))
        for a, b in zip(xs[::2], xs[1::2]):
            out += [[i * r + j * y + m * h for i, j, m in zip(u, v, n)] for r in (a + (b - a) * t for t in (.2, .5, .8))]
    return out


def _points(f: dict, inner: bool) -> list[tuple[Any, Any]]:
    """(point, outward normal) on a face: its samples, for a flat one points of its outline (and inside)."""
    if f["own"]:
        return f["own"]
    feet = [_gap(f, p)[2:0:-1] for e in f["edges"] for p in e["check"]] or [(f["f"]["pt"], f["f"]["n"])]
    return feet + ([(p, f["f"]["n"]) for p in _inner_points(f)] if inner and f["kind"] == "plane" else [])


def _check_surface(s: dict, y: dict, twin: int | None, go: Any, turn: Any, tol: float, full: bool) -> tuple:
    if twin is not None:
        faces, worst, last = y["surfaces"][twin]["faces"], (0.0, None), None
        for p, _ in (q for f in s["faces"] for q in _points(f, False)):
            q = go(p)
            d = _gap(last, q)[0] if last else math.inf
            if d > tol:
                d, last = min(((_gap(f, q)[0], f) for f in faces), key=lambda x: x[0])
            if d > worst[0]:
                worst = (d, p)
            if d > tol:
                break
        else:
            return True, *worst, {twin}
    worst, last, links, fine, known = (0.0, None), None, set(), True, True
    for p, n in (q for f in s["faces"] for q in _points(f, True)):
        q, m = go(p), turn(n)
        hit = _hit(y, q, m, tol, last)
        if hit:
            d, last = hit
            links.add(last["surface"])
        elif not full:
            return False, None, None, links
        else:
            fine, d = False, _far(y, q, m)
            known = known and d is not None
            d = min(d or 0.0, s["size"])                    # nothing like it: not farther off than it is big
        if d > worst[0]:
            worst = (d, p)
    return (fine, *worst, links) if known else (False, None, None, links)


def _smooth(e: dict, p: Any) -> Any:
    """The normal at p when the skin runs smoothly over edge e there, else None."""
    ns = [_gap(f, p)[1] for f in e["faces"]]
    return ns[0] if None not in ns and all(dot(ns[0], n) > SMOOTH for n in ns[1:]) else None


def _check_edge(e: dict, y: dict, go: Any, turn: Any, tol: float, full: bool) -> tuple:
    worst, last, fine, known = (0.0, None), None, True, True
    for p in e["check"]:
        q = go(p)
        for o in ([last] if last else []) + [o for o in y["edges"] if o is not last]:
            if _box_gap(o, q) <= o["chord"] + REACH * tol:
                d, ok = _to_edge(o, q, tol)
                if ok:
                    last = o
                    break
        else:
            n = _smooth(e, p)                               # the other body may store both faces as one
            hit = _hit(y, q, turn(n), tol, None) if n else None
            if hit:
                d = hit[0]
            elif not full:
                return False, None, None, set()
            else:
                fine, d = False, _far(y, q, turn(n)) if n else _far_edge(y, q, tol)
                known = known and d is not None
                d = min(d or 0.0, e["size"])
        if d > worst[0]:
            worst = (d, p)
    return (fine, *worst, set()) if known else (False, None, None, set())


def _far_edge(y: dict, p: Any, tol: float) -> float | None:
    best = math.inf
    for low, _, e in sorted((_box_gap(e, p), k, e) for k, e in enumerate(y["edges"])):
        if low - e["chord"] >= best:
            break
        d = _to_edge(e, p, tol)[0]
        if d is None:
            return None
        best = min(best, d)
    return best


# ---- areas ----------------------------------------------------------------------------------
def _groups(nodes: list, pairs: list[tuple]) -> list[list]:
    """What hangs together through the pairs."""
    root = {n: n for n in nodes}

    def find(n: Any) -> Any:
        while root[n] != n:
            n = root[n]
        return n
    for a, b in pairs:
        root[find(a)] = find(b)
    out: dict[Any, list] = {}
    for n in nodes:
        out.setdefault(find(n), []).append(n)
    return list(out.values())


def _area_play(faces: list[dict], area: float, tol: float) -> float:
    """How much an area may differ when nothing is off by more than tol: along its outline, and by its curvature."""
    rim = sum(e["length"] for f in faces for e in f["edges"])
    bend = max((math.dist(n, m) / math.dist(p, q) for f in faces for i, (p, n) in enumerate(f["own"])
                for q, m in f["own"][:i] if math.dist(p, q) > 1e-3), default=0.0)
    return max(1e-3 * area, 2 * tol * (rim + bend * area))


def _areas(bodies: tuple, links: list[tuple], wrong: set, tol: float) -> list[tuple]:
    """Groups of surfaces that belong together but differ in area: [(nodes, area a, area b)]. node = (side, index)."""
    def entry(n: tuple) -> dict:
        return bodies[n[0]]["surfaces"][n[1]]

    def differs(group: list) -> tuple[float, float] | None:
        a, b = (sum(entry(n)["entry"]["area"] for n in group if n[0] == k) for k in (0, 1))
        if abs(a - b) <= 1e-3 * max(a, b):
            return None
        play = _area_play([f for n in group for f in entry(n)["faces"]], max(a, b), tol)
        return (a, b) if abs(a - b) > play else None
    nodes = [(k, i) for k in (0, 1) for i in range(len(bodies[k]["surfaces"]))]
    out = [(g, d) for g in _groups(nodes, links) if not wrong & set(g) for d in [differs(g)] if d]
    if out:                                                 # a smooth edge may lie a little beside its twin
        seams = [((k, e["faces"][0]["surface"]), (k, f["surface"])) for k in (0, 1) for e in bodies[k]["edges"]
                 for f in e["faces"][1:] if _smooth(e, e["mid"])]
        chains = [g for g in _groups(nodes, links + seams) if not wrong & set(g) and not differs(g)]
        out = [(g, d) for g, d in out if not any(g[0] in c for c in chains)]
    return out


# ---- skins ------------------------------------------------------------------------------------
def _skins(ways: tuple, links: list[tuple], tol: float) -> list[tuple]:
    """Free-form surfaces that lie off the other body somewhere between their sample points: [(side, index, distance, where)]"""
    out = []
    for k, (x, y, go, _) in enumerate(ways):
        for i, s in enumerate(x["surfaces"]):
            pts = [p for f in s["faces"] for p in f["f"].get("dense") or []]
            if not pts:
                continue
            there = [go(p) for p in pts]
            on = {j for (a, b), (c, j) in links if (a, b) == (k, i) and c != k}
            faces = [f for j in on for f in y["surfaces"][j]["faces"]]
            gaps = [nurbs.distances(f["patch"], there, tol) if f["patch"] else [_gap(f, q)[0] for q in there] for f in faces]
            near = [min(g) for g in zip(*gaps)]
            if near and max(near) > tol:
                d = max(near)
                out.append((k, i, d, pts[near.index(d)]))
    return out


# ---- one position ------------------------------------------------------------------------------
def _turns(a: tuple, b: tuple, tol: float) -> list[dict]:
    """The positions that fit the sizes best, no turn first (it only has to fit roughly: two versions of one part). Bodies
    that already lie in the same place are compared as they lie, before lining them up: a free-form body's box is only
    as good as its sample points."""
    size = sub(b[1], b[0])
    out = []
    for m, det in G.turns():
        ends = [[dot(row, p) for row in m] for p in a]
        lo, hi = [min(x) for x in zip(*ends)], [max(x) for x in zip(*ends)]
        off = [abs(h - q - s) for h, q, s in zip(hi, lo, size)]
        out.append({"turn": m, "det": det, "shift": sub(b[0], lo), "plain": all(m[i][i] == 1 for i in range(3)),
                    "off": max(off), "near": all(d <= max(5.0, 5 * tol, 0.25 * s) for d, s in zip(off, size))})
    best = min(t["off"] for t in out)
    out = [t for t in out if t["near"] and (t["plain"] or t["off"] <= best + max(tol, 0.05))]
    if out and out[0]["plain"] and 0 < max(map(abs, out[0]["shift"])) < 0.2:
        out.insert(0, {**out[0], "shift": [0.0, 0.0, 0.0]})
    return out


def _place(a: dict, b: dict, t: dict, tol: float) -> dict:
    """The turn with a's surfaces put in b's place and the twins found there."""
    ea = []
    for s in a["surfaces"]:
        ea.append({**G.surfaces([s["faces"][0]["f"]], t["turn"], t["shift"])[0], "area": s["entry"]["area"]})
    eb = [s["entry"] for s in b["surfaces"]]
    twins: tuple[dict, dict] = ({}, {})
    for side, (xs, ys) in enumerate(((ea, eb), (eb, ea))):
        for i, s in enumerate(xs):
            near = [(max(map(abs, sub(s["key"], o["key"]))), j) for j, o in enumerate(ys)
                    if o["kind"] == s["kind"] and o["outer"] == s["outer"] and G._near(s, o, tol)]
            if near:
                twins[side][i] = min(near)[1]
    return {**t, "entries": (ea, eb), "twins": twins, "alone": len(ea) + len(eb) - len(twins[0]) - len(twins[1])}


def _fit(a: dict, b: dict, t: dict, tol: float, full: bool, best: dict | None = None) -> dict | None:
    """Every check in one position. Quick (not full): only whether each one fails; None = no better than best."""
    m, s = t["turn"], t["shift"]
    back = [list(c) for c in zip(*m)]

    def turner(rows: list) -> Any:
        return lambda v: [r[0] * v[0] + r[1] * v[1] + r[2] * v[2] for r in rows]
    to_b, to_a = turner(m), turner(back)
    ways = ((a, b, lambda p: G.add(to_b(p), s), to_b), (b, a, lambda p: to_a(sub(p, s)), to_a))
    todo = [(k, w, i) for k in (0, 1) for w in ("surfaces", "edges") for i in range(len(ways[k][0][w]))]
    before = set(best["failed"]) if best else set()         # what failed in the last position is looked at first,
    todo.sort(key=lambda c: (c not in before, c[1] == "surfaces" and c[2] not in t["twins"][c[0]]))   # splines last
    failed: dict[tuple, float | None] = {}
    links, worst, known = [], (0.0, None), True
    for c in todo:
        k, what, i = c
        x, y, go, turn = ways[k]
        if what == "surfaces":
            twin = t["twins"][k].get(i) if x["surfaces"][i]["entry"]["kind"] != "other" else None
            ok, d, at, on = _check_surface(x["surfaces"][i], y, twin, go, turn, tol, full)
            links += [((k, i), (1 - k, j)) for j in on]
        else:
            ok, d, at, _ = _check_edge(x["edges"][i], y, go, turn, tol, full)
        if not ok:
            failed[c] = d
            if best and len(failed) >= best["bad"]:
                return None
        known = known and d is not None
        if d is not None and d > worst[0]:
            worst = (d, at if k == 0 else ways[1][2](at))
    wrong = {(k, i) for k, w, i in failed if w == "surfaces"}
    areas = _areas((a, b), links, wrong, tol)
    ea, eb = t["entries"]
    off = [[{**e[i], "off": failed[c] if failed[c] is None else round(failed[c], 6)} for c in sorted(failed)
            for i in [c[2]] if c[0] == k and c[1] == "surfaces"] for k, e in enumerate((ea, eb))]
    mids = [[x["edges"][c[2]]["mid"] for c in sorted(failed) if c[0] == k and c[1] == "edges"][:12]
            for k, x in enumerate((a, b))]
    if not failed and not areas:
        for k, i, d, p in _skins(ways, links, tol):
            off[k].append({**(ea, eb)[k][i], "off": round(d, 6)})
            failed[(k, "surfaces", i)] = d
            worst = max(worst, (d, p if k == 0 else ways[1][2](p)), key=lambda w: w[0])
    diff = round(worst[0], 6) if known or worst[0] > tol else None
    odd = {n for g, _ in areas for n in g if n[0] == 0}
    return {"bad": len(failed) + len(areas), "matched": len(ea) - len(off[0]) - len(odd), "only_a": off[0], "only_b": off[1],
            "area": [({**ea[next(i for k, i in g if k == 0)], "area": p}, {**eb[next(i for k, i in g if k == 1)], "area": q})
                     for g, (p, q) in areas],
            "edges_a": [list(p) for p in mids[0]], "edges_b": [ways[1][2](p) for p in mids[1]], "max_diff": diff,
            "max_at": list(worst[1]) if diff else None, "turn": m, "det": t["det"], "plain": t["plain"], "shift": s,
            "surfaces_a": len(ea), "surfaces_b": len(eb), "failed": failed, "position": t}


def compare(a: dict, b: dict, tol: float = 0.01, in_place: bool = False) -> dict | None:
    """a, b = {faces, edges, box}. The best fit of all positions (in_place: only as they lie); None = the sizes differ in
    every turn (by more than a quarter and 5 mm: other parts, nothing to line up).
    bad = number of differences (0 = the same shape within tol): only_a, only_b (surfaces; off = how far away the
    nearest one is, at most its own size, None = unknown), area ([(a, b)]), edges without a twin.
    edges_a, edges_b = their middle points, at most 12 each. max_diff = the largest distance measured (0.0 = none, None =
    it can't be told), max_at = where (None without a difference).
    PLACES: edges_a, edges_b and max_at are on body a, as a lies. "at" of a surface is on b (a put in place by
    turn + shift)."""
    turns = _turns(a["box"], b["box"], tol)
    if in_place:
        turns = [{**t, "shift": [0.0, 0.0, 0.0]} for t in turns if t["plain"]][:1]
    if not turns:
        return None
    xa, xb = _index(a), _index(b)
    best = None
    for places in ([t for t in turns if t["plain"]], [t for t in turns if not t["plain"]]):
        for t in sorted((_place(xa, xb, t, tol) for t in places), key=lambda t: t["alone"]):
            r = _fit(xa, xb, t, tol, False, best)
            if r and (best is None or r["bad"] < best["bad"]):
                best = r
                if not r["bad"]:
                    break
        if best and not best["bad"]:
            break
    if best["bad"]:
        best = _fit(xa, xb, best["position"], tol, True)
    return {k: v for k, v in best.items() if k not in ("failed", "position")}
