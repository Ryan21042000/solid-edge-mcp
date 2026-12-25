"""Pure geometry behind read_shape / compare_shapes (no Solid Edge, unit tested). Lengths mm.

A body arrives as plain dicts (se/shape_read.extract):
  face = {id, kind, area, pt, n, edges, samples, sweep, [base, axis, r], [r2]}   n = OUTWARD normal at pt;
         kind plane | cylinder | cone | torus | sphere | other; sweep = angle covered about the axis (rad);
         samples = [(point, outward normal), ...] over a curved face
  edge = {id, kind line | circle | other, pts, closed, faces, [center, axis, r]}
analyze() cuts one piece into LAYERS along an axis (constant outline, taper, turned profile), HOLES and edge
ROUNDS; what doesn't fit is reported as unresolved, never guessed. volume = what the result explains: comparing it
with the real volume proves (or disproves) the reading.
Outlines are [a, b, bulge] vertices: bulge belongs to the segment STARTING there, tan(arc angle / 4), + = counter-
clockwise, 0 = straight line. Outer loops run counter-clockwise, inner loops clockwise."""
from __future__ import annotations

import itertools
import math
from typing import Any

from . import shape_curve

TOL = 2e-3          # mm: two positions are the same
ATOL = 1e-5         # directions
FULL = 2 * math.pi - 1e-3
FRAMES = {"top": ((1, 0, 0), (0, 1, 0), (0, 0, 1)),       # sketch a, sketch b, normal: as in the sketch tools
          "front": ((1, 0, 0), (0, 0, 1), (0, -1, 0)),
          "right": ((0, 1, 0), (0, 0, 1), (1, 0, 0))}
REVOLVED = ("cylinder", "cone", "torus", "sphere")


# ---- vectors ------------------------------------------------------------------
def dot(a: Any, b: Any) -> float:
    return sum(x * y for x, y in zip(a, b))


def sub(a: Any, b: Any) -> list[float]:
    return [x - y for x, y in zip(a, b)]


def add(a: Any, b: Any, k: float = 1.0) -> list[float]:
    return [x + k * y for x, y in zip(a, b)]


def cross(a: Any, b: Any) -> list[float]:
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def unit(a: Any) -> list[float]:
    n = math.sqrt(dot(a, a))
    return [x / n for x in a]


def parallel(a: Any, b: Any, tol: float = ATOL) -> bool:
    return abs(abs(dot(a, b)) - 1) < tol ** 2 * 10 or math.sqrt(dot(cross(a, b), cross(a, b))) < tol


def _line_gap(p: Any, base: Any, axis: Any) -> float:
    d = sub(p, base)
    r = add(d, axis, -dot(d, axis))
    return math.sqrt(dot(r, r))


def coaxial(f: dict, g: dict) -> bool:
    if g["kind"] == "sphere":
        return _line_gap(g["base"], f["base"], f["axis"]) < TOL
    return parallel(f["axis"], g["axis"]) and _line_gap(g["base"], f["base"], f["axis"]) < TOL


def radial(f: dict) -> float:
    """Outward normal . direction away from the axis, at the face's middle: > 0 = outer surface, < 0 = bore."""
    d = sub(f["pt"], f["base"])
    r = add(d, f["axis"], -dot(d, f["axis"]))
    k = math.sqrt(dot(r, r))
    return dot(r, f["n"]) / k if k > 1e-9 else 0.0


# ---- outlines -----------------------------------------------------------------
def _arc(p: Any, q: Any, bulge: float) -> tuple[tuple[float, float], float, float]:
    """(centre, radius, signed sweep) of a bulge segment."""
    sweep = 4 * math.atan(bulge)
    dx, dy = q[0] - p[0], q[1] - p[1]
    chord = math.hypot(dx, dy)
    h = chord * (1 - bulge * bulge) / (4 * bulge)      # centre offset to the left of p -> q
    c = ((p[0] + q[0]) / 2 - dy / chord * h, (p[1] + q[1]) / 2 + dx / chord * h)
    return c, math.dist(c, p[:2]), sweep


def outline_moments(pts: list) -> tuple[float, float, float]:
    """(signed area, area x centroid a, area x centroid b), exact for lines + arcs."""
    area = ma = mb = 0.0
    for p, q in zip(pts, pts[1:] + pts[:1]):
        c = p[0] * q[1] - q[0] * p[1]
        area += c / 2
        ma += (p[0] + q[0]) * c / 6
        mb += (p[1] + q[1]) * c / 6
        b = p[2] if len(p) > 2 else 0.0
        if abs(b) > 1e-12:
            ctr, r, s = _arc(p, q, b)
            seg = r * r * (s - math.sin(s)) / 2          # signed circular segment
            k = 4 * r * math.sin(abs(s) / 2) ** 3 / (3 * (abs(s) - math.sin(abs(s))))
            a0 = math.atan2(p[1] - ctr[1], p[0] - ctr[0]) + s / 2
            area += seg
            ma += seg * (ctr[0] + k * math.cos(a0))
            mb += seg * (ctr[1] + k * math.sin(a0))
    return area, ma, mb


def outline_points(pts: list, step_deg: float = 5.0) -> list[tuple[float, float]]:
    """The outline as a dense polygon (boxes, inside tests)."""
    out = []
    for p, q in zip(pts, pts[1:] + pts[:1]):
        out.append((p[0], p[1]))
        b = p[2] if len(p) > 2 else 0.0
        if abs(b) > 1e-12:
            c, r, s = _arc(p, q, b)
            a0 = math.atan2(p[1] - c[1], p[0] - c[0])
            n = max(2, int(abs(math.degrees(s)) / step_deg) + 1)
            out += [(c[0] + r * math.cos(a0 + s * i / n), c[1] + r * math.sin(a0 + s * i / n)) for i in range(1, n)]
    return out


def inside(p: Any, poly: list) -> bool:
    hit = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > p[1]) != (y2 > p[1]) and p[0] < (x2 - x1) * (p[1] - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def bulge_through(p: Any, m: Any, q: Any) -> float:
    """Bulge of the arc p -> q through m (0 when they are in line)."""
    u, v = (p[0] - m[0], p[1] - m[1]), (q[0] - m[0], q[1] - m[1])
    c = u[0] * v[1] - u[1] * v[0]
    if abs(c) < 1e-9 * max(1.0, math.hypot(*u) * math.hypot(*v)):
        return 0.0
    phi = math.atan2(abs(c), u[0] * v[0] + u[1] * v[1])   # angle at m; the arc's sweep = 2 (pi - phi)
    return math.tan((math.pi - phi) / 2) * (-1 if c > 0 else 1)


def simplify(pts: list) -> list:
    """Joins segments of one straight line / one circle (faces split by the modeller or a STEP file)."""
    pts = [list(p) + [0.0] * (3 - len(p)) for p in pts]
    i = 0
    while len(pts) > 2 and i < len(pts):
        n = len(pts)
        p, m, q = pts[i - 1], pts[i], pts[(i + 1) % n]
        b1, b2 = p[2], m[2]
        joined = None
        if abs(b1) < 1e-9 and abs(b2) < 1e-9:
            u, v = (m[0] - p[0], m[1] - p[1]), (q[0] - m[0], q[1] - m[1])
            lu, lv = math.hypot(*u), math.hypot(*v)
            if abs(u[0] * v[1] - u[1] * v[0]) <= 1e-6 * lu * lv + 1e-9 and u[0] * v[0] + u[1] * v[1] > 0:
                joined = 0.0
        elif b1 * b2 > 0 and math.dist(p[:2], q[:2]) > TOL:
            (c1, r1, s1), (c2, r2, s2) = _arc(p, m, b1), _arc(m, q, b2)
            if math.dist(c1, c2) < TOL and abs(r1 - r2) < TOL and abs(s1 + s2) < 2 * math.pi - 1e-3:
                joined = math.tan((s1 + s2) / 4)
        if joined is None:
            i += 1
        else:
            pts[i - 1][2] = joined
            pts.pop(i)
            i = max(0, i - 1)
    return pts


def circle_of(pts: list) -> tuple[float, float, float] | None:
    """(ca, cb, diameter) when the whole outline is one circle."""
    if not pts or any(abs(p[2]) < 1e-9 for p in pts):
        return None
    arcs = [_arc(p, q, p[2]) for p, q in zip(pts, pts[1:] + pts[:1])]
    c, r, _ = arcs[0]
    if all(math.dist(c, a[0]) < TOL and abs(a[1] - r) < TOL for a in arcs) and \
            abs(abs(sum(a[2] for a in arcs)) - 2 * math.pi) < 1e-3:
        return c[0], c[1], 2 * r
    return None


def describe(pts: list) -> dict:
    """What an outline is, in words a person would use: circle, rectangle, regular polygon, slot ..."""
    c = circle_of(pts)
    if c:
        return {"shape": "circle", "diameter": c[2], "center": [c[0], c[1]]}
    poly = outline_points(pts)
    lo = [min(p[k] for p in poly) for k in (0, 1)]
    hi = [max(p[k] for p in poly) for k in (0, 1)]
    out: dict[str, Any] = {"min": lo, "size": [hi[0] - lo[0], hi[1] - lo[1]]}
    n = len(pts)
    sides = [math.dist(p[:2], q[:2]) for p, q in zip(pts, pts[1:] + pts[:1])]
    if all(abs(p[2]) < 1e-9 for p in pts):
        if n == 4:
            d = [sub(q[:2], p[:2]) for p, q in zip(pts, pts[1:] + pts[:1])]
            if all(abs(dot(d[i], d[(i + 1) % 4])) < 1e-6 * sides[i] * sides[(i + 1) % 4] + 1e-9 for i in range(4)):
                if min(abs(d[0][0]), abs(d[0][1])) < TOL:
                    return {"shape": "rectangle", **out}
                return {"shape": "rectangle, turned", "sides": [sides[0], sides[1]],
                        "angle_deg": math.degrees(math.atan2(d[0][1], d[0][0])), **out}
        cen = [sum(p[k] for p in pts) / n for k in (0, 1)]
        rad = [math.dist(p[:2], cen) for p in pts]
        if n > 4 and max(sides) - min(sides) < 2 * TOL and max(rad) - min(rad) < 2 * TOL:
            return {"shape": f"regular {n}-gon", "across_flats": 2 * rad[0] * math.cos(math.pi / n),
                    "center": cen, **out}
        return {"shape": f"polygon, {n} corners", **out}
    radii = sorted({round(_arc(p, q, p[2])[1], 3) for p, q in zip(pts, pts[1:] + pts[:1]) if abs(p[2]) > 1e-9})
    name = "outline with arcs"
    lines = [k for k, p in enumerate(pts) if abs(p[2]) < 1e-9]
    if len(radii) == 1 and n == 4 and len(lines) == 2 and all(abs(abs(p[2]) - 1) < 1e-6 for p in pts if p[2]):
        name = "slot"
    elif len(radii) == 1 and n == 8 and len(lines) == 4 and \
            all(abs(p[2] - math.tan(math.pi / 8)) < 1e-6 for p in pts if p[2]):
        name = "rectangle with rounded corners"
    return {"shape": name, "arc_radii": radii, **out}


def circle_through(p: Any, q: Any, s: Any) -> tuple[list[float], list[float], float]:
    """(center, axis, radius) of the circle through three points in space."""
    a, b = sub(q, p), sub(s, p)
    n = cross(a, b)
    k = [(dot(a, a) * v - dot(b, b) * u) / (2 * dot(n, n)) for u, v in zip(a, b)]
    c = add(p, cross(k, n))
    return c, unit(n), math.dist(c, p)


# ---- faces --------------------------------------------------------------------
def on_face(f: dict) -> list:
    """The sample points that lie on the trimmed face (its parameter range is a box that can be larger)."""
    flags = f.get("on") or [True] * len(f["samples"])
    return [s for s, ok in zip(f["samples"], flags) if ok]


def normal_near(f: dict, p: Any) -> list[float]:
    """A face's normal at a point of its edge."""
    if f["kind"] == "plane":
        return f["n"]
    if f["kind"] in ("cylinder", "sphere", "torus"):
        def out(q: Any) -> list[float]:
            d = sub(q, f["base"])
            if f["kind"] != "sphere":
                flat = add(d, f["axis"], -dot(d, f["axis"]))
                d = flat if f["kind"] == "cylinder" else sub(d, [v * f["r"] for v in unit(flat)])
            return unit(d)
        s, n = min(f["samples"], key=lambda q: math.dist(q[0], p))
        return out(p) if dot(out(s), n) > 0 else [-v for v in out(p)]
    return min(f["samples"], key=lambda q: math.dist(q[0], p))[1]


def smooth_edges(f: dict, by_id: dict[int, dict], edges: dict[int, dict]) -> int:
    """How many of a face's edges run smoothly into the neighbour: an edge round has two, a cut has none."""
    out = 0
    for e in (edges[k] for k in f["edges"] if k in edges):
        mid = e["pts"][len(e["pts"]) // 2] if len(e["pts"]) > 2 else [(a + b) / 2 for a, b in zip(*e["pts"])]
        for h in e["faces"]:
            if h != f["id"] and h in by_id:
                lim = 0.9 if by_id[h]["kind"] == "other" else 0.9999 if f["kind"] == "cylinder" else 0.99
                out += dot(normal_near(by_id[h], mid), normal_near(f, mid)) > lim
    return out


# ---- pieces -------------------------------------------------------------------
def split_pieces(faces: list[dict], edges: dict[int, dict]) -> list[list[dict]]:
    """Faces joined by shared edges = one piece."""
    by_id = {f["id"]: f for f in faces}
    seen: set[int] = set()
    out = []
    for f in faces:
        if f["id"] in seen:
            continue
        stack, piece = [f["id"]], []
        seen.add(f["id"])
        while stack:
            g = by_id[stack.pop()]
            piece.append(g)
            for e in g["edges"]:
                for h in edges[e]["faces"]:
                    if h not in seen:
                        seen.add(h)
                        stack.append(h)
        out.append(piece)
    return out


def _on_ball(f: dict, edges: dict[int, dict], p: Any) -> bool:
    """Is a point of the sphere on this face? The way there over the ball, from a point well inside the face, crosses its
    edges an even number of times."""
    rings = [edges[k]["pts"] for k in f["edges"]]
    own = [s[0] for s in on_face(f)]
    if not rings or not own:
        return not rings
    start = max(own, key=lambda q: min(math.dist(q, x) for pts in rings for x in pts))
    q, p = sub(start, f["base"]), sub(p, f["base"])
    way = cross(q, p)
    if dot(way, way) < 1e-12 * f["r"] ** 4:                  # the same point, or the one right across the ball
        return dot(q, p) > 0
    n = 0
    for pts in rings:
        for a, b in zip(pts, pts[1:]):
            a, b = sub(a, f["base"]), sub(b, f["base"])
            seg = cross(a, b)
            if (dot(seg, q) > 0) != (dot(seg, p) > 0) and (dot(way, a) > 0) != (dot(way, b) > 0):
                x = cross(seg, way)                          # the two great circles meet at x and right across from it
                n += (dot(x, a) + dot(x, b) > 0) == (dot(x, q) + dot(x, p) > 0)
    return n % 2 == 0


def piece_box(piece: list[dict], edges: dict[int, dict]) -> tuple[list[float], list[float]]:
    pts: list = []
    for f in piece:
        pts += [s[0] for s in on_face(f)] + ([f["pt"]] if f["kind"] == "plane" else [])
        if f["kind"] == "sphere":                            # its farthest points, if the face covers them
            pts += [p for p in (add(f["base"], d, f["r"]) for d in (
                (1, 0, 0), (0, 1, 0), (0, 0, 1), (-1, 0, 0), (0, -1, 0), (0, 0, -1))) if _on_ball(f, edges, p)]
        for e in (edges[k] for k in f["edges"]):
            pts += e["pts"]
            if e["kind"] == "circle" and e["closed"]:
                ext = [e["r"] * math.sqrt(max(0.0, 1 - a * a)) for a in e["axis"]]
                pts += [add(e["center"], ext), add(e["center"], ext, -1)]
    return [min(p[k] for p in pts) for k in range(3)], [max(p[k] for p in pts) for k in range(3)]


def group_identical(pieces: list[list[dict]], edges: dict[int, dict]) -> list[dict]:
    """Pieces that are the same solid, only moved: [{faces, box, at: [offset from the first, ...]}]."""
    groups: list[dict] = []
    for p in pieces:
        lo, hi = piece_box(p, edges)
        sig = sorted((f["kind"], round(f["area"], 1), *(round(v, 1) + 0.0 for v in sub(f["pt"], lo))) for f in p)
        for g in groups:
            if len(sig) == len(g["sig"]) and all(
                    a[0] == b[0] and all(abs(x - y) <= 0.11 for x, y in zip(a[1:], b[1:]))
                    for a, b in zip(sig, g["sig"])):
                g["at"].append(sub(lo, g["box"][0]))
                break
        else:
            groups.append({"faces": p, "box": (lo, hi), "sig": sig, "at": [[0.0, 0.0, 0.0]]})
    return groups


# ---- holes --------------------------------------------------------------------
def find_holes(piece: list[dict], edges: dict[int, dict]) -> tuple[list[dict], set[int]]:
    """Full round bores (counterbores, countersinks, drill points, pocket floors included) and the face ids they
    use. hole = {start, axis (into the material), through, parts: [{d1, d2, from, to}], volume}."""
    bores = [f for f in piece if f["kind"] in ("cylinder", "cone") and radial(f) < -1e-6]
    groups: list[list[dict]] = []
    left = sorted(bores, key=lambda f: max(_line_gap(p, f["base"], f["axis"]) for p, _ in f["samples"]))
    while left:                                          # widest bore first: it owns the step to the next one
        grp = [left.pop()]
        grew = True
        while grew:
            grew = False
            ids = {e for f in grp for e in f["edges"]}
            floors = [p for p in piece if p["kind"] == "plane" and p["edges"] and p not in grp and
                      parallel(p["n"], grp[0]["axis"]) and
                      all(_ring_on(edges[e], grp[0]) for e in p["edges"]) and any(e in ids for e in p["edges"]) and
                      (_is_step(p, edges, ids))]
            for x in [f for f in left if coaxial(grp[0], f) and ids & set(f["edges"])] + floors:
                grp.append(x)
                if x in left:
                    left.remove(x)
                grew = True
        groups.append(grp)
    holes, used = [], set()
    for grp in groups:
        base, axis = grp[0]["base"], grp[0]["axis"]
        parts: dict[tuple, dict] = {}
        for f in (f for f in grp if f["kind"] != "plane"):
            pts = [q for e in f["edges"] for q in edges[e]["pts"]] + [s[0] for s in f["samples"]]
            tr = [(dot(sub(q, base), axis), _line_gap(q, base, axis)) for q in pts]
            t0, t1 = min(tr), max(tr)
            r0, r1 = (f["r"], f["r"]) if f["kind"] == "cylinder" else (t0[1], t1[1])
            key = (round(t0[0], 2), round(t1[0], 2), round(r0, 2), round(r1, 2))
            p = parts.setdefault(key, {"from": t0[0], "to": t1[0], "d1": 2 * r0, "d2": 2 * r1, "sweep": 0.0})
            p["sweep"] += f["sweep"]
        if not parts or any(p["sweep"] < FULL for p in parts.values()):
            continue
        ps = sorted(parts.values(), key=lambda p: p["from"])
        gid = {f["id"] for f in grp}
        ends = {"lo": False, "hi": False}
        mouth: dict[str, list[float]] = {"lo": [], "hi": []}
        for f in grp:
            for e in f["edges"]:
                if set(edges[e]["faces"]) - gid:
                    t = [dot(sub(q, base), axis) for q in edges[e]["pts"][:-1 if edges[e]["closed"] else None]]
                    side = "lo" if sum(t) / len(t) < (ps[0]["from"] + ps[-1]["to"]) / 2 else "hi"
                    ends[side] = True
                    mouth[side] += t
        if not (ends["lo"] or ends["hi"]):
            continue                                     # a closed inner void: not a drilled hole
        # a slanted mouth: the bore ends, on average, where its axis meets the surface
        mean = {k: sum(v) / len(v) for k, v in mouth.items() if v}
        real = [dict(p) for p in ps]
        real[0]["from"], real[-1]["to"] = mean.get("lo", ps[0]["from"]), mean.get("hi", ps[-1]["to"])
        vol = sum(math.pi / 12 * (p["d1"] ** 2 + p["d1"] * p["d2"] + p["d2"] ** 2) * (p["to"] - p["from"]) for p in real)
        wide_last = ends["hi"] and ps[-1]["d2"] > ps[0]["d1"] + TOL
        if not ends["lo"] or wide_last:                  # opening first; a through hole from its wide end
            axis = [-a for a in axis]
            ps = [{"from": -p["to"], "to": -p["from"], "d1": p["d2"], "d2": p["d1"]} for p in reversed(ps)]
        t0 = ps[0]["from"]
        holes.append({"start": add(base, axis, t0), "axis": [a + 0.0 for a in axis], "volume": vol,
                      "through": ends["lo"] and ends["hi"],
                      "parts": [{"d1": p["d1"], "d2": p["d2"], "from": p["from"] - t0, "to": p["to"] - t0} for p in ps]})
        used |= gid
    return holes, used


def _ring_on(e: dict, f: dict) -> bool:
    return e["kind"] == "circle" and parallel(e["axis"], f["axis"]) and _line_gap(e["center"], f["base"], f["axis"]) < TOL


def _is_step(p: dict, edges: dict[int, dict], ids: set[int]) -> bool:
    """A pocket floor / counterbore step: its LARGEST ring touches the bore (on an opening face the bore is the small
    ring, or the face has more than rings)."""
    rings = sorted(((edges[e]["r"], e) for e in p["edges"]), reverse=True)
    return any(e in ids for r, e in rings if rings[0][0] - r < TOL)


# ---- one piece along one axis --------------------------------------------------
def to_frame(piece: list[dict], edges: dict[int, dict], fr: tuple) -> tuple[list[dict], dict[int, dict]]:
    def loc(v: Any) -> list[float]:
        return [dot(v, fr[0]), dot(v, fr[1]), dot(v, fr[2])]
    fs, need = [], {}
    for f in piece:
        g = dict(f, pt=loc(f["pt"]), n=loc(f["n"]), samples=[(loc(p), loc(n)) for p, n in f["samples"]])
        for k in ("base", "axis"):
            if f.get(k) is not None:
                g[k] = loc(f[k])
        if f.get("nurbs"):
            g["nurbs"] = dict(f["nurbs"], poles=[loc(p) for p in f["nurbs"]["poles"]])
        fs.append(g)
        for e in f["edges"]:
            if e not in need:
                x = edges[e]
                need[e] = dict(x, pts=[loc(p) for p in x["pts"]])
                for k in ("center", "axis"):
                    if x.get(k) is not None:
                        need[e][k] = loc(x[k])
    return fs, need


def _levels(values: list[float]) -> list[float]:
    out: list[float] = []
    for v in sorted(values):
        if not out or v - out[-1] > TOL:
            out.append(v)
    return out


def _cut(e: dict, h: float) -> tuple[float, float] | None:
    """Where a straight edge crosses height h."""
    p, q = e["pts"][0], e["pts"][-1]
    if (p[2] - h) * (q[2] - h) >= 0:
        return None
    k = (h - p[2]) / (q[2] - p[2])
    return p[0] + k * (q[0] - p[0]), p[1] + k * (q[1] - p[1])


def _at(e: dict, h: float) -> tuple[float, float]:
    p, q = e["pts"][0], e["pts"][-1]
    k = (h - p[2]) / (q[2] - p[2])
    return p[0] + k * (q[0] - p[0]), p[1] + k * (q[1] - p[1])


def _segments(faces: list[dict], edges: dict[int, dict], live: set[int], a: float, b: float) -> list[tuple] | None:
    """The outline pieces at mid height, each running with the material on its LEFT:
    (start, end, bulge | [points], start edge id, end edge id[, exact curve]). None = can't be read."""
    h = (a + b) / 2
    segs: list[tuple] = []
    for f in faces:
        hits = []
        for e in (edges[k] for k in f["edges"] if k in live):
            lo, hi = min(p[2] for p in e["pts"]), max(p[2] for p in e["pts"])
            if lo < h < hi:
                if e["kind"] != "line":
                    return None
                hits.append((_cut(e, h), e["id"]))
        if len(hits) % 2:
            return None
        if f["kind"] == "plane":
            nl = math.hypot(f["n"][0], f["n"][1])
            d = (-f["n"][1] / nl, f["n"][0] / nl)
            hits.sort(key=lambda x: x[0][0] * d[0] + x[0][1] * d[1])
            segs += [(p[0], q[0], 0.0, p[1], q[1]) for p, q in zip(hits[::2], hits[1::2])]
            if not hits:
                return None
        elif f["kind"] == "cylinder":
            c, r = f["base"][:2], f["r"]
            sgn = 1 if radial(f) > 0 else -1
            if not hits:
                p, q = (c[0] + r, c[1]), (c[0] - r, c[1])
                segs += [(p, q, float(sgn), None, None), (q, p, float(sgn), None, None)]
                continue
            ang = sorted((math.atan2(p[1] - c[1], p[0] - c[0]) % (2 * math.pi), p, e) for p, e in hits)
            mid = math.atan2(f["pt"][1] - c[1], f["pt"][0] - c[0]) % (2 * math.pi)
            first = next((i for i in range(len(ang)) if ang[i][0] > mid), 0) - 1   # the arc holding the face's middle
            for k in range(0, len(ang), 2):
                s, t = ang[(first + k) % len(ang)], ang[(first + k + 1) % len(ang)]
                bul = math.tan(((t[0] - s[0]) % (2 * math.pi)) / 4)
                segs.append((s[1], t[1], bul, s[2], t[2]) if sgn > 0 else (t[1], s[1], -bul, t[2], s[2]))
        else:                                                    # a free curve swept straight along the axis
            if len(hits) not in (0, 2):
                return None
            curve = shape_curve.directrix(f["nurbs"]) if f.get("nurbs") else None
            if curve and hits:
                curve = shape_curve.between(curve, hits[0][0], hits[1][0])
            if curve:
                pts = [tuple(p) for p in shape_curve.sample(curve)[1]]
            else:
                flat = [edges[k] for k in f["edges"] if k in live and
                        max(p[2] for p in edges[k]["pts"]) - min(p[2] for p in edges[k]["pts"]) < TOL]
                low = [e for e in flat if abs(e["pts"][0][2] - min(x["pts"][0][2] for x in flat)) < TOL] if flat else []
                if len(low) != 1:
                    return None
                pts = [tuple(p[:2]) for p in low[0]["pts"]]
            k = min(range(len(f["samples"])), key=lambda i: min(math.dist(f["samples"][i][0][:2], q) for q in pts))
            sp, sn = f["samples"][k]
            j = min(range(len(pts) - 1), key=lambda i: math.dist(pts[i], sp[:2]) + math.dist(pts[i + 1], sp[:2]))
            t = (pts[j + 1][0] - pts[j][0], pts[j + 1][1] - pts[j][1])
            if t[1] * sn[0] - t[0] * sn[1] < 0:
                pts.reverse()
                curve = shape_curve.reverse(curve) if curve else None
            ids = (None, None)
            if hits:
                ids = tuple(min(hits, key=lambda x: math.dist(x[0], p))[1] for p in (pts[0], pts[-1]))
            segs.append((pts[0], pts[-1], pts, *ids, curve))
    return segs


def _chain(segs: list[tuple]) -> list[list[tuple]] | None:
    left, loops = list(segs), []
    while left:
        loop = [left.pop(0)]
        while math.dist(loop[0][0], loop[-1][1]) > 5 * TOL or (len(loop) == 1 and not isinstance(loop[0][2], list)):
            nxt = [s for s in left if math.dist(s[0], loop[-1][1]) < 5 * TOL]
            if not nxt:
                return None
            loop.append(nxt[0])
            left.remove(nxt[0])
        loops.append(loop)
    return loops


def _loop_out(loop: list[tuple]) -> dict:
    """{pts, free}: free = "closed" (one smooth closed curve), "mixed" (with free curves, pts follow them in short
    lines), None. exact = {points, splines} for sketch_from_points when every free curve is known exactly."""
    free = [s for s in loop if isinstance(s[2], list)]
    exact = None
    if free and all(len(s) > 5 and s[5] for s in free):
        exact = {"points": [[*s[0], 0.0 if isinstance(s[2], list) else s[2]] for s in loop],
                 "splines": [{"at": i, **s[5]} for i, s in enumerate(loop) if isinstance(s[2], list)]}
    if len(loop) == 1 and free:
        pts = [[*p, 0.0] for p in loop[0][2][:-1]]
        return {"pts": pts, "free": "closed", "exact": exact}
    pts = []
    for s in loop:
        if isinstance(s[2], list):
            pts += [[*p, 0.0] for p in s[2][:-1]]
        else:
            pts.append([*s[0], s[2]])
    return {"pts": simplify(pts), "free": "mixed" if free else None, "exact": exact}


def _radius_at(f: dict, t: float, side: float) -> float | None:
    """Radius of a revolved face at height t (frame coordinates, axis = height). side: +1 outer half of a torus."""
    if f["kind"] == "cylinder":
        return f["r"]
    if f["kind"] == "cone":
        rt = sorted((p[2], math.dist(p[:2], f["base"][:2])) for p, _ in f["samples"])
        (t0, r0), (t1, r1) = rt[0], rt[-1]
        return max(0.0, r0 + (r1 - r0) * (t - t0) / (t1 - t0)) if t1 - t0 > 1e-9 else None
    big, small = (f["r"], f["r2"]) if f["kind"] == "torus" else (0.0, f["r"])
    q = small ** 2 - (t - f["base"][2]) ** 2
    return big + side * math.sqrt(max(0.0, q)) if q > -TOL * small else None


def _turned(faces: list[dict], a: float, b: float) -> dict | None:
    """One outer surface of revolution between two levels: {center, profile: [[r, t, bulge], [r, t, 0]]}."""
    f0 = faces[0]
    if any(f["kind"] not in REVOLVED or (f["kind"] != "sphere" and not parallel(f["axis"], (0, 0, 1))) or
           math.dist(f["base"][:2], f0["base"][:2]) > TOL for f in faces):
        return None
    if any(f["kind"] != f0["kind"] or abs(f.get("r", 0) - f0.get("r", 0)) > TOL and f["kind"] != "cone" for f in faces):
        return None
    if f0["kind"] == "sphere":
        if dot(sub(f0["pt"], f0["base"]), f0["n"]) < 0 or not any(f.get("round_about") for f in faces):
            return None
    elif sum(f["sweep"] for f in faces) < FULL or radial(f0) < -1e-6:
        return None
    h = (a + b) / 2
    side = 1.0
    if f0["kind"] == "torus":
        near = min((s for f in faces for s in f["samples"] if a - TOL <= s[0][2] <= b + TOL),
                   key=lambda s: abs(s[0][2] - h), default=None)
        if near is None:
            return None
        side = 1.0 if math.dist(near[0][:2], f0["base"][:2]) > f0["r"] else -1.0
    r = [_radius_at(f0, t, side) for t in (a, h, b)]
    if any(v is None for v in r):
        return None
    bul = bulge_through((r[0], a), (r[1], h), (r[2], b))
    return {"center": list(f0["base"][:2]), "profile": [[r[0], a, bul], [r[2], b, 0.0]]}


def _taper(faces: list[dict], edges: dict[int, dict], live: set[int], a: float, b: float) -> list[dict] | None:
    """Straight taper (all flat sides): each loop at the start and the end level, corners in the same order."""
    if any(f["kind"] != "plane" or math.hypot(f["n"][0], f["n"][1]) < 1e-6 for f in faces):
        return None
    segs = _segments(faces, edges, live, a, b)
    loops = _chain(segs) if segs else None
    if not loops:
        return None
    out = []
    for lp in loops:
        ids = [s[3] for s in lp]
        ends = [[list(_at(edges[i], t)) + [0.0] for i in ids] for t in (a, (a + b) / 2, b)]
        if any(abs(outline_moments(p)[0]) < 1e-3 for p in ends):
            return None
        out.append({"start": ends[0], "mid": ends[1], "end": ends[2], "area": outline_moments(ends[1])[0]})
    return out if all(o["area"] > 0 for o in out) else None


def _constant(f: dict) -> bool:
    if f["kind"] == "plane":
        return abs(f["n"][2]) < ATOL
    if f["kind"] == "cylinder":
        return parallel(f["axis"], (0, 0, 1))
    return f["kind"] == "other" and bool(f["samples"]) and all(abs(n[2]) < 1e-4 for _, n in f["samples"])


def _poles(f: dict, es: dict[int, dict], live: set[int]) -> list[float]:
    """Heights of the poles a spherical face covers (its samples don't reach them)."""
    z, r = f["base"][2], f["r"]
    rings = [sum(p[2] for p in es[e]["pts"]) / len(es[e]["pts"]) for e in f["edges"] if e in live and
             max(p[2] for p in es[e]["pts"]) - min(p[2] for p in es[e]["pts"]) < 5 * TOL]
    if len(rings) != len([e for e in f["edges"] if e in live]) or len(rings) > 1:
        return []
    if not rings:
        return [z - r, z + r]
    up = f["area"] / (2 * math.pi * r)                       # height of the cap: which side of its ring is it?
    if abs(abs(rings[0] - z) - 0) > 1e-3 * r:
        return [z + r] if abs(z + r - rings[0] - up) < abs(rings[0] - z + r - up) else [z - r]
    on = on_face(f) or f["samples"]
    return [z + r] if sum(p[2] for p, _ in on) / max(1, len(on)) > rings[0] else [z - r]


def analyze(piece: list[dict], edges: dict[int, dict], fr: tuple) -> dict:
    """Read one piece along the frame's normal: {layers, holes, unresolved, volume, approx}."""
    holes, used = find_holes(piece, edges)
    dead = {e for f in piece if f["id"] in used for e in f["edges"]}
    faces, es = to_frame([f for f in piece if f["id"] not in used], edges, fr)
    live = {e for f in faces for e in f["edges"]} - dead
    span: dict[int, tuple[float, float]] = {}
    lv: list[float] = []
    for f in faces:
        ts = [p[2] for e in f["edges"] if e in live for p in es[e]["pts"]]
        along = f["kind"] == "sphere" or (f["kind"] in REVOLVED and parallel(f["axis"], (0, 0, 1)))
        if along or f["kind"] == "other":
            ts += [p[2] for p, _ in (on_face(f) or f["samples"])]
        if f["kind"] == "plane" and parallel(f["n"], (0, 0, 1)):
            ts = [f["pt"][2]]
            lv.append(ts[0])
        if not ts:
            ts = [f["pt"][2]]
        if f["kind"] == "sphere":
            ts += _poles(f, es, live)
            f["round_about"] = all(max(p[2] for p in es[e]["pts"]) - min(p[2] for p in es[e]["pts"]) < 5 * TOL
                                   for e in f["edges"] if e in live)      # its own axis says nothing: a ball has none
        span[f["id"]] = (min(ts), max(ts))
        if along:
            lv += span[f["id"]]
    for e in (es[k] for k in live):
        t = [p[2] for p in e["pts"]]
        lv += [min(t), max(t)] if e["closed"] else [t[0], t[-1]]
    lv += [min(a for a, _ in span.values()), max(b for _, b in span.values())]     # a round end can bulge past its edges
    lv = _levels(lv)
    layers: list[dict] = []
    for a, b in zip(lv, lv[1:]):
        h = (a + b) / 2
        hit = [f for f in faces if span[f["id"]][0] < h < span[f["id"]][1]]
        if not hit:
            continue
        lay: dict[str, Any] = {"from": a, "to": b}
        if all(_constant(f) for f in hit):
            segs = _segments(hit, es, live, a, b)
            loops = _chain(segs) if segs else None
            if loops:
                ls = [_loop_out(lp) for lp in loops]
                for lp in ls:
                    lp["area"] = outline_moments(lp["pts"])[0]
                if sum(lp["area"] for lp in ls) > 0:
                    layers.append({**lay, "type": "straight", "loops": ls})
                    continue
        else:
            t = _turned(hit, a, b)
            if t:
                layers.append({**lay, "type": "turned", **t})
                continue
            tp = _taper(hit, es, live, a, b)
            if tp:
                layers.append({**lay, "type": "taper", "loops": tp})
                continue
        layers.append({**lay, "type": "unresolved", "faces": [f["id"] for f in hit]})
    for x in layers:
        if x["type"] == "taper":
            x["faces"] = [f["id"] for f in faces if span[f["id"]][0] < (x["from"] + x["to"]) / 2 < span[f["id"]][1]]
    layers = _merge_straight(layers)
    by_id = {f["id"]: f for f in faces}
    layers = _resolve_bevels(_resolve_rounds(layers, by_id), by_id)
    layers = _merge_turned(layers)
    volume = sum(_volume(x) for x in layers) - sum(h["volume"] for h in holes)
    bad = [x for x in layers if x["type"] == "unresolved"]
    approx = any(x.get("rounds") for x in layers) or any(
        lp.get("free") for x in layers if x["type"] == "straight" for lp in x["loops"])
    return {"layers": layers, "holes": holes, "unresolved": bad, "volume": volume, "approx": approx,
            "steps": sum(len(x.get("loops", [1])) + len(x.get("rounds", [])) + len(x.get("bevels", [])) for x in layers)}


def _same_loops(a: list[dict], b: list[dict]) -> bool:
    if len(a) != len(b):
        return False
    def key(lp: dict) -> list:
        xs = [p[0] for p in outline_points(lp["pts"])]
        ys = [p[1] for p in outline_points(lp["pts"])]
        return [lp["area"], min(xs), max(xs), min(ys), max(ys), *outline_moments(lp["pts"])[1:]]
    ka, kb = sorted(map(key, a)), sorted(map(key, b))
    return all(abs(x - y) < 1e-6 * max(1.0, abs(x)) + 5 * TOL for p, q in zip(ka, kb) for x, y in zip(p, q))


def _merge_straight(layers: list[dict]) -> list[dict]:
    """A level that only comes from another feature doesn't split an unchanged outline."""
    out: list[dict] = []
    for x in layers:
        p = out[-1] if out else None
        if p and p["type"] == x["type"] == "straight" and abs(p["to"] - x["from"]) < TOL and \
                _same_loops(p["loops"], x["loops"]):
            p["to"] = x["to"]
        else:
            out.append(x)
    return out


def _resolve_rounds(layers: list[dict], faces: dict[int, dict]) -> list[dict]:
    """An unresolved end layer that is only edge rounds of radius = its height on the straight layer beside it:
    extend the straight layer and note the rounds ({radius, level, segments: [indexes] | "all"})."""
    out = list(layers)
    for i, x in enumerate(layers):
        if x["type"] != "unresolved":
            continue
        h = x["to"] - x["from"]
        for j, at_end in ((i - 1, True), (i + 1, False)):
            if not 0 <= j < len(layers) or layers[j]["type"] != "straight":
                continue
            base = layers[j]
            if abs((base["to"] - x["from"]) if at_end else (base["from"] - x["to"])) > TOL:
                continue
            if len(base["loops"]) != 1 or base["loops"][0]["free"]:
                continue
            pts = base["loops"][0]["pts"]
            hit, ok = set(), True
            for f in (faces[k] for k in x["faces"]):
                if _constant(f):
                    continue
                rad = f["r2"] if f["kind"] == "torus" else f.get("r") if f["kind"] in ("cylinder", "sphere") else None
                out_dir = f["n"][2] * (1 if at_end else -1)
                if rad is None or abs(rad - h) > TOL or out_dir < 1e-3:
                    ok = False
                    break
                if f["kind"] == "sphere":
                    continue
                seg = _segment_of(f, pts, rad)
                if seg is None:
                    ok = False
                    break
                hit.add(seg)
            if ok and hit:
                level = x["to"] if at_end else x["from"]
                base["to" if at_end else "from"] = level
                base.setdefault("rounds", []).append(
                    {"radius": h, "level": level, "segments": "all" if len(hit) == len(pts) else sorted(hit)})
                out.remove(x)
                break
    return out


def _resolve_bevels(layers: list[dict], faces: dict[int, dict]) -> list[dict]:
    """An end layer whose sides lean in by the same amount all the way round (flat along the straight sides, a cone along
    the arcs) = chamfered edges of the straight layer beside it: {setback (in from the side), height, level, segments}."""
    out = list(layers)
    for i, x in enumerate(layers):
        if x["type"] not in ("unresolved", "taper"):
            continue
        h = x["to"] - x["from"]
        for j, at_end in ((i - 1, True), (i + 1, False)):
            if not 0 <= j < len(layers) or layers[j]["type"] != "straight" or len(layers[j]["loops"]) != 1:
                continue
            base = layers[j]
            joint, level = (x["from"], x["to"]) if at_end else (x["to"], x["from"])
            if abs((base["to"] if at_end else base["from"]) - joint) > TOL or base["loops"][0]["free"]:
                continue
            pts = base["loops"][0]["pts"]
            got: dict[int, float] = {}
            for f in (faces[k] for k in x["faces"]):
                if _constant(f):
                    continue
                k = _leaning_side(f, pts, joint, level)
                if k is None:
                    got = {}
                    break
                got[k[0]] = k[1]
            s = got and sum(got.values()) / len(got)
            if not got or s <= TOL or max(got.values()) - min(got.values()) > 2 * TOL:
                continue
            if x["type"] == "taper" and (len(got) < len(pts) or h > 60 or not 0.1 < h / s < 10):
                continue                                     # a tapered post, not an edge treatment
            base["to" if at_end else "from"] = level
            base.setdefault("bevels", []).append({"setback": s, "height": h, "level": level, "at_end": at_end,
                                                  "segments": "all" if len(got) == len(pts) else sorted(got)})
            out.remove(x)
            break
    return out


def _leaning_side(f: dict, pts: list, joint: float, level: float) -> tuple[int, float] | None:
    """(outline segment, how far the face leans in at `level`) of a flat or conical face that starts on it at `joint`."""
    for k, (p, q) in enumerate(zip(pts, pts[1:] + pts[:1])):
        if f["kind"] == "plane" and abs(p[2]) < 1e-9:
            d = unit([q[0] - p[0], q[1] - p[1]])
            m = (-d[1], d[0])
            a = f["n"][0] * m[0] + f["n"][1] * m[1]
            if a > -1e-6 or abs(f["n"][0] * d[0] + f["n"][1] * d[1]) > ATOL or \
                    abs(dot(f["n"], sub([p[0], p[1], joint], f["pt"]))) > 2 * TOL:
                continue
            t = (f["pt"][0] - p[0]) * d[0] + (f["pt"][1] - p[1]) * d[1]
            if -TOL < t < math.dist(p[:2], q[:2]) + TOL:
                return k, -dot(f["n"], sub([p[0], p[1], level], f["pt"])) / a
        if f["kind"] == "cone" and abs(p[2]) > 1e-9 and parallel(f["axis"], (0, 0, 1)):
            c, r, _ = _arc(p, q, p[2])
            r0, r1 = _radius_at(f, joint, 1.0), _radius_at(f, level, 1.0)
            if math.dist(c, f["base"][:2]) < 5 * TOL and r0 is not None and abs(r0 - r) < 5 * TOL:
                return k, (r - r1) * (1 if p[2] > 0 else -1)
    return None


def _segment_of(f: dict, pts: list, rad: float) -> int | None:
    """The outline segment an edge round belongs to."""
    for k, (p, q) in enumerate(zip(pts, pts[1:] + pts[:1])):
        if f["kind"] == "cylinder" and abs(p[2]) < 1e-9 and abs(f["axis"][2]) < ATOL:
            d = unit([q[0] - p[0], q[1] - p[1]])
            off = (f["base"][0] - p[0]) * -d[1] + (f["base"][1] - p[1]) * d[0]
            if abs(d[0] * f["axis"][1] - d[1] * f["axis"][0]) < ATOL and abs(off - rad) < 5 * TOL:
                t = (f["pt"][0] - p[0]) * d[0] + (f["pt"][1] - p[1]) * d[1]
                if -TOL < t < math.dist(p[:2], q[:2]) + TOL:
                    return k
        if f["kind"] == "torus" and abs(p[2]) > 1e-9:
            c, r, s = _arc(p, q, p[2])
            if math.dist(c, f["base"][:2]) < 5 * TOL and abs(abs(r - f["r"]) - rad) < 5 * TOL:
                return k if circle_of(pts) is None else (0 if len(pts) == 1 else k)
    return None


def _merge_turned(layers: list[dict]) -> list[dict]:
    """Neighbouring round layers on one axis = one turned profile (a stepped or shaped turned part)."""
    def as_turned(x: dict) -> dict | None:
        if x["type"] == "turned":
            return x
        if x["type"] == "straight" and len(x["loops"]) == 1 and not x.get("rounds"):
            c = circle_of(x["loops"][0]["pts"])
            if c:
                return {"center": [c[0], c[1]], "profile": [[c[2] / 2, x["from"], 0.0], [c[2] / 2, x["to"], 0.0]]}
        return None
    out: list[dict] = []
    for x in layers:
        t, p = as_turned(x), out[-1] if out else None
        pt = as_turned(p) if p else None
        if t and pt and abs(p["to"] - x["from"]) < TOL and math.dist(t["center"], pt["center"]) < TOL:
            prof = [list(v) for v in pt["profile"]]
            new = [list(v) for v in t["profile"]]
            if math.dist(prof[-1][:2], new[0][:2]) < TOL:
                prof.pop()
            out[-1] = {"from": p["from"], "to": x["to"], "type": "turned", "center": pt["center"], "profile": prof + new}
        else:
            out.append(x)
    return out


def turned_outline(x: dict) -> list:
    """Half section [r, t, bulge], closed along the axis."""
    if "outline" in x:                                       # shape_lathe: the whole section, bores included
        return x["outline"]
    prof = [list(p) for p in x["profile"]]
    out = [[0.0, prof[0][1], 0.0]] if prof[0][0] > TOL else []
    out += prof
    if prof[-1][0] > TOL:
        out.append([0.0, prof[-1][1], 0.0])
    return simplify(out)


def _offset_law(pts: list) -> tuple[float, float]:
    """(perimeter, c): the outline moved in by s has the area A - perimeter * s + c * s^2."""
    per = c = 0.0
    dirs = []
    for p, q in zip(pts, pts[1:] + pts[:1]):
        a = math.atan2(q[1] - p[1], q[0] - p[0])
        s = 4 * math.atan(p[2])
        per += math.dist(p[:2], q[:2]) if abs(p[2]) < 1e-9 else abs(s) * _arc(p, q, p[2])[1]
        c += s / 2
        dirs.append((a - s / 2, a + s / 2))
    for (_, end), (start, _) in zip(dirs, dirs[1:] + dirs[:1]):
        c += math.tan(((start - end + math.pi) % (2 * math.pi) - math.pi) / 2)
    return per, c


def _volume(x: dict) -> float:
    h = x["to"] - x["from"]
    if x["type"] == "straight":
        v = sum(lp["area"] for lp in x["loops"]) * h
        for r in x.get("rounds", []):                    # straight edges exact, corners not
            pts = x["loops"][0]["pts"]
            segs = range(len(pts)) if r["segments"] == "all" else r["segments"]
            for k in segs:
                p, q = pts[k], pts[(k + 1) % len(pts)]
                ln = math.dist(p[:2], q[:2])
                if abs(p[2]) > 1e-9:
                    _, rr, s = _arc(p, q, p[2])
                    ln = abs(s) * max(0.0, rr - 0.223 * r["radius"] * (1 if p[2] > 0 else -1))
                v -= (1 - math.pi / 4) * r["radius"] ** 2 * ln
        for b in x.get("bevels", []):
            pts, s = x["loops"][0]["pts"], b["setback"]
            if b["segments"] == "all":                      # an outline moved in by s has the area A - P s + c s^2
                per, c = _offset_law(pts)
                v -= b["height"] * (per * s / 2 - c * s * s / 3)
            else:
                v -= s * b["height"] / 2 * sum(math.dist(pts[k][:2], pts[(k + 1) % len(pts)][:2]) for k in b["segments"])
        return v
    if x["type"] == "taper":
        return sum((outline_moments(lp["start"])[0] + 4 * outline_moments(lp["mid"])[0] + outline_moments(lp["end"])[0])
                   * h / 6 for lp in x["loops"])
    if x["type"] == "turned":
        return 2 * math.pi * abs(outline_moments(turned_outline(x))[1])
    return 0.0


def candidate_frames(piece: list[dict]) -> list[tuple[str | None, tuple]]:
    """The three model directions, then the piece's own (tilted) ones: the direction the most side area runs along
    first (a leaning leg with ends cut level shows it only as the crossing of its side planes)."""
    planes = sorted((f for f in piece if f["kind"] == "plane"), key=lambda f: -f["area"])
    dirs = [f["n"] for f in planes] + [f["axis"] for f in piece if f["kind"] in ("cylinder", "cone")]
    big: list[Any] = []
    for f in planes:
        if len(big) < 6 and not any(parallel(f["n"], n, 1e-4) for n in big):
            big.append(f["n"])
    for i, m in enumerate(big):
        for n in big[i + 1:]:
            c = cross(m, n)
            if dot(c, c) > 1e-4:
                dirs.append(unit(c))
    seen: list[Any] = [v[2] for v in FRAMES.values()]
    own: list[tuple[float, Any]] = []
    for d in dirs:
        if any(parallel(d, s, 1e-4) for s in seen):
            continue
        w = unit(d if max(d, key=abs) > 0 else [-v for v in d])
        seen.append(w)
        side = sum(f["area"] for f in piece if (f["kind"] == "plane" and abs(dot(f["n"], w)) < ATOL) or
                   (f["kind"] == "cylinder" and parallel(f["axis"], w)))
        end = sum(f["area"] for f in planes if parallel(f["n"], w))
        own.append((side + 0.5 * end, w))
    out: list[tuple[str | None, tuple]] = [(k, v) for k, v in FRAMES.items()]
    for _, w in sorted(own, key=lambda x: -x[0])[:6]:
        side_n = next((f["n"] for f in planes if abs(dot(f["n"], w)) < 1e-4), None)
        u = unit(side_n) if side_n else unit(cross((0, 0, 1) if abs(w[2]) < 0.9 else (1, 0, 0), w))
        u = unit(add(u, w, -dot(u, w)))
        out.append((None, (u, cross(w, u), w)))
    return out


def best_reading(piece: list[dict], edges: dict[int, dict], volume: float | None, prefer: Any = None) -> dict:
    """The axis that explains the piece best. Adds plane (None = tilted), frame, explained_pct, complete.
    prefer = a direction to take when it explains the piece (a pocket is read from its mouth)."""
    best = None
    for plane, fr in sorted(candidate_frames(piece), key=lambda c: not (prefer and parallel(c[1][2], prefer))):
        if plane is None and best and best["complete"] and best["plane"]:
            break
        r = analyze(piece, edges, fr)
        pct = 100 * r["volume"] / volume if volume else None
        off = abs(pct - 100) if pct is not None else 0.0
        r.update(plane=plane, frame=fr, explained_pct=pct,
                 complete=not r["unresolved"] and bool(r["layers"]) and off < (1.0 if r["approx"] else 0.01))
        rank = (not r["complete"], bool(r["unresolved"]), round(off, 1), r["approx"], r["steps"])
        if best is None or rank < best["rank"]:
            best = {**r, "rank": rank}
        if prefer and r["complete"] and parallel(fr[2], prefer):
            break
    return best


# ---- build steps ---------------------------------------------------------------
def _rnd(pts: list) -> list:
    return [[round(p[0], 6), round(p[1], 6)] + ([round(p[2], 9)] if len(p) > 2 and abs(p[2]) > 1e-9 else [])
            for p in pts]


def _sketch(plane: str, offset: float, lp: dict) -> dict:
    c = circle_of(lp["pts"])
    if c:
        return {"tool": "sketch_circle", "plane": plane, "offset": round(offset, 6), "cx": round(c[0], 6),
                "cy": round(c[1], 6), "diameter": round(c[2], 6)}
    s = {"tool": "sketch_from_points", "plane": plane, "offset": round(offset, 6), "points": _rnd(lp["pts"])}
    if lp.get("exact"):
        s["points"] = _rnd(lp["exact"]["points"])
        s["splines"] = [{**c, "poles": _rnd(c["poles"]), "knots": [round(k, 12) for k in c["knots"]]}
                        for c in lp["exact"]["splines"]]
    elif lp.get("free") == "closed":
        s["smooth"] = True
    return s


def moved(lp: dict, du: float, dv: float) -> dict:
    """An outline moved in its sketch plane."""
    out = {**lp, "pts": [[p[0] + du, p[1] + dv, *p[2:]] for p in lp["pts"]]}
    if lp.get("exact"):
        out["exact"] = {"points": [[p[0] + du, p[1] + dv, *p[2:]] for p in lp["exact"]["points"]],
                        "splines": [{**c, "poles": [[p[0] + du, p[1] + dv] for p in c["poles"]]}
                                    for c in lp["exact"]["splines"]]}
    return out


def _side_plane(w: Any) -> str:
    return "right" if abs(w[1]) > 0.5 else "front"       # a sketch plane that contains the axis


def _is_model(w: Any) -> bool:
    return any(parallel(w, v[2]) for v in FRAMES.values())


def _free_plane(point: Any, normal: Any, x_dir: Any) -> dict:
    return {"tool": "add_plane", "point": [round(v, 6) for v in point], "normal": [round(v, 12) + 0.0 for v in normal],
            "x_dir": [round(v, 12) + 0.0 for v in x_dir]}


def revolve_steps(center3: Any, w: Any, u: Any, outline: list, before: int) -> list[dict]:
    """Revolve an outline [r, t, bulge] about the axis through center3 along w; on a leaning axis it is drawn on a plane
    of its own (x = u, square to w). before = number of steps already there."""
    if _is_model(w):
        return [_revolve(center3, w, outline)]
    return [_free_plane(center3, cross(u, w), u),
            {"tool": "revolve", "plane": f"${before + 1}.plane_id", "points": _rnd(outline), "axis": [[0.0, 0.0], [0.0, 100.0]]}]


def _revolve(center3: Any, w: Any, outline: list) -> dict:
    """Revolve arguments: outline [r, t, bulge] about the axis through center3 along w (a model direction)."""
    plane = _side_plane(w)
    u, v, n = FRAMES[plane]
    d = u if abs(dot(u, w)) < 0.5 else v
    det = dot(d, u) * dot(w, v) - dot(d, v) * dot(w, u)
    pts = []
    for r, t, b in outline:
        p = add(add(center3, d, r), w, t)
        pts.append([dot(p, u), dot(p, v), b * (1 if det > 0 else -1)])
    ax = [[round(dot(p, u), 6), round(dot(p, v), 6)] for p in (center3, add(center3, w, 100.0))]
    return {"tool": "revolve", "plane": plane, "offset": round(dot(center3, n), 6), "points": _rnd(pts), "axis": ax}


def build_steps_for(r: dict, name: str, move: Any = (0.0, 0.0, 0.0)) -> tuple[list[dict], list[str]]:
    """(steps for build_steps in mm, what they leave out). The steps make ONE body called `name`, at the original
    place + move. A leaning piece is sketched on a plane of its own (add_plane)."""
    missing: list[str] = []
    plane, (u, v, w) = r["plane"], r["frame"]
    steps: list[dict] = []
    bodies: list[str] = []
    if plane is None:
        steps.append(_free_plane(move, w, u))
        plane, (mu, mv, mw) = "$1.plane_id", (0.0, 0.0, 0.0)
    else:
        mu, mv, mw = dot(move, u), dot(move, v), dot(move, w)

    def shift(pts: list) -> list:
        return [[p[0] + mu, p[1] + mv, *p[2:]] for p in pts]

    def new_body() -> str:
        bodies.append(name if not bodies else f"{name} PART {len(bodies) + 1}")
        steps.append({"tool": "add_body", "name": bodies[-1]})
        return bodies[-1]
    for x in r["layers"]:
        a, h = x["from"] + mw, x["to"] - x["from"]
        if x["type"] == "unresolved":
            missing.append(f"layer {x['from']:.3f} to {x['to']:.3f} mm")
        elif x["type"] == "turned":
            new_body()
            c3 = [sum(k) for k in zip([x["center"][0] * q for q in u], [x["center"][1] * q for q in v], move)]
            steps += revolve_steps(c3, w, u, turned_outline(x), len(steps))
            steps[-1]["mode"] = "add"
        elif x["type"] == "taper":
            for lp in x["loops"]:
                new_body()
                for pts, t in ((lp["start"], a), (lp["end"], a + h)):
                    steps.append(_sketch(plane, t, {"pts": shift(pts)}))
                n = len(steps)
                steps.append({"tool": "loft", "profile_ids": [f"${n - 1}.profile_id", f"${n}.profile_id"]})
        else:
            outer = [lp for lp in x["loops"] if lp["area"] > 0]
            inner = [lp for lp in x["loops"] if lp["area"] < 0]
            polys = [outline_points(lp["pts"]) for lp in outer]
            for i, lp in enumerate(outer):
                b = new_body()
                steps.append(_sketch(plane, a, moved(lp, mu, mv)))
                steps.append({"tool": "extrude", "mode": "add", "profile_id": f"${len(steps)}.profile_id",
                              "distance": round(h, 6)})
                for bv in x.get("bevels", []):
                    if _is_model(w):
                        steps += _bevel_steps(bv, lp["pts"], b, r["frame"], move)
                    else:
                        missing.append("chamfered edges on a leaning piece")
                for q in inner:
                    own = [k for k, poly in enumerate(polys) if inside(outline_points(q["pts"])[0], poly)]
                    if own and min(own, key=lambda k: outer[k]["area"]) == i:
                        steps.append(_sketch(plane, a, moved(q, mu, mv)))
                        steps.append({"tool": "extrude", "mode": "cut", "profile_id": f"${len(steps)}.profile_id",
                                      "through_all": True, "cut_bodies": [b]})
                for rd in x.get("rounds", []):
                    steps += _round_steps(rd, lp["pts"], b, r["frame"], move)
                if lp.get("free") == "mixed" and not lp.get("exact"):
                    missing.append("a free curve joined to lines is approximated by short straight lines")
    if len(bodies) > 1:
        steps.append({"tool": "union", "bodies": list(bodies)})
    for hole in r["holes"]:
        steps += hole_steps(hole, name, move, len(steps))
    return steps, missing


SIDES = {"top": ("bottom", "top"), "front": ("back", "front"), "right": ("left", "right")}


def _bevel_steps(bv: dict, pts: list, body: str, fr: tuple, move: Any) -> list[dict]:
    """Chamfers on the end face of a body along a model direction (_bevels_fit guards the others)."""
    plane = next(k for k, v in FRAMES.items() if parallel(v[2], fr[2]))
    side = SIDES[plane][bv["at_end"] == (dot(fr[2], FRAMES[plane][2]) > 0)]
    out = {"tool": "add_chamfer", "body": body, "on_face": side, "setback": round(bv["setback"], 6),
           "setback2": round(bv["height"], 6), "dry_run": False}
    if bv["segments"] == "all":
        return [out]
    boxes = _round_steps({"radius": 1.0, "level": bv["level"], "segments": bv["segments"]}, pts, body, fr, move)
    return [{**out, "within_bbox_min": b["within_bbox_min"], "within_bbox_max": b["within_bbox_max"]} for b in boxes]


def _round_steps(rd: dict, pts: list, body: str, fr: tuple, move: Any) -> list[dict]:
    pick = [None] if rd["segments"] == "all" else rd["segments"]
    out = []
    for k in pick:
        part = pts if k is None else [pts[k], pts[(k + 1) % len(pts)]]
        poly = outline_points(pts) if k is None else (
            [p[:2] for p in part] if abs(part[0][2]) < 1e-9 else outline_points([part[0], [*part[1][:2], 0.0]]))
        world = [add(add(add(move, fr[0], p[0]), fr[1], p[1]), fr[2], rd["level"]) for p in poly]
        lo = [min(p[i] for p in world) - 0.05 for i in range(3)]
        hi = [max(p[i] for p in world) + 0.05 for i in range(3)]
        out.append({"tool": "add_round", "body": body, "radius": round(rd["radius"], 6), "dry_run": False,
                    "within_bbox_min": [round(v, 4) for v in lo], "within_bbox_max": [round(v, 4) for v in hi]})
    return out


def hole_steps(h: dict, name: str, move: Any, before: int) -> list[dict]:
    """A round hole of any depth profile and direction, cut into the body `name`."""
    w = h["axis"]
    steps: list[dict] = []
    s0 = add(h["start"], move)
    plane = next((k for k, v in FRAMES.items() if parallel(v[2], w)), None)
    side = unit(cross(w, (0, 0, 1) if abs(w[2]) < 0.9 else (1, 0, 0)))
    own = None
    if plane is None and any(abs(p["d1"] - p["d2"]) < TOL for p in h["parts"]):
        steps.append(_free_plane(s0, w, side))
        own = f"${before + 1}.plane_id"
    for p in h["parts"]:
        if abs(p["d1"] - p["d2"]) < TOL:
            if own:
                at = {"plane": own, "offset": round(p["from"], 6), "cx": 0.0, "cy": 0.0}
            else:
                u, v, n = FRAMES[plane]
                s = add(s0, w, p["from"])
                at = {"plane": plane, "offset": round(dot(s, n), 6), "cx": round(dot(s, u), 6), "cy": round(dot(s, v), 6)}
            steps.append({"tool": "sketch_circle", **at, "diameter": round(p["d1"], 6)})
            steps.append({"tool": "extrude", "mode": "cut", "profile_id": f"${before + len(steps)}.profile_id",
                          "distance": round(p["to"] - p["from"], 6), "cut_bodies": [name],
                          "direction": "normal" if own or dot(w, FRAMES[plane][2]) > 0 else "reverse"})
        else:
            prof = [[p["d1"] / 2, p["from"], 0.0], [p["d2"] / 2, p["to"], 0.0]]
            steps += revolve_steps(s0, w, side, turned_outline({"profile": prof}), before + len(steps))
            steps[-1].update(mode="cut", cut_bodies=[name])
    return steps


# ---- compare -------------------------------------------------------------------
def surfaces(faces: list[dict], m: Any = None, t: Any = (0, 0, 0)) -> list[dict]:
    """One entry per SURFACE (faces of the same plane / cylinder ... are added up: a split face is no difference).
    m: 3 rows of a turn, t: shift afterwards."""
    def vec(v: Any) -> list[float]:
        return [dot(row, v) for row in m] if m else list(v)
    out: list[dict] = []
    for f in faces:
        s: dict[str, Any] = {"kind": f["kind"], "area": f["area"], "outer": True}
        p, n = add(vec(f["pt"]), t), vec(f["n"])
        if f["kind"] == "plane":
            s["key"] = [*n, dot(n, p)]
            s["size"] = []
            s["at"] = p
        elif f["kind"] in REVOLVED:
            base = add(vec(f["base"]), t)
            s["outer"] = radial(f) >= 0 if f["kind"] != "sphere" else dot(sub(f["pt"], f["base"]), f["n"]) > 0
            s["size"] = [f["r"]] + ([f["r2"]] if f["kind"] == "torus" else [])
            if f["kind"] == "sphere":
                s["key"] = list(base)
            else:
                ax = vec(f["axis"])
                big = max(range(3), key=lambda i: round(abs(ax[i]), 6))
                if ax[big] < 0:
                    ax = [-a for a in ax]
                if f["kind"] == "cylinder":
                    base = add(base, ax, -dot(base, ax))
                elif f["kind"] == "cone":                # base / radius are free along a cone: use the apex
                    s["size"] = [f["r2"]]                # half angle (deg)
                    rt = sorted((dot(sub(q, f["base"]), f["axis"]), _line_gap(q, f["base"], f["axis"]))
                                for q, _ in f["samples"])
                    (t0, r0), (t1, r1) = rt[0], rt[-1]
                    base = add(vec(add(f["base"], f["axis"], t0 - r0 * (t1 - t0) / (r1 - r0))), t)
                s["key"] = [*ax, *base]
            s["at"] = base if f["kind"] != "cylinder" else p
        else:
            s["key"], s["size"], s["at"] = list(p), [], p
        for o in out:
            if f["kind"] != "other" and o["kind"] == s["kind"] and o["outer"] == s["outer"] and _near(o, s):
                o["area"] += s["area"]
                break
        else:
            out.append(s)
    return out


def _near(a: dict, b: dict, tol: float = 0.01) -> bool:
    if len(a["size"]) != len(b["size"]) or any(abs(x - y) > tol for x, y in zip(a["size"], b["size"])):
        return False
    if a["kind"] == "sphere" or a["kind"] == "other":
        lim = tol if a["kind"] == "sphere" else 0.5
        return all(abs(x - y) < lim for x, y in zip(a["key"], b["key"]))
    lim = 2 * tol if a["kind"] != "cone" else 5 * tol
    return all(abs(x - y) < 1e-4 for x, y in zip(a["key"][:3], b["key"][:3])) and \
        all(abs(x - y) < lim for x, y in zip(a["key"][3:], b["key"][3:]))


def match(sa: list[dict], sb: list[dict], tol: float) -> tuple[int, list[dict], list[dict], list[tuple]]:
    """(matched, only in a, only in b, same surface but another area)."""
    left, only_a, area, n = list(sb), [], [], 0
    for s in sa:
        hit = next((o for o in left if o["kind"] == s["kind"] and o["outer"] == s["outer"] and _near(s, o, tol)), None)
        if hit is None:
            only_a.append(s)
            continue
        left.remove(hit)
        if abs(hit["area"] - s["area"]) > max(1e-3 * s["area"], 0.5 * tol * math.sqrt(s["area"]) * 4):
            area.append((s, hit))
        else:
            n += 1
    return n, only_a, left, area


def turns() -> list[tuple[list[list[float]], int]]:
    """The 48 axis-aligned turns / mirror images, no turn first, mirror images last: (rows, determinant)."""
    out = []
    for perm in itertools.permutations(range(3)):
        for sg in itertools.product((1, -1), repeat=3):
            m = [[float(sg[i]) if j == perm[i] else 0.0 for j in range(3)] for i in range(3)]
            out.append((m, round(dot(m[0], cross(m[1], m[2])))))
    return sorted(out, key=lambda x: (-x[1], -sum(x[0][i][i] for i in range(3))))


def compare(a: dict, b: dict, tol: float = 0.01) -> dict:
    """a, b = {faces, box}. Lines the two up by their boxes, tries the turns, returns the best fit."""
    size_b = sub(b["box"][1], b["box"][0])
    sb = surfaces(b["faces"])
    best = None
    for m, det in turns():
        c = [[dot(row, p) for row in m] for p in a["box"]]
        lo, hi = [min(x) for x in zip(*c)], [max(x) for x in zip(*c)]
        plain = all(m[i][i] == 1 for i in range(3))
        if not plain and any(abs(h - q - s) > max(tol, 0.05) for h, q, s in zip(hi, lo, size_b)):
            continue
        shift = sub(b["box"][0], lo)
        n, oa, ob, ar = match(surfaces(a["faces"], m, shift), sb, tol)
        bad = len(oa) + len(ob) + len(ar)
        if best is None or bad < best["bad"]:
            best = {"bad": bad, "matched": n, "only_a": oa, "only_b": ob, "area": ar, "turn": m, "det": det,
                    "plain": plain, "shift": shift, "surfaces_a": n + len(oa) + len(ar), "surfaces_b": len(sb)}
        if bad == 0:
            break
    return best
