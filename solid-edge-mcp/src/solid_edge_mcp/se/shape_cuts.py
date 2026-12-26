"""A straight stock with cuts, along any axis (pure geometry, no Solid Edge, unit tested; mm).

Most furniture parts are one constant outline (legs, rails, tubes, boards) that was cut afterwards: ends sawn at an angle,
a tube coped onto another one, notches, dadoes, slots, holes. read() takes the fullest constant outline of a piece as its
STOCK over the whole length; every face that is not on the stock's surface belongs to a CUT:
  trim  a flat cut, everything on its outer side is gone                        {pt, n}
  cut   a closed outline cut along a direction (notch, dado, cope, slot)        {a, b, d, lp, from, to}
  round a cut by a turned shape: a ball, or a bent round tube                   {base, axis, u, profile}
  skin  a cut along a free-form surface, run on until it crosses the stock      {nurbs, pt, n, reach}
A piece without any constant outline (a tapered leg, a crowned seat) gets a plain block as its stock: read(block=True).
Coordinates are the frame's (u, v, w); a cut's outline point (x, y) at depth t is x*a + y*b + t*d."""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from . import nurbs, shape_curve
from . import shape_geom as G
from .shape_geom import ATOL, FULL, TOL, cross, dot, parallel, sub, unit
from .shape_geom import add as add_

NEAR = 0.02         # mm: on the surface
AXES = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


# ---- outlines -----------------------------------------------------------------
def gap(p: Any, lp: dict) -> float:
    """Distance from a point to an outline."""
    pts, curves = lp["pts"], {}
    if lp.get("exact"):
        pts, curves = lp["exact"]["points"], {c["at"]: c for c in lp["exact"]["splines"]}
    best = math.inf
    for i, (a, b) in enumerate(zip(pts, pts[1:] + pts[:1])):
        if i in curves:
            d = shape_curve.closest(curves[i], p)[1]
        elif abs(a[2]) < 1e-9:
            ln = math.dist(a[:2], b[:2])
            t = max(0.0, min(1.0, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / ln ** 2))
            d = math.dist(p[:2], (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
        else:
            c, r, _ = G._arc(a, b, a[2])
            t0, t1 = (a, b) if a[2] > 0 else (b, a)
            on = (math.atan2(p[1] - c[1], p[0] - c[0]) - math.atan2(t0[1] - c[1], t0[0] - c[0])) % (2 * math.pi)
            if on <= 4 * math.atan(abs(a[2])):
                d = abs(math.dist(p[:2], c) - r)
            else:
                d = min(math.dist(p[:2], t0[:2]), math.dist(p[:2], t1[:2]))
        best = min(best, d)
    return best


def _poly(lp: dict) -> list:
    return G.outline_points(lp["pts"], 2.0)


# ---- the stock ----------------------------------------------------------------
_on = G.on_face


def points_of(f: dict, es: dict[int, dict]) -> list:
    return [p for e in f["edges"] for p in es[e]["pts"]] + [s[0] for s in _on(f)]


def _wall_on(f: dict, es: dict[int, dict], loops: list[dict]) -> bool:
    """Is this face part of the stock's side?"""
    if not G._constant(f):
        return False
    pts = [p for e in f["edges"] for p in (es[e]["pts"][0], es[e]["pts"][len(es[e]["pts"]) // 2], es[e]["pts"][-1])]
    pts.append(f["pt"])
    return any(all(gap(p, lp) < NEAR for p in pts) for lp in loops)


PAST = 0.5          # mm a stock runs on past an end that is cut off anyway
CROWN = 5.0         # the same with free-form cuts (a crown may rise above its sample points), and a block's margin
REACHES = (10.0, 25.0, 60.0, 120.0)     # mm a free-form surface may run on to cross the stock


def read(piece: list[dict], edges: dict[int, dict], fr: tuple, block: bool = False) -> dict | None:
    """The stock along the frame's w and its cuts; None = no constant outline that holds the whole piece."""
    r = G.analyze(piece, edges, fr)
    straight = [x for x in r["layers"] if x["type"] == "straight"]
    _, used = G.find_holes(piece, edges)
    faces, es = G.to_frame([f for f in piece if f["id"] not in used], edges, fr)
    body = [p for f in faces for p in points_of(f, es)]
    if block:
        (x0, y0, _), (x1, y1, _) = ([m(p[k] for p in body) for k in range(3)] for m in (min, max))
        box = [[x0 - CROWN, y0 - CROWN, 0.0], [x1 + CROWN, y0 - CROWN, 0.0], [x1 + CROWN, y1 + CROWN, 0.0], [x0 - CROWN, y1 + CROWN, 0.0]]
        straight = [{"type": "straight", "from": 0.0, "to": 0.0, "loops": [
            {"pts": box, "free": None, "exact": None, "area": G.outline_moments(box)[0]}]}]
    elif not straight:
        straight = _from_walls(faces, es)
        if not straight:
            return None
    lo, hi = min(p[2] for p in body), max(p[2] for p in body)
    base = max(straight, key=lambda x: (round(sum(lp["area"] for lp in x["loops"]), 1), x["to"] - x["from"]))
    loops = [lp for lp in base["loops"]]
    outer = [(lp, _poly(lp)) for lp in loops if lp["area"] > 0]
    xyz = np.array(body, float)
    flat = np.unique(xyz[:, :2].round(4), axis=0)
    for _, poly in outer:
        flat = flat[~_within(flat, np.array(poly))]
    if any(min(gap(p, lp) for lp, _ in outer) > NEAR for p in flat.tolist()):
        return None
    end = {f["id"]: 0 if f["n"][2] < 0 else 1 for f in faces if f["kind"] == "plane" and parallel(f["n"], (0, 0, 1)) and
           abs(f["pt"][2] - (lo if f["n"][2] < 0 else hi)) < NEAR}
    left = {f["id"]: f for f in faces if f["id"] not in end and not _wall_on(f, es, loops)}
    cuts: list[dict] = []
    open_ids: list[int] = []
    voids = [(lp, _poly(lp)) for lp in loops if lp["area"] < 0]

    def in_stock(p: Any, past: float = -NEAR) -> bool:
        return lo - past < p[2] < hi + past and any(G.inside(p, poly) for _, poly in outer) and not any(
            G.inside(p, poly) for _, poly in voids) and all(gap(p, lp) > NEAR for lp in loops)
    rim = [p for _, poly in outer for p in poly]             # the stock as it is built: longer than the piece at both ends
    corners = [[x, y, z] for x in (min(p[0] for p in rim), max(p[0] for p in rim))
               for y in (min(p[1] for p in rim), max(p[1] for p in rim)) for z in (lo - PAST, hi + PAST)]
    around = {"es": es, "body": body, "xyz": xyz, "in_stock": in_stock, "faces": {f["id"]: f for f in faces},
              "corners": np.array(corners, float)}
    if block:                                                # every face a cut of its own; the quick ones first
        for f in sorted(left.values(), key=lambda f: (f["kind"] != "plane", len((f.get("nurbs") or {}).get("poles", [])))):
            got = _solve([f], around)
            if got:
                cuts += got
                del left[f["id"]]
            elif f.get("nurbs"):
                return None
    while left:
        stack, grp = [next(iter(left))], []
        while stack:
            k = stack.pop()
            if k in left:
                grp.append(left.pop(k))
                stack += [h for e in grp[-1]["edges"] for h in es[e]["faces"] if h in left]
        got = _solve(grp, around)
        if block and not got:
            return None
        cuts += got or []
        open_ids += [] if got else [f["id"] for f in grp]
    cuts = _once(cuts)
    holes = []
    for h in r["holes"]:                                     # a bore right along the stock = a tube
        if h["through"] and len(h["parts"]) == 1 and abs(h["parts"][0]["d1"] - h["parts"][0]["d2"]) < TOL and \
                parallel(h["axis"], fr[2]):
            c, rad = [dot(h["start"], fr[0]), dot(h["start"], fr[1])], h["parts"][0]["d1"] / 2
            loops.append({"pts": [[c[0] + rad, c[1], -1.0], [c[0] - rad, c[1], -1.0]], "free": None, "exact": None,
                          "area": -math.pi * rad * rad})
        else:
            holes.append(h)
    free = any(lp.get("free") for lp in loops)
    mid, z = (lo + hi) / 2, {f["id"]: f["pt"][2] for f in faces}
    flush = [k in end.values() or any(c["op"] == "round" and (z[c["faces"][0]] > mid) == bool(k) for c in cuts) for k in (0, 1)]
    return {"stock": {"from": lo, "to": hi, "loops": loops, "square": flush}, "cuts": cuts, "frame": fr, "holes": holes, "open": sorted(open_ids),
            "approx": free, "block": block, "steps": 1 + len(loops) + 2 * len(cuts)}


def _from_walls(faces: list[dict], es: dict[int, dict]) -> list[dict]:
    """No height with an unchanged outline (a board curved on both faces, a crowned cushion): its upright walls alone, seen
    along the axis, may still close to an outline."""
    walls = [f for f in faces if G._constant(f)]
    segs = _chains(walls, es) if walls else None
    if not segs or any(math.dist(c[0][0], c[-1][1]) > NEAR for c in segs):
        return []
    loops = []
    for chain in segs:                                       # _segment keeps the material on the right: turn it round
        back = [(s[1], s[0], s[2][::-1] if isinstance(s[2], list) else -s[2], s[3] and shape_curve.reverse(s[3]))
                for s in reversed(chain)]
        lp = _loop(back, [])
        loops.append({k: v for k, v in lp.items() if k != "way"})
    return [{"type": "straight", "from": 0.0, "to": 0.0, "loops": loops}] if any(lp["area"] > 0 for lp in loops) else []


# ---- the cuts -----------------------------------------------------------------
def _once(cuts: list[dict]) -> list[dict]:
    """Flat faces in one plane are one trim: a second cut there would find nothing left, and Solid Edge refuses it ([LIVE 2026-12-26] the
    slanted backs of two legs)."""
    out: list[dict] = []
    for c in cuts:
        twin = next((o for o in out if c["op"] == o["op"] == "trim" and dot(o["n"], c["n"]) > 1 - 1e-9
                     and abs(dot(sub(c["pt"], o["pt"]), o["n"])) < TOL), None)
        if twin:
            twin["faces"] = twin["faces"] + c["faces"]
        else:
            out.append(c)
    return out


def _solve(grp: list[dict], around: dict) -> list[dict] | None:
    es, body, in_stock = around["es"], around["body"], around["in_stock"]
    if len(grp) == 1 and grp[0]["kind"] == "plane":
        f = grp[0]
        if all(dot(sub(p, f["pt"]), f["n"]) < NEAR for p in body):
            return [{"op": "trim", "pt": list(f["pt"]), "n": list(f["n"]), "faces": [f["id"]]}]
    one = _profile_cut(grp, es, around["xyz"], in_stock, around["corners"]) or _round_cut(grp, body)
    if one:
        return [one]
    if len(grp) == 1:
        f = grp[0]
        if f["kind"] != "other" or not f.get("nurbs") or (f.get("round") and G.smooth_edges(f, around["faces"], es)):
            return None                                      # an edge round goes back on as a round
        return _skin(f, body, in_stock)
    out: list[dict] = []                                     # cuts that meet: each face on its own
    for f in grp:
        got = _solve([f], around)
        if not got:
            return None
        out += got
    return out


def _skin(f: dict, body: list, in_stock: Any) -> list[dict] | None:
    """A cut along the face's own surface, run on as far as it takes to leave the stock on all sides; the whole piece has
    to lie on its inner side."""
    s = nurbs.clamp(f["nurbs"])
    cu, cv = nurbs.closed(s)
    pts = body if len(body) <= 90 else body[::len(body) // 90 + 1]
    for reach in REACHES:
        try:
            e = nurbs.extend(s, (0.0 if cu else reach,) * 2 + (0.0 if cv else reach,) * 2)
        except ValueError:
            return None
        u0, u1, v0, v1 = nurbs.domain(e)
        rim = [] if cu else [nurbs.point(e, u, v0 + (v1 - v0) * k / 24) for u in (u0, u1) for k in range(25)]
        rim += [] if cv else [nurbs.point(e, u0 + (u1 - u0) * k / 24, v) for v in (v0, v1) for k in range(25)]
        if any(in_stock(p, CROWN) for p in rim):
            continue
        g = nurbs.prepare(e)
        u, v, _, _ = nurbs.closest(g, f["pt"])
        way = 1.0 if dot(nurbs.normal(g, u, v), f["n"]) > 0 else -1.0
        for p in pts:
            u, v, q, d = nurbs.closest(g, p)
            if d > NEAR and way * dot(sub(p, q), nurbs.normal(g, u, v)) > 0.05 * d:
                return None                                  # part of the piece is on the side that goes
        return [{"op": "skin", "nurbs": s, "pt": f["pt"], "n": f["n"], "reach": reach, "faces": [f["id"]]}]
    return None


def _round_cut(grp: list[dict], body: list) -> dict | None:
    """Everything inside a ball or a ring is gone (a dimple; a tube coped onto a bent tube)."""
    f = grp[0]
    if f["kind"] not in ("sphere", "torus") or any(g["kind"] != f["kind"] or abs(g["r"] - f["r"]) > TOL or
                                                   math.dist(g["base"], f["base"]) > TOL for g in grp):
        return None
    c, ax = f["base"], ((0.0, 0.0, 1.0) if f["kind"] == "sphere" else unit(f["axis"]))
    big, r = (0.0, f["r"]) if f["kind"] == "sphere" else (f["r"], f["r2"])
    if f["kind"] == "torus" and r >= big:
        return None

    def rt(p: Any) -> tuple[float, float]:
        q = sub(p, c)
        t = dot(q, ax)
        return math.sqrt(max(0.0, dot(q, q) - t * t)), t
    x, t = rt(f["pt"])
    k = sub(f["pt"], c)
    out = sub(k, [t * a for a in ax])
    mid = add_(c, [v * big / x for v in out]) if big and x > 1e-9 else c
    if dot(sub(f["pt"], mid), f["n"]) > 0:                   # the material is inside the ball / ring: not a cut
        return None
    if any(math.dist(q, (big, 0.0)) < r - NEAR for q in map(rt, body)):
        return None
    prof = [[big - r, 0.0, 1.0], [big + r, 0.0, 1.0]] if big else [[0.0, -r, 1.0], [0.0, r, 0.0]]
    side = unit(cross(ax, AXES[0] if abs(ax[0]) < 0.9 else AXES[1]))
    return {"op": "round", "base": list(c), "axis": list(ax), "u": side, "profile": prof, "faces": [g["id"] for g in grp]}


def _directions(grp: list[dict]) -> list:
    out: list = []
    planes = [f["n"] for f in grp if f["kind"] == "plane"]
    cand = [f["axis"] for f in grp if f["kind"] == "cylinder"]
    cand += [cross(m, n) for i, m in enumerate(planes) for n in planes[i + 1:]]
    cand += [cross(n, a) for n in planes for a in AXES] + planes + [a for a in AXES]
    for f in grp:
        if f.get("nurbs"):
            nu, ps = f["nurbs"]["nu"], f["nurbs"]["poles"]
            cand += [sub(ps[nu], ps[0]), sub(ps[1], ps[0])]
    for d in cand:
        if dot(d, d) > 1e-12 and not any(parallel(unit(d), x) for x in out):
            d = unit(d)
            out.append(next((list(a) for a in AXES if parallel(a, d)), d))
    return sorted(out, key=lambda d: not any(parallel(a, d) for a in AXES))


def _profile_cut(grp: list[dict], es: dict[int, dict], xyz: Any, in_stock: Any, corners: Any) -> dict | None:
    """The whole group as ONE outline cut along a direction, with a flat floor at one or both ends or through.
    corners: of the stock as it is built, so that a cut across an end takes all of it off."""
    for d in _directions(grp):
        a = next((list(x) for x in AXES if abs(dot(x, d)) < ATOL), None) or unit(cross(d, AXES[0] if abs(d[0]) < 0.9 else AXES[1]))
        b = cross(d, a)
        fs, le = G.to_frame(grp, es, (a, b, d))
        walls = [f for f in fs if G._constant(f)]
        floors = [f for f in fs if f["kind"] == "plane" and parallel(f["n"], (0, 0, 1))]
        if not walls or len(walls) + len(floors) != len(fs):
            continue
        up = {round(f["pt"][2], 3) for f in floors if f["n"][2] > 0}
        down = {round(f["pt"][2], 3) for f in floors if f["n"][2] < 0}
        chains = _chains(walls, le)
        if len(up) > 1 or len(down) > 1 or not chains or len(chains) != 1:
            continue
        pts = xyz @ np.array([a, b, d], float).T
        far = np.vstack([pts, corners @ np.array([a, b, d], float).T])
        ends = [far.min(0).tolist(), far.max(0).tolist()]
        own = [p for f in fs for p in points_of(f, le)]
        for lp in _closed(chains[0], ends, own):
            inside = pts[_within(pts[:, :2], np.array(_poly(lp)))]
            for reach in (ends, own):
                t0 = min(up) if up else min(p[2] for p in reach) - 1.0
                t1 = min(down) if down else max(p[2] for p in reach) + 1.0
                if t1 - t0 <= TOL:
                    continue
                deep = inside[(inside[:, 2] > t0 + NEAR) & (inside[:, 2] < t1 - NEAR)]
                if not any(gap(p, lp) > NEAR for p in deep.tolist()) and not _through_solid(
                        lp, (a, b, d), max(t0, min(p[2] for p in own)), min(t1, max(p[2] for p in own)), in_stock):
                    return {"op": "cut", "a": a, "b": b, "d": list(d), "lp": lp, "from": t0, "to": t1,
                            "through": not floors, "faces": [f["id"] for f in grp]}
    return None


def _through_solid(lp: dict, fr: tuple, t0: float, t1: float, in_stock: Any) -> bool:
    """Does the way the outline was closed (not the walls themselves) run through the stock? Then it is no real cut."""
    for (p, q) in lp.get("way", []):
        for k in range(1, 12):
            x, y = (p[0] + (q[0] - p[0]) * k / 12, p[1] + (q[1] - p[1]) * k / 12)
            for j in (0.13, 0.5, 0.87):
                t = t0 + (t1 - t0) * j
                if in_stock([x * fr[0][i] + y * fr[1][i] + t * fr[2][i] for i in range(3)]):
                    return True
    return False


def _segment(f: dict, le: dict[int, dict]) -> tuple | None:
    """A wall's trace (start, end, bulge | [points], curve) with the REMOVED side on its left."""
    pts = [p for e in f["edges"] for p in le[e]["pts"]]
    if f["kind"] == "plane":
        nl = math.hypot(f["n"][0], f["n"][1])
        t = (f["n"][1] / nl, -f["n"][0] / nl)
        s = [(p[0] - f["pt"][0]) * t[0] + (p[1] - f["pt"][1]) * t[1] for p in pts]
        p0, p1 = ((f["pt"][0] + k * t[0], f["pt"][1] + k * t[1]) for k in (min(s), max(s)))
        return p0, p1, 0.0, None
    if f["kind"] == "cylinder":
        c, r = f["base"][:2], f["r"]
        if f["sweep"] >= FULL or not pts:
            return None
        mid = math.atan2(f["pt"][1] - c[1], f["pt"][0] - c[0])
        ang = [(math.atan2(p[1] - c[1], p[0] - c[0]) - mid + math.pi) % (2 * math.pi) - math.pi for p in pts]
        t0, t1 = min(ang), max(ang)
        at = lambda t: (c[0] + r * math.cos(mid + t), c[1] + r * math.sin(mid + t))                     # noqa: E731
        if t1 - t0 < 1e-6:
            return None
        bul = math.tan((t1 - t0) / 4)
        return (at(t0), at(t1), bul, None) if G.radial(f) < 0 else (at(t1), at(t0), -bul, None)
    curve = shape_curve.directrix(f["nurbs"]) if f.get("nurbs") else None
    if not curve:
        return None
    ts = [shape_curve.closest(curve, p)[0] for p in pts]
    if max(ts) - min(ts) < 1e-9:
        return None
    lo, hi = shape_curve.domain(curve)
    if min(ts) - lo > 1e-7 * (hi - lo) or hi - max(ts) > 1e-7 * (hi - lo):
        curve = shape_curve.trim(curve, min(ts), max(ts))
    sp, sn = _on(f)[0] if _on(f) else f["samples"][0]
    line = shape_curve.sample(curve)[1]
    j = min(range(len(line) - 1), key=lambda i: math.dist(line[i], sp[:2]) + math.dist(line[i + 1], sp[:2]))
    if (line[j + 1][0] - line[j][0]) * sn[1] - (line[j + 1][1] - line[j][1]) * sn[0] < 0:
        curve = shape_curve.reverse(curve)
        line = line[::-1]
    return tuple(line[0]), tuple(line[-1]), [tuple(p) for p in line], curve


def _chains(walls: list[dict], le: dict[int, dict]) -> list[list[tuple]] | None:
    """The walls' traces joined end to start; None = one can't be read."""
    segs: list[tuple] = []
    for f in walls:
        s = _segment(f, le)
        if s is None:
            return None
        if not any(math.dist(s[0], q[0]) < NEAR and math.dist(s[1], q[1]) < NEAR for q in segs):
            segs.append(s)
    out = []
    while segs:
        k = next((i for i, s in enumerate(segs) if not any(math.dist(q[1], s[0]) < NEAR for q in segs if q is not s)), 0)
        chain = [segs.pop(k)]
        while True:
            nxt = next((i for i, s in enumerate(segs) if math.dist(chain[-1][1], s[0]) < NEAR), None)
            if nxt is None:
                break
            chain.append(segs.pop(nxt))
        out.append(chain)
    return out


def _tangent(s: tuple, at_end: bool) -> list[float]:
    if isinstance(s[2], list):
        p, q = (s[2][-2], s[2][-1]) if at_end else (s[2][0], s[2][1])
        return unit([q[0] - p[0], q[1] - p[1], 0.0])
    d = unit([s[1][0] - s[0][0], s[1][1] - s[0][1], 0.0])
    t = 2 * math.atan(s[2]) * (1 if at_end else -1)
    return [d[0] * math.cos(t) - d[1] * math.sin(t), d[0] * math.sin(t) + d[1] * math.cos(t), 0.0]


def _closed(chain: list[tuple], pts: list, own: list) -> list[dict]:
    """Closed outlines for the cut: the chain itself if it closes, else its ends run on straight out of the piece and
    the outline goes round outside it (round the whole piece first, then round the cut only)."""
    if math.dist(chain[0][0], chain[-1][1]) < NEAR:
        lp = _loop(chain, [])
        return [lp] if lp["area"] > 0 else []
    out = []
    for cloud in (pts, own + [[*s[k], 0.0] for s in chain for k in (0, 1)]):
        xs, ys = [p[0] for p in cloud], [p[1] for p in cloud]
        m = 1.0 if cloud is not pts else 2.0
        x0, x1, y0, y1 = min(xs) - m, max(xs) + m, min(ys) - m, max(ys) + m
        back, fwd = _tangent(chain[0], False), _tangent(chain[-1], True)
        e0 = _exit(chain[0][0], (-back[0], -back[1]), x0, x1, y0, y1)
        en = _exit(chain[-1][1], fwd, x0, x1, y0, y1)
        if e0 is None or en is None:
            continue
        lp = _loop(chain, [en, *_around(en, e0, x0, x1, y0, y1), e0])
        if lp["area"] > 0:
            out.append(lp)
    return out


def _loop(chain: list[tuple], rest: list) -> dict:
    segs = [(*s[:3], None, None, s[3]) for s in chain]
    way = [chain[-1][1], *rest, chain[0][0]] if rest else []
    segs += [(p, q, 0.0, None, None, None) for p, q in zip(way, way[1:]) if math.dist(p, q) > TOL]
    lp = G._loop_out(segs)
    lp["area"] = G.outline_moments(lp["pts"])[0]
    lp["way"] = [(p, q) for p, q in zip(way, way[1:]) if math.dist(p, q) > TOL]
    return lp


def _exit(p: Any, d: Any, x0: float, x1: float, y0: float, y1: float) -> tuple[float, float] | None:
    """Where a ray from p leaves the box."""
    ts = [((x1 if d[0] > 0 else x0) - p[0]) / d[0]] if abs(d[0]) > 1e-12 else []
    ts += [((y1 if d[1] > 0 else y0) - p[1]) / d[1]] if abs(d[1]) > 1e-12 else []
    t = min(ts) if ts else -1.0
    return (p[0] + t * d[0], p[1] + t * d[1]) if t > 0 else None


def _around(p: Any, q: Any, x0: float, x1: float, y0: float, y1: float) -> list[tuple[float, float]]:
    """Box corners passed counter-clockwise on the way from p to q (both on the box)."""
    w, h = x1 - x0, y1 - y0

    def s(v: Any) -> float:
        if abs(v[1] - y0) < 1e-7:
            return v[0] - x0
        if abs(v[0] - x1) < 1e-7:
            return w + v[1] - y0
        if abs(v[1] - y1) < 1e-7:
            return w + h + x1 - v[0]
        return 2 * w + h + y1 - v[1]
    full, a, b = 2 * (w + h), s(p), s(q)
    b += full if b <= a else 0.0
    corners = [(w, (x1, y0)), (w + h, (x1, y1)), (2 * w + h, (x0, y1)), (full, (x0, y0))]
    corners += [(t + full, c) for t, c in corners]
    return [c for t, c in corners if a + 1e-7 < t < b - 1e-7]


# ---- check --------------------------------------------------------------------
def volume(r: dict, n: int = 60) -> float:
    """What the reading explains, counted on a grid (about 0.5 %; a sanity check, compare_shapes is the proof). Cuts along
    a free-form surface are left out: with one the figure is too big."""
    st = r["stock"]
    polys = [(np.array(_poly(lp)), lp["area"] > 0) for lp in st["loops"]]
    allp = np.vstack([p for p, outer in polys if outer])
    lo, hi = np.array([*allp.min(0), st["from"]]), np.array([*allp.max(0), st["to"]])
    size = hi - lo
    if min(size) <= 0:
        return 0.0
    k = (n ** 3 / float(np.prod(size))) ** (1 / 3)
    num = [int(max(16, min(240, round(s * k)))) for s in size]
    ax = [lo[i] + (np.arange(num[i]) + 0.5) * size[i] / num[i] for i in range(3)]
    flat = np.stack(np.meshgrid(ax[0], ax[1], indexing="ij"), -1).reshape(-1, 2)
    keep = np.zeros(len(flat), bool)
    for poly, _ in polys:
        keep ^= _within(flat, poly)
    if not keep.any():
        return 0.0
    cell = sum(lp["area"] for lp in st["loops"]) * size[2] / (int(keep.sum()) * num[2])
    grid = np.concatenate([np.repeat(flat[keep], num[2], 0), np.tile(ax[2], int(keep.sum()))[:, None]], 1)
    solid = np.ones(len(grid), bool)

    def turned(base: Any, axis: Any, profile: list) -> None:
        q = grid - np.array(base)
        t = q @ np.array(axis)
        x = np.sqrt(np.maximum(0.0, (q * q).sum(1) - t * t))
        solid[_within(np.stack([x, t], 1), np.array(G.outline_points(profile)))] = False
    for c in r["cuts"]:
        if c["op"] == "trim":
            solid &= (grid - np.array(c["pt"])) @ np.array(c["n"]) <= 0
        elif c["op"] == "cut":
            q = grid @ np.array([c["a"], c["b"], c["d"]]).T
            deep = (q[:, 2] > c["from"]) & (q[:, 2] < c["to"]) & solid
            solid[deep] &= ~_within(q[deep][:, :2], np.array(_poly(c["lp"])))
        elif c["op"] == "round":
            turned(c["base"], c["axis"], c["profile"])
    for h in r["holes"]:
        fr = r["frame"]
        for p in h["parts"]:
            turned([dot(h["start"], d) for d in fr], [dot(h["axis"], d) for d in fr],
                   G.turned_outline({"profile": [[p["d1"] / 2, p["from"], 0.0], [p["d2"] / 2, p["to"], 0.0]]}))
    return float(cell * int(solid.sum()))


def _within(q: Any, poly: Any) -> Any:
    """Which of the points q lie inside the polygon."""
    out = np.zeros(len(q), bool)
    for a, b in zip(poly, np.roll(poly, -1, 0)):
        if a[1] != b[1]:
            cross_y = (a[1] > q[:, 1]) != (b[1] > q[:, 1])
            out ^= cross_y & (q[:, 0] < (b[0] - a[0]) * (q[:, 1] - a[1]) / (b[1] - a[1]) + a[0])
    return out
