"""Simulate build_steps calls as bodies made of straight prisms (mm), without Solid Edge.

The picture only needs outlines, so every solid is a closed planar loop swept along one vector. Cuts are kept
as their own dashed solids (never subtracted). Steps the simulation can't draw are listed in `not_drawn`.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Callable

Vec = tuple[float, float, float]

REF = re.compile(r"^\$(\d+)\.([A-Za-z_][\w.]*)$")
TURN = 32          # points per full circle
ARC = 8            # points per fillet arc
MM_PER = {"mm": 1.0, "in": 25.4}


def to_mm(v: float, units: str | None) -> float:
    return float(v) * MM_PER.get((units or "mm").lower(), 1.0)


def from_mm(v: float, units: str | None) -> float:
    return float(v) / MM_PER.get((units or "mm").lower(), 1.0)


@dataclass
class Solid:
    loop: list[Vec]          # closed outline (mm); the prism joins loop and loop + vec
    vec: Vec
    cut: bool = False

    def points(self) -> list[Vec]:
        return list(self.loop) + [_add(p, self.vec) for p in self.loop]

    def moved(self, d: Vec) -> "Solid":
        return Solid([_add(p, d) for p in self.loop], self.vec, self.cut)


@dataclass
class Body:
    name: str
    solids: list[Solid] = field(default_factory=list)

    def box(self) -> tuple[float, ...] | None:
        pts = [p for s in self.solids if not s.cut for p in s.points()]
        if not pts:
            return None
        return tuple(min(p[i] for p in pts) for i in range(3)) + tuple(max(p[i] for p in pts) for i in range(3))


@dataclass
class Sim:
    bodies: dict[str, Body] = field(default_factory=dict)
    cuts: list[tuple[str, Solid]] = field(default_factory=list)
    not_drawn: list[dict] = field(default_factory=list)
    drawn: int = 0
    problems: list[str] = field(default_factory=list)
    frames: list[dict] = field(default_factory=list)   # per step: bodies set / gone (for the animated popup)


class NotDrawn(Exception):
    """A step the simulation can't draw (the reason goes to not_drawn)."""


# ---- small vector helpers ------------------------------------------------------------------------------------
def _add(a: Vec, b: Vec) -> Vec:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _mul(a: Vec, k: float) -> Vec:
    return (a[0] * k, a[1] * k, a[2] * k)


def _dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


# ---- planes ----------------------------------------------------------------------------------------------------
# sketch (a, b) at offset -> model xyz, and the plane normal (gotchas: front x->+X, y->+Z, normal -Y)
PLANES: dict[str, tuple[Callable[[float, float, float], Vec], Vec]] = {
    "top": (lambda a, b, o: (a, b, o), (0.0, 0.0, 1.0)),
    "front": (lambda a, b, o: (a, -o, b), (0.0, -1.0, 0.0)),
    "right": (lambda a, b, o: (o, a, b), (1.0, 0.0, 0.0)),
}


def _plane(args: dict) -> tuple[Callable[[float, float, float], Vec], Vec]:
    plane = args.get("plane")
    key = plane.strip().lower() if isinstance(plane, str) else ""
    if key not in PLANES:
        raise NotDrawn(f"sketch on plane {plane!r} (only top / front / right are drawn)")
    return PLANES[key]


def _sketch(args: dict, pts2d: list[tuple[float, float]]) -> tuple[list[Vec], Vec]:
    """2D points in the call's units -> model loop (mm) and plane normal."""
    to3d, normal = _plane(args)
    u = args.get("units")
    off = to_mm(args.get("offset") or 0, u)
    return [to3d(to_mm(a, u), to_mm(b, u), off) for a, b in pts2d], normal


def _ellipse(cx: float, cy: float, rx: float, ry: float, rot_deg: float = 0.0, n: int = TURN):
    c, s = math.cos(math.radians(rot_deg)), math.sin(math.radians(rot_deg))
    out = []
    for i in range(n):
        t = 2 * math.pi * i / n
        x, y = rx * math.cos(t), ry * math.sin(t)
        out.append((cx + x * c - y * s, cy + x * s + y * c))
    return out


def _fillet_loop(corners: list) -> list[tuple[float, float]]:
    """sketch_profile corners [[a, b, r], ...] -> polygon with an arc of radius r at each corner."""
    pts = [(float(c[0]), float(c[1]), float(c[2]) if len(c) > 2 and c[2] else 0.0) for c in corners]
    n, out = len(pts), []
    for i, (x, y, r) in enumerate(pts):
        if r <= 0:
            out.append((x, y))
            continue
        px, py, _ = pts[i - 1]
        nx, ny, _ = pts[(i + 1) % n]
        v1, v2 = (px - x, py - y), (nx - x, ny - y)
        l1, l2 = math.hypot(*v1), math.hypot(*v2)
        if l1 == 0 or l2 == 0:
            out.append((x, y))
            continue
        u1, u2 = (v1[0] / l1, v1[1] / l1), (v2[0] / l2, v2[1] / l2)
        half = math.acos(max(-1.0, min(1.0, u1[0] * u2[0] + u1[1] * u2[1]))) / 2
        if half < 1e-9 or half > math.pi / 2 - 1e-9:                # no corner (straight on / folded back)
            out.append((x, y))
            continue
        t = min(r / math.tan(half), l1 / 2, l2 / 2)                  # tangent distance from the corner
        p1 = (x + u1[0] * t, y + u1[1] * t)
        p2 = (x + u2[0] * t, y + u2[1] * t)
        bis = (u1[0] + u2[0], u1[1] + u2[1])
        bl = math.hypot(*bis)
        rr = t * math.tan(half)
        cdist = rr / math.sin(half)
        c = (x + bis[0] / bl * cdist, y + bis[1] / bl * cdist)
        a1 = math.atan2(p1[1] - c[1], p1[0] - c[0])
        a2 = math.atan2(p2[1] - c[1], p2[0] - c[0])
        da = (a2 - a1 + math.pi) % (2 * math.pi) - math.pi            # the short way round
        for k in range(ARC + 1):
            a = a1 + da * k / ARC
            out.append((c[0] + rr * math.cos(a), c[1] + rr * math.sin(a)))
    return out


# ---- handlers --------------------------------------------------------------------------------------------------
def _profile(state: dict, call: dict, loop: list[Vec], normal: Vec) -> None:
    state["profiles"][call["n"]] = (loop, normal)


def h_add_body(sim: Sim, call: dict, state: dict) -> None:
    name = call["args"].get("name") or (call["names"] or [None])[0]
    if not name:
        raise NotDrawn("add_body without a name")
    state["pending"] = name


def h_sketch_rectangle(sim, call, state):
    a = call["args"]
    x, y, w, h = (float(a.get(k) or 0) for k in ("x", "y", "width", "height"))
    r = float(a.get("corner_radius") or 0)
    corners = [[x, y, r], [x + w, y, r], [x + w, y + h, r], [x, y + h, r]]
    _profile(state, call, *_sketch(a, _fillet_loop(corners) if r else [(c[0], c[1]) for c in corners]))


def h_sketch_circle(sim, call, state):
    a = call["args"]
    r = float(a["diameter"]) / 2
    _profile(state, call, *_sketch(a, _ellipse(float(a.get("cx") or 0), float(a.get("cy") or 0), r, r)))


def h_sketch_from_points(sim, call, state):
    a = call["args"]
    _profile(state, call, *_sketch(a, [(float(p[0]), float(p[1])) for p in a.get("points") or []]))


def h_sketch_profile(sim, call, state):
    a = call["args"]
    _profile(state, call, *_sketch(a, _fillet_loop(a.get("corners") or [])))


def h_sketch_shape(sim, call, state):
    a = call["args"]
    cx, cy = (float(v) for v in (a.get("center") or [0, 0])[:2])
    rot = float(a.get("rotation_deg") or 0)
    if (a.get("kind") or "").lower() == "ellipse":
        pts = _ellipse(cx, cy, float(a["width"]) / 2, float(a["height"]) / 2, rot)
    else:
        n = int(a.get("sides") or 6)
        if a.get("radius"):
            r = float(a["radius"])
        elif a.get("across_flats"):
            r = float(a["across_flats"]) / 2 / math.cos(math.pi / n)
        else:
            raise NotDrawn("polygon without radius / across_flats")
        pts = _ellipse(cx, cy, r, r, rot + 90, n)
    _profile(state, call, *_sketch(a, pts))


def _resolve_profile(state: dict, ref: Any) -> tuple[list[Vec], Vec]:
    m = REF.match(ref) if isinstance(ref, str) else None
    if not m or int(m.group(1)) not in state["profiles"]:
        raise NotDrawn(f"profile {ref!r} not drawn")
    return state["profiles"][int(m.group(1))]


def _span_along(box: tuple[float, ...], normal: Vec, origin: float) -> tuple[float, float]:
    """Range of the body box along the normal, relative to the plane position `origin`."""
    corners = [(x, y, z) for x in (box[0], box[3]) for y in (box[1], box[4]) for z in (box[2], box[5])]
    vals = [_dot(c, normal) - origin for c in corners]
    return min(vals), max(vals)


def h_extrude(sim, call, state):
    a = call["args"]
    loop, normal = _resolve_profile(state, a.get("profile_id"))
    mode = (a.get("mode") or "add").lower()
    direction = (a.get("direction") or "normal").lower()
    dist = to_mm(a["distance"], a.get("units")) if a.get("distance") else 0.0
    if mode == "cut":
        names = a.get("cut_bodies") or []
        if not names:
            raise NotDrawn("cut without cut_bodies")
        origin = _dot(loop[0], normal)
        for name in names:
            body = sim.bodies.get(name)
            box = body.box() if body else None
            if box is None:
                raise NotDrawn(f"body {name!r} not drawn")
            if a.get("through_all"):
                lo, hi = _span_along(box, normal, origin)
                if direction == "reverse":
                    lo, hi = min(lo, 0.0), 0.0
                elif lo < 0 < hi:
                    pass                                         # plane inside the body: both ways
                else:
                    lo, hi = 0.0, max(hi, 0.0)
            elif direction == "reverse":
                lo, hi = -dist, 0.0
            elif direction == "symmetric":
                lo, hi = -dist / 2, dist / 2
            else:
                lo, hi = 0.0, dist
            solid = Solid([_add(p, _mul(normal, lo)) for p in loop], _mul(normal, hi - lo), cut=True)
            sim.cuts.append((name, solid))
        return
    if not dist:
        raise NotDrawn("extrude add without a distance")
    if direction == "reverse":
        lo, hi = -dist, 0.0
    elif direction == "symmetric":
        lo, hi = -dist / 2, dist / 2
    else:
        lo, hi = 0.0, dist
    solid = Solid([_add(p, _mul(normal, lo)) for p in loop], _mul(normal, hi - lo))
    target = a.get("body") or state.get("pending")
    if not target:
        raise NotDrawn("extrude add with no body (add_body first)")
    if not a.get("body"):
        state["pending"] = None                                      # add_body's new body is made now
    sim.bodies.setdefault(target, Body(target)).solids.append(solid)


# ---- body operations -------------------------------------------------------------------------------------------
def _box_solid(x: float, y: float, z: float, w: float, d: float, h: float) -> Solid:
    return Solid([(x, y, z), (x + w, y, z), (x + w, y + d, z), (x, y + d, z)], (0.0, 0.0, h))


def _body(sim: Sim, name: Any) -> Body:
    body = sim.bodies.get(name) if isinstance(name, str) else None
    if body is None:
        raise NotDrawn(f"body {name!r} not drawn")
    return body


def _map_solid(s: Solid, f: Callable[[Vec], Vec]) -> Solid:
    """An affine map applied to a prism (loop points, and the sweep vector through its first point)."""
    loop = [f(p) for p in s.loop]
    tip = f(_add(s.loop[0], s.vec))
    return Solid(loop, (tip[0] - loop[0][0], tip[1] - loop[0][1], tip[2] - loop[0][2]), s.cut)


def _transform(sim: Sim, name: str, f: Callable[[Vec], Vec], new_name: str | None = None) -> None:
    """Move `name` (its cuts too) by f, or copy it as `new_name`."""
    body = _body(sim, name)
    solids = [_map_solid(s, f) for s in body.solids]
    cuts = [(new_name or name, _map_solid(c, f)) for n, c in sim.cuts if n == name]
    if new_name:
        sim.bodies[new_name] = Body(new_name, solids)
        sim.cuts.extend(cuts)
    else:
        body.solids = solids
        sim.cuts = [(n, c) for n, c in sim.cuts if n != name] + cuts


def _rename(sim: Sim, old: str, new: str) -> None:
    body = sim.bodies.pop(old)
    body.name = new
    sim.bodies[new] = body
    sim.cuts = [(new if n == old else n, c) for n, c in sim.cuts]


def _rotation(axis: Vec, origin: Vec, deg: float) -> Callable[[Vec], Vec]:
    """Rotate about the line through origin along axis (right-hand rule), Rodrigues' formula."""
    n = math.sqrt(_dot(axis, axis))
    if n == 0:
        raise NotDrawn("rotation axis has no length")
    k = _mul(axis, 1 / n)
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))

    def f(p: Vec) -> Vec:
        v = (p[0] - origin[0], p[1] - origin[1], p[2] - origin[2])
        kxv = (k[1] * v[2] - k[2] * v[1], k[2] * v[0] - k[0] * v[2], k[0] * v[1] - k[1] * v[0])
        kv = _dot(k, v) * (1 - c)
        r = tuple(v[i] * c + kxv[i] * s + k[i] * kv for i in range(3))
        return _add(r, origin)
    return f


AXES = {"x": 0, "y": 1, "z": 2}


def h_add_panel(sim, call, state):
    a = call["args"]
    name = state.get("pending")
    if not name:
        raise NotDrawn("add_panel with no body (add_body first)")
    state["pending"] = None
    sim.bodies.setdefault(name, Body(name)).solids.append(
        _box_solid(*(float(a[k]) for k in ("x_mm", "y_mm", "z_mm", "width_mm", "depth_mm", "height_mm"))))


def h_add_panels(sim, call, state):
    a = call["args"]
    u = a.get("units")
    for p in a.get("panels") or []:
        name = p["name"]
        sim.bodies[name] = Body(name, [_box_solid(*(to_mm(p[k], u) for k in
                                                    ("x", "y", "z", "width", "depth", "height")))])


def h_add_rod(sim, call, state):
    a = call["args"]
    u = a.get("units")
    p0 = tuple(to_mm(v, u) for v in a["start"])
    p1 = tuple(to_mm(v, u) for v in a["end"])
    d = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
    ln = math.sqrt(_dot(d, d))
    if ln == 0:
        raise NotDrawn("rod start and end are the same point")
    k = _mul(d, 1 / ln)
    helper = (1.0, 0.0, 0.0) if abs(k[0]) < 0.9 else (0.0, 1.0, 0.0)
    uvec = (k[1] * helper[2] - k[2] * helper[1], k[2] * helper[0] - k[0] * helper[2],
            k[0] * helper[1] - k[1] * helper[0])
    uvec = _mul(uvec, 1 / math.sqrt(_dot(uvec, uvec)))
    vvec = (k[1] * uvec[2] - k[2] * uvec[1], k[2] * uvec[0] - k[0] * uvec[2], k[0] * uvec[1] - k[1] * uvec[0])
    r = to_mm(a["diameter"], u) / 2
    loop = [_add(p0, _add(_mul(uvec, r * math.cos(t)), _mul(vvec, r * math.sin(t))))
            for t in (2 * math.pi * i / TURN for i in range(TURN))]
    name = a["name"]
    sim.bodies[name] = Body(name, [Solid(loop, d)])
    if a.get("mirror_name"):
        _mirror(sim, name, a["mirror_name"], a.get("mirror_plane") or "right", 0.0)


def _mirror(sim: Sim, name: str, new_name: str, plane: str, at_mm: float) -> None:
    key = (plane or "right").lower()
    if key not in ("right", "front", "top"):
        raise NotDrawn(f"mirror plane {plane!r}")
    i = {"right": 0, "front": 1, "top": 2}[key]

    def f(p: Vec) -> Vec:
        q = list(p)
        q[i] = 2 * at_mm - q[i]
        return (q[0], q[1], q[2])
    _transform(sim, name, f, new_name)


def h_mirror_body(sim, call, state):
    a = call["args"]
    _body(sim, a["body"])
    _mirror(sim, a["body"], a["new_name"], a.get("plane") or "right", to_mm(a.get("at") or 0, a.get("units")))


def h_pattern_body(sim, call, state):
    a = call["args"]
    _body(sim, a["body"])
    axis = (a.get("axis") or "").lower()
    if axis not in AXES:
        raise NotDrawn(f"pattern axis {a.get('axis')!r}")
    step = to_mm(a["spacing"], a.get("units"))
    names = list(a.get("names") or [])
    for k in range(1, int(a["count"])):
        d = [0.0, 0.0, 0.0]
        d[AXES[axis]] = step * k
        new = names[k - 1] if k - 1 < len(names) else f"{a['body']} {k + 1}"
        _transform(sim, a["body"], lambda p, d=tuple(d): _add(p, d), new)


def h_edit_body(sim, call, state):
    a = call["args"]
    body = _body(sim, a["body"])
    u = a.get("units")
    if a.get("move"):
        d = tuple(to_mm(v, u) for v in a["move"])
        _transform(sim, a["body"], lambda p: _add(p, d))
    if a.get("new_min") or a.get("new_max"):
        old = body.box()
        if old is None:
            raise NotDrawn(f"body {a['body']!r} not drawn")
        lo, hi = list(old[:3]), list(old[3:])
        for i, v in enumerate(a.get("new_min") or []):
            if v is not None:
                lo[i] = to_mm(v, u)
        for i, v in enumerate(a.get("new_max") or []):
            if v is not None:
                hi[i] = to_mm(v, u)

        def f(p: Vec) -> Vec:
            out = []
            for i in range(3):
                span = old[3 + i] - old[i]
                t = (p[i] - old[i]) / span if span else 0.0
                out.append(lo[i] + t * (hi[i] - lo[i]))
            return (out[0], out[1], out[2])
        _transform(sim, a["body"], f)


def h_move_faces(sim, call, state):
    a = call["args"]
    if not a.get("whole_body") or a.get("use_selection"):
        raise NotDrawn("face move (only whole_body moves are drawn)")
    body = _body(sim, a["body"])
    u = a.get("units")
    if a.get("angle"):
        if a.get("axis_start") and a.get("axis_end"):
            p0 = tuple(to_mm(v, u) for v in a["axis_start"])
            p1 = tuple(to_mm(v, u) for v in a["axis_end"])
            axis = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
        elif (a.get("axis") or "").lower() in AXES:
            b = body.box()
            p0 = ((b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2)
            axis = tuple(1.0 if i == AXES[a["axis"].lower()] else 0.0 for i in range(3))
        else:
            raise NotDrawn("rotation without an axis")
        f = _rotation(axis, p0, float(a["angle"]))
    elif a.get("direction") and a.get("distance"):
        d = tuple(float(v) for v in a["direction"])
        n = math.sqrt(_dot(d, d))
        if n == 0:
            raise NotDrawn("direction has no length")
        move = _mul(d, to_mm(a["distance"], u) / n)
        f = lambda p: _add(p, move)                                   # noqa: E731
    else:
        raise NotDrawn("move_faces without a move or a rotation")
    _transform(sim, a["body"], f, a.get("copy_name"))


def h_delete_body(sim, call, state):
    a = call["args"]
    if a["body"] not in sim.bodies:
        return                                   # an old body from before this list: nothing in the sketch
    if a.get("dry_run", True) is False:
        del sim.bodies[a["body"]]
        sim.cuts = [(n, c) for n, c in sim.cuts if n != a["body"]]


def h_rename_body(sim, call, state):
    a = call["args"]
    _body(sim, a["old_name"])
    _rename(sim, a["old_name"], a["new_name"])


def h_union(sim, call, state):
    a = call["args"]
    names = list(a.get("bodies") or [])
    for n in names:
        _body(sim, n)
    first = sim.bodies[names[0]]
    for n in names[1:]:
        first.solids.extend(sim.bodies.pop(n).solids)
        sim.cuts = [(names[0] if m == n else m, c) for m, c in sim.cuts]
    if a.get("new_name"):
        _rename(sim, names[0], a["new_name"])


def h_nothing(sim, call, state):
    """Tools that change nothing the picture shows (looks, reads, checks)."""


NO_CHANGE_PREFIXES = ("list_", "get_", "measure")
NO_CHANGE = {"show_sketches", "show_bodies", "show_dimensions", "set_color", "set_material", "toggle_construction",
             "check_design", "check_changes", "set_attributes"}


def _plane_ref_note(call: dict) -> str | None:
    plane = call["args"].get("plane")
    return f"sketch on {plane!r} (an add_plane plane)" if isinstance(plane, str) and REF.match(plane) else None


HANDLERS: dict[str, Callable[[Sim, dict, dict], None]] = {
    "add_body": h_add_body,
    "sketch_rectangle": h_sketch_rectangle,
    "sketch_circle": h_sketch_circle,
    "sketch_from_points": h_sketch_from_points,
    "sketch_profile": h_sketch_profile,
    "sketch_shape": h_sketch_shape,
    "extrude": h_extrude,
    "add_panel": h_add_panel,
    "add_panels": h_add_panels,
    "add_rod": h_add_rod,
    "mirror_body": h_mirror_body,
    "pattern_body": h_pattern_body,
    "edit_body": h_edit_body,
    "move_faces": h_move_faces,
    "delete_body": h_delete_body,
    "rename_body": h_rename_body,
    "union": h_union,
}


def _handler(tool: str) -> Callable[[Sim, dict, dict], None] | None:
    if tool in HANDLERS:
        return HANDLERS[tool]
    if tool in NO_CHANGE or tool.startswith(NO_CHANGE_PREFIXES):
        return h_nothing
    return None


def simulate(calls: list[dict]) -> Sim:
    """Run every prepared build_steps call through its handler; unknown tools go to not_drawn."""
    sim = Sim()
    state: dict[str, Any] = {"profiles": {}, "pending": None}
    for call in calls:
        tool = call["tool"]
        handler = _handler(tool)
        before = _signatures(sim)
        drawn_before = sim.drawn
        try:
            if handler is None:
                raise NotDrawn("not drawn in the sketch")
            note = _plane_ref_note(call)
            if note:
                raise NotDrawn(note)
            handler(sim, call, state)
            sim.drawn += 1
        except NotDrawn as e:
            sim.not_drawn.append({"n": call["n"], "tool": tool, "label": call.get("label") or "", "reason": str(e)})
        except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError, AttributeError) as e:
            sim.not_drawn.append({"n": call["n"], "tool": tool, "label": call.get("label") or "",
                                  "reason": f"bad arguments ({type(e).__name__}: {e})"})
        sim.frames.append(_frame(sim, call, before, sim.drawn > drawn_before))
    return sim


def _signatures(sim: Sim) -> dict[str, tuple]:
    """Each body's solids and cuts (compared by value: a step that changes a body changes these)."""
    return {n: (tuple(b.solids), tuple(c for m, c in sim.cuts if m == n)) for n, b in sim.bodies.items()}


def _solid_json(s: Solid) -> dict:
    return {"loop": [[round(v, 3) for v in p] for p in s.loop], "vec": [round(v, 3) for v in s.vec]}


def _frame(sim: Sim, call: dict, before: dict[str, tuple], drawn: bool) -> dict:
    after = _signatures(sim)
    changed = [n for n, sig in after.items() if before.get(n) != sig]
    return {"n": call["n"], "tool": call["tool"], "label": call.get("label") or "", "drawn": drawn,
            "set": {n: {"solids": [_solid_json(x) for x in sim.bodies[n].solids],
                        "cuts": [_solid_json(c) for m, c in sim.cuts if m == n]} for n in changed},
            "gone": [n for n in before if n not in after]}
