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
}


def simulate(calls: list[dict]) -> Sim:
    """Run every prepared build_steps call through its handler; unknown tools go to not_drawn."""
    sim = Sim()
    state: dict[str, Any] = {"profiles": {}, "pending": None}
    for call in calls:
        tool = call["tool"]
        handler = HANDLERS.get(tool)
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
        except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError) as e:
            sim.not_drawn.append({"n": call["n"], "tool": tool, "label": call.get("label") or "",
                                  "reason": f"bad arguments ({type(e).__name__}: {e})"})
    return sim
