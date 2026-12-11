"""Read-only NURBS sampling of B-spline faces in a STEP file (pure Python, no numpy).

Import as a module (load(path) -> Model) or run: python -I step_nurbs.py <file.step> <brep_id> ...
Coordinates are returned in Solid Edge axes: X = X, Y = -Z (front = -Y), Z = Y (up), inches.
"""
from __future__ import annotations

import re
import sys


def _tokens(s: str):
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c in "(),":
            yield c
            i += 1
        elif c == "'":
            j = s.index("'", i + 1)
            yield ("str", s[i + 1:j])
            i = j + 1
        elif c.isspace():
            i += 1
        else:
            j = i
            while j < n and s[j] not in "(), ":
                j += 1
            yield s[i:j]
            i = j


def parse_params(s: str):
    """'(a, (b, c), #3)' -> nested lists; numbers -> float, #n -> ('ref', n)."""
    stack = [[]]
    for t in _tokens(s):
        if t == "(":
            stack.append([])
        elif t == ")":
            done = stack.pop()
            stack[-1].append(done)
        elif t == ",":
            continue
        elif isinstance(t, tuple):
            stack[-1].append(t[1])
        elif t.startswith("#"):
            stack[-1].append(("ref", int(t[1:])))
        else:
            try:
                stack[-1].append(float(t))
            except ValueError:
                stack[-1].append(t)
    return stack[0][0]


def _part(body: str, keyword: str):
    """Params of `keyword ( ... )` inside a (possibly complex) entity body."""
    m = re.search(r"(?<![A-Z_])" + keyword + r"\s*\(", body)
    if not m:
        return None
    i, depth = m.end() - 1, 0
    for j in range(i, len(body)):
        if body[j] == "(":
            depth += 1
        elif body[j] == ")":
            depth -= 1
            if depth == 0:
                return parse_params(body[i:j + 1])
    return None


class Model:
    def __init__(self, path: str):
        text = open(path, encoding="latin-1").read()
        data = text.split("DATA;", 1)[1]
        self.ents: dict[int, str] = {}
        for m in re.finditer(r"#(\d+)\s*=\s*(.*?);\s*(?=#\d+\s*=|ENDSEC)", data, re.S):
            self.ents[int(m.group(1))] = " ".join(m.group(2).split())

    def kind(self, n: int) -> str:
        b = self.ents[n]
        return "COMPLEX" if b.startswith("(") else b.split("(", 1)[0].strip()

    def refs(self, n: int) -> list[int]:
        return [int(r) for r in re.findall(r"#(\d+)", self.ents[n])]

    def point(self, n: int):
        x, y, z = (float(v) for v in re.search(r"\(([^()]*)\)\s*\)\s*$", self.ents[n]).group(1).split(","))
        return (x, -z, y)

    def faces(self, brep: int) -> list[int]:
        return self.refs(self.refs(brep)[0])

    def bspline_curve(self, n: int):
        """B_SPLINE_CURVE(_WITH_KNOTS) (plain or rational complex) -> (degree, points, knot vector, weights)."""
        body = self.ents[n]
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
        pts = [self.point(r[1]) for r in cps]
        U = [k for k, m in zip(knots, mults) for _ in range(int(m))]
        return int(deg), pts, U, weights

    def surface(self, face: int):
        s = self.refs(face)[-1]
        body = self.ents[s]
        if body.startswith("SURFACE_OF_LINEAR_EXTRUSION"):
            # exact B-spline equivalent: the curve swept along the direction, degree 1 in v (Solid Edge exports
            # extruded smooth-spline faces this way). v spans the face's vertices (+ margin).
            cur, vec = self.refs(s)[:2]
            if "B_SPLINE_CURVE" not in self.ents[cur]:
                return None
            deg, pts, U, wts = self.bspline_curve(cur)
            d = self.point(self.refs(vec)[0])
            ln = sum(c * c for c in d) ** 0.5
            d = tuple(c / ln for c in d)
            dot = lambda p: p[0] * d[0] + p[1] * d[1] + p[2] * d[2]  # noqa: E731
            vq = [dot(q) for q in self.vertices(face)] or [0.0]
            vc = [dot(p) for p in pts]
            v0, v1 = min(vq) - max(vc) - 0.01, max(vq) - min(vc) + 0.01
            grid = [[tuple(p[k] + d[k] * v0 for k in range(3)), tuple(p[k] + d[k] * v1 for k in range(3))]
                    for p in pts]
            weights = [[w, w] for w in wts] if wts else None
            return Nurbs(deg, 1, grid, U, [0.0, 0.0, 1.0, 1.0], weights)
        if "B_SPLINE_SURFACE" not in body:
            return None
        if body.startswith("("):
            base = _part(body, "B_SPLINE_SURFACE")
            knots = _part(body, "B_SPLINE_SURFACE_WITH_KNOTS")
            w = _part(body, "RATIONAL_B_SPLINE_SURFACE")
            du, dv, cps = base[0], base[1], base[2]
            mu, mv, ku, kv = knots[0], knots[1], knots[2], knots[3]
            weights = w[0] if w else None
        else:
            p = _part(body, "B_SPLINE_SURFACE_WITH_KNOTS")
            du, dv, cps = p[1], p[2], p[3]
            mu, mv, ku, kv = p[8], p[9], p[10], p[11]
            weights = None
        grid = [[self.point(r[1]) for r in row] for row in cps]
        U = [k for k, m in zip(ku, mu) for _ in range(int(m))]
        V = [k for k, m in zip(kv, mv) for _ in range(int(m))]
        return Nurbs(int(du), int(dv), grid, U, V, weights)

    def vertices(self, face: int):
        seen, stack, out = set(), [face], []
        while stack:
            n = stack.pop()
            if n in seen:
                continue
            seen.add(n)
            k = self.kind(n)
            if k == "VERTEX_POINT":
                p = self.point(self.refs(n)[0])
                if p not in out:
                    out.append(p)
                continue
            if k in ("ADVANCED_FACE", "FACE_BOUND", "FACE_OUTER_BOUND", "EDGE_LOOP", "ORIENTED_EDGE", "EDGE_CURVE"):
                r = self.refs(n)
                if k == "ADVANCED_FACE":
                    r = r[:-1]
                if k == "EDGE_CURVE":
                    r = r[:2]
                stack.extend(r)
        return out


def _basis(i: int, p: int, u: float, U: list[float]) -> list[float]:
    N = [0.0] * (p + 1)
    left, right = [0.0] * (p + 1), [0.0] * (p + 1)
    N[0] = 1.0
    for j in range(1, p + 1):
        left[j] = u - U[i + 1 - j]
        right[j] = U[i + j] - u
        saved = 0.0
        for r in range(j):
            den = right[r + 1] + left[j - r]
            t = N[r] / den if den else 0.0
            N[r] = saved + right[r + 1] * t
            saved = left[j - r] * t
        N[j] = saved
    return N


def _span(n: int, p: int, u: float, U: list[float]) -> int:
    if u >= U[n + 1]:
        return n
    lo, hi = p, n + 1
    mid = (lo + hi) // 2
    while u < U[mid] or u >= U[mid + 1]:
        if u < U[mid]:
            hi = mid
        else:
            lo = mid
        mid = (lo + hi) // 2
    return mid


class Nurbs:
    def __init__(self, du, dv, grid, U, V, weights):
        self.du, self.dv, self.grid, self.U, self.V = du, dv, grid, U, V
        self.w = weights or [[1.0] * len(row) for row in grid]
        self.nu, self.nv = len(grid) - 1, len(grid[0]) - 1

    def range(self):
        return (self.U[self.du], self.U[self.nu + 1]), (self.V[self.dv], self.V[self.nv + 1])

    def at(self, u: float, v: float):
        su, sv = _span(self.nu, self.du, u, self.U), _span(self.nv, self.dv, v, self.V)
        Nu, Nv = _basis(su, self.du, u, self.U), _basis(sv, self.dv, v, self.V)
        x = y = z = w = 0.0
        for a in range(self.du + 1):
            for b in range(self.dv + 1):
                i, j = su - self.du + a, sv - self.dv + b
                c = Nu[a] * Nv[b] * self.w[i][j]
                p = self.grid[i][j]
                x += c * p[0]; y += c * p[1]; z += c * p[2]; w += c
        return (x / w, y / w, z / w)

    def sample(self, n: int = 40, m: int = 40):
        (u0, u1), (v0, v1) = self.range()
        return [[self.at(u0 + (u1 - u0) * i / n, v0 + (v1 - v0) * j / m) for j in range(m + 1)] for i in range(n + 1)]


def bbox(points):
    lo = [min(p[i] for p in points) for i in range(3)]
    hi = [max(p[i] for p in points) for i in range(3)]
    return "x %7.3f..%7.3f  y %7.3f..%7.3f  z %7.3f..%7.3f" % (lo[0], hi[0], lo[1], hi[1], lo[2], hi[2])


if __name__ == "__main__":
    mdl = Model(sys.argv[1])
    for bid in map(int, sys.argv[2:]):
        print(f"\n=== #{bid} {re.search(chr(39) + '([^' + chr(39) + ']*)' + chr(39), mdl.ents[bid]).group(1)}")
        allpts = []
        for f in mdl.faces(bid):
            srf = mdl.surface(f)
            verts = mdl.vertices(f)
            if srf is None:
                print(f" face {f}: {mdl.kind(mdl.refs(f)[-1])} verts {bbox(verts) if verts else '-'}")
                continue
            g = srf.sample(24, 24)
            pts = [p for row in g for p in row]
            allpts += pts
            corners = [g[0][0], g[0][-1], g[-1][0], g[-1][-1]]
            print(f" face {f}: deg {srf.du}x{srf.dv} cps {srf.nu+1}x{srf.nv+1} rational={srf.w != [[1.0]*len(r) for r in srf.grid]}")
            print("    surface:", bbox(pts))
            print("    verts  :", bbox(verts) if verts else "-", f"({len(verts)} vertices)")
            print("    corners:", [tuple(round(c, 3) for c in p) for p in corners])
        if allpts:
            print(" BODY surface bbox:", bbox(allpts))
