"""Seating section kit: design LOFT-READY upholstery cross-sections (SYSTEM Python with shapely:
C:\\Users\\tadoan\\AppData\\Local\\Programs\\Python\\Python311\\python.exe -I your_script.py; the server venv has no shapely).

Import from your own build script:
    import sys; sys.path.insert(0, r"c:\\RYAN\\SE MCP\\.claude\\skills\\seating\\scripts")
    import sections_kit as sk

Coordinates: model mm, Solid Edge axes (X right, Y back = front is -Y, Z up). A section dict is
    {"c": station_in, "plane": "right"|"front"|"top", "offset_mm": ..., "points_mm": [[a, b], ...], "split": m}
which is exactly what scripts/loft_sections.py and the MCP tool sketch_from_points(smooth=true, split_at=[split]) take.
Plane conventions (verified live):
    axis 0  x = const  right plane  points (Y, Z)  offset_mm = +x
    axis 1  y = const  front plane  points (X, Z)  offset_mm = -y   (front plane offset +d is the plane y = -d!)
    axis 2  z = const  top plane    points (X, Y)  offset_mm = +z
Every function keeps POINT ORDER, so sections made from one base match point-for-point (loft correspondence).
Why each tool exists: references/upholstery-recipes.md."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from shapely.geometry import LineString, MultiPolygon, Polygon, box
from shapely.ops import unary_union

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
IN = 25.4
PLANES = {0: ("right", (1, 2), 1.0), 1: ("front", (0, 2), -1.0), 2: ("top", (0, 1), 1.0)}


# ---- geometry helpers -------------------------------------------------------------------------------------------
def largest(g):
    """The biggest polygon of a (Multi)Polygon result."""
    if isinstance(g, MultiPolygon):
        return max(g.geoms, key=lambda p: p.area)
    return g


def ccw_coords(poly: Polygon) -> list[tuple[float, float]]:
    ext = list(poly.exterior.coords)[:-1]
    if not poly.exterior.is_ccw:
        ext.reverse()
    return ext


def resample_adaptive(path, m: int, l0: float = 12.0):
    """m points along an open path (start included, end excluded), denser where it TURNS (each radian of turn
    counts like l0 mm of length): the spline then follows tight rounds and rim tips."""
    w = [0.0]
    for i in range(1, len(path)):
        seg = math.dist(path[i - 1], path[i])
        turn = 0.0
        if 0 < i < len(path) - 1:
            a = (path[i][0] - path[i - 1][0], path[i][1] - path[i - 1][1])
            b = (path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1])
            la, lb = math.hypot(*a), math.hypot(*b)
            if la > 1e-9 and lb > 1e-9:
                turn = math.acos(max(-1.0, min(1.0, (a[0] * b[0] + a[1] * b[1]) / (la * lb))))
        w.append(w[-1] + seg + l0 * turn)
    total, out, k = w[-1], [], 0
    for i in range(m):
        s = total * i / m
        while w[k + 1] < s:
            k += 1
        t = (s - w[k]) / (w[k + 1] - w[k]) if w[k + 1] > w[k] else 0.0
        out.append(tuple(a + (b - a) * t for a, b in zip(path[k], path[k + 1])))
    return out


def inradius(poly: Polygon) -> float:
    lo, hi = 0.0, 400.0
    for _ in range(30):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if not poly.buffer(-mid).is_empty else (lo, mid)
    return lo


# ---- slicing a designer STEP --------------------------------------------------------------------------------------
def step_sections(step_path: str, brep_id: int, axis: int, stations_in, model=None) -> list[dict]:
    """Planar sections of one STEP body (ids: scripts/step_bodies.py) at the given stations (inches) along
    axis 0/1/2 -> section dicts with a shapely 'poly' (no points yet: shape it, then call points_*)."""
    from step_nurbs import Model
    from step_slice import Slicer
    mdl = model or Model(step_path)
    sl = Slicer(mdl, brep_id)
    name, (ia, ib), sign = PLANES[axis]
    out = []
    for c in stations_in:
        loops = [lp for lp in sl.section(axis, c) if len(lp) >= 8]
        if not loops:
            continue
        polys = [Polygon([(p[ia] * IN, p[ib] * IN) for p in lp]).buffer(0) for lp in loops]
        poly = largest(max(polys, key=lambda p: p.area))
        if poly.area < 20:
            continue
        out.append({"c": c, "plane": name, "offset_mm": round(sign * c * IN, 3), "poly": poly})
    return out


# ---- shaping (all keep the polygon; points come last) ---------------------------------------------------------
def round_convex(poly: Polygon, r: float) -> Polygon:
    """Round every CONVEX corner to radius r (morphological opening). Thickness / rounds belong IN the sections:
    SE Rounds on loft bodies are unreliable (G30)."""
    return largest(poly.buffer(-r, join_style=1).buffer(r, join_style=1))


def smooth_outline(poly: Polygon, r: float) -> Polygon:
    """Round corners by SMOOTHING the outline (Laplacian / curvature flow) instead of a morphological opening:
    same parameters on every section -> results vary continuously along a loft, and thin parts / tapered tips are
    blunted, never DELETED (an opening deletes everything thinner than 2r, an amount that jumps between stations).
    Corners get ~radius r; a curve of radius R moves in by ~r^2 / (2R)."""
    import numpy as np
    pts = np.array(ccw_coords(poly), dtype=float)
    seg = np.r_[np.hypot(*np.diff(np.vstack([pts, pts[:1]]), axis=0).T)]
    s = np.r_[0.0, np.cumsum(seg)]
    h = r / 6.0
    n = max(24, int(s[-1] / h))
    u = np.linspace(0.0, s[-1], n, endpoint=False)
    closed = np.vstack([pts, pts[:1]])
    p = np.c_[np.interp(u, s, closed[:, 0]), np.interp(u, s, closed[:, 1])]
    for _ in range(int(2 * (r / h) ** 2)):
        p = p + 0.5 * ((np.roll(p, 1, 0) + np.roll(p, -1, 0)) / 2 - p)
    out = Polygon(p).buffer(0)
    return largest(out) if not out.is_empty else poly


def thicken_band(poly: Polygon, chain, t: float) -> Polygon:
    """Add a band of thickness t on the RIGHT of an open chain of points (e.g. under a shell deck top / inside the
    walls) -> minimum thickness for a thin designer lip. Clean the chain first (no points < 0.2 mm apart)."""
    clean = [chain[0]]
    for p in chain[1:]:
        if math.dist(p, clean[-1]) > 0.2:
            clean.append(p)
    band = LineString(clean).simplify(0.1).buffer(-t, single_sided=True)
    return largest(unary_union([poly, band]).buffer(0))


def bullnose(poly: Polygon, a_cut: float, toward: int = -1, settle_r: float = 4.0) -> Polygon:
    """Replace the part of the section beyond a = a_cut (toward -1 = smaller a, i.e. the FRONT on a right-plane
    section) by a half-ellipse: full local thickness at a_cut, out to the original extreme -> a round, THICK front."""
    lo, hi = poly.bounds[0], poly.bounds[2]
    tip = lo if toward < 0 else hi
    if abs(tip - a_cut) < 1.0:
        return poly
    cut = poly.intersection(box(a_cut - 0.01, -1e5, a_cut + 0.01, 1e5))
    if cut.is_empty:
        return poly
    z_lo, z_hi = cut.bounds[1], cut.bounds[3]
    zc, b = (z_lo + z_hi) / 2, (z_hi - z_lo) / 2
    a = abs(a_cut - tip)
    pts = [(a_cut + toward * a * math.sin(t), zc + b * math.cos(t)) for t in [math.pi * k / 48 for k in range(49)]]
    nose = Polygon(pts + [(a_cut - toward * 1.0, zc - b), (a_cut - toward * 1.0, zc + b)])
    keep = poly.intersection(box(a_cut, -1e5, 1e5, 1e5) if toward < 0 else box(-1e5, -1e5, a_cut, 1e5))
    return round_convex(largest(unary_union([keep, nose]).buffer(0)), settle_r)


# ---- points (fixed count, start, direction, split) ---------------------------------------------------------------
def _spread(pts, min_gap: float = 0.05):
    """Adaptive resampling can stack points on a very short segment next to a sharp turn; after rounding they
    become DUPLICATES, which the server drops -> the split index shifts -> the loft twists. Move such a point to
    the middle of its neighbours (count and order kept)."""
    pts = [list(p) for p in pts]
    n = len(pts)
    for _ in range(4):
        moved = False
        for i in range(n):
            if math.dist(pts[i], pts[i - 1]) < min_gap:
                nxt = pts[(i + 1) % n]
                pts[i] = [(pts[i - 1][0] + nxt[0]) / 2, (pts[i - 1][1] + nxt[1]) / 2]
                moved = True
        if not moved:
            break
    return pts


def _finish(sec: dict, pts, m: int) -> dict:
    out = {k: v for k, v in sec.items() if k != "poly"}
    out["points_mm"] = [[round(a, 2), round(b, 2)] for a, b in _spread(pts)]
    out["split"] = m
    return out


def points_front_back(sec: dict, m: int = 36, front_dir=(-1.0, 0.0), back_dir=(1.0, 0.0), l0: float = 12.0) -> dict:
    """Cushion lofted SIDE TO SIDE (right-plane sections): start at the FRONT-most point (min a), CCW, split at the
    BACK-most point -> 2m points, split index m. Pieces of one closed spline in SE = smooth joints.
    front_dir / back_dir: the anchors are the extreme points in these directions. Sections CLIPPED by straight
    lines (three_view_sections) have vertical walls where 'front-most' jumps between the wall's top and bottom from
    station to station -> the loft rippled (2026-11-28); a slight tilt, e.g. (-1, 0.15) / (1, 0.3), makes the anchor
    move continuously."""
    loop = ccw_coords(sec["poly"])
    n = len(loop)
    i0 = min(range(n), key=lambda i: loop[i][0] * front_dir[0] + loop[i][1] * front_dir[1])
    loop = loop[i0:] + loop[:i0]
    j = max(range(n), key=lambda i: loop[i][0] * back_dir[0] + loop[i][1] * back_dir[1])
    return _finish(sec, resample_adaptive(loop[:j + 1], m, l0) + resample_adaptive(loop[j:] + [loop[0]], m, l0), m)


def points_anchored(sec: dict, dirs, counts, l0: float = 0.0, min_gap: float = 8.0) -> dict:
    """Points split at SEVERAL anchors = the extreme points of the outline in the directions `dirs` (CCW order,
    the first is the start), `counts[i]` points from anchor i to anchor i+1, split = the list of anchor indices.
    Each anchor is searched only AFTER the previous one (at least min_gap mm of outline later, and min_gap before
    the start), so anchors never swap or merge: a feature that fades out along the loft (the crease of a back
    that ends) parks its anchor just behind the previous one instead of jumping.
    Use when the sections change shape a lot along the loft (three_view_sections: L-shaped seat + back at the
    centre, wing slivers at the sides): with one front / back split the points slid -> zigzag correspondence ->
    ripples. Anchors at features every section has (front nose, bottom-rear corner, top) stop the sliding; points
    sliding along IDENTICAL geometry wrinkle too (a seat-back crease shared by many stations while the back above
    it shrinks) -> anchor that crease as well (direction (1, -3) on a side profile: max y - 3z; (1, -2) hopped onto a low back stub)."""
    raw = ccw_coords(sec["poly"])
    loop = []                                            # densify: clipped edges are single long segments
    for i, p in enumerate(raw):
        q = raw[(i + 1) % len(raw)]
        k = max(1, int(math.dist(p, q) / 0.5))    # 0.5 mm: an anchor on a flat maximum jittered at 2 mm
        loop += [(p[0] + (q[0] - p[0]) * j / k, p[1] + (q[1] - p[1]) * j / k) for j in range(k)]
    n = len(loop)
    d0 = dirs[0]
    i0 = min(range(n), key=lambda i: -(loop[i][0] * d0[0] + loop[i][1] * d0[1]))
    loop = loop[i0:] + loop[:i0]
    s = [0.0]
    for i in range(1, n):
        s.append(s[-1] + math.dist(loop[i - 1], loop[i]))
    total = s[-1] + math.dist(loop[-1], loop[0])
    min_gap = min(min_gap, total / (4 * len(dirs)))      # tiny closing sections still get all anchors
    idx = [0]
    for d in dirs[1:]:
        cand = [i for i in range(idx[-1] + 1, n) if s[idx[-1]] + min_gap <= s[i] <= total - min_gap]
        if not cand:
            raise ValueError(f"c={sec.get('c')}: no room for anchor {d}")
        idx.append(max(cand, key=lambda i: loop[i][0] * d[0] + loop[i][1] * d[1]))
    pts, splits = [], []
    for k, cnt in enumerate(counts):
        a, b = idx[k], (idx[k + 1] if k + 1 < len(idx) else n)
        piece = loop[a:b + 1] if b < n else loop[a:] + [loop[0]]
        splits.append(len(pts))
        pts += resample_adaptive(piece, cnt, l0)
    out = _finish(sec, pts, 0)
    out["split"] = splits[1:]
    return out


def points_u_split(sec: dict, m: int = 36) -> dict:
    """Symmetric U section (shell with arms, front-plane section, a = X): start at the LOWEST x = 0 crossing, go
    through +X to the HIGHEST x = 0 crossing (index m), back through -X. Matching points at the bottom and deck
    centre stop deep U sections from folding in the loft."""
    loop = ccw_coords(sec["poly"])
    n = len(loop)
    cr = []
    for i in range(n):
        p, q = loop[i], loop[(i + 1) % n]
        if (p[0] < 0) != (q[0] < 0):
            t = p[0] / (p[0] - q[0])
            cr.append((i + 1, (0.0, p[1] + (q[1] - p[1]) * t)))
    lo, hi = min(cr, key=lambda c: c[1][1]), max(cr, key=lambda c: c[1][1])

    def walk(a, b):
        path, i = [a[1]], a[0]
        while i % n != b[0] % n:
            path.append(loop[i % n])
            i += 1
        return path + [b[1]]
    h1, h2 = walk(lo, hi), walk(hi, lo)
    if sum(p[0] for p in h1) / len(h1) < 0:      # make h1 the +X half
        h1, h2 = walk(hi, lo)[::-1], walk(lo, hi)[::-1]
    return _finish(sec, resample_adaptive(h1, m) + resample_adaptive(h2, m), m)


# ---- closing an end without a flat cap ---------------------------------------------------------------------------
def _principal(pts):
    n = len(pts)
    cx, cy = sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
    sxx = sum((p[0] - cx) ** 2 for p in pts)
    syy = sum((p[1] - cy) ** 2 for p in pts)
    sxy = sum((p[0] - cx) * (p[1] - cy) for p in pts)
    return 0.5 * math.atan2(2 * sxy, sxx - syy), (cx, cy)


def midline_scale(pts, k: float, length_scale: float = 1.0, toward=None):
    """Thickness x k about the section's own MID-LINE, length x length_scale, in its principal frame (works for
    leaning backs). Point order kept. k -> 0 closes the section to a seam line (sewn-cushion side).
    toward = (da, db) direction in section coordinates: close toward THAT face instead of the mid-line, e.g.
    (0, -1) = the bottom of a seat side profile, (1, 0) = the rear (+Y) of a back side profile. The unavoidable
    thin end cap then lands on the hidden face (seat on the deck, back against the shell).
    toward = (da, db, w): only part of the way (w 0..1 between the mid-line and that face)."""
    th, (cx, cy) = _principal(pts)
    c, s = math.cos(th), math.sin(th)
    uv = [((x - cx) * c + (y - cy) * s, -(x - cx) * s + (y - cy) * c) for x, y in pts]
    poly = Polygon(uv).buffer(0)
    lo, hi = poly.bounds[1] - 10, poly.bounds[3] + 10
    dv = None if toward is None else (-toward[0] * s + toward[1] * c)
    w = 1.0 if toward is None or len(toward) < 3 else float(toward[2])
    out = []
    for u, v in uv:
        cut = poly.intersection(LineString([(u, lo), (u, hi)]))
        if cut.is_empty:
            mid = v
        else:
            mid = (cut.bounds[1] + cut.bounds[3]) / 2
            if dv is not None:
                face = cut.bounds[1] if dv < 0 else cut.bounds[3]
                mid = mid + w * (face - mid)
        u2, v2 = u * length_scale, mid + (v - mid) * k
        out.append([cx + u2 * c - v2 * s, cy + u2 * s + v2 * c])
    # strongly shortened tips (corner_mm ~ half the length) pack points < 0.01 mm apart -> keep them distinct
    return [[round(a, 3), round(b, 3)] for a, b in _spread(out, 0.004)]


PILLOW_F = (0.25, 0.45, 0.62, 0.76, 0.86, 0.93, 0.97, 0.99, 0.995)
PILLOW_F_FINE = (0.25, 0.45, 0.62, 0.76, 0.86, 0.93, 0.97, 0.985, 0.993, 0.997, 0.999)


def section_length(pts) -> float:
    """Length of a section along its principal axis (mm)."""
    th, (cx, cy) = _principal(pts)
    us = [(x - cx) * math.cos(th) + (y - cy) * math.sin(th) for x, y in pts]
    return max(us) - min(us)


def filled_points(base: dict, r_mm: float, m: int | None = None) -> list:
    """The base section with its NOTCHES filled (morphological closing, radius r_mm), resampled with the same
    structure (points_front_back: same count, start = front-most, split = back-most) so it blends point-for-point
    with the base. Use it as pillow_end(fill=...) for sections whose tuft-seam notch pinches when thinned."""
    poly = Polygon(base["points_mm"]).buffer(0)
    closed = largest(poly.buffer(r_mm, join_style=1).buffer(-r_mm, join_style=1))
    m = m or base.get("split") or len(base["points_mm"]) // 2
    return points_front_back({"poly": closed, "c": base["c"], "plane": base["plane"]}, m)["points_mm"]


def pillow_end(base: dict, c_end_in: float, fractions=PILLOW_F, k_min: float = 0.1, corner: float = 0.08,
               corner_mm: float | None = None, fill: list | None = None, fill_by: float = 0.86,
               toward=None) -> list:
    """Close a cushion END (side of a side-to-side loft) like a sewn pillow: copies of the base section at
    c = c_base + f (c_end - c_base), thickness k = max(k_min, sqrt(1 - f^2)) about the mid-line. Returned in loft
    order (from the base outward).
    Corners (user 2026-11-28: 'corners should be rounded, not edgy'): corner_mm = corner radius along the
    section's length (plan corners of a seat, top/bottom corners of a back in front view): each end of the
    length moves in by corner_mm (1 - sqrt(1 - f^2)) - an elliptical corner corner_mm x (c_end - c_base).
    Without corner_mm the old proportional shrink 1 - corner (1 - k) is used (0.08 = nearly square: 'edgy').
    fill: filled_points(base, r) -> the section blends from base to notch-free by f = fill_by (weight (f/fill_by)^2)
    BEFORE it gets thin, so a tuft-seam notch can't pinch (back cushion: k 0.12 instead of 0.24).
    toward: close toward a hidden face (see midline_scale) so the thin end cap sits there.
    Limit (2026-11-28): ONE loft closes to about f 0.993 / k 0.12; past ~0.995 the multi-section loft fails
    although every pair lofts, and lofting the tip INTO the body fails too -> hide the cap with `toward`."""
    name, _, sign = next(v for v in PLANES.values() if v[0] == base["plane"])
    c0 = base["c"]
    L = section_length(base["points_mm"])
    out = []
    for f in fractions:
        e = math.sqrt(max(0.0, 1 - f * f))
        k = max(k_min, e)
        if corner_mm:
            ls = max(0.05, 1 - 2 * corner_mm * (1 - e) / L)
        else:
            ls = 1 - corner * (1 - k)
        pts = base["points_mm"]
        if fill:
            w = min(1.0, f / fill_by) ** 2
            pts = [[a[0] + (b[0] - a[0]) * w, a[1] + (b[1] - a[1]) * w] for a, b in zip(pts, fill)]
        c = round(c0 + f * (c_end_in - c0), 4)
        out.append({"c": c, "plane": name, "offset_mm": round(sign * c * IN, 3), "split": base.get("split"),
                    "points_mm": midline_scale(pts, k, ls, toward), "f": f, "k": round(k, 3),
                    "length_scale": round(ls, 3)})
    return out


NOSE_F = (0.12, 0.25, 0.38, 0.5, 0.6, 0.7, 0.78, 0.85, 0.9, 0.94, 0.97, 0.985, 0.995, 0.999)


NOSE_F_FINE = NOSE_F + (0.9995, 0.9998)


def nose_end(base: dict, c_tip_in: float, t_round_mm: float, rim_descent=None, fractions=NOSE_F,
             st_min: float = 0.08) -> list:
    """Close a SHELL end (front lip of a front-to-back loft, front-plane U section, a = X) without a hook:
    plan width x sqrt(1 - f^2) (elliptical edge), the section's curl flattened toward the centre mid-line by
    rim_descent(f) (1 -> 0; default 1 - f; or the reference's own rim descent), thickness held, then
    a quarter-round over the last t_round_mm / 2 -> round tip. Returned front-most first (loft order front->back).
    Tip cap: NOSE_F (to f 0.999, st_min 0.08) left a ~27 x 3 mm flat cap the user still saw ('1 small flat surface
    on the front of the shell'); NOSE_F_FINE + st_min 0.03 shrinks it to ~9 x 1 mm."""
    pts = base["points_mm"]
    poly = Polygon(pts).buffer(0)
    lo, hi = poly.bounds[1] - 10, poly.bounds[3] + 10
    mids = []
    for x, z in pts:
        cut = poly.intersection(LineString([(x, lo), (x, hi)]))
        mids.append(z if cut.is_empty else (cut.bounds[1] + cut.bounds[3]) / 2)
    m0 = mids[0]
    D = abs(c_tip_in - base["c"])
    R = (t_round_mm / 2 / IN) / D
    f0 = 1 - R
    name, _, sign = next(v for v in PLANES.values() if v[0] == base["plane"])
    out = []
    for f in sorted(fractions, reverse=True):
        c = round(base["c"] + f * (c_tip_in - base["c"]), 4)
        sx = math.sqrt(max(0.0, 1 - f * f))
        st = 1.0 if f <= f0 else max(st_min, math.sqrt(max(0.0, 1 - ((f - f0) / R) ** 2)))
        kc = rim_descent(f) if rim_descent else (1 - f)
        new = [[round(x * sx, 2), round(m0 + (m - m0) * kc + (z - m) * st, 2)] for (x, z), m in zip(pts, mids)]
        out.append({"c": c, "plane": name, "offset_mm": round(sign * c * IN, 3), "split": base.get("split"),
                    "points_mm": new, "f": f})
    return out


# ---- a body from its THREE SILHOUETTES (side / front / plan), lofted side to side ---------------------------------
def smooth_closed(points, per_seg: int = 10) -> list[tuple[float, float]]:
    """Closed Catmull-Rom curve THROUGH traced points (any unit) - for smooth outlines read off a drawing view
    (front-view taper of a back, plan U of a shell) where corner + radius tracing is clumsy."""
    n, out = len(points), []
    for i in range(n):
        p0, p1, p2, p3 = (points[(i + k) % n] for k in (-1, 0, 1, 2))
        for j in range(per_seg):
            t = j / per_seg
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * (2 * b + (-a + c) * t + (2 * a - 5 * b + 4 * c - d) * t2 + (-a + 3 * b - 3 * c + d) * t3)
                             for a, b, c, d in zip(p0, p1, p2, p3)))
    return out


def mirror_half(half) -> list[tuple[float, float]]:
    """Half outline traced on the +X side, from the centre line round to the centre line (first and last point on
    x = 0) -> full symmetric closed point list."""
    return list(half) + [(-x, y) for x, y in reversed(half[1:-1])]


def _span(poly: Polygon, t: float):
    cut = poly.intersection(LineString([(t, -1e4), (t, 1e4)]))
    return None if cut.is_empty else (cut.bounds[1], cut.bounds[3])


def three_view_sections(side: Polygon, front: Polygon, plan: Polygon, stations_in, cut=None, r_in: float = 0.5,
                        close_in: float = 0.0, dirs=((-1.0, 0.15), (1.0, -1.0), (0.3, 1.0), (1.0, -3.0)),
                        counts=(40, 34, 40, 56), l0: float = 0.0, tip=((0.004, 0.6), (0.008, 0.3), (0.0095, 0.15))) -> list[dict]:
    """Sections of a body defined by its THREE drawing silhouettes, for a SIDE-TO-SIDE loft (right-plane sections at
    x = each station). All inputs in INCHES, SE axes: side = Polygon in (Y, Z) (the side view, front = -Y),
    front = Polygon in (X, Z) (the front view, full width), plan = Polygon in (X, Y) (the top view).
    At each station x: section = (side - cut(x)) clipped to the front view's Z span and the plan's Y span at that x,
    concave corners closed (close_in), convex corners rounded (r_in, reduced on thin sections so nothing vanishes).
    cut(x) -> optional Polygon in (Y, Z) to remove at that station (seat dish, back dish, pockets: whatever the
    side silhouette alone can't say - it is the ENVELOPE). Use: one-piece shells (seat + back + wings), tapered
    backs, rounded U plans. The outer stations close the body where the front / plan silhouettes meet - put them
    close together there (e.g. ... 10.5, 10.65, 10.76, 10.83, 10.855, 10.868, 10.877 for a 10.875 half width).
    Lessons (one-piece shell chair, 2026-11-28; first loft rippled, the 9th was clean):
    - points: points_anchored at front nose / bottom-rear / top / seat-back crease (defaults): one front/back split
      slid and rippled; points sliding along geometry shared by many stations wrinkled even with 170 points.
    - where a clip edge runs OBLIQUE to the loft (a back tapering in front view), stations every 0.1" and a big
      corner round (r_in 0.9) - the rounded corner jumps less than its own size per station.
    - trace the plan's max-width zone with its real bow: a straight max-width side makes the last section a long
      sliver = a flat strip / slot on the side face. `tip` copies (scaled 0.6 / 0.3 / 0.15 about the centre) close
      it to a dot; a 0.1 copy folded the loft (crease lines, +2 000 cm3 volume) - check the volume vs the run before.
    - the sections' own corners/rounds are the surface quality: no SE rounds afterwards.
    - user review ("rectangular flat" wings/sides): one global front-view clip only shapes the region where the
      silhouette is reached; elsewhere the wing stays a flat-topped box. Give the wing / side a CROSS-SECTION at
      every depth inside cut(x): crowned panel -> seam -> rise (zero slope at the seam) -> round crest ~0.7" inside
      the max width -> small shoulder -> max width = the plan outline (vertical tangent) -> broad underside.
      Then sections become lens-shaped at the sides and close smoothly (no flat side walls).
    - a plan U at the REAR leans with the back (plan holds at the height where it is reached, the rear boundary
      follows the side profile's rear face below) - a vertical plan clip left a flat wall + wavy reflections.
    - corners = smooth_outline (r ~ 0.8 x inradius, capped by r_in); never an opening with a pass/fail r."""
    from shapely import affinity
    out = []
    for x in stations_in:
        zs, ys = _span(front, x), _span(plan, x)
        if not zs or not ys:
            continue
        body = side if cut is None else side.difference(cut(x))
        sec = largest(body.intersection(box(ys[0], zs[0], ys[1], zs[1])).buffer(0))
        if sec.is_empty:
            continue
        if close_in:
            sec = largest(sec.buffer(close_in, join_style=1).buffer(-close_in, join_style=1))
        # Corners: smooth_outline (same r on every station). Tried and dropped (2026-11-28): a morphological
        # opening with r shrunk by a pass/fail test (area / outline moved) - the test flips between neighbouring
        # stations -> dents, notches, anchor jumps; with r tied to the section size, thin tapered tips were cut back
        # by inches. Smoothing never deletes, so the sections change continuously.
        rounded = smooth_outline(sec, min(r_in, 0.8 * inradius(sec)))   # thin slivers: smaller r, no collapse
        sec = affinity.scale(rounded, IN, IN, origin=(0, 0))
        out.append(points_anchored({"c": round(x, 4), "plane": "right", "offset_mm": round(x * IN, 3),
                                    "poly": sec}, dirs, counts, l0))
    # the outermost station is a small but FLAT cap (a 2 x 0.4" 'slot' on the side face, 2026-11-28): close each end
    # like a pillow tip with copies of the end section scaled about its centre, a few thousandths further out
    ends = {0: out[0], -1: out[-1]} if out else {}
    for (dc, k) in (tip or ()):
        for end, sgn in ((0, -1), (-1, 1)):
            base = ends[end]
            if (base["c"] < 0) != (sgn < 0):
                continue
            pts = base["points_mm"]
            cx = sum(p[0] for p in pts) / len(pts)
            cz = sum(p[1] for p in pts) / len(pts)
            c = round(base["c"] + sgn * dc, 4)
            new = {**base, "c": c, "offset_mm": round(c * IN, 3), "tip_scale": k,
                   "points_mm": [[round(cx + (p[0] - cx) * k, 3), round(cz + (p[1] - cz) * k, 3)] for p in pts]}
            if end == 0:
                out.insert(0, new)
            else:
                out.append(new)
    return out


# ---- checks, save, plot -------------------------------------------------------------------------------------------
def check(sections: list) -> list[str]:
    """Problems that make SE lofts fail or twist: point counts, self-intersection, duplicate neighbours (the server
    drops them -> the split index shifts), split index, stations not monotonic."""
    issues = []
    counts = {len(s["points_mm"]) for s in sections}
    if len(counts) > 1:
        issues.append(f"different point counts {sorted(counts)}")
    cs = [s["c"] for s in sections]
    if not (all(a < b for a, b in zip(cs, cs[1:])) or all(a > b for a, b in zip(cs, cs[1:]))):
        issues.append("stations not monotonic")
    for s in sections:
        p = s["points_mm"]
        if not Polygon(p).is_valid:
            issues.append(f"c={s['c']}: self-intersecting")
        if any(p[i] == p[(i + 1) % len(p)] for i in range(len(p))):
            issues.append(f"c={s['c']}: duplicate neighbouring points")
    return issues


def save(path, groups: dict) -> None:
    """groups = {"seat": [sections], ...} -> JSON for scripts/loft_sections.py (polygons dropped)."""
    clean = {k: [{kk: vv for kk, vv in s.items() if kk != "poly"} for s in v] for k, v in groups.items()}
    Path(path).write_text(json.dumps(clean))


def plot(path, sections: list, scale: float = 1.0, size=(1600, 1000)) -> None:
    """Overlay of all sections (blue -> red in order, dot = start point): eyeball order, start and shape."""
    from PIL import Image, ImageDraw
    pts = [p for s in sections for p in s["points_mm"]]
    a0, a1 = min(p[0] for p in pts), max(p[0] for p in pts)
    b0, b1 = min(p[1] for p in pts), max(p[1] for p in pts)
    sc = scale * min((size[0] - 40) / max(1, a1 - a0), (size[1] - 40) / max(1, b1 - b0))
    img = Image.new("RGB", size, "white")
    dr = ImageDraw.Draw(img)
    for k, s in enumerate(sections):
        col = (int(255 * k / max(1, len(sections) - 1)), 60, int(255 * (1 - k / max(1, len(sections) - 1))))
        q = [(20 + (p[0] - a0) * sc, size[1] - 20 - (p[1] - b0) * sc) for p in s["points_mm"]]
        dr.polygon(q, outline=col)
        dr.ellipse([q[0][0] - 3, q[0][1] - 3, q[0][0] + 3, q[0][1] + 3], fill=col)
    img.save(path)
