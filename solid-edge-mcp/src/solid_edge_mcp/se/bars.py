"""add_bar, section_body: bars along a path and bodies through cross-sections (gotchas G93).

[LIVE 2026-12-25] The API has no loft or BlueSurf through 3 or more free sections. Exact B-spline sides that share their edge
curves, flat ends from Surface By Boundaries and one stitch give the same: a closed native body in about a second, with one face
per side, and its edges take rounds. Straight, tapered and bent bars are made of planes, cylinders, cones and tori."""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from . import booleans, design, part, shape_copy, shape_read, skin, spine
from . import spline_surface as sp
from . import surfacing as sf
from . import dome, padding
from . import shape_geom as G
from .design import _all_boxes, _body_out, _factor
from .subdivision import direction
from ..core.safety import compute_delayed
from ..core.util import safe


SAME = 0.01                 # mm: points of a path closer than this are one point, and a corner this shallow is none
PLANE = 0.025                # mm: a path with corners this close to a plane is a flat one with rounded coordinates


# ---- surfaces -> body ---------------------------------------------------------------
def _end_edges(s: dict, feat: Any, end: int) -> list[Any]:
    """The edges of a side at the first (0) or last (-1) section."""
    us, vs = skin.spans(s)
    u = np.unique(np.concatenate([np.linspace(a, b, 41) for a, b in zip(us, us[1:])]))
    line = skin.sampled(s, u, vs[[end]])[0].tolist()
    es = feat.Edges(1)
    return [e for e in (es.Item(i) for i in range(1, es.Count + 1)) if all(dome._on(p, line) for p in dome._three(e))]


def close_up(doc: Any, name: str, b: dict) -> None:
    """Sides and end faces of skin.body -> one named design body. Its steps need each other's results at once."""
    with compute_delayed(doc.Application, False):
        _close_up(doc, name, b)


def _close_up(doc: Any, name: str, b: dict) -> None:
    cons = doc.Constructions
    n0, solids, feats = cons.Count, {i for i, _ in sf._solids(doc)}, []
    try:
        sides = skin.halves(b["sides"][0]) if len(b["sides"]) == 1 and not b["caps"] else b["sides"]
        for s in sides:
            feats.append(sp.make(doc, s))
        for end, cap in zip((0, -1), b["caps"]):
            if cap is None:
                ring = [e for s, f in zip(sides, feats) for e in _end_edges(s, f, end)]
                feats.append(sf._first(cons.SurfaceByBoundaries.Add(len(ring), ring)))
            else:
                feats.append(sp.make(doc, cap))
        bodies = [cons.Item(i).Body for i in range(n0 + 1, cons.Count + 1)]
        if len(bodies) > 1:
            cons.StitchSurfaces.Add(len(bodies), bodies, True, 1e-5)
        new = [x for i, x in sf._solids(doc) if i not in solids]
        if not new:
            raise RuntimeError("the sides don't close to a solid")
        names = {m.BodyName for m in part._design_models(doc)}
        doc.Models.ToggleToDesigns.Add(1, [new[-1]])
        made = [m for m in part._design_models(doc) if m.BodyName not in names]
        if len(made) != 1:
            raise RuntimeError(f"expected one new body, found {len(made)}")
        part.give_name(doc, made[0], name)
    except Exception:
        for f in reversed(feats):
            safe(lambda f=f: f.Delete())
        raise
    finally:
        safe(lambda: sf.drop_key(doc))


def _same_volume(doc: Any, name: str, want: float) -> None:
    """[LIVE 2026-12-25] Body.Volume is up to 1 % off on spline faces, the sum over the shells is exact (and fast on these)."""
    m = part._model_named(doc, name)
    v = part.body_volume(m.Body) * 1e9
    if abs(v - want) > 1e-3 * want:
        v = part.body_volume(m.Body, exact=True) * 1e9
    if abs(v - want) > 1e-3 * want:
        raise RuntimeError(f"its volume is {v:.0f} mm3 instead of {want:.0f}")


def _new_name(doc: Any, name: str) -> str:
    """The checks of add_body for a body that comes from surfaces."""
    part._require_sync(doc)
    name = (name or "").strip()
    if not name:
        raise ValueError("Body name is required.")
    if doc.FullName in part._PENDING_BODY:
        raise ValueError(f"Body '{part._PENDING_BODY[doc.FullName]}' was added but has no geometry yet. Create its geometry first.")
    if name.lower() in {n.lower() for n in shape_copy.bodies(doc)}:
        raise ValueError(f"A body named '{name}' already exists.")
    return name


# ---- edges -----------------------------------------------------------------------------
def _in_plane(pts: list, planes: list[tuple]) -> bool:
    return any(all(abs(sum((a - b) * c for a, b, c in zip(p, at, n))) < 0.02 for p in pts) for at, n in planes)


def round_all(doc: Any, name: str, long: float, ends: Any, end_planes: list[tuple], keep: list[tuple] = (),
              tubes: list[dict] = ()) -> tuple[list[str], int]:
    """Round the edges along the body (radius `long`) and around its end faces (`ends`, one or one per plane); edges in the planes `keep`
    and on the tubes that an end was cut to stay."""
    tips = list(ends) if isinstance(ends, (list, tuple)) else [ends] * len(end_planes)

    def radius(e: dict) -> float:
        three = [*e["ends"], e["mid"]]
        if _in_plane(three, list(keep)) or any((abs(_from_axis(three, t) - t["r"]) < 0.02).all() for t in tubes):
            return 0.0
        return next((r for r, pl in zip(tips, end_planes) if _in_plane(three, [pl])), long)
    todo = [(radius(e), shape_read._edge(e["e"], 0)["pts"], f"the edge at {[round(v, 1) for v in e['mid']]}")
            for e in dome._edges_now(doc, name) if dome._sharp(e)]
    lost, _ = dome.round_edges(doc, name, todo)
    return lost, sum(1 for e in dome._edges_now(doc, name) if radius(e) and dome._sharp(e))


def _from_axis(points: Any, tube: dict) -> np.ndarray:
    """The distance of points from a tube's axis."""
    return np.linalg.norm(np.cross(np.asarray(points, float) - tube["base"], tube["axis"]), axis=-1)


def _radii(long: Any, ends: Any) -> list[float]:
    """Checks both; returns the radius for the start and for the end."""
    two = list(ends) if isinstance(ends, (list, tuple)) else [ends, ends]
    if len(two) != 2:
        raise ValueError(f"round_ends: one radius, or [start, end], got {ends}.")
    for what, r in (("round_edges", long), ("round_ends", two[0]), ("round_ends", two[1])):
        if not 0 <= float(r or 0) < math.inf:
            raise ValueError(f"{what} must be 0 or a radius, got {r}.")
    return [float(r or 0) for r in two]


# ---- bars --------------------------------------------------------------------------------
def _sketch(doc: Any, plane: str, shape: dict, ex: Any, ey: Any, a: Any, b: Any, move: tuple[float, float] = (0.0, 0.0)) -> list:
    """The section in the axes ex, ey of a sketch plane (a, b = right and up of the section): points with bulges."""
    m = [[float(np.dot(d, e)) for d in (a, b)] for e in (ex, ey)]
    turn = 1 if m[0][0] * m[1][1] - m[0][1] * m[1][0] > 0 else -1
    pts = shape["pts"] if shape["kind"] != "round" else [[-shape["w"] / 2, 0.0, 1.0], [shape["w"] / 2, 0.0, 1.0]]
    return [[m[0][0] * p[0] + m[0][1] * p[1] + move[0], m[1][0] * p[0] + m[1][1] * p[1] + move[1],
             *([turn * p[2]] if len(p) > 2 and p[2] else [])] for p in pts]


def _section_sketch(doc: Any, shape: dict, p: Any, way: Any, a: Any, b: Any) -> str:
    """The section drawn square to the path at p: profile id."""
    pl = part.add_plane_at(doc, list(map(float, p)), list(map(float, way)), list(map(float, a)))
    if shape["kind"] == "round":
        return part.sketch_circle(doc, pl["plane_id"], 0.0, 0.0, shape["w"])["profile_id"]
    return part.sketch_from_points(doc, pl["plane_id"], _sketch(doc, pl["plane_id"], shape, a, np.cross(way, a), a, b))["profile_id"]


def _shape_at(section: Any, size: Any) -> dict:
    """One section as numbers: {"kind", "w", "h", "pts"}."""
    if not isinstance(section, str):
        return {"kind": "outline", "pts": [[float(v) for v in p] for p in section]}
    if isinstance(size, (list, tuple)) and len(size) != 2:
        raise ValueError(f"a size is one number (the diameter, or the side of a square) or [width, height], got {list(size)}.")
    w, h = (float(x) for x in (size if isinstance(size, (list, tuple)) else (size, size)))
    if min(w, h) <= 0:
        raise ValueError("a section's width and height must be > 0.")
    if section == "round" and abs(w - h) < 1e-9:
        return {"kind": "round", "w": w, "h": h}
    if section == "round":
        return {"kind": "oval", "w": w, "h": h}
    return {"kind": "rect", "w": w, "h": h, "pts": [[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]]}


def _straight(doc: Any, name: str, p: list, shapes: list[dict], a: Any, b: Any) -> None:
    """A straight bar with one section, or two different ones at its ends."""
    p0, p1 = (np.asarray(x, float) for x in p)
    way = (p1 - p0) / np.linalg.norm(p1 - p0)
    length = float(np.linalg.norm(p1 - p0))
    part.add_body(doc, name)
    if len(shapes) == 1:
        part.extrude(doc, _section_sketch(doc, shapes[0], p0, way, a, b), length, "normal", "add")
    elif shapes[0]["kind"] == "round":
        pl = part.add_plane_at(doc, list(p0), list(b), list(a))      # sketch x = a, sketch y = b x a = way
        r0, r1 = shapes[0]["w"] / 2, shapes[1]["w"] / 2
        part.revolve(doc, pl["plane_id"], [[0.0, 0.0], [r0, 0.0], [r1, length], [0.0, length]], [[0.0, 0.0], [0.0, length]], 360.0)
    else:
        part.loft(doc, [_section_sketch(doc, s, q, way, a, b) for s, q in zip(shapes, (p0, p1))])


def _bent(doc: Any, name: str, runs: list[dict], shape: dict, a: Any, b: Any, radii: list[float], points: list, loop: bool) -> None:
    """A bar with round or mitred corners, one section all the way."""
    corners = [r for r in runs if r["kind"] != "line"]
    flat = all(np.linalg.norm(np.cross(corners[0]["axis"], c["axis"])) < 1e-6 for c in corners)
    lines = [i for i, r in enumerate(runs) if r["kind"] == "line"]
    if flat and len(set(radii)) == 1 and lines:              # one native sweep
        i, start, q = 0, points[0], list(points)
        if loop:                                             # it starts inside the longest run
            i = max(lines, key=lambda k: float(np.linalg.norm(runs[k]["b"] - runs[k]["a"])))
            start = (runs[i]["a"] + runs[i]["b"]) / 2
            k = max(range(len(points)), key=lambda j: _between(start, points[j], points[(j + 1) % len(points)]))
            q = [start, *points[k + 1:], *points[:k + 1], start]
            for r in runs[:i]:
                if r["kind"] != "line":
                    a, b = (spine.turned(v, r["axis"], r["angle"]) for v in (a, b))
        w, ax = runs[i]["way"], corners[0]["axis"]
        part.add_body(doc, name)
        section = _section_sketch(doc, shape, start, w, a, b)
        pl = part.add_plane_at(doc, list(map(float, start)), list(map(float, ax)), list(map(float, w)))
        y = np.cross(ax, w)
        part.sweep(doc, pl["plane_id"], [[float((np.asarray(x) - start) @ w), float((np.asarray(x) - start) @ y)] for x in q],
                   section, radii[0])
        return
    apart = loop or any(r["kind"] == "mitre" for r in runs)
    size = max(math.hypot(*q[:2]) for q in (shape["pts"] if "pts" in shape else [[shape["w"] / 2, 0.0]]))
    names: list[str] = []
    bodies = [r for r in runs if r["kind"] != "mitre"]
    for i, r in enumerate(runs):
        if r["kind"] == "mitre":
            a, b = (spine.turned(v, r["axis"], r["angle"]) for v in (a, b))
            continue
        here = name if not names or not apart else f"{name} RUN {len(names) + 1}"
        if apart or not names:
            part.add_body(doc, here)
        into = None if apart or not names else name
        names.append(here)
        if r["kind"] == "line":
            before, after = runs[i - 1] if i or loop else None, runs[(i + 1) % len(runs)] if i + 1 < len(runs) or loop else None
            more = [size * math.tan(m["angle"] / 2) + 1 if m and m["kind"] == "mitre" else 0.0 for m in (before, after)]
            start = r["a"] - more[0] * r["way"]
            part.extrude(doc, _section_sketch(doc, shape, start, r["way"], a, b), float(np.linalg.norm(r["b"] - r["a"])) + sum(more),
                         "normal", "add", body=into)
            for m, side, e in ((before, -1, more[0]), (after, 1, more[1])):
                if e:
                    cut_end(doc, here, m["at"], side * m["normal"], size, m["angle"] / 2, e)
        else:
            u = (r["a"] - r["center"]) / r["radius"]
            pl = part.add_plane_at(doc, list(r["center"]), list(r["way"]), list(u))
            pts = _sketch(doc, pl["plane_id"], shape, u, np.cross(r["way"], u), a, b, (r["radius"], 0.0))
            part.revolve(doc, pl["plane_id"], pts, [[0.0, 0.0], [0.0, 100.0]], math.degrees(r["angle"]), mode="add", body=into)
            a, b = (spine.turned(v, r["axis"], r["angle"]) for v in (a, b))
    if len(names) > 1 and apart:
        design.union(doc, names)
    if len(bodies) != len(names):
        raise RuntimeError("a run is missing")


def _between(p: Any, a: Any, b: Any) -> float:
    """1 when p lies on the straight way from a to b, less elsewhere."""
    return float(np.linalg.norm(b - a) / (np.linalg.norm(p - a) + np.linalg.norm(b - p)))


def cut_end(doc: Any, name: str, at: Any, out: Any, size: float, lean: float, more: float) -> None:
    """Cut a bar's end along the plane at `at`: what lies past it in the direction `out` goes. size = how far the section reaches
    from the path, lean = the angle between path and `out`, more = how far the bar runs on past the point."""
    half, deep = size / math.cos(lean) + 2, more * math.cos(lean) + size * math.sin(lean) + 2
    pl = part.add_plane_at(doc, list(map(float, at)), list(map(float, out)))
    sk = part.sketch_rectangle(doc, pl["plane_id"], -half, -half, 2 * half, 2 * half)
    part.extrude(doc, sk["profile_id"], deep, "normal", "cut", cut_bodies=[name])


def _tube_body(doc: Any, name: str, e: dict) -> None:
    """The round rod that an end is cut to fit (e: an end of the plan)."""
    ax, base = e["fit"]["axis"], e["fit"]["base"]
    a, b = spine.first_directions(ax)
    _straight(doc, name, [base - e["fit"]["half"] * ax, base + e["fit"]["half"] * ax], [{"kind": "round", "w": 2 * e["fit"]["r"], "h": 2 * e["fit"]["r"]}], a, b)


def _pairs(v: Any, f: float) -> Any:
    return [float(x) * f for x in v] if isinstance(v, (list, tuple)) else float(v) * f


def _plan(path: list, size: Any, sizes: list | None, section: Any, turn: Any, smooth: bool, bend_radius: Any, up: Any, ends: Any,
          wall: float, f: float) -> dict:
    """Everything add_bar needs to know before Solid Edge does anything (mm)."""
    for what, v in (("path", path), ("size", size), ("sizes", sizes), ("section", None if isinstance(section, str) else section), ("turn", turn),
                    ("bend_radius", bend_radius), ("wall", wall)):
        if not all(math.isfinite(x) for x in _flat(v)):
            raise ValueError(f"{what}: every number must be finite.")
        if what in ("bend_radius", "wall") and any(x < 0 for x in _flat(v)):
            raise ValueError(f"{what} can't be negative.")
    if not path or len(path) < 2 or any(len(p) != 3 for p in path):
        raise ValueError("path must be a list of 2 or more points [x, y, z].")
    p = np.array([[float(c) * f for c in q] for q in path])
    near = np.flatnonzero(np.linalg.norm(np.diff(p, axis=0), axis=1) < SAME)
    if len(near):
        raise ValueError(f"points {near[0]} and {near[0] + 1} of the path are the same: leave one out.")
    loop = len(p) > 3 and float(np.linalg.norm(p[0] - p[-1])) < SAME
    given = len(p)
    p = p[:-1] if loop else p
    own = isinstance(section, (list, tuple)) and len(section) > 0
    if not own and (not isinstance(section, str) or section not in ("round", "rect")):
        raise ValueError("section must be 'round', 'rect' or an outline [[a, b], ...].")
    if own and (size is not None or sizes is not None):
        raise ValueError("a section given as an outline has its size already: leave size and sizes out.")
    if smooth and any(_flat(bend_radius)):
        raise ValueError("smooth=true is one curve through the points, bend_radius rounds the corners between straight runs: "
                         "give one of them.")
    if not own and (size is None) == (sizes is None):
        raise ValueError("give size (one for the whole bar) or sizes (one for each point of the path).")
    several = own and bool(section) and isinstance(section[0][0], (list, tuple))
    if own:
        raw = [[[float(q[0]) * f, float(q[1]) * f, *map(float, q[2:3])] for q in o] for o in (section if several else [section])]
    else:
        raw = [_pairs(s, f) for s in (sizes if sizes is not None else [size])]
    what = "outlines in section" if own else "sizes"
    if (several or sizes is not None) and len(raw) not in (len(p), given):
        raise ValueError(f"{what}: one for each of the {len(p)} points of the path, got {len(raw)}.")
    if loop and len(raw) == given and raw[-1] != raw[0]:
        raise ValueError(f"{what}: the last point of a ring is its first one, so the last one must be the same as the first.")
    raw = raw[:len(p)] if len(raw) > 1 else raw
    kinds = [_shape_at(o if own else section, None if own else o) for o in raw]
    if own:
        if len({len(o) for o in raw}) > 1:
            raise ValueError(f"every outline in section needs the same number of points, point for point along the bar: got "
                             f"{[len(o) for o in raw]}.")
        for o in raw:
            _closed_outline(o)
        cut = [max(k) for k in zip(*(spine.pieces(o) for o in raw))]
    nums = [spine.outline(o, cut) if own else spine.shape(section, o) for o in raw]
    shapes = np.array([n[0] for n in nums])
    turns = [float(t) for t in turn] if isinstance(turn, (list, tuple)) else [float(turn or 0)]
    if len(turns) not in (1, len(p), given):
        raise ValueError(f"turn: one number, or one for each of the {len(p)} points of the path, got {len(turns)}.")
    if loop and len(turns) == given:
        if abs((turns[-1] - turns[0]) / 360 - round((turns[-1] - turns[0]) / 360)) > 1e-9:
            raise ValueError("turn: the last point of a ring is its first one, so the last turn must be the first one, or full turns "
                             "(360) more.")
    else:
        turns = turns[:len(p)]
    if len(shapes) > 1 and (abs(shapes - shapes[0]) < 1e-9).all():
        shapes, kinds = shapes[:1], kinds[:1]
    if len(set(turns)) == 1:
        turns = turns[:1]
    changing = len(shapes) > 1 or len(turns) > 1
    if changing and len(p) > 2 and not smooth:
        raise ValueError("a section that changes along the way needs a straight bar or smooth=true (a curve through the points).")
    names = list(range(len(p)))
    if not smooth and len(p) > 2:
        inner = names if loop else names[1:-1]
        if isinstance(bend_radius, (list, tuple)) and len(bend_radius) != len(inner):
            raise ValueError(f"bend_radius: one number, or one for each of the {len(inner)} corners of the path.")
        if skin.flat(p) < PLANE:
            p = skin._flattened(p)
        names = spine.corners_of(p, loop, SAME)
        if names[0]:                                         # a ring that starts inside a straight run: that run stays the first one
            names = names[-1:] + names[:-1]
        if isinstance(bend_radius, (list, tuple)):
            each = dict(zip(inner, bend_radius))
            bend_radius = [each[i] for i in names if i in each]
        p = p[names]
    straight = len(p) == 2
    if wall and (own or wall * 2 * f >= min(min(s["w"], s["h"]) for s in kinds)):
        raise ValueError("wall must be thinner than half the section, and goes with 'round' or 'rect' only.")
    reach = float(np.linalg.norm(shapes, axis=2).max())
    out = {"p": p, "loop": loop, "kinds": kinds, "shapes": shapes, "corners": nums[0][1], "turns": turns, "changing": changing,
           "smooth": bool(smooth) and not straight, "straight": straight, "reach": reach, "up": None if up is None else direction(up)}
    if out["smooth"]:
        out["path"] = spine.Path(p, loop)
        ways = out["path"](np.array([0.0, 1.0]))[1]
    else:
        out["runs"] = [] if straight else spine.bends(p, _pairs(bend_radius, f) if bend_radius else 0.0, loop, names)
        if out["runs"]:
            _bends_fit(out)
        ways = [spine._unit(p[1] - p[0]), spine._unit(p[-1] - p[-2])]
    if loop and ends not in (None, "square"):
        raise ValueError("a closed path has no ends.")
    out["ends"] = [] if loop else _ends(ends, p, ways, shapes, f)
    for i, e in enumerate(out["ends"]):
        if "fit" in e:
            _fitted(out, i)
    out["fits"] = _expected(out)
    return out


def _flat(v: Any) -> list[float]:
    """All numbers in nested lists."""
    return [x for q in v for x in _flat(q)] if isinstance(v, (list, tuple)) else [] if v is None else [float(v)]


def _closed_outline(o: list) -> None:
    """Refuses an outline that crosses itself or encloses nothing."""
    sides = padding.sides_of(o)
    both = padding._crossing(sides) if len(o) > 2 else None
    if both:
        raise ValueError(f"sides {both[0]} and {both[1]} of an outline in section cross each other.")
    if abs(G.outline_moments([list(q) for q in o])[0]) < 1e-3:
        raise ValueError("an outline in section encloses nothing.")


def _bends_fit(pl: dict) -> None:
    """Refuses bends tighter than the section and a ring whose section doesn't fit where it closes."""
    pts, first = pl["shapes"][0], spine.first_directions(pl["runs"][0]["way"], pl["up"], pl["turns"][0])
    a, b = first
    for r in pl["runs"]:
        if r["kind"] == "arc":
            side = (r["center"] - r["a"]) / r["radius"]
            deep = float((pts @ [a @ side, b @ side]).max())
            if deep > r["radius"] - 1e-6:
                raise ValueError(f"bend_radius {r['radius']:.4g} mm is too small: the section reaches {deep:.4g} mm from the path towards the "
                                 "inside of the bend. Give more than that, or 0 for a mitred corner.")
        if r["kind"] != "line":
            a, b = (spine.turned(v, r["axis"], r["angle"]) for v in (a, b))
    off = math.degrees(math.atan2(a @ first[1], a @ first[0]))
    kind = pl["kinds"][0]["kind"]
    seam = abs(off) if kind == "outline" else min(abs(off), 180 - abs(off))                # a rect or an oval fits upside down too
    if pl["loop"] and kind != "round" and seam > 0.05:
        raise ValueError(f"this ring leaves its plane: where it closes, the section comes back turned by {abs(off):.1f} deg. Use smooth=true, or "
                         "section='round'.")


def _free(pl: dict, i: int) -> float:
    """How much of the bar at its start (0) or end (1) is straight: it can be made shorter by less than this."""
    if pl["straight"]:
        return float(np.linalg.norm(pl["p"][1] - pl["p"][0]))
    if pl["smooth"]:
        return pl["path"].length / 4
    r = pl["runs"][-i]
    return float(np.linalg.norm(r["b"] - r["a"])) if r["kind"] == "line" else 0.0


def _end_section(pl: dict, i: int, more: float) -> np.ndarray:
    """The points of the bar's section where it runs on by `more` past its start (0) or end (1)."""
    p, turns = pl["p"], np.array(pl["turns"])
    if pl["straight"] or pl["smooth"]:
        path = pl.get("path") or spine.Path(p)
        s = more / path.length
        q = spine.sections(path, pl["shapes"], turns, np.array([1 + s if i else -s]), pl["up"])[0]
        if pl["straight"] and len(pl["shapes"]) > 1:         # a taper runs on growing
            two = spine.sections(path, pl["shapes"], turns, np.array([0.0, 1.0]), pl["up"])
            q = two[i] + (two[i] - two[1 - i]) * s
        return q
    a, b = spine.first_directions(pl["runs"][0]["way"], pl["up"], pl["turns"][0])
    for r in pl["runs"] if i else ():
        if r["kind"] != "line":
            a, b = (spine.turned(v, r["axis"], r["angle"]) for v in (a, b))
    return pl["ends"][i]["at"] + more * pl["ends"][i]["out"] + pl["shapes"][0] @ np.array([a, b])


def _fitted(pl: dict, i: int) -> None:
    """How far the bar has to run (more, < 0 = shorter) so that its end lies inside the tube it is cut to, and how long a piece of that
    tube the cut takes."""
    e = pl["ends"][i]
    t, way = e["fit"], e["out"]
    across, along = np.cross(way, t["axis"]), abs(float(way @ t["axis"]))
    sine = float(np.linalg.norm(across))
    if sine < 0.3:
        raise ValueError("ends: the bar runs almost along the tube it should fit.")
    to = e["at"] - t["base"]
    e["more"] = -float((to - (to @ t["axis"]) * t["axis"]) @ (way - (way @ t["axis"]) * t["axis"])) / sine ** 2
    if -e["more"] > _free(pl, i) - 1:
        raise ValueError("ends: the tube to fit lies beside the bar, not at its end.")
    ring = _end_section(pl, i, e["more"])
    far = float(_from_axis(ring, t).max())
    if far > t["r"] - 0.01:
        raise ValueError(f"ends: the bar is too wide for the tube it should fit: its section reaches {far:.4g} mm from the tube's axis, the tube only "
                         f"{t['r']:.4g} mm.")
    t["base"] = t["base"] + (ring.mean(0) - t["base"]) @ t["axis"] * t["axis"]
    t["half"] = 2 * pl["reach"] / sine + (t["r"] + pl["reach"]) * along / sine + 2


def _tube(e: dict, f: float) -> dict:
    """{"at", "axis", "diameter"} of a tube -> {"base", "axis", "r"} in mm."""
    if set(e) != {"at", "axis", "diameter"} or len(_flat(e["at"])) != 3:
        raise ValueError('ends: a tube to fit is {"at": [x, y, z] on its axis, "axis": direction, "diameter": d}.')
    r = float(e["diameter"]) * f / 2
    if not (0 < r < math.inf and all(math.isfinite(x) for x in _flat(e["at"]))):
        raise ValueError("ends: the tube's diameter must be > 0 and every number finite.")
    return {"base": np.array(_flat(e["at"])) * f, "axis": np.array(direction(e["axis"]), float), "r": r}


def _ends(ends: Any, p: np.ndarray, ways: Any, shapes: np.ndarray, f: float = 1.0) -> list[dict]:
    """[{"at", "out", "lean", "more"}] for the start and the end: more = how far the bar has to run on before the cut. An end cut to a tube
    has "fit" as well."""
    if isinstance(ends, dict):
        raise ValueError("ends: a tube to fit belongs to one end: give [start, end].")
    two = list(ends) if isinstance(ends, (list, tuple)) and len(ends) == 2 else [ends, ends]
    out = []
    for e, at, way, own, other in zip(two, (p[0], p[-1]), (-np.asarray(ways[0]), np.asarray(ways[1])), (shapes[0], shapes[-1]),
                                      (shapes[-1], shapes[0])):
        if isinstance(e, dict):
            out.append({"at": at, "out": way, "lean": 0.0, "more": 0.0, "fit": _tube(e, f)})
            continue
        n = way if e in (None, "square") else np.array(direction("z" if e == "level" else e))
        n = n if n @ way >= 0 else -n
        c = min(1.0, float(n @ way))
        if c < 0.3:
            raise ValueError("an end cut that runs almost along the bar: choose another direction for `ends`.")
        lean = math.acos(c)
        reach = float(np.linalg.norm(own, axis=1).max())
        grows = 0.0                                          # mm wider per mm that a tapered bar runs on
        if len(p) == 2:
            grows = max(0.0, reach - float(np.linalg.norm(other, axis=1).max())) / float(np.linalg.norm(p[1] - p[0]))
        if grows * math.tan(lean) > 0.8:
            raise ValueError("the bar widens too fast for this end cut: use ends='square'.")
        out.append({"at": at, "out": n, "lean": lean,
                    "more": reach * math.tan(lean) / (1 - grows * math.tan(lean)) + 1 if lean > 1e-6 else 0.0})
    return out


def _expected(pl: dict) -> float | None:
    """The volume the bar must have (mm3) before its edges are rounded; None = not known beforehand."""
    if pl["smooth"] or len(pl["turns"]) > 1:
        return None                                          # comes with the skins
    pts = pl["shapes"]
    area = [abs(float(np.sum(o[:, 0] * np.roll(o[:, 1], -1) - np.roll(o[:, 0], -1) * o[:, 1]))) / 2 for o in pts]
    if pl["kinds"][0]["kind"] in ("round", "oval"):
        area = [math.pi / 4 * k["w"] * k["h"] for k in pl["kinds"]]
    elif pl["kinds"][0]["kind"] == "outline":
        return None
    if pl["straight"]:
        length = float(np.linalg.norm(pl["p"][1] - pl["p"][0]))
        if len(area) == 1:
            return area[0] * length
        (a, b), (c, d) = ((k["w"], k["h"]) for k in pl["kinds"])
        return length / 6 * (area[0] + area[1] + 4 * area[0] * ((a + c) / 2) * ((b + d) / 2) / (a * b))
    return area[0] * sum(float(np.linalg.norm(r["b"] - r["a"])) if r["kind"] == "line" else r["radius"] * r["angle"]
                         for r in pl["runs"] if r["kind"] != "mitre")


def _build(doc: Any, name: str, pl: dict, less: float, more: list[float]) -> float | None:
    """One solid bar: its sections smaller by `less` all around, running on by `more` past each end (< 0: ending short of it). Returns the
    volume its skins enclose when it is made of them."""
    kinds = pl["kinds"]
    if less:
        kinds = [_shape_at(k["kind"] if k["kind"] != "oval" else "round", [k["w"] - 2 * less, k["h"] - 2 * less]) for k in kinds]
    shapes = pl["shapes"] if not less else np.array([spine.shape("rect" if k["kind"] == "rect" else "round", [k["w"], k["h"]])[0] for k in kinds])
    p = pl["p"]
    skinned = pl["smooth"] or len(pl["turns"]) > 1 or any(k["kind"] == "oval" for k in kinds) or \
        (len(kinds) > 1 and any(k["kind"] == "outline" and any(len(q) > 2 and q[2] for q in k["pts"]) for k in kinds))
    if skinned:
        path = pl.get("path") or spine.Path(p, pl["loop"])
        b = spine.along(path, shapes, pl["corners"], np.array(pl["turns"]), pl["up"], tuple(more) if more else (0.0, 0.0))
        if not pl["loop"] and len(b["sections"]) > sp.MOST:
            raise ValueError(f"the bar winds too much for one piece: it takes {len(b['sections'])} sections, Solid Edge {sp.MOST}. Make it from "
                             "two or more bars.")
        at = skin.folds(b)
        if at:
            raise ValueError(f"the bar folds over itself near {at} mm: the path bends tighter there than the section is wide. Move the "
                             "points apart, or make the section narrower.")
        at = spine.meets_itself(path, shapes, np.array(pl["turns"]), pl["up"])
        if at:
            raise ValueError(f"the bar runs through itself near {at} mm: move that part of the path away, or make the section narrower.")
        close_up(doc, name, b)
        return skin.volume(b)
    a, b = spine.first_directions(spine._unit(p[1] - p[0]), pl["up"], pl["turns"][0])
    if pl["straight"]:
        way = spine._unit(p[1] - p[0])
        length = float(np.linalg.norm(p[1] - p[0]))
        q = [p[0] - more[0] * way, p[1] + more[1] * way]
        if len(kinds) > 1:
            grow = lambda k, t: [(1 - t) * x + t * y for x, y in zip(kinds[0]["pts"][k], kinds[1]["pts"][k])]   # noqa: E731
            t0, t1 = -more[0] / length, 1 + more[1] / length
            if kinds[0]["kind"] == "round":
                w = [k["w"] for k in kinds]
                kinds = [{**kinds[0], "w": w[0] + t * (w[1] - w[0])} for t in (t0, t1)]
            else:
                kinds = [{**kinds[0], "pts": [grow(i, t) for i in range(len(kinds[0]["pts"]))]} for t in (t0, t1)]
            if min(k.get("w", 1) for k in kinds) <= 0 or any(_turned_over(k, q) for k, q in zip(kinds, pl["kinds"])):
                raise ValueError("the bar runs to a point before its cut end: use ends='square'.")
        _straight(doc, name, q, kinds, a, b)
        return None
    runs = [dict(r) for r in pl["runs"]]
    q = [np.array(x) for x in p]
    if more:
        ways = [-spine._unit(p[1] - p[0]), spine._unit(p[-1] - p[-2])]
        q[0], q[-1] = p[0] + more[0] * ways[0], p[-1] + more[1] * ways[1]
        if runs[0]["kind"] == "arc" and more[0]:             # a bend that begins right at the end
            runs.insert(0, {"kind": "line", "a": q[0], "b": p[0], "way": -ways[0]})
        if runs[-1]["kind"] == "arc" and more[1]:
            runs.append({"kind": "line", "a": p[-1], "b": q[-1], "way": ways[1]})
        for i, k, x in ((0, "a", q[0]), (-1, "b", q[-1])):
            if runs[i]["kind"] == "line":
                runs[i][k] = x
    radii = [r["radius"] if r["kind"] == "arc" else 0.0 for r in runs if r["kind"] != "line"]
    _bent(doc, name, runs, kinds[0], a, b, radii, q, pl["loop"])
    return None


def _turned_over(k: dict, was: dict) -> bool:
    """Has a section run on past its point?"""
    if "pts" not in k:
        return False
    a, b = (G.outline_moments([list(q) for q in x["pts"]])[0] for x in (k, was))
    return a * b <= 0 or min(np.ptp(np.array([q[:2] for q in k["pts"]]), axis=0)) <= 0 or \
        any((p[i] - q[i]) * (r[i] - s[i]) < 0 for i in (0, 1) for p, q, r, s in zip(k["pts"], k["pts"][1:], was["pts"], was["pts"][1:]))


def add_bar(doc: Any, name: str, path: list, size: Any = None, sizes: list | None = None, section: Any = "round", turn: Any = 0.0,
            smooth: bool = False, bend_radius: Any = 0.0, up: Any = None, ends: Any = "square", wall: float = 0.0,
            round_edges: float = 0.0, round_ends: Any = 0.0, units: str = "mm") -> dict:
    f = _factor(units)
    name = _new_name(doc, name)
    tips = [r * f for r in _radii(round_edges, round_ends)]
    pl = _plan(path, size, sizes, section, turn, smooth, bend_radius, up, ends, float(wall or 0), f)
    wall, long = (float(x or 0) * f for x in (wall, round_edges))
    if any(tips):
        _rounded_ends(pl, tips, wall)
    before, marks = _all_boxes(doc), shape_copy.marks()
    cuts = [e for e in pl["ends"] if e["more"] or "fit" in e]
    more = [e["more"] for e in pl["ends"]]
    flat = [(e, r) for e, r in zip(pl["ends"], tips) if "fit" not in e]
    end_planes, radii = [(e["at"], e["out"]) for e, _ in flat], [r for _, r in flat]
    bore, tube = f"{name} BORE", f"{name} TUBE"
    step, lost, sharp = "the bar", [], None
    try:
        with part.only_new(doc):
            enclosed = _build(doc, name, pl, 0.0, more)
            want = pl["fits"] if pl["fits"] is not None else enclosed if not cuts else None
            if want is not None and not cuts:
                _same_volume(doc, name, want)
            for e in cuts:
                step = "the cut at an end"
                if "fit" in e:
                    _tube_body(doc, tube, e)
                    booleans.subtract(doc, [name], [tube], keep_tools=False)
                    continue
                cut_end(doc, name, e["at"], e["out"], pl["reach"] * (1.5 if pl["changing"] else 1.0), e["lean"], e["more"])
            if long or any(radii):
                step = "the rounds"
                keep = [(r["at"], r["normal"]) for r in pl.get("runs", []) if r["kind"] == "mitre"]
                lost, sharp = round_all(doc, name, long, radii, end_planes, keep, [e["fit"] for e in cuts if "fit" in e])
            if wall:
                step = "the hollow"
                lost += _bore(doc, bore, pl, wall, tips)
                booleans.subtract(doc, [name], [bore], keep_tools=False)
    except Exception as e:
        shape_copy.close_pending(doc)
        left = shape_copy.remove(doc, [n for n in shape_copy.bodies(doc) if n not in before])
        shape_copy.tidy(doc, marks)
        if isinstance(e, ValueError):
            raise
        raise RuntimeError(f"Solid Edge refused {step} ({f'{e}'[:200]}). " + (f"Still there, unfinished: {left}." if left
                           else "Nothing was left behind.")) from e
    shape_copy.tidy(doc, marks)
    return report(doc, name, before, f, lost, sharp, units, _pieces(doc, name))


def _rounded_ends(pl: dict, tips: list[float], wall: float) -> None:
    """Refuses rounds at ends that can't take them."""
    if pl["loop"]:
        raise ValueError("a closed path has no ends to round.")
    for i, (e, r) in enumerate(zip(pl["ends"], tips)):
        if r and "fit" in e:
            raise ValueError("round_ends: an end cut to fit a tube can't be rounded. Give [start, end] with 0 there.")
        if r and wall and wall * (2 if pl["straight"] and all(tips) else 1) > _free(pl, i) - 1:
            raise ValueError("round_ends closes the ends of a tube with a cap as thick as the wall: the straight piece there is too short for it.")


def _bore(doc: Any, bore: str, pl: dict, wall: float, tips: list[float]) -> list[str]:
    """The inside of a tube: past its open ends, `wall` short of the ones that are rounded (closed), its own ends round there too. Returns
    what stayed sharp."""
    shut = [bool(r) for r in tips] if pl["ends"] else []
    _build(doc, bore, pl, wall, [-wall if s and not e["more"] else e["more"] + 2 for e, s in zip(pl["ends"], shut)])
    planes = [(e["at"] - wall * e["out"], e["out"]) for e in pl["ends"]]
    for e, s, (at, out) in zip(pl["ends"], shut, planes):
        if s and e["more"]:
            cut_end(doc, bore, at, out, pl["reach"] * (1.5 if pl["changing"] else 1.0), e["lean"], e["more"] + 2 + wall / math.cos(e["lean"]))
    inside = [max(0.0, r - wall) if r - wall > SAME else 0.0 for r in tips]
    if not any(inside) or not planes:
        return []
    return [f"{x}, inside" for x in round_all(doc, bore, 0.0, inside, planes)[0]]


def _pieces(doc: Any, name: str) -> list[str]:
    n = design._piece_count(part._model_named(doc, name))
    return [f"it is {n} separate pieces"] if n not in (None, 1) else []


def report(doc: Any, name: str, before: dict, f: float, lost: list[str], sharp: int | None, units: str, more: list[str] = ()) -> dict:
    after = _all_boxes(doc)
    others = [n for n in before if n != sf.KEY and (n not in after or abs(before[n][2] - after[n][2]) > 0.5 + 1e-6 * before[n][2])]
    problems = [f"still sharp: {x}" for x in lost] + [f"changed: {n}" for n in others] + list(more)
    out = {"document": doc.FullName, "body": name, "units": units, "box": _body_out(name, after[name], f),
           "faces": safe(lambda: part._model_named(doc, name).Body.Faces(1).Count)}
    if sharp is not None:
        out["sharp_edges_left"] = sharp
    out["check"] = "LOOK" if problems else "ok"
    if problems:
        out["problems"] = problems
    return out


# ---- bodies through sections -----------------------------------------------------------------
def section_body(doc: Any, name: str, sections: list, corners: list[int] | None = None, loop: bool = False, round_edges: float = 0.0,
                 round_ends: Any = 0.0, units: str = "mm") -> dict:
    f = _factor(units)
    name = _new_name(doc, name)
    rings = [[[float(c) * f for c in p] for p in s] for s in sections or []]
    if len(rings) < 2 or any(len(p) != 3 for s in rings for p in s):
        raise ValueError("sections: 2 or more closed outlines, each a list of points [x, y, z].")
    tips = [r * f for r in _radii(round_edges, round_ends)]
    if not all(math.isfinite(c) for s in rings for p in s for c in p):
        raise ValueError("sections: every coordinate must be a finite number.")
    rings = [s[:-1] if len(s) > 3 and math.dist(s[0], s[-1]) < 1e-4 else s for s in rings]
    if len({len(s) for s in rings}) > 1 or len(rings[0]) < 3:
        raise ValueError(f"every section needs the same number of points (3 or more), point for point along the body: got "
                         f"{[len(s) for s in rings]}.")
    if len(rings) > 3 and max(math.dist(p, q) for p, q in zip(rings[0], rings[-1])) < 1e-4:
        rings, loop = rings[:-1], True                       # the first section once more at the end: a ring, as with a path
    n = len(rings[0])
    wrong = [c for c in corners or [] if not -n <= int(c) < n]
    if wrong:
        raise ValueError(f"corners {wrong}: the points of these sections are numbered 0 ... {n - 1}.")
    cs = sorted({int(c) % n for c in (corners if corners is not None else range(n) if n < 5 else [])})
    b = skin.body(rings, cs, bool(loop), even=True)
    at = skin.folds(b)
    if at:
        raise ValueError(f"the body folds over itself near {[round(v / f, 3) for v in at]}: give the points of all sections in the same "
                         "order, starting at the same place, spaced alike (also in a narrow tip), and keep sections from crossing each other.")
    want = skin.volume(b)
    if want < 1:
        raise ValueError("the sections enclose nothing.")
    before = _all_boxes(doc)
    try:
        with part.only_new(doc):
            close_up(doc, name, b)
            _same_volume(doc, name, want)
    except Exception as e:
        left = shape_copy.remove(doc, [x for x in shape_copy.bodies(doc) if x not in before])
        raise RuntimeError(f"Solid Edge can't close these sections to a body ({f'{e}'[:200]}). " + (f"Still there: {left}." if left else
                           "Nothing was left behind.")) from e
    long = float(round_edges or 0) * f
    lost, sharp = [], None
    if long or any(tips):
        planes = [] if loop else [(np.mean(s, 0).tolist(), skin.normal(s).tolist()) for s in (rings[0], rings[-1])]
        lost, sharp = round_all(doc, name, long, tips, planes)
    return report(doc, name, before, f, lost, sharp, units, _pieces(doc, name))
