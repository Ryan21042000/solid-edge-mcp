"""Read-only: planar cross-sections of a closed B-spline body from a STEP file, honoring face trims.

Coordinates in Solid Edge axes (inches): X = X, Y = -Z_sw (front = -Y), Z = Y_sw (up).
Usage (module): sl = Slicer(model, brep_id); loops = sl.section(axis, value)  -> list of closed 3D polylines.
"""
from __future__ import annotations

import math
import re
import sys

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from step_nurbs import Model, Nurbs, _part  # noqa: E402

GRID = 90


def _curve_points(mdl: Model, ec: int, n: int = 30):
    """Sample an EDGE_CURVE start->end (3D, SE axes)."""
    r = mdl.refs(ec)
    v1, v2, cur = r[0], r[1], r[2]
    p1 = mdl.point(mdl.refs(v1)[0])
    p2 = mdl.point(mdl.refs(v2)[0])
    body = mdl.ents[cur]
    if "B_SPLINE_CURVE" in body:
        if body.startswith("("):
            base = _part(body, "B_SPLINE_CURVE")
            kn = _part(body, "B_SPLINE_CURVE_WITH_KNOTS")
            w = _part(body, "RATIONAL_B_SPLINE_CURVE")
            deg, cps, mults, knots = base[0], base[1], kn[0], kn[1]
            weights = w[0] if w else None
        else:
            p = _part(body, "B_SPLINE_CURVE_WITH_KNOTS")
            deg, cps, mults, knots = p[1], p[2], p[6], p[7]
            weights = None
        pts = [mdl.point(c[1]) for c in cps]
        U = [k for k, m in zip(knots, mults) for _ in range(int(m))]
        crv = Nurbs(int(deg), 0, [[q] for q in pts], U, [0.0, 1.0], [[x] for x in weights] if weights else None)
        u0, u1 = U[int(deg)], U[len(pts)]
        out = [crv.at(u0 + (u1 - u0) * i / n, 0.0) for i in range(n + 1)]
        if math.dist(out[0], p1) > math.dist(out[-1], p1):
            out.reverse()
        return out
    if body.startswith("LINE") or "CIRCLE" not in body:
        return [tuple(a + (b - a) * i / 4 for a, b in zip(p1, p2)) for i in range(5)]
    # CIRCLE: arc p1 -> p2 in the circle's own frame, the way the EDGE_CURVE runs (same_sense .T. = CCW about the
    # axis); p1 == p2 = full circle. (Before 2026-11-28: short way only - wrong for arcs > 180 deg.)
    fr = _frame(mdl, mdl.refs(cur)[0])
    c, ex, ey = fr["loc"], fr["ref"], fr["y"]
    ang = lambda p: math.atan2(_dot(_sub(p, c), ey), _dot(_sub(p, c), ex))  # noqa: E731
    a1, a2 = ang(p1), ang(p2)
    ccw = mdl.ents[ec].rstrip(") ").endswith(".T.")
    span = (a2 - a1) % (2 * math.pi) if ccw else -((a1 - a2) % (2 * math.pi))
    if math.dist(p1, p2) < 1e-7:
        span = 2 * math.pi if ccw else -2 * math.pi
    R = math.dist(p1, c)
    n = max(n, int(abs(span) / (2 * math.pi) * 72))
    return [tuple(c[k] + R * (math.cos(a1 + span * i / n) * ex[k] + math.sin(a1 + span * i / n) * ey[k])
                  for k in range(3)) for i in range(n + 1)]


# ---- analytic surfaces (SolidWorks STEPs: planes, fillets = cylinders / tori, cones, spheres) ----------------------
def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(a):
    L = math.sqrt(_dot(a, a)) or 1.0
    return tuple(x / L for x in a)


def _frame(mdl: Model, ax: int) -> dict:
    """AXIS2_PLACEMENT_3D -> loc, axis (z), ref (x), y in SE axes (Model.point converts points AND directions)."""
    body = mdl.ents[ax]
    r = mdl.refs(ax)
    loc = mdl.point(r[0])
    axis = _unit(mdl.point(r[1])) if len(r) > 1 else (0.0, 0.0, 1.0)
    if len(r) > 2:
        ref = mdl.point(r[2])
    else:
        ref = (1.0, 0.0, 0.0) if abs(axis[0]) < 0.9 else (0.0, 1.0, 0.0)
    ref = _unit(_sub(ref, tuple(axis[k] * _dot(ref, axis) for k in range(3))))
    del body
    return {"loc": loc, "axis": axis, "ref": ref, "y": _cross(axis, ref)}


def _angle_range(angles: list[float]) -> tuple[float, float]:
    """Smallest arc that holds all the angles (cut at the largest gap); a full turn if no gap > 20 deg."""
    a = sorted(x % (2 * math.pi) for x in angles)
    gaps = [(a[(i + 1) % len(a)] - a[i]) % (2 * math.pi) for i in range(len(a))]
    k = max(range(len(a)), key=lambda i: gaps[i])
    if gaps[k] < math.radians(20):
        return 0.0, 2 * math.pi
    lo = a[(k + 1) % len(a)]
    hi = a[k]
    while hi <= lo:
        hi += 2 * math.pi
    pad = 0.02 * (hi - lo) + 1e-3
    return lo - pad, hi + pad


class Analytic:
    """PLANE / CYLINDRICAL / CONICAL / SPHERICAL / TOROIDAL surface with at(u, v) and a range() fitted to the
    face's trim loops (u = angle about the axis for rotational surfaces)."""

    def __init__(self, mdl: Model, sid: int, loops3d: list):
        body = mdl.ents[sid]
        self.kind = body.split("(", 1)[0].strip()
        nums = [float(x) for x in re.findall(r",\s*([-+0-9.Ee]+)\s*(?=[,)])", body.split("#", 2)[-1])]
        self.f = _frame(mdl, mdl.refs(sid)[0])
        self.p = nums
        pts = [p for lp in loops3d for p in lp]
        o, ex, ey, ez = self.f["loc"], self.f["ref"], self.f["y"], self.f["axis"]
        loc = [(_dot(_sub(p, o), ex), _dot(_sub(p, o), ey), _dot(_sub(p, o), ez)) for p in pts]
        if self.kind == "PLANE":
            us, vs = [q[0] for q in loc], [q[1] for q in loc]
            pu, pv = 0.02 * (max(us) - min(us)) + 1e-3, 0.02 * (max(vs) - min(vs)) + 1e-3
            self._r = ((min(us) - pu, max(us) + pu), (min(vs) - pv, max(vs) + pv))
            return
        ur = _angle_range([math.atan2(q[1], q[0]) for q in loc])
        if self.kind in ("CYLINDRICAL_SURFACE", "CONICAL_SURFACE"):
            vs = [q[2] for q in loc]
            pv = 0.02 * (max(vs) - min(vs)) + 1e-3
            self._r = (ur, (min(vs) - pv, max(vs) + pv))
        elif self.kind == "SPHERICAL_SURFACE":
            R = nums[0]
            vs = [math.asin(max(-1.0, min(1.0, q[2] / R))) for q in loc]
            self._r = (ur, (max(-math.pi / 2, min(vs) - 0.02), min(math.pi / 2, max(vs) + 0.02)))
        elif self.kind == "TOROIDAL_SURFACE":
            Rm = nums[0]
            vs = [math.atan2(q[2], math.hypot(q[0], q[1]) - Rm) for q in loc]
            self._r = (ur, _angle_range(vs))
        else:
            raise ValueError(f"unsupported surface {self.kind}")

    def range(self):
        return self._r

    def invert(self, p):
        """Exact (u, v) of a point on the surface (angles brought into the range)."""
        o, ex, ey, ez = self.f["loc"], self.f["ref"], self.f["y"], self.f["axis"]
        d = _sub(p, o)
        a, b, c = _dot(d, ex), _dot(d, ey), _dot(d, ez)
        if self.kind == "PLANE":
            return (a, b)

        def wrap(t, lo):
            while t < lo:
                t += 2 * math.pi
            while t >= lo + 2 * math.pi:
                t -= 2 * math.pi
            return t
        u = wrap(math.atan2(b, a), self._r[0][0])
        if self.kind in ("CYLINDRICAL_SURFACE", "CONICAL_SURFACE"):
            return (u, c)
        if self.kind == "SPHERICAL_SURFACE":
            return (u, math.asin(max(-1.0, min(1.0, c / self.p[0]))))
        return (u, wrap(math.atan2(c, math.hypot(a, b) - self.p[0]), self._r[1][0]))

    def at(self, u: float, v: float):
        o, ex, ey, ez = self.f["loc"], self.f["ref"], self.f["y"], self.f["axis"]
        if self.kind == "PLANE":
            a, b, c = u, v, 0.0
        elif self.kind == "CYLINDRICAL_SURFACE":
            R = self.p[0]
            a, b, c = R * math.cos(u), R * math.sin(u), v
        elif self.kind == "CONICAL_SURFACE":
            R = self.p[0] + v * math.tan(self.p[1])
            a, b, c = R * math.cos(u), R * math.sin(u), v
        elif self.kind == "SPHERICAL_SURFACE":
            R = self.p[0]
            a, b, c = R * math.cos(v) * math.cos(u), R * math.cos(v) * math.sin(u), R * math.sin(v)
        else:  # TOROIDAL
            Rm, rm = self.p[0], self.p[1]
            a, b, c = (Rm + rm * math.cos(v)) * math.cos(u), (Rm + rm * math.cos(v)) * math.sin(u), rm * math.sin(v)
        return tuple(o[k] + a * ex[k] + b * ey[k] + c * ez[k] for k in range(3))


class Face:
    def __init__(self, mdl: Model, fid: int):
        self.fid = fid
        self.srf = mdl.surface(fid)
        pre = None
        if self.srf is None:  # analytic surface: its parameter range comes from the trim loops
            pre = self._loops(mdl)
            self.srf = Analytic(mdl, mdl.refs(fid)[-1], pre)
        (u0, u1), (v0, v1) = self.srf.range()
        self.ur, self.vr = (u0, u1), (v0, v1)
        n = GRID
        self.us = [u0 + (u1 - u0) * i / n for i in range(n + 1)]
        self.vs = [v0 + (v1 - v0) * j / n for j in range(n + 1)]
        self.P = [[self.srf.at(u, v) for v in self.vs] for u in self.us]
        self.loops3d = pre if pre is not None else self._loops(mdl)
        self.loops_uv = [[self._invert(p) for p in lp] for lp in self.loops3d]
        R = u1 - u0
        self.periodic_u = all(math.dist(self.P[0][j], self.P[-1][j]) < 1e-4 for j in range(0, GRID + 1, 15))
        if self.periodic_u:  # closed ring surface: unwrap the trim loops across the seam
            unwrapped = []
            for lp in self.loops_uv:
                out = [lp[0]]
                for u, v in lp[1:]:
                    pu = out[-1][0]
                    while u - pu > R / 2:
                        u -= R
                    while u - pu < -R / 2:
                        u += R
                    out.append((u, v))
                unwrapped.append(out)
            self.loops_uv = unwrapped
        self.inside = self._mask()

    def _loops(self, mdl: Model):
        loops = []
        for b in mdl.refs(self.fid)[:-1]:  # FACE_BOUND / FACE_OUTER_BOUND
            loop = mdl.refs(b)[0]
            if mdl.ents[loop].startswith("VERTEX_LOOP"):   # degenerate bound at a surface pole: no trim edge
                continue
            edges = []
            for oe in mdl.refs(loop):
                ec = mdl.refs(oe)[-1]
                pts = _curve_points(mdl, ec)
                fwd = mdl.ents[oe].rstrip(") ").endswith(".T.")
                edges.append(pts if fwd else pts[::-1])
            # chain by endpoints (robust to orientation flags)
            chain = edges[0][:]
            rest = edges[1:]
            while rest:
                best = min(range(len(rest)), key=lambda k: min(math.dist(chain[-1], rest[k][0]),
                                                               math.dist(chain[-1], rest[k][-1])))
                e = rest.pop(best)
                if math.dist(chain[-1], e[-1]) < math.dist(chain[-1], e[0]):
                    e = e[::-1]
                chain += e[1:]
            loops.append(chain)
        return loops

    def _invert(self, p):
        if isinstance(self.srf, Analytic):
            return self.srf.invert(p)
        best, bi, bj = 1e18, 0, 0
        for i, row in enumerate(self.P):
            for j, q in enumerate(row):
                d = (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 + (q[2] - p[2]) ** 2
                if d < best:
                    best, bi, bj = d, i, j
        u, v = self.us[bi], self.vs[bj]
        du = (self.ur[1] - self.ur[0]) / GRID
        dv = (self.vr[1] - self.vr[0]) / GRID
        # local refinement: shrinking pattern search
        for _ in range(30):
            improved = False
            for su, sv in ((du, 0), (-du, 0), (0, dv), (0, -dv)):
                uu = min(max(u + su, self.ur[0]), self.ur[1])
                vv = min(max(v + sv, self.vr[0]), self.vr[1])
                q = self.srf.at(uu, vv)
                d = (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 + (q[2] - p[2]) ** 2
                if d < best:
                    best, u, v, improved = d, uu, vv, True
            if not improved:
                du, dv = du / 2, dv / 2
        return (u, v)

    def _mask(self):
        """inside[i][j]: grid node inside the trimmed face (even-odd over all loops, scanline per u row)."""
        edges = []
        for lp in self.loops_uv:
            edges += list(zip(lp, lp[1:] + lp[:1]))
        R = self.ur[1] - self.ur[0]
        shifts = (0.0, R, -R) if self.periodic_u else (0.0,)
        inside = []
        for u0 in self.us:
            row = [False] * len(self.vs)
            for sh in shifts:
                u = u0 + sh
                xs = []
                for (ua, va), (ub, vb) in edges:
                    if (ua <= u < ub) or (ub <= u < ua):
                        t = (u - ua) / (ub - ua)
                        xs.append(va + t * (vb - va))
                xs.sort()
                for j, v in enumerate(self.vs):
                    if sum(1 for x in xs if x < v) % 2 == 1:
                        row[j] = True
            inside.append(row)
        # nodes ON the boundary (degenerate rows) -> be generous: dilate by one node
        n = GRID + 1
        dil = [[inside[i][j] or any(inside[a][b] for a in (i - 1, i, i + 1) for b in (j - 1, j, j + 1)
                                    if 0 <= a < n and 0 <= b < n) for j in range(n)] for i in range(n)]
        return dil

    def segments(self, axis: int, c: float):
        """Marching squares on trimmed cells -> list of 3D polylines where the face meets plane axis=c."""
        P, ins, n = self.P, self.inside, GRID

        def cross(a, b):
            fa, fb = a[axis] - c, b[axis] - c
            if (fa < 0) == (fb < 0):
                return None
            t = fa / (fa - fb)
            return tuple(x + (y - x) * t for x, y in zip(a, b))

        segs = []
        for i in range(n):
            for j in range(n):
                if not (ins[i][j] and ins[i + 1][j] and ins[i][j + 1] and ins[i + 1][j + 1]):
                    continue
                corners = [P[i][j], P[i + 1][j], P[i + 1][j + 1], P[i][j + 1]]
                keys = [("u", i, j), ("v", i + 1, j), ("u", i, j + 1), ("v", i, j)]
                pts = []
                for k in range(4):
                    x = cross(corners[k], corners[(k + 1) % 4])
                    if x is not None:
                        pts.append((keys[k], x))
                if len(pts) == 2:
                    segs.append(pts)
                elif len(pts) == 4:
                    segs.append(pts[:2])
                    segs.append(pts[2:])
        # link segments by shared crossing keys
        adj: dict = {}
        for s in segs:
            (ka, pa), (kb, pb) = s
            adj.setdefault(ka, []).append((kb, pb, pa))
            adj.setdefault(kb, []).append((ka, pa, pb))
        used = set()
        lines = []
        for s in segs:
            (ka, pa), (kb, pb) = s
            if (ka, kb) in used or (kb, ka) in used:
                continue
            used.add((ka, kb))
            line = [pa, pb]
            # extend forward from kb
            for head, tail_list in ((kb, line), (ka, None)):
                cur = head
                ext = []
                while True:
                    nxt = [(k, p) for k, p, _ in adj.get(cur, []) if (cur, k) not in used and (k, cur) not in used]
                    if not nxt:
                        break
                    k, p = nxt[0]
                    used.add((cur, k))
                    ext.append(p)
                    cur = k
                if tail_list is not None:
                    line += ext
                else:
                    line = ext[::-1] + line
            lines.append(line)
        return lines


class Slicer:
    def __init__(self, mdl: Model, brep: int):
        self.faces = [Face(mdl, f) for f in mdl.faces(brep)]

    def section(self, axis: int, c: float, join_tol: float = 0.6):
        """Closed loops (3D points) of the body's cross-section at plane axis=c."""
        pieces = []
        for f in self.faces:
            pieces += [ln for ln in f.segments(axis, c) if len(ln) >= 2]
        loops = []
        while pieces:
            cur = pieces.pop(0)
            while True:
                if math.dist(cur[0], cur[-1]) < 1e-6 and len(cur) > 3:
                    break
                best, bk, rev, d = None, -1, False, 1e18
                for k, pc in enumerate(pieces):
                    for r, end in ((False, pc[0]), (True, pc[-1])):
                        dd = math.dist(cur[-1], end)
                        if dd < d:
                            d, bk, rev = dd, k, r
                if bk < 0 or d > join_tol or d > math.dist(cur[-1], cur[0]) and math.dist(cur[-1], cur[0]) < join_tol:
                    break
                pc = pieces.pop(bk)
                cur += pc[::-1] if rev else pc
            loops.append(cur)
        loops.sort(key=len, reverse=True)
        return loops
