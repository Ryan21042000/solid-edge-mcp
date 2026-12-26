"""Exact faces and edges from a closed triangle mesh of a machined, turned or sawn piece (pure geometry, unit tested; mm).

read_mesh() finds the planes, cylinders, cones, balls and rings a mesh was made from and gives them back in the form
shape_read.extract() has for a real solid, so that the planners of shape_features can write native steps:
  weld     corners that are the same point (float32 noise) become one, every triangle looks out of the solid
  facets   triangles in one plane belong together
  regions  a curved face is found by GROWING a fitted surface over the facets, not by an angle: the corners of its facets
           lie ON the true surface, the facets themselves dip inside it
  rest     single facets are planes; what is left in smooth groups is free-form (with a spline surface where it is a
           height over a plane)
  rounds   a strip that runs smoothly from one face into another is an edge round: it is taken off and listed
  edges    neighbouring faces are intersected again, so that corners and edges are exact
plan_mesh() writes the steps for build_steps.

A surface is a dict: kind, base (a point; center of a ball or ring), axis (a plane's normal), r, and s = a cone's half angle in
rad (its radius grows along the axis) or a ring's tube radius. "sheet" = a free-form height over a plane."""
from __future__ import annotations

import itertools
import math
from typing import Any, Iterator

import numpy as np

from . import shape_cuts as C
from . import shape_features as F
from . import shape_geom as G
from . import skin

TOL = 0.1                      # mm: a nearly flat face this close to its plane is taken as flat (said in the notes)
STEEP = math.radians(33)       # facets that turn more than this from each other are no smooth surface (12 a turn = 30)
CLOSE = 1.0                    # %: a plan's volume may be this much off the mesh's
TRIES = 60                     # facets without a surface in one smooth area before the rest of it counts as free-form
FREE = {"plane": "zab", "cylinder": "xyabr", "cone": "xyabrs", "sphere": "xyzr", "torus": "xyzabrs"}
ROUND = ("cylinder", "cone", "sphere", "torus")


# ---- the mesh -------------------------------------------------------------------
def _places(p: np.ndarray, step: float) -> np.ndarray:
    """Number of the place of every point: points closer than step share one."""
    lab = np.arange(len(p))
    while True:
        was = lab
        for shift in itertools.product((0.0, 0.5), repeat=3):
            _, at = np.unique(np.floor(p / (2 * step) + shift).astype(np.int64), axis=0, return_inverse=True)
            low = np.full(at.max() + 1, len(p))
            np.minimum.at(low, at.ravel(), lab)
            lab = low[at.ravel()]
        if (lab == was).all():
            return np.unique(lab, return_inverse=True)[1]


def _sides(t: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """((k, 3) number of the edge at every triangle side, how many triangles use each edge)."""
    e = np.sort(np.stack([t, np.roll(t, -1, 1)], 2).reshape(-1, 2), 1)
    _, at, n = np.unique(e, axis=0, return_inverse=True, return_counts=True)
    return at.reshape(-1, 3), n


def _grain(p: np.ndarray) -> float:
    """How far off the numbers may be (mm): float32, or decimals that were cut off (in mm or inches)."""
    fine = float(np.abs(p).max()) * 2.0 ** -24
    for unit in (1.0, 25.4):
        for k in range(1, 7):
            q = p / unit * 10 ** k
            if fine / unit * 10 ** k < 0.02 and np.abs(q - np.round(q)).max() < 0.05:
                return max(fine, 0.5 * unit * 10.0 ** -k)
    return fine


def _weld(tris: np.ndarray) -> tuple[np.ndarray, np.ndarray, float, int]:
    """(points, triangles as point numbers, grain, open sides): the smallest step that closes the mesh."""
    p = tris.reshape(-1, 3)
    u, back = np.unique(p, axis=0, return_inverse=True)
    fine = _grain(u)
    best = None
    for step in (4 * fine, 1e-3, 1e-2):
        if step < 4 * fine:
            continue
        at = _places(u, step)[back.ravel()].reshape(-1, 3)
        t = at[(at[:, 0] != at[:, 1]) & (at[:, 1] != at[:, 2]) & (at[:, 2] != at[:, 0])]
        if not len(t):
            break
        opened = int((_sides(t)[1] != 2).sum())
        if best is None or opened < best[3]:
            v, n = np.zeros((at.max() + 1, 3)), np.bincount(at.ravel())
            np.add.at(v, at.ravel(), p)
            best = (v / n[:, None], t, fine, opened)
        if not opened:
            break
    if best is None:
        raise ValueError("The mesh has no triangle with an area: check its unit (mm) and that it is no single point or line.")
    return best


def _neighbours(t: np.ndarray) -> np.ndarray:
    """(k, 3): the triangle across the side from corner i to i + 1, -1 = none."""
    e, n = _sides(t)
    order = np.argsort(e.ravel(), kind="stable")
    s = e.ravel()[order]
    pair = np.flatnonzero((s[:-1] == s[1:]) & (n[s[:-1]] == 2))
    out = np.full(3 * len(t), -1)
    out[order[pair]], out[order[pair + 1]] = order[pair + 1] // 3, order[pair] // 3
    return out.reshape(-1, 3)


def _volume(v: np.ndarray, t: np.ndarray) -> float:
    x = v[t] - v[t[0, 0]]
    return float(np.einsum("ij,ij->", x[:, 0], np.cross(x[:, 1], x[:, 2])) / 6)


def _winding(x: np.ndarray, p: np.ndarray) -> float:
    """How often the triangles x go round the point p (1 = inside)."""
    a, b, c = (x[:, k] - p for k in range(3))
    la, lb, lc = (np.linalg.norm(q, axis=1) for q in (a, b, c))
    top = np.einsum("ij,ij->i", a, np.cross(b, c))
    low = la * lb * lc + (a * b).sum(1) * lc + (b * c).sum(1) * la + (c * a).sum(1) * lb
    return float(2 * np.arctan2(top, low).sum() / (4 * math.pi))


def _outward(v: np.ndarray, t: np.ndarray) -> np.ndarray:
    """The triangles with their corners counter-clockwise seen from outside; the skin of a closed hollow looks into it."""
    nb, t = _neighbours(t), t.copy()
    shell, turned = np.full(len(t), -1), np.zeros(len(t), bool)
    count = 0
    for first in range(len(t)):
        if shell[first] >= 0:
            continue
        shell[first] = count
        stack = [first]
        while stack:
            i = stack.pop()
            for s in range(3):
                j = nb[i, s]
                if j >= 0 and shell[j] < 0:
                    a, b = t[i, s], t[i, (s + 1) % 3]
                    same = any(t[j, k] == a and t[j, (k + 1) % 3] == b for k in range(3))
                    shell[j], turned[j] = count, turned[i] ^ same
                    stack.append(j)
        count += 1
    t[turned] = t[turned][:, ::-1]
    parts = [np.flatnonzero(shell == k) for k in range(count)]
    for q in parts:
        if _volume(v, t[q]) < 0:
            t[q] = t[q][:, ::-1]
    if 1 < count <= 50:
        depth = [sum(abs(_winding(v[t[o]], v[t[q[0]]].mean(0))) > 0.5 for o in parts if o is not q) for q in parts]
        for q, d in zip(parts, depth):
            if d % 2:
                t[q] = t[q][:, ::-1]
    return t


# ---- surfaces -------------------------------------------------------------------
def _unit(x: np.ndarray) -> np.ndarray:
    return x / max(float(np.linalg.norm(x)), 1e-300)


def _across(w: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Two directions square to w and to each other."""
    u = _unit(np.cross(w, (0, 0, 1) if abs(w[2]) < 0.9 else (1, 0, 0)))
    return u, np.cross(w, u)


def _around(s: dict, p: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(height along the axis, distance from it, direction away from it) of every point."""
    q = p - s["base"]
    t = q @ s["axis"]
    out = q - t[:, None] * s["axis"]
    rho = np.linalg.norm(out, axis=1)
    return t, rho, out / np.maximum(rho, 1e-12)[:, None]


def gap(s: dict, p: np.ndarray) -> np.ndarray:
    """Distance of points from a surface (mm), + on the side its normal shows to."""
    if s["kind"] == "plane":
        return (p - s["base"]) @ s["axis"]
    if s["kind"] == "sphere":
        return np.linalg.norm(p - s["base"], axis=1) - s["r"]
    if s["kind"] == "sheet":
        z, zx, zy = _height(s, p)
        return ((p - s["base"]) @ s["axis"] - z) / np.sqrt(1 + zx ** 2 + zy ** 2)
    t, rho, _ = _around(s, p)
    if s["kind"] == "cylinder":
        return rho - s["r"]
    if s["kind"] == "cone":
        return (rho - s["r"]) * math.cos(s["s"]) - t * math.sin(s["s"])
    return np.hypot(rho - s["r"], t) - s["s"]


def normal(s: dict, p: np.ndarray) -> np.ndarray:
    """The surface's normal next to every point: away from the axis / center, a plane's own axis."""
    if s["kind"] == "plane":
        return np.broadcast_to(s["axis"], p.shape)
    if s["kind"] == "sphere":
        q = p - s["base"]
        return q / np.maximum(np.linalg.norm(q, axis=1), 1e-12)[:, None]
    if s["kind"] == "sheet":
        _, zx, zy = _height(s, p)
        n = s["axis"] - zx[:, None] * s["x"] - zy[:, None] * s["y"]
        return n / np.linalg.norm(n, axis=1)[:, None]
    t, rho, out = _around(s, p)
    if s["kind"] == "cylinder":
        return out
    if s["kind"] == "cone":
        return math.cos(s["s"]) * out - math.sin(s["s"]) * s["axis"]
    q = (rho - s["r"])[:, None] * out + t[:, None] * s["axis"]
    return q / np.maximum(np.linalg.norm(q, axis=1), 1e-12)[:, None]


def _slopes(s: dict, p: np.ndarray, free: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(gap, its change by every free number, two directions across the axis): x y z move the base across and along the
    axis, a b tilt the axis, r s are the sizes."""
    e1, e2 = _across(s["axis"])
    g, n = gap(s, p), normal(s, p)
    turn = np.cross(p - s["base"], n)
    one = np.ones(len(p))
    dr, ds = -one, 0 * one
    if s["kind"] == "cone":
        t, rho, _ = _around(s, p)
        dr, ds = -math.cos(s["s"]) * one, -(rho - s["r"]) * math.sin(s["s"]) - t * math.cos(s["s"])
    elif s["kind"] == "torus":
        _, rho, _ = _around(s, p)
        dr, ds = -(rho - s["r"]) / np.maximum(g + s["s"], 1e-12), -one
    col = {"x": -n @ e1, "y": -n @ e2, "z": -n @ s["axis"], "a": -turn @ e1, "b": -turn @ e2, "r": dr, "s": ds}
    return g, np.stack([col[c] for c in free], 1), e1, e2


def fit(s: dict, p: np.ndarray, free: str | None = None) -> dict:
    """The surface moved, turned and resized until it runs through the points (least squares). free = the numbers that may
    change (FREE; without "ab" the direction stays, without "xyab" the whole axis)."""
    free = FREE[s["kind"]] if free is None else free
    s = dict(s)
    if s["kind"] in ("cylinder", "cone", "plane"):           # the base next to the points: moving and tilting stay apart
        d = p.mean(0) - s["base"]
        t = d @ s["axis"]
        if s["kind"] == "plane":
            s["base"] = p.mean(0) - t * s["axis"]
        else:
            s["base"] = s["base"] + t * s["axis"]
            s["r"] += t * math.tan(s["s"]) if s["kind"] == "cone" else 0.0
    if not free:
        return s
    size = max(float(np.linalg.norm(np.ptp(p, 0))), 1e-9)
    scale = np.array([1.0 / size if c in "ab" or (c == "s" and s["kind"] == "cone") else 1.0 for c in free])
    for _ in range(30):
        g, slope, e1, e2 = _slopes(s, p, free)
        step = np.linalg.lstsq(slope * scale, -g, rcond=1e-12)[0] * scale
        d = dict(zip(free, step))
        s["base"] = s["base"] + d.get("x", 0) * e1 + d.get("y", 0) * e2 + d.get("z", 0) * s["axis"]
        w = d.get("a", 0) * e1 + d.get("b", 0) * e2
        s["axis"] = _unit(s["axis"] + np.cross(w, s["axis"]))
        for c in "rs":
            if c in d:
                s[c] = s[c] + d[c]
        if np.abs(step / scale).max() < 1e-10 * size:
            break
    return s


def _plane(p: np.ndarray, like: np.ndarray) -> dict:
    """The best plane through points, its normal on the side of `like`."""
    c = p.mean(0)
    n = np.linalg.svd(p - c, full_matrices=False)[2][2]
    return {"kind": "plane", "base": c, "axis": n if n @ like > 0 else -n, "r": 0.0, "s": 0.0}


# ---- free-form faces: a height over a plane -----------------------------------------
def _height(s: dict, p: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(height, its two slopes) of a sheet below / above points."""
    q = p - s["base"]
    x = np.clip(q @ s["x"], s["ku"][0], s["ku"][-1])
    y = np.clip(q @ s["y"], s["kv"][0], s["kv"][-1])
    bu, bv = (skin.basis(s["ku"], s["ou"], x, d) for d in (0, 1)), (skin.basis(s["kv"], s["ov"], y, d) for d in (0, 1))
    (u0, u1), (v0, v1) = bu, bv
    z = s["z"]
    return np.einsum("ij,ji->i", v0, z @ u0.T), np.einsum("ij,ji->i", v0, z @ u1.T), np.einsum("ij,ji->i", v1, z @ u0.T)


def _sheet(p: np.ndarray, n: np.ndarray, weight: np.ndarray, tol: float) -> dict | None:
    """A smooth spline height over a plane through the points: straight along one direction where that is enough. None =
    the face bends too far round for it, or no surface comes within tol."""
    w = _unit((n * weight[:, None]).sum(0))
    if (n @ w).min() < 0.35:
        return None
    along = np.linalg.eigh((n * weight[:, None]).T @ n)[1][:, 0]        # the direction the normals lean to least
    y = _unit(along - along @ w * w)
    s = {"kind": "sheet", "base": p.mean(0), "axis": w, "x": np.cross(y, w), "y": y, "r": 0.0, "s": 0.0}
    q = (p - s["base"]) @ np.stack([s["x"], y, w], 1)
    lo, hi = q[:, :2].min(0), q[:, :2].max(0)
    room = 0.02 * (hi - lo) + 1e-3
    best = None
    for nu, nv in ((4, 2), (6, 2), (8, 2), (12, 2), (4, 4), (6, 4), (8, 6), (12, 8), (16, 12)):
        if nu * nv > 1.5 * len(p):
            break
        ks = []
        for a, b, m in zip(lo - room, hi + room, (nu, nv)):
            o = min(4, m)
            ks.append((np.concatenate([[a] * o, np.linspace(a, b, m - o + 2)[1:-1], [b] * o]), o))
        (ku, ou), (kv, ov) = ks
        rows = np.einsum("ij,ik->ikj", skin.basis(ku, ou, q[:, 0]), skin.basis(kv, ov, q[:, 1])).reshape(len(q), -1)
        calm = [np.kron(np.eye(nv), np.diff(np.eye(nu), 2, 0))] + ([np.kron(np.diff(np.eye(nv), 2, 0), np.eye(nu))] if nv > 2 else [])
        k = 1e-3 * math.sqrt(len(q) / (nu * nv))             # just enough to hold the poles no point reaches
        full = np.vstack([rows, *(k * m for m in calm)])
        z = np.linalg.lstsq(full, np.concatenate([q[:, 2], np.zeros(len(full) - len(q))]), rcond=None)[0]
        off = float(np.abs(rows @ z - q[:, 2]).max())
        if best is None or off < 0.7 * best[0]:
            best = (off, dict(s, ku=ku, kv=kv, ou=ou, ov=ov, z=z.reshape(nv, nu)))
        if off <= 0.2 * tol:
            break
    return best[1] if best and best[0] <= tol else None


def _spline(s: dict) -> dict:
    """A sheet in the planners' B-spline form."""
    gu, gv = skin.greville(s["ku"], s["ou"]), skin.greville(s["kv"], s["ov"])
    poles = s["base"] + gu[None, :, None] * s["x"] + gv[:, None, None] * s["y"] + s["z"][..., None] * s["axis"]
    return skin.surface(poles, s["ku"], s["kv"], s["ou"], s["ov"])


# ---- facets ---------------------------------------------------------------------
def _facets(v: np.ndarray, t: np.ndarray, nb: np.ndarray, fine: float) -> tuple[np.ndarray, list[dict]]:
    """(facet of every triangle, their planes): triangles side by side in one plane."""
    flat, thin_at = max(6 * fine, 2e-4), max(40 * fine, 1e-3)
    x = v[t]
    cr = np.cross(x[:, 1] - x[:, 0], x[:, 2] - x[:, 0])
    dbl = np.linalg.norm(cr, axis=1)
    n = cr / np.maximum(dbl, 1e-300)[:, None]
    thin = dbl / np.linalg.norm(x - np.roll(x, -1, 1), axis=2).max(1) < thin_at      # its normal says nothing
    lab = np.full(len(t), -1)
    planes: list[dict] = []
    for first in np.argsort(-dbl):
        if lab[first] >= 0 or thin[first]:
            continue
        s = {"kind": "plane", "base": x[first].mean(0), "axis": n[first], "r": 0.0, "s": 0.0}
        lab[first] = len(planes)
        got, front, fitted = [first], np.array([first]), 1
        while len(front):
            front = np.unique(nb[front])
            front = front[front >= 0]
            front = front[lab[front] < 0]
            if len(front):
                off = np.abs(gap(s, x[front].reshape(-1, 3))).reshape(-1, 3).max(1)
                front = front[(off <= flat) & (thin[front] | (n[front] @ s["axis"] > 0.99))]
            lab[front] = len(planes)
            got += front.tolist()
            if len(got) >= 2 * fitted:
                s, fitted = _plane(v[np.unique(t[got])], s["axis"]), len(got)
        planes.append(_plane(v[np.unique(t[got])], s["axis"]) if len(got) > fitted else s)
    left = np.flatnonzero(lab < 0)
    while len(left):                                         # slivers go to the neighbour whose plane holds them best
        for i in left:
            near = [lab[j] for j in nb[i] if j >= 0 and lab[j] >= 0]
            if near:
                lab[i] = min(near, key=lambda k: np.abs(gap(planes[k], x[i])).max())
        was, left = len(left), np.flatnonzero(lab < 0)
        if len(left) == was:
            raise ValueError("The mesh has pieces of slivers only (triangles without a width): no faces can be read from it.")
    return lab, planes


def _graph(v: np.ndarray, t: np.ndarray, nb: np.ndarray, lab: np.ndarray, planes: list[dict]) -> dict:
    """The facets and how they meet: N normals, C centers, area, fv (facet, corner) sorted, pair = two facets side by side with
    the length of their joint, the turn between them (rad) and rim (its points); adj[facet] = [(neighbour, pair)]."""
    m, x = len(planes), v[t]
    a = np.linalg.norm(np.cross(x[:, 1] - x[:, 0], x[:, 2] - x[:, 0]), axis=1) / 2
    normals = np.array([p["axis"] for p in planes])
    area = np.bincount(lab, a, m)
    c = np.zeros((m, 3))
    np.add.at(c, lab, x.mean(1) * a[:, None])
    fv = np.unique(np.stack([np.repeat(lab, 3), t.ravel()], 1), axis=0)
    i, s = np.nonzero(nb >= 0)
    j = nb[i, s]
    k = lab[i] < lab[j]
    i, s, j = i[k], s[k], j[k]
    pair, at = np.unique(np.stack([lab[i], lab[j]], 1), axis=0, return_inverse=True)
    at = at.ravel()
    p, q = t[i, s], t[i, (s + 1) % 3]
    adj: list[list] = [[] for _ in range(m)]
    for k, (f, h) in enumerate(pair):
        adj[f].append((int(h), k))
        adj[h].append((int(f), k))
    rim: list[set] = [set() for _ in pair]
    for k, f, h in zip(at, p, q):
        rim[k].update((int(f), int(h)))
    return {"v": v, "N": normals, "C": c / np.maximum(area, 1e-300)[:, None], "area": area, "fv": fv,
            "first": np.searchsorted(fv[:, 0], np.arange(m)), "pair": pair, "adj": adj, "rim": [sorted(r) for r in rim],
            "length": np.bincount(at, np.linalg.norm(v[p] - v[q], axis=1), len(pair)),
            "turn": np.arccos(np.clip((normals[pair[:, 0]] * normals[pair[:, 1]]).sum(1), -1, 1)) if len(pair) else np.zeros(0)}


# ---- curved faces: a first guess --------------------------------------------------
def _strip(g: dict, f: int, r: int) -> list[int]:
    """Facets from f over r on, as long as they keep turning the same way by the same angle: a row round an axis."""
    n = g["N"]
    out, way = [f, r], _unit(np.cross(n[f], n[r]))
    step = math.acos(np.clip(n[f] @ n[r], -1, 1))
    while step * len(out) < 0.6 and len(out) < 14:
        x = out[-1]
        near = [(_unit(np.cross(n[x], n[y])) @ way, y) for y, q in g["adj"][x] if y not in out and
                0.9 * step < g["turn"][q] < 1.1 * step]
        if not near or max(near)[0] <= 0.95:
            break
        out.append(max(near)[1])
    return out


def _rows(g: dict, f: int) -> list[list[int]]:
    """The rows of facets through f, one per direction in which the surface bends there."""
    n = g["N"]
    near = [(y, q) for y, q in g["adj"][f] if 1e-4 < g["turn"][q] < STEEP]
    out, used = [], set()
    for r, _ in sorted(near, key=lambda x: -g["length"][x[1]]):
        if r in used:
            continue
        d = _unit(n[r] - n[f])
        back = min(((_unit(n[y] - n[f]) @ d, y) for y, _ in near if y != r), default=(0.0, -1))
        if back[0] < -0.8:
            used |= {r, back[1]}
            out.append(_strip(g, f, back[1])[:0:-1] + _strip(g, f, r))
    return out


def _starts(g: dict, row: list[int]) -> Iterator[dict]:
    """A first cylinder and cone for a row of facets."""
    n, k = g["N"], len(row) // 2
    a, b, c = mid = [row[k - 1], row[k], row[min(k + 1, len(row) - 1)]]
    for kind in ("cylinder", "cone"):
        ends = row[0], row[-1]
        d = np.cross(n[ends[0]], n[ends[1]]) if kind == "cylinder" else np.cross(n[ends[0]] - n[b], n[b] - n[ends[1]])
        if np.linalg.norm(d) < 1e-9:
            continue
        d = _unit(d)
        lean = n[row] @ d
        if kind == "cylinder" and np.abs(lean).max() > 0.02:
            continue
        side = 1.0 if (g["C"][c] - g["C"][a]) @ (n[c] - n[a]) > 0 else -1.0
        half = 0.0 if kind == "cylinder" else -math.asin(float(np.clip(side * lean.mean(), -1, 1)))
        if abs(half) > 1.55:
            continue
        p, out = [], []                                      # two joints: a point and the direction away from the axis
        for x, y in zip(mid, mid[1:]):
            q = next(q for z, q in g["adj"][x] if z == y)
            w = n[x] + n[y]
            p.append(g["v"][g["rim"][q]].mean(0))
            out.append(side * _unit(w - w @ d * d))
        other = p[1] + (p[0] - p[1]) @ d * (d + math.tan(half) * out[1])
        turn = out[0] - out[1]
        r = float((p[0] - other) @ turn / max(turn @ turn, 1e-300))
        if 0 < r < 1e6:
            yield {"kind": kind, "base": p[0] - r * out[0], "axis": d, "r": r, "s": half}


def _ball(g: dict, f: int) -> dict | None:
    """A first ball for f and its smooth neighbours."""
    ids = [f] + [y for y, q in g["adj"][f] if g["turn"][q] < STEEP]
    p = g["v"][np.unique(g["fv"][np.isin(g["fv"][:, 0], ids), 1])]
    m = p.mean(0)
    q = p - m
    if len(p) < 5:
        return None
    x = np.linalg.lstsq(np.c_[2 * q, np.ones(len(q))], (q * q).sum(1), rcond=None)[0]
    r2 = x[3] + x[:3] @ x[:3]
    return {"kind": "sphere", "base": m + x[:3], "axis": np.array([0.0, 0, 1]), "r": math.sqrt(r2), "s": 0.0} if 0 < r2 < 1e10 else None


def _rings(g: dict, s: dict, mask: np.ndarray, f: int, step: float) -> Iterator[tuple[dict, float]]:
    """(ring or ball, step) about the axis of a cylinder / cone that goes on bending beyond it, next to facet f."""
    for y, q in g["adj"][f]:
        if mask[y] or g["turn"][q] > STEEP:
            continue
        sel = mask.copy()
        sel[y] = True
        t, rho, _ = _around(s, g["v"][np.unique(g["fv"][sel[g["fv"][:, 0]], 1])])
        p = np.stack([rho, t], 1)
        m = p.mean(0)
        p = p - m
        x, _, rank, _ = np.linalg.lstsq(np.c_[2 * p, np.ones(len(p))], (p * p).sum(1), rcond=1e-9)
        r2 = x[2] + x[0] ** 2 + x[1] ** 2
        if rank < 3 or not 0 < r2 < 1e10:
            continue
        big, small = float(x[0] + m[0]), math.sqrt(r2)
        new = {"kind": "torus", "base": s["base"] + (x[1] + m[1]) * s["axis"], "axis": s["axis"], "r": big, "s": small}
        if abs(big) < 0.02 * small:
            new.update(kind="sphere", r=small, s=0.0)
        if new["r"] > 0:
            yield new, max(step, float(g["turn"][q]))


# ---- curved faces: growing ----------------------------------------------------------
def _sag(s: dict, p: np.ndarray, step: float) -> Any:
    """How far a facet dips below the surface when its neighbours turn by step."""
    half = 1 - math.cos(step / 2)
    if s["kind"] in ("cylinder", "cone"):
        return _around(s, p)[1] * half
    return s["r"] * (1 - math.cos(0.75 * step)) if s["kind"] == "sphere" else s["s"] * half + (s["r"] + s["s"]) * half


def _grow(g: dict, s: dict, seed: int, free: np.ndarray, e: float, step: float) -> np.ndarray | None:
    """The facets round seed that lie on the surface."""
    d = gap(s, g["v"])
    dip = 1.1 * _sag(s, g["v"], step)
    good = (d <= (e if s["kind"] != "torus" else e + dip)) & (d >= -dip - e)
    ok = np.minimum.reduceat(good[g["fv"][:, 1]], g["first"])
    c = g["C"]
    nn = (normal(s, c) * g["N"]).sum(1)
    side = 1.0 if nn[seed] > 0 else -1.0
    ok = free & ok & (gap(s, c) >= -1.1 * _sag(s, c, step) - e) & (side * nn > math.cos(0.75 * step + 2e-3))
    if s["kind"] in ("cylinder", "cone"):                    # a flat strip of it holds a ruling
        ok &= np.abs(side * (g["N"] @ s["axis"]) + math.sin(s["s"])) < 0.1 * step + 1e-3
    if not ok[seed]:
        return None
    mask = np.zeros(len(ok), bool)
    mask[seed] = True
    stack = [seed]
    while stack:
        for y, q in g["adj"][stack.pop()]:
            if ok[y] and not mask[y] and g["turn"][q] <= 1.5 * step:
                mask[y] = True
                stack.append(y)
    return mask


def _held(g: dict, s: dict, mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(points that must lie on the surface: the region's facets meet there along a ruling or all round the point; points of its
    smooth border, which do so if the neighbour is tangent). The others may lie on a chord of a facet that was cut."""
    fv, many = g["fv"], len(g["v"])
    n = np.bincount(fv[mask[fv[:, 0]], 1], minlength=many)
    side = np.zeros(many, bool)
    for q in np.flatnonzero((mask[g["pair"][:, 0]] != mask[g["pair"][:, 1]]) & (g["turn"] < STEEP)):
        side[g["rim"][q]] = True
    must = n >= 2
    if s["kind"] not in ("cylinder", "cone"):
        must &= n == np.bincount(fv[:, 1], minlength=many)
    return np.flatnonzero(must), np.flatnonzero((side | (n >= 2)) & ~must)


def _settle(g: dict, s: dict, seed: int, free: np.ndarray, e: float, step: float, row: list[int] | None = None) -> tuple | None:
    """Grow and fit in turns until nothing changes: (surface, facets, step), None = no surface there."""
    size = len(FREE[s["kind"]])
    if row is not None:
        first = np.zeros(len(g["N"]), bool)
        first[row] = True
        must, may = _held(g, s, first)
        i = must if len(must) > size else np.concatenate([must, may])
        if len(i) < size:
            return None
        s = fit(s, g["v"][i])
    mask = None
    for _ in range(12):
        new = _grow(g, s, seed, free, e, step) if 0 < s["r"] < 1e6 else None
        if new is None or new.sum() < 3:
            return None
        if mask is not None and (new == mask).all():
            break
        mask = new
        must, may = _held(g, s, mask)
        i = np.concatenate([must, may[np.abs(gap(s, g["v"][may])) <= e]])
        if len(i) < size + 1:
            return None
        s = fit(s, g["v"][i])
    p = g["v"][_held(g, s, mask)[0]]
    return (s, mask, step) if len(p) and np.abs(gap(s, p)).max() <= e else None


def _surface_at(g: dict, f: int, free: np.ndarray, e: float) -> tuple | None:
    """The curved surface through facet f that explains most facets: (surface, facets, step)."""
    out = []
    for row in _rows(g, f):
        step = max(g["turn"][q] for x, y in zip(row, row[1:]) for z, q in g["adj"][x] if z == y)
        for s in _starts(g, row):
            got = _settle(g, s, f, free, e, step, row)
            if got:
                out += [got] + [_settle(g, big, f, free, e, wide) for big, wide in _rings(g, got[0], got[1], f, step)]
    s = _ball(g, f)
    if s:
        out.append(_settle(g, s, f, free, e, max(g["turn"][q] for _, q in g["adj"][f] if g["turn"][q] < STEEP)))
    out = [x for x in out if x and _is_face(g, *x, e)]
    return max(out, key=lambda x: (x[1].sum(), x[0]["kind"] == "cylinder")) if out else None


def _wide(s: dict, p: np.ndarray) -> float:
    """The angle a facet covers about the axis (rad)."""
    a = _angles(s, p)
    return float(np.ptp((a - a[0] + math.pi) % (2 * math.pi)))


def _is_face(g: dict, s: dict, mask: np.ndarray, step: float, e: float) -> bool:
    """A face of its own, not a patch of a free-form one: it turns far enough, the surface doesn't just run on beyond its border,
    and where few facets make it up it really ends at the joints with its smooth neighbours."""
    n = g["N"][mask]
    spread = math.acos(float(np.clip((n @ n.T).min() if len(n) < 3000 else -1.0, -1, 1)))
    if spread < math.radians(8) or (spread < math.radians(20) and mask.sum() < 8):
        return False
    if mask.sum() < 20:                                      # a flat face with narrow strips beside it lies on a big circle too
        area = np.sort(g["area"][mask])
        if s["kind"] in ("cylinder", "cone"):
            area = np.sort([_wide(s, g["v"][g["fv"][g["fv"][:, 0] == f, 1]]) for f in np.flatnonzero(mask)])
        if s["kind"] != "sphere" and area[-1] > (2.5 if s["kind"] in ("cylinder", "cone") else 8) * area[(len(area) - 1) // 2]:
            return False
    seed = np.flatnonzero(mask)[:1]
    side = 1.0 if normal(s, g["C"][seed])[0] @ g["N"][seed[0]] > 0 else -1.0
    out = away = whole = 0.0
    small = 8 * float(np.median(g["area"][mask]))
    for q in np.flatnonzero(mask[g["pair"][:, 0]] != mask[g["pair"][:, 1]]):
        x, y = g["pair"][q]
        y = x if mask[y] else y
        whole += g["length"][q]
        if g["turn"][q] < STEEP and np.abs(gap(s, g["v"][g["rim"][q]])).max() > e:
            away += g["length"][q]
        if g["turn"][q] <= 1.5 * step and g["area"][y] < small:
            off = math.acos(float(np.clip(side * normal(s, g["C"][[y]])[0] @ g["N"][y], -1, 1)))
            out += g["length"][q] if off < 0.4 * g["turn"][q] else 0.0
    if mask.sum() < 20 and away > 0.1 * whole:
        return False
    return out <= (0.25 if spread >= math.radians(20) else 0.0) * whole


def _components(g: dict, ok: np.ndarray, turn: float) -> list[np.ndarray]:
    """Facets of `ok` in groups that hang together over joints turning less than `turn`."""
    seen, out = ~ok, []
    for f in np.flatnonzero(ok):
        if seen[f]:
            continue
        seen[f] = True
        grp, k = [int(f)], 0
        while k < len(grp):
            for y, q in g["adj"][grp[k]]:
                if not seen[y] and g["turn"][q] < turn:
                    seen[y] = True
                    grp.append(y)
            k += 1
        out.append(np.array(grp))
    return out


def _with_crumbs(g: dict, groups: list[np.ndarray]) -> list[np.ndarray]:
    """Single small facets at the rim of a free-form group belong to it."""
    big = [list(p) for p in groups if len(p) >= 5]
    size = [float(g["area"][p].sum()) for p in big]
    left = [p for p in groups if len(p) < 5]
    while True:
        home = {f: k for k, p in enumerate(big) for f in p}
        for i, p in enumerate(left):
            near = [home[y] for f in p for y, q in g["adj"][f] if y in home and g["turn"][q] < 2 * STEEP]
            near = [k for k in near if g["area"][p].sum() < 0.02 * size[k]]
            if near:
                big[near[0]] += list(p)
                del left[i]
                break
        else:
            return [np.array(p) for p in big] + left


def _regions(g: dict, e: float, tol: float, notes: list[str]) -> list[dict]:
    """The faces: [{s (surface), facets, side (+1 = the solid's outside is where the surface's normal shows), p (points that
    lie on it), step}]; a free-form face without a spline surface has s = None."""
    free = np.ones(len(g["N"]), bool)
    out: list[dict] = []
    flat: list[float] = []

    def keep(s: dict | None, ids: np.ndarray, step: float = 0.0, held: np.ndarray | None = None) -> None:
        free[ids] = False
        p = g["v"][held if held is not None else np.unique(g["fv"][np.isin(g["fv"][:, 0], ids), 1])]
        big = ids[np.argmax(g["area"][ids])]
        side = 1.0 if s is None or normal(s, g["C"][[big]])[0] @ g["N"][big] > 0 else -1.0
        out.append({"s": s, "facets": ids, "side": side, "p": p, "step": step})
    for grp in _components(g, free, STEEP):
        misses = 0
        for f in grp[np.argsort(-g["area"][grp], kind="stable")]:
            if not free[f] or misses > TRIES or len(grp) < 3:
                continue
            got = _surface_at(g, f, free, e)
            misses += not got
            if got:
                must, may = _held(g, got[0], got[1])
                may = may[np.abs(gap(got[0], g["v"][may])) <= e]
                keep(got[0], np.flatnonzero(got[1]), got[2], np.concatenate([must, may]))
    both = free[g["pair"][:, 0]] & free[g["pair"][:, 1]] & (g["turn"] < STEEP)
    turn = min(max(6 * float(np.median(g["turn"][both])) if both.any() else 0.0, math.radians(3)), STEEP)
    for grp in _with_crumbs(g, _components(g, free, turn)):
        if len(grp) < 5:
            for f in grp:
                keep(_plane(g["v"][np.unique(g["fv"][g["fv"][:, 0] == f, 1])], g["N"][f]), np.array([f]))
            continue
        p = g["v"][np.unique(g["fv"][np.isin(g["fv"][:, 0], grp), 1])]
        s = _plane(p, (g["N"][grp] * g["area"][grp, None]).sum(0))
        off = float(np.abs(gap(s, p)).max())
        if off <= tol and (g["N"][grp] @ s["axis"]).min() > 0.9:
            flat.append(off)
        else:
            ids = grp[g["N"][grp] @ _unit((g["N"][grp] * g["area"][grp, None]).sum(0)) > 0.35]
            if g["area"][ids].sum() < 0.98 * g["area"][grp].sum():
                ids = grp                                    # too steep for a height; only crumbs at the rim may be
            held = np.unique(g["fv"][np.isin(g["fv"][:, 0], ids), 1])
            s = _sheet(np.vstack([g["v"][held], g["C"][ids]]), g["N"][ids], g["area"][ids], tol)
            if s and len(ids) < len(grp):
                notes.append(f"{len(grp) - len(ids)} tiny facets at the rim of a free-form face are up to "
                             f"{np.abs(gap(s, p)).max():.2f} mm off it.")
            keep(s, grp, 0.0, held)
            continue
        keep(s, grp)
    if flat:
        notes.append(f"{len(flat)} nearly flat faces of many facets are taken as flat (up to {max(flat):.3f} mm off).")
    return out


# ---- round numbers --------------------------------------------------------------------
def _nice(x: float, room: float) -> float | None:
    """The roundest length (mm or inches) within room of x; None when the room is too big to tell round numbers apart."""
    for step in (1.0, 0.5, 0.1, 25.4 / 16, 25.4 / 32, 25.4 / 64, 0.05, 0.254, 0.01, 0.0254):
        q = round(x / step) * step
        if step >= 10 * room and q > 0 and abs(q - x) <= room:
            return q
    return None


def _square_up(regions: list[dict], fine: float, notes: list[str]) -> None:
    """Directions that are parallel, square or along the model's axes but for the mesh's own error become exactly so, axes that
    are one line become one, radii round numbers: only as far as the points allow it."""
    dirs: list[np.ndarray] = [np.eye(3)[k] for k in range(3)]
    lines: list[tuple[np.ndarray, np.ndarray]] = []
    moved, sizes = 0.0, []
    todo = [r for r in regions if r["s"] and r["s"]["kind"] != "sheet" and len(r["p"]) >= 3]
    for r in sorted(todo, key=lambda r: -float(np.linalg.norm(np.ptp(r["p"], 0)))):
        s, p = r["s"], r["p"]
        off = float(np.abs(gap(s, p)).max())
        room = max(2 * off, 5 * fine, 1e-4)

        def fits(new: dict) -> bool:
            return float(np.abs(gap(new, p)).max()) <= off + room
        if s["kind"] != "sphere":
            size = float(np.linalg.norm(p - p.mean(0), axis=1).max())
            w = s["axis"]
            tries = dirs + [_unit(np.cross(a, b)) for a, b in itertools.combinations(dirs[3:9], 2) if abs(a @ b) < 0.999]
            tries += [_unit(w - w @ d * d) for d in dirs if abs(w @ d) < 0.5]
            for d in tries:
                d = d if d @ w > 0 else -d
                if float(np.linalg.norm(d - w)) * size > 2 * room:
                    continue
                new = fit(dict(s, axis=d), p, FREE[s["kind"]].replace("ab", ""))
                if fits(new):
                    moved = max(moved, float(np.linalg.norm(d - w)) * size)
                    s = new
                    break
            if not any(abs(s["axis"] @ d) > 1 - 1e-14 for d in dirs):
                dirs.append(s["axis"])
        if s["kind"] in ROUND:
            for b, d in lines:
                if s["kind"] != "sphere" and abs(s["axis"] @ d) < 1 - 1e-12:
                    continue
                q = b + (s["base"] - b) @ d * d
                if np.linalg.norm(q - s["base"]) <= room:
                    new = fit(dict(s, base=q), p, {"sphere": "r", "torus": "zrs", "cone": "rs"}.get(s["kind"], "r"))
                    if fits(new):
                        s = new
                        break
            else:
                if s["kind"] != "sphere":
                    lines.append((s["base"], s["axis"]))
            for k in ("r", "s"):
                if (k == "s" or s["kind"] == "cone") and s["kind"] != "torus":
                    continue
                q = _nice(s[k], room)
                if q is not None and fits(dict(s, **{k: q})):
                    sizes.append(f"{s[k]:.4f} -> {q:g}")
                    s = dict(s, **{k: q})
        r["s"] = s
    if moved > 1e-9:
        notes.append(f"Directions that were parallel or square but for up to {moved:.1g} mm of mesh error were made exactly so.")
    if sizes:
        notes.append(f"Radii taken as round numbers: {', '.join(sorted(set(sizes)))} mm.")


# ---- edge rounds ------------------------------------------------------------------------
def _sweep(angles: np.ndarray, step: float) -> tuple[float, float]:
    """(middle, size) of the part of a circle that angles cover (rad); 2 pi when no gap is wider than the steps."""
    a = np.sort(angles % (2 * math.pi))
    gaps = np.diff(np.append(a, a[0] + 2 * math.pi))
    k = int(gaps.argmax())
    if gaps[k] <= 1.6 * max(step, 1e-3):
        return 0.0, 2 * math.pi
    size = 2 * math.pi - float(gaps[k])
    return float(a[(k + 1) % len(a)]) + size / 2, size


def _angles(s: dict, p: np.ndarray) -> np.ndarray:
    """Angle of points about the axis."""
    e1, e2 = _across(s["axis"])
    q = p - s["base"]
    return np.arctan2(q @ e2, q @ e1)


def _meet(ss: list[dict], p: np.ndarray) -> np.ndarray:
    """The points next to p that lie on all the surfaces (Newton; where they only touch, the point stays along them)."""
    p = np.array(p, float)
    for _ in range(40):
        g = np.stack([gap(s, p) for s in ss], 1)
        step = np.einsum("nij,nj->ni", np.linalg.pinv(np.stack([normal(s, p) for s in ss], 1), rcond=5e-3), g)
        p = p - step
        if np.abs(step).max() < 1e-11:
            break
    return p


def _strips(g: dict, regions: list[dict], own: np.ndarray) -> list[tuple[int, int, int, float]]:
    """Edge rounds: (region, the two faces it runs between, radius), smallest first."""
    size = float(np.linalg.norm(np.ptp(g["v"], 0)))
    out = []
    for i, r in enumerate(regions):
        s = r["s"]
        if not s or s["kind"] not in ("cylinder", "torus"):
            continue
        p = g["v"][np.unique(g["fv"][own[g["fv"][:, 0]] == i, 1])]
        if s["kind"] == "cylinder":
            rad, turn = s["r"], _sweep(_angles(s, p), r["step"])[1]
        else:
            t, rho, _ = _around(s, p)
            rad, turn = s["s"], _sweep(np.arctan2(t, rho - s["r"]), r["step"])[1]
        if turn > math.radians(175) or rad > 0.25 * size:
            continue
        side: dict[int, float] = {}
        whole = 0.0
        a, b = own[g["pair"][:, 0]], own[g["pair"][:, 1]]
        for q in np.flatnonzero((a == i) != (b == i)):
            ends = g["v"][g["rim"][q]]
            d = _unit(ends[-1] - ends[0])
            along = s["axis"] if s["kind"] == "cylinder" else _unit(np.cross(s["axis"], ends.mean(0) - s["base"]))
            if abs(d @ along) < 0.9:
                continue
            whole += g["length"][q]
            j = int(b[q] if a[q] == i else a[q])
            h = regions[j]
            if h["s"] and h["s"]["kind"] != "sheet":
                n = [x["side"] * normal(x["s"], ends[:1])[0] for x in (r, h)]
                if n[0] @ n[1] > math.cos(math.radians(3)):
                    side[j] = side.get(j, 0.0) + g["length"][q]
        two = sorted(side, key=side.get)[-2:]
        if len(two) == 2 and sum(side[j] for j in two) > 0.8 * whole:
            out.append((i, *two, rad))
    return sorted(out, key=lambda x: x[3])


def _rounds_off(g: dict, regions: list[dict], own: np.ndarray, notes: list[str]) -> list[dict]:
    """Give every facet of an edge round to the nearer of the faces beside it (own changes): the rounds that went, each with
    its radius and points of the sharp edge it sat on."""
    strips = _strips(g, regions, own)
    beside = {i: {a, b} for i, a, b, _ in strips}
    old = own.copy()
    out = []
    for i, a, b, r in strips:
        s = regions[i]["s"]
        ends = [regions[a]["s"], regions[b]["s"]]
        pts = _meet(ends, regions[i]["p"])
        at = np.argsort(pts @ s["axis"] if s["kind"] == "cylinder" else _angles(s, pts), kind="stable")
        pts = pts[at][np.append(True, np.linalg.norm(np.diff(pts[at], axis=0), axis=1) > 1e-3)]
        nice = _nice(r, 0.003 * r)
        if nice and abs(nice - r) > 1e-6:
            notes.append(f"Edge round {r:.4f} taken as {nice:g} mm.")
        out.append({"r": float(nice or r), "pts": pts.tolist(), "faces": [int(a), int(b)]})
        own[own == i] = np.where(np.abs(gap(ends[0], g["C"][own == i])) <= np.abs(gap(ends[1], g["C"][own == i])), a, b)
    near: dict[int, set] = {}
    for q in np.flatnonzero(g["turn"] < STEEP):
        a, b = (int(old[f]) for f in g["pair"][q])
        if a != b:
            near.setdefault(a, set()).add(b)
            near.setdefault(b, set()).add(a)
    gone, stay = set(beside), {h for ab in beside.values() for h in ab}
    for i, js in near.items():                               # the patch where rounds meet at a corner
        if i not in beside and i not in stay and len(js) >= 2 and all(j in beside for j in js) and (
                not regions[i]["s"] or regions[i]["s"]["kind"] in ("sphere", "sheet", "torus") or len(regions[i]["facets"]) < 5):
            faces = sorted({h for j in js for h in beside[j]} - gone)
            ids = np.flatnonzero(old == i)
            if faces:
                own[ids] = np.array(faces)[np.abs(np.stack([gap(regions[h]["s"], g["C"][ids]) for h in faces])).argmin(0)]
                gone.add(i)
    _no_islands(g, own, np.isin(old, list(gone)))
    return out


def _no_islands(g: dict, own: np.ndarray, loose: np.ndarray) -> None:
    """A handed over facet that hangs on no other one of its new face goes to the face round it."""
    for _ in range(5):
        parts = [p for k in np.unique(own[loose]) for p in _components(g, own == k, 9.0) if loose[p].all()]
        if not parts:
            return
        for p in parts:
            side: dict[int, float] = {}
            for f in p:
                for y, q in g["adj"][f]:
                    if own[y] != own[f]:
                        side[int(own[y])] = side.get(int(own[y]), 0.0) + g["length"][q]
            if side:
                own[p] = max(side, key=side.get)


# ---- edges ------------------------------------------------------------------------------
def _chains(t: np.ndarray, nb: np.ndarray, own: np.ndarray) -> list[tuple[int, int, list[int]]]:
    """The borders between faces: (face, face across, points in the order that has the first face on the left)."""
    i, s = np.nonzero(nb >= 0)
    j = nb[i, s]
    k = own[i] != own[j]
    i, s, j = i[k], s[k], j[k]
    go: dict[int, list[tuple[int, int, int]]] = {}
    round_about: dict[int, set] = {}
    for a, b, f, h in zip(t[i, s].tolist(), t[i, (s + 1) % 3].tolist(), own[i].tolist(), own[j].tolist()):
        go.setdefault(a, []).append((b, f, h))
        round_about.setdefault(a, set()).update((f, h))
    stop = {a for a, fs in round_about.items() if len(fs) > 2 or len(go[a]) != 2}
    out, seen = [], set()
    for a in sorted(go, key=lambda a: a not in stop):        # from the corners first, what is left are closed rings
        for b, f, h in go[a]:
            if f > h or (a, b, f) in seen:
                continue
            chain = [a, b]
            seen.add((a, b, f))
            while chain[-1] not in stop and chain[-1] != a:
                b = next(x for x, y, _ in go[chain[-1]] if y == f)
                seen.add((chain[-1], b, f))
                chain.append(b)
            out.append((f, h, chain))
    return out


def _forward(p: np.ndarray) -> np.ndarray:
    """The points without those that slipped past their neighbour (or past the corner) when they moved onto the edge."""
    out = list(p)
    while len(out) > 2:
        k = next((k for k in range(1, len(out) - 1) if (out[k] - out[k - 1]) @ (out[k + 1] - out[k]) < 0), None)
        if k is None:
            break
        del out[k]
    return np.array(out)


def _shape(p: np.ndarray, tol: float) -> dict:
    """An edge's points as a line, a circle or a free curve."""
    closed = float(np.linalg.norm(p[0] - p[-1])) < 1e-9
    d = p - p[0]
    if not closed:
        w = _unit(d[-1])
        if np.linalg.norm(d - (d @ w)[:, None] * w, axis=1).max() <= tol:
            return {"kind": "line", "pts": p[[0, -1]].tolist(), "closed": False}
    m = p.mean(0)
    _, _, axes = np.linalg.svd(p - m, full_matrices=False)
    q = (p - m) @ axes.T
    if len(p) > 3 and np.abs(q[:, 2]).max() <= tol:
        x = np.linalg.lstsq(np.c_[2 * q[:, :2], np.ones(len(q))], (q[:, :2] ** 2).sum(1), rcond=None)[0]
        r = math.sqrt(max(0.0, x[2] + x[0] ** 2 + x[1] ** 2))
        if r < 1e5 and np.abs(np.hypot(*(q[:, :2] - x[:2]).T) - r).max() <= tol:
            c = m + x[:2] @ axes[:2]
            a = np.unwrap(np.arctan2(q[:, 1] - x[1], q[:, 0] - x[0]))
            end = a[0] + math.copysign(2 * math.pi, a[-1] - a[0]) if closed else a[-1]
            a = np.linspace(a[0], end, 33)
            pts = c + r * (np.cos(a)[:, None] * axes[0] + np.sin(a)[:, None] * axes[1])
            pts[[0, -1]] = p[[0, -1]]
            return {"kind": "circle", "pts": pts.tolist(), "closed": closed, "center": c.tolist(), "axis": axes[2].tolist(), "r": r}
    return {"kind": "other", "pts": p.tolist(), "closed": closed}


def _edges(v: np.ndarray, t: np.ndarray, nb: np.ndarray, own: np.ndarray, regions: list[dict], fine: float
           ) -> tuple[dict[int, dict], dict[int, list[list[int]]]]:
    """(edges as shape_read has them, the loops of every face as lists of edge numbers)."""
    chains = _chains(t, nb, own)
    faces_at: dict[int, set] = {}
    for f, h, c in chains:
        for a in (c[0], c[-1]) if c[0] != c[-1] else ():
            faces_at.setdefault(a, set()).update((f, h))
    corner = {a: _meet([regions[k]["s"] for k in fs if regions[k]["s"]], v[[a]])[0] if any(regions[k]["s"] for k in fs) else v[a]
              for a, fs in faces_at.items()}
    edges: dict[int, dict] = {}
    ways: dict[int, list[tuple[int, int, int]]] = {}
    for f, h, c in chains:
        ss = [regions[k]["s"] for k in (f, h) if regions[k]["s"]]
        p = _meet(ss, v[c]) if ss else v[c].copy()
        ring = c[0] == c[-1]
        if ring:
            p[-1] = p[0]
        else:
            p[0], p[-1] = corner[c[0]], corner[c[-1]]
        p = _forward(p[np.append(True, np.linalg.norm(np.diff(p, axis=0), axis=1) > 1e-6)])
        if len(p) < 2 or (not ring and np.linalg.norm(p[0] - p[-1]) < 1e-5 and np.ptp(p, 0).max() < 1e-4):
            continue
        if len(ss) == 2 and not all(s["kind"] == "plane" for s in ss):       # points between: the edge is curved there
            k = max(1, math.ceil(32 / (len(p) - 1)))
            at = np.linspace(0, len(p) - 1, k * (len(p) - 1) + 1)
            more = np.stack([np.interp(at, np.arange(len(p)), p[:, i]) for i in range(3)], 1)
            more[1:-1] = _meet(ss, more[1:-1])
            p = more
        n = len(edges) + 1
        edges[n] = {"id": n, **_shape(p, max(5 * fine, 2e-4)), "faces": [int(f), int(h)]}
        ways.setdefault(f, []).append((c[0], c[-1], n))
        ways.setdefault(h, []).append((c[-1], c[0], n))
    loops: dict[int, list[list[int]]] = {}
    for f, left in ways.items():
        while left:
            a, b, n = left.pop(0)
            loop = [n]
            while b != a:
                k = next((k for k, w in enumerate(left) if w[0] == b), None)
                if k is None:
                    break
                _, b, n = left.pop(k)
                loop.append(n)
            loops.setdefault(f, []).append(loop)
    return edges, loops


# ---- faces ------------------------------------------------------------------------------
def _face(g: dict, i: int, r: dict, own: np.ndarray, edges: dict[int, dict], loops: list[list[int]]) -> dict:
    """One face in the form of shape_read._face."""
    s, ids = r["s"], np.flatnonzero(own == i)
    c, n = g["C"][ids], g["N"][ids]
    if s:
        if s["kind"] in ROUND:                               # a facet's middle moves out to the surface: not over the face's rim
            c = c + np.array([2 * d * _unit(q) for d, q in zip(np.abs(gap(s, c)), c.mean(0) - c)])
        c = _meet([s], c)
        n = r["side"] * normal(s, c)
    k = int(np.argmax(g["area"][ids]))
    kind = s["kind"] if s and s["kind"] != "sheet" else "other"
    out = {"id": i, "kind": kind, "area": float(g["area"][ids].sum()), "edges": [e for lp in loops for e in lp], "samples": [],
           "sweep": 0.0}
    if kind in ROUND:
        rim = np.array([p for e in out["edges"] for p in edges[e]["pts"]] or c)
        mid, out["sweep"] = _sweep(np.concatenate([_angles(s, g["v"][np.unique(g["fv"][np.isin(g["fv"][:, 0], ids), 1])]),
                                                   _angles(s, rim)]), r["step"])
        k = int(np.abs((_angles(s, c) - mid + math.pi) % (2 * math.pi) - math.pi).argmin())
        out.update(base=s["base"].tolist(), axis=[0.0, 0.0, 1.0] if kind == "sphere" else s["axis"].tolist(), r=float(s["r"]))
        if kind == "cone":
            out["r2"] = abs(math.degrees(s["s"]))
        if kind == "torus":
            out["r2"] = float(s["s"])
        if kind == "sphere":
            out["area"] = 4 * math.pi * s["r"] ** 2 * abs(_winding(g["x"][np.isin(g["lab"], ids)], s["base"]))
        far = _meet([s], rim)                                # the edges too: the facets' middles don't reach the ends
        far = far[::max(1, len(far) // 60)]
        n = np.vstack([n, r["side"] * normal(s, far)])
        c = np.vstack([c, far])
    if kind == "other":
        out.update(nurbs=_spline(s) if s else None, round=None)
    if kind != "plane":
        keep = np.unique(np.append(np.arange(0, len(c), max(1, len(c) // 100)), k))
        out["samples"] = [(p, q) for p, q in zip(c[keep].tolist(), n[keep].tolist())]
        rim = np.zeros(len(c), bool)
        if kind == "other":                                  # a facet at the rim: its middle may have slipped over it
            rim[:len(ids)] = [any(own[y] != i for y, _ in g["adj"][f]) for f in ids]
        out["on"] = [bool(rim.all() or not rim[q]) for q in keep]
    out.update(pt=c[k].tolist(), n=n[k].tolist())
    if len(loops) > 1:
        size = []
        for lp in loops:
            p = np.array(F.loop_points(lp, edges))
            size.append(float(np.linalg.norm(np.cross(p - p[0], np.roll(p, -1, 0) - p[0]).sum(0))))
        out["loops"] = [{"outer": k == int(np.argmax(size)), "edges": lp} for k, lp in enumerate(loops)]
    return out


def _shares(v: np.ndarray, t: np.ndarray, own: np.ndarray, regions: list[dict]) -> list[float]:
    """What every face adds to the volume of the solid with its real faces: the mesh's own, plus what its flat facets cut off the
    round ones."""
    x = v[t]
    cr = np.cross(x[:, 1] - x[:, 0], x[:, 2] - x[:, 0])
    a = np.linalg.norm(cr, axis=1) / 2
    part = np.einsum("ij,ij->i", x[:, 0] - v[t[0, 0]], cr) / 6
    out = []
    for i, r in enumerate(regions):
        k = own == i
        out.append(float(part[k].sum()))
        if r["s"] and r["s"]["kind"] in ROUND:
            mids = (x[k] + np.roll(x[k], -1, 1)) / 2          # the middles of the sides: exact for a parabola
            out[-1] -= r["side"] * float((gap(r["s"], mids.reshape(-1, 3)).reshape(-1, 3).mean(1) * a[k]).sum())
    return out


def read_mesh(tris: Any, tol: float | None = None) -> dict:
    """The exact faces of a closed triangle mesh, (n, 3, 3) in mm:
      faces, edges  as shape_read.extract() gives them, WITHOUT the edge rounds (their neighbours meet in a sharp edge)
      rounds        [{r, pts (points of the sharp edge the round sat on), faces (the two it ran between)}]
      free          ids of the free-form faces (nurbs = a spline surface where one comes within tol, else None)
      off           largest distance of a mesh corner that belongs on a face from that face
      sag           the same for every corner and the middle of every facet (a flat facet dips inside a round face)
      volume        of the mesh; smooth_volume = with the real round faces, rounds included; shares = by face id
      notes         what was taken as flat, parallel or a round number.
    tol = how far a nearly flat or a free-form face may be off its plane or spline (default 0.1 mm); planes, cylinders,
    cones, balls and rings always have to fit to about 0.001 mm (more only when the mesh's numbers are coarser)."""
    x = np.asarray(tris, float)
    if x.ndim != 3 or x.shape[1:] != (3, 3) or len(x) < 4 or not np.isfinite(x).all():
        raise ValueError(f"The mesh must be a list of at least 4 triangles of 3 points (x, y, z) in mm; got shape {x.shape}.")
    tol = TOL if tol is None else float(tol)
    notes: list[str] = []
    v, t, fine, opened = _weld(x)
    if opened:
        notes.append(f"The mesh is not closed: {opened} sides have no triangle beside them.")
    t = _outward(v, t)
    nb = _neighbours(t)
    lab, planes = _facets(v, t, nb, fine)
    g = _graph(v, t, nb, lab, planes)
    g.update(lab=lab, x=v[t])
    regions = _regions(g, max(20 * fine, 1e-3), tol, notes)
    _square_up(regions, fine, notes)
    own = np.zeros(len(planes), int)
    off = sag = 0.0
    for i, r in enumerate(regions):
        own[r["facets"]] = i
        if r["s"]:
            off = max(off, float(np.abs(gap(r["s"], r["p"])).max()))
            p = np.vstack([g["C"][r["facets"]], v[np.unique(t[np.isin(lab, r["facets"])])]])
            sag = max(sag, float(np.abs(gap(r["s"], p)).max()))
    shares = _shares(v, t, own[lab], regions)
    found = [r["s"]["kind"] if r["s"] else "other" for r in regions]
    rounds = _rounds_off(g, regions, own, notes)
    edges, loops = _edges(v, t, nb, own[lab], regions, fine)
    faces = [_face(g, i, r, own, edges, loops.get(i, [])) for i, r in enumerate(regions) if (own == i).any()]
    return {"faces": faces, "edges": edges, "rounds": rounds, "off": off, "sag": sag, "volume": _volume(v, t), "smooth_volume": sum(shares),
            "shares": shares,
            "free": [f["id"] for f in faces if f["kind"] == "other"], "found": {k: found.count(k) for k in sorted(set(found))},
            "notes": notes}


# ---- build steps ---------------------------------------------------------------------------
def _around_stock(faces: list[dict], es: dict[int, dict], in_stock: Any, rim: list) -> dict:
    """What shape_cuts wants to know about the piece when it reads a cut."""
    body = [p for f in faces for p in C.points_of(f, es)]
    return {"es": es, "body": body, "xyz": np.array(body, float), "in_stock": in_stock, "faces": {f["id"]: f for f in faces},
            "corners": np.array(rim, float)}


def _cone_cut(f: dict, around: dict) -> dict | None:
    """Everything inside a cone is gone: a rail's end that fits a tapered leg."""
    s = _as_surface(f)
    if s["kind"] != "cone" or G.dot(f["n"], normal(s, np.array([f["pt"]]))[0]) > 0:
        return None
    t = [(np.array(p) - s["base"]) @ s["axis"] for p in around["corners"]]
    own = [(np.array(p) - s["base"]) @ s["axis"] for p in C.points_of(f, around["es"])]
    k = math.tan(s["s"])
    for lo, hi in ((min(t) - 1, max(t) + 1), (min(own) - 1, max(own) + 1)):
        r0, r1 = s["r"] + lo * k, s["r"] + hi * k
        h = (around["xyz"] - s["base"]) @ s["axis"]
        if min(r0, r1) > 0 and (gap(s, around["xyz"])[(h > lo) & (h < hi)] > -C.NEAR).all():
            return {"op": "round", "base": s["base"].tolist(), "axis": s["axis"].tolist(), "u": _across(s["axis"])[0].tolist(),
                    "profile": [[0.0, lo, 0.0], [r0, lo, 0.0], [r1, hi, 0.0], [0.0, hi, 0.0]], "faces": [f["id"]]}
    return None


def _as_surface(f: dict) -> dict:
    """A face dict as a surface of this module; a cone's radius grows along its axis or against it as its samples say."""
    s = {"kind": f["kind"], "base": np.array(f["base"], float), "axis": np.array(f["axis"], float), "r": f["r"], "s": 0.0}
    if f["kind"] == "cone":
        t, rho, _ = _around(s, np.array([p for p, _ in f["samples"]]))
        s["s"] = math.copysign(math.radians(f["r2"]), np.polyfit(t, rho, 1)[0])
    return s


def _cuts(left: list[dict], around: dict) -> tuple[list[dict], list[int]]:
    """(cuts that explain the faces that are not on the stock, ids of faces nothing explains)."""
    left, cuts, opened = {f["id"]: f for f in left}, [], []
    while left:
        stack, grp = [next(iter(left))], []
        while stack:
            k = stack.pop()
            if k in left:
                grp.append(left.pop(k))
                stack += [h for e in grp[-1]["edges"] for h in around["es"][e]["faces"] if h in left]
        got = C._solve(grp, around) if all(f["kind"] != "cone" for f in grp) else None
        for f in grp if not got else []:
            one = [_cone_cut(f, around)] if f["kind"] == "cone" else C._solve([f], around)
            if one and one[0]:
                cuts += one
            else:
                opened.append(f["id"])
        cuts += got or []
    return cuts, opened


def _bend(a: Any, b: Any, c: Any) -> float:
    return (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])


def _sawn(faces: list[dict], es: dict[int, dict]) -> dict | None:
    """The straight stock whose outline is the hull of the piece seen along the axis; None = the hull has a side that no
    upright flat face lies on."""
    xyz = np.array([p for f in faces for p in C.points_of(f, es)])
    hull: list[np.ndarray] = []
    for p in sorted(xyz[:, :2].tolist()) + sorted(xyz[:, :2].tolist(), reverse=True):
        while len(hull) > 1 and _bend(hull[-2], hull[-1], p) <= 1e-3 * np.linalg.norm(p - hull[-1]):
            hull.pop()
        hull.append(np.array(p))
    pts = [[*p.tolist(), 0.0] for p in hull[:-1]]
    walls = [f for f in faces if f["kind"] == "plane" and G._constant(f)]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        if not any(all(abs(G.dot(f["n"], G.sub([*p[:2], f["pt"][2]], f["pt"]))) < C.NEAR for p in (a, b)) for f in walls):
            return None
    lp = {"pts": pts, "free": None, "exact": None, "area": G.outline_moments(pts)[0]}
    lo, hi = float(xyz[:, 2].min()), float(xyz[:, 2].max())
    ends = {f["id"]: f["n"][2] > 0 for f in faces if f["kind"] == "plane" and G.parallel(f["n"], (0, 0, 1)) and
            abs(f["pt"][2] - (hi if f["n"][2] > 0 else lo)) < C.NEAR}
    left = [f["id"] for f in faces if f["id"] not in ends and not C._wall_on(f, es, [lp])]
    return {"stock": {"from": lo, "to": hi, "loops": [lp], "square": [k in ends.values() for k in (False, True)]}, "cuts": [], "holes": [],
            "open": left, "approx": False}


def _board(piece: list[dict], edges: dict[int, dict]) -> dict | None:
    """A straight stock with cuts, cones among them."""
    best = None
    for plane, fr in G.candidate_frames(piece):
        faces, es = G.to_frame(piece, edges, fr)
        r = C.read(piece, edges, fr) or _sawn(faces, es)
        if r is None:
            continue
        st = r["stock"]
        solid = [(lp, C._poly(lp)) for lp in st["loops"]]

        def in_stock(p: Any, past: float = -C.NEAR) -> bool:
            return st["from"] - past < p[2] < st["to"] + past and sum(
                G.inside(p, poly) * (1 if lp["area"] > 0 else -1) for lp, poly in solid) > 0 and all(
                C.gap(p, lp) > C.NEAR for lp, _ in solid)
        q = np.array([p for lp, poly in solid for p in poly])
        rim = [[x, y, z] for x in (q[:, 0].min(), q[:, 0].max()) for y in (q[:, 1].min(), q[:, 1].max())
               for z in (st["from"] - C.PAST, st["to"] + C.PAST)]
        cuts, opened = _cuts([f for f in faces if f["id"] in r["open"]], _around_stock(faces, es, in_stock, rim))
        r = {**r, "cuts": r["cuts"] + cuts, "open": opened, "plane": plane, "frame": fr}
        if best is None or (len(opened), len(r["cuts"])) < (len(best["open"]), len(best["cuts"])):
            best = r
    return best


def _bar(piece: list[dict], edges: dict[int, dict]) -> dict | None:
    """A tapered or straight round bar with cuts: its own taper is the stock."""
    round_ = [f for f in piece if f["kind"] in ("cone", "cylinder") and f["sweep"] >= G.FULL and
              G.dot(f["n"], normal(_as_surface(f), np.array([f["pt"]]))[0]) > 0]
    if not round_:
        return None
    main = max(round_, key=lambda f: f["area"])
    s = _as_surface(main)
    if s["axis"][np.abs(s["axis"]).argmax()] < 0:
        s.update(axis=-s["axis"], s=-s["s"])
    u, v = _across(s["axis"])
    fr = (u.tolist(), v.tolist(), s["axis"].tolist())
    faces, es = G.to_frame(piece, edges, fr)
    s = dict(s, base=np.array([G.dot(s["base"], d) for d in fr]), axis=np.array([0.0, 0.0, 1.0]))
    xyz = np.array([p for f in faces for p in C.points_of(f, es)])
    if gap(s, xyz).max() > C.NEAR:
        return None
    lo, hi, k = xyz[:, 2].min(), xyz[:, 2].max(), math.tan(s["s"])
    (cx, cy), (r0, r1) = s["base"][:2], (s["r"] + (z - s["base"][2]) * k for z in (lo - C.PAST, hi + C.PAST))
    wide = max(r0, r1)

    def in_stock(p: Any, past: float = -C.NEAR) -> bool:
        return lo - past < p[2] < hi + past and gap(s, np.array([p]))[0] < -C.NEAR
    level = {f["id"]: abs(f["pt"][2] - (lo if f["n"][2] < 0 else hi)) < C.NEAR for f in faces if
             f["kind"] == "plane" and G.parallel(f["n"], (0, 0, 1))}
    ends = [any(level[f["id"]] and (f["n"][2] > 0) == up for f in faces if f["id"] in level) for up in (False, True)]
    rim = [[cx + a * wide, cy + b * wide, z] for a in (-1, 1) for b in (-1, 1) for z in (lo - C.PAST, hi + C.PAST)]
    left = [f for f in faces if f["id"] != main["id"] and not level.get(f["id"])]
    cuts, opened = _cuts(left, _around_stock(faces, es, in_stock, rim))
    a, b = (lo if ends[0] else lo - C.PAST), (hi if ends[1] else hi + C.PAST)
    bar = [[0.0, a, 0.0], [s["r"] + (a - s["base"][2]) * k, a, 0.0], [s["r"] + (b - s["base"][2]) * k, b, 0.0], [0.0, b, 0.0]]
    box = [[cx + x * wide, cy + y * wide, 0.0] for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    return {"stock": {"from": float(lo), "to": float(hi), "loops": [{"pts": box, "free": None, "exact": None, "area": 4 * wide ** 2}],
                      "square": ends},
            "bar": {"center": [float(cx), float(cy), 0.0], "profile": bar}, "cuts": cuts, "holes": [], "frame": fr,
            "plane": None, "open": opened, "approx": False}


def _bar_steps(r: dict, name: str) -> tuple[list[dict], list[str]]:
    """The bar turned about its axis, then its cuts as shape_features writes them for any stock."""
    u, v, w = r["frame"]
    c = r["bar"]["center"]
    center = [c[0] * u[i] + c[1] * v[i] for i in range(3)]
    steps = [{"tool": "add_body", "name": name}]
    steps += G.revolve_steps(center, w, u, r["bar"]["profile"], len(steps))
    rest, missing = F.solid_steps(r, name, (0.0, 0.0, 0.0))
    skip = len(F.solid_steps(dict(r, cuts=[]), name, (0.0, 0.0, 0.0))[0])
    by = len(steps) - skip
    return steps + [{k: F._refs(x, by) for k, x in s.items()} for s in rest[skip:]], missing


def _carved_volume(r: dict) -> float:
    """The volume of a board or bar with its cuts, counted on a grid (free-form cuts are left out)."""
    if "bar" in r:                                           # the block round the bar, turned off outside its taper
        _, p, q, _ = r["bar"]["profile"]
        out = 2 * max(p[0], q[0])
        ring = [[p[0], p[1], 0.0], [out, p[1], 0.0], [out, q[1], 0.0], [q[0], q[1], 0.0]]
        r = dict(r, cuts=r["cuts"] + [{"op": "round", "base": r["bar"]["center"], "axis": [0.0, 0.0, 1.0], "profile": ring}])
    return C.volume(r)


def _at(p: Any) -> str:
    return "(" + ", ".join(f"{x:.1f}" for x in p) + ")"


def _plan_piece(p: dict, edges: dict[int, dict], name: str, true: float | None) -> tuple[list[dict], list[str], float | None, dict]:
    """(steps, what they leave out, volume or None = not known, reading) of one loose piece.
    true = its volume, None = not known (it has edge rounds that are off now)."""
    r = F.read(p["faces"], edges, true, p["hollows"])
    skins = any(b.get("skins") for b in r["bases"])
    if r["bases"] and not r["obstacles"] and (not true or skins or abs(r["explained_pct"] - 100) < CLOSE):
        steps, missing = F.steps_for(r, name)
        return steps, missing, None if skins else r["volume"], r
    tries = [q for q in (_bar(p["faces"], edges), _board(p["faces"], edges)) if q] if not p["hollows"] else []
    q = min(tries, key=lambda q: len(q["open"]), default=None)
    if q is None or ("bar" not in q and len(q["open"]) >= max(1, len(r["obstacles"]))):
        return [], [f"{name}: {len(r['obstacles'])} of {len(p['faces'])} faces fit no simple feature"], None, r
    steps, missing = _bar_steps(q, name) if "bar" in q else F.solid_steps(q, name, (0.0, 0.0, 0.0))
    if q["open"]:
        left = [f for f in p["faces"] if f["id"] in q["open"]]
        lo, hi = G.piece_box(left, edges)
        free = sum(f["kind"] == "other" for f in left)
        missing.append(f"{name}: {len(left)} of {len(p['faces'])} faces ({free} free-form) are not built, between {_at(lo)} and "
                       f"{_at(hi)} mm")
    known = not q["open"] and not any(c["op"] == "skin" for c in q["cuts"])
    return steps, missing, _carved_volume(q) if known else None, q


def plan_mesh(tris: Any, name: str, tol: float | None = None) -> dict:
    """Steps for build_steps (mm) that make the solid of a mesh natively at its place:
      steps    one body `name`; a loose second piece is called "<name> PIECE 2"
      missing  what the steps leave out or get wrong; empty = every face is explained, and the volume agrees within
               1 % (not checked where a free-form cut or an edge round leaves no exact figure)
      reading  one reading per piece (shape_features, or a stock with cuts); mesh = read_mesh()'s answer
      rounds, off, notes  from read_mesh()."""
    m = read_mesh(tris, tol)
    steps: list[dict] = []
    missing: list[str] = []
    readings, home = [], {}
    for k, p in enumerate(F.solids(m["faces"], m["edges"])):
        nm = name if k == 0 else f"{name} PIECE {k + 1}"
        ids = [f["id"] for f in p["faces"] + [f for h in p["hollows"] for f in h]]
        true = None if m["rounds"] else sum(m["shares"][i] for i in ids)
        got, why, volume, r = _plan_piece(p, m["edges"], nm, true)
        if volume and true and abs(volume / true - 1) > CLOSE / 100:
            why = why + [f"{nm}: the steps give {100 * volume / true:.1f} % of the mesh's volume"]
        F.append(steps, got)
        missing += why
        readings.append(r)
        home.update({i: nm for i in ids if got})
    near: dict[tuple[float, str], list] = {}
    for x in m["rounds"]:
        if x["faces"][0] in home:
            near.setdefault((x["r"], home[x["faces"][0]]), []).append([round(v, 5) for v in x["pts"][len(x["pts"]) // 2]])
    for (r, nm), pts in sorted(near.items(), reverse=True):  # the big ones first: a small one runs round them
        steps.append({"tool": "add_round", "body": nm, "radius": round(r, 4), "near": pts, "dry_run": False})
    return {"steps": steps, "missing": missing, "reading": readings, "rounds": m["rounds"], "off": m["off"], "notes": m["notes"], "mesh": m}
