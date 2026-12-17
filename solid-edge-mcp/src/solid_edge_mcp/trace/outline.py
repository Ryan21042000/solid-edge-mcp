"""Closed-outline tracing on region pixels (numpy only; spike: dev/explore/trace_outline_spike.py).

Pipeline: neutral-ink levels -> for each setting (darkness threshold, gap closing) fill the outside from the
region border and take the shape -> fill holes, close notches -> follow the contour -> move each contour point
to the centre of the drawn line along the normal -> rotate / scale / centre -> resample -> fit check."""
from __future__ import annotations

import math

import numpy as np

from . import TraceError
from .load import Region

# (darkness threshold, gap closing px), tried in order; the first closed shape wins. 130 before 170: a scan's
# line is faint when rendered above its own resolution, and at 170 its grey extension lines count as ink too.
TRIES = [(100, 1), (100, 2), (100, 4), (100, 6), (100, 9), (130, 1), (130, 2), (130, 4), (130, 6), (130, 9),
         (170, 2), (170, 4), (170, 6), (170, 9)]
MAX_CHROMA = 60            # channel spread above this = a coloured line (dimensions, boxes): not ink
MIN_SHAPE = 0.03           # a shape must cover more than this fraction of the region
XY_WARN = 0.005            # x / y scale mismatch that earns a warning


# ---------------- pixels ----------------
def ink_levels(rgb: np.ndarray) -> np.ndarray:
    """Darkness per pixel (max channel, 0 = black); coloured pixels count as white."""
    hi = rgb.max(axis=2)
    a = hi.astype(np.float32)
    a[(hi.astype(np.int16) - rgb.min(axis=2).astype(np.int16)) > MAX_CHROMA] = 255.0
    return a


def grow(m: np.ndarray, n: int) -> np.ndarray:
    """Dilation by n steps (4-neighbour)."""
    for _ in range(n):
        o = m.copy()
        o[1:, :] |= m[:-1, :]
        o[:-1, :] |= m[1:, :]
        o[:, 1:] |= m[:, :-1]
        o[:, :-1] |= m[:, 1:]
        m = o
    return m


def shrink(m: np.ndarray, n: int) -> np.ndarray:
    """Erosion by n steps (4-neighbour); the image border counts as empty."""
    for _ in range(n):
        o = m.copy()
        o[1:, :] &= m[:-1, :]
        o[:-1, :] &= m[1:, :]
        o[:, 1:] &= m[:, :-1]
        o[:, :-1] &= m[:, 1:]
        o[0, :] = o[-1, :] = False
        o[:, 0] = o[:, -1] = False
        m = o
    return m


def bold_only(ink: np.ndarray) -> np.ndarray:
    """Keep lines thicker than ~3 px (drops thin / dashed lines)."""
    return grow(shrink(ink, 1), 1)


def label(mask: np.ndarray) -> np.ndarray:
    """4-connected component labels of True pixels (0 = background), from row runs + a vectorised union-find."""
    h, w = mask.shape
    m = np.zeros((h, w + 2), np.int8)
    m[:, 1:-1] = mask
    d = np.diff(m, axis=1)                       # (h, w + 1): +1 at a run start, -1 one past its end
    ys, xs = np.nonzero(d == 1)
    _, xe = np.nonzero(d == -1)                   # same order as the starts (row-major)
    n = len(ys)
    lab = np.zeros((h, w + 1), np.int32)
    if n == 0:
        return lab[:, :w]
    K = w + 1
    s_key = ys.astype(np.int64) * K + xs
    e_key = ys.astype(np.int64) * K + xe
    b = np.nonzero(ys > 0)[0]
    prev = (ys[b].astype(np.int64) - 1) * K
    lo = np.searchsorted(e_key, prev + xs[b], side="right")     # first run above ending after B starts
    hi = np.searchsorted(s_key, prev + xe[b], side="left")      # runs above starting before B ends
    cnt = np.clip(hi - lo, 0, None)
    parent = np.arange(n)
    tot = int(cnt.sum())
    if tot:
        bi = np.repeat(b, cnt)
        ai = np.repeat(lo, cnt) + (np.arange(tot) - np.repeat(np.cumsum(cnt) - cnt, cnt))
        while True:
            ra, rb = parent[ai], parent[bi]
            diff = ra != rb
            if not diff.any():
                break
            np.minimum.at(parent, np.maximum(ra[diff], rb[diff]), np.minimum(ra[diff], rb[diff]))
            while True:
                nxt = parent[parent]
                if np.array_equal(nxt, parent):
                    break
                parent = nxt
    _, inv = np.unique(parent, return_inverse=True)
    run_lab = (inv + 1).astype(np.int32)
    lab[ys, xs] = run_lab
    lab[ys, xe] -= run_lab
    return np.cumsum(lab, axis=1, dtype=np.int32)[:, :w]


def _border_labels(lab: np.ndarray) -> np.ndarray:
    b = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    return b[b != 0]


def _touches(m: np.ndarray) -> bool:
    return bool(m[0].any() or m[-1].any() or m[:, 0].any() or m[:, -1].any())


def fill_holes(m: np.ndarray) -> np.ndarray:
    holes = label(~m)
    return m | ~np.isin(holes, _border_labels(holes))


def _largest(lab: np.ndarray) -> np.ndarray | None:
    cnt = np.bincount(lab.ravel())
    cnt[0] = 0
    if cnt.max() == 0:
        return None
    return lab == int(cnt.argmax())


# ---------------- the shape ----------------
def find_shape(a: np.ndarray, mode: str, seed: np.ndarray | None, lines: str) -> tuple[np.ndarray, int, int]:
    """(shape mask, threshold, gap closing) for the first setting that gives a closed shape."""
    h, w = a.shape
    seed_xy = None
    if seed is not None:
        sx, sy = int(round(seed[0])), int(round(seed[1]))
        if not (0 <= sx < w and 0 <= sy < h):
            raise TraceError("The seed is outside the region: put it inside the shape and the region around it.")
        seed_xy = (sx, sy)
    touched = seed_outside = False
    for thr, dil in TRIES:
        ink = a < thr
        if lines == "bold":
            ink = bold_only(ink)
        free = ~grow(ink, dil)
        lab = label(free)
        outside = np.isin(lab, _border_labels(lab))
        if seed_xy is not None and outside[seed_xy[1], seed_xy[0]]:
            seed_outside = True
            continue
        sl = label(~outside) if mode == "outer" else label(free & ~outside)
        if sl.max() == 0:
            continue
        if seed_xy is not None:
            sx, sy = seed_xy
            k = int(sl[sy, sx])
            if k == 0:                       # the seed sits on a line: the nearest closed area
                r = 3 * (dil + 3) + 10
                win = sl[max(0, sy - r): sy + r + 1, max(0, sx - r): sx + r + 1]
                yy, xx = np.nonzero(win)
                if not len(yy):
                    continue
                j = int(np.argmin((yy + max(0, sy - r) - sy) ** 2 + (xx + max(0, sx - r) - sx) ** 2))
                k = int(win[yy[j], xx[j]])
            comp = sl == k
        else:
            comp = _largest(sl)
        op = dil + 3                         # thin spurs (lines running out of the shape) are not the shape
        comp = grow(shrink(comp, op), op)
        comp = _largest(label(comp))
        if comp is None:
            continue
        if _touches(comp):
            touched = True
            continue
        if comp.sum() / comp.size > MIN_SHAPE:
            return comp, thr, dil
    if seed_outside and seed_xy is not None:
        raise TraceError("The seed is not inside a closed area: put it inside the wanted shape, and keep the whole "
                         "outline inside the region (a region that cuts the outline, or a gap in the line, opens "
                         "the area).")
    if touched:
        raise TraceError("The shape touches the region's edge: the region cuts through the outline. Make the "
                         "region a little larger than the whole outline.")
    raise TraceError("No closed outline inside the region: the line may have a gap or run out of the region. "
                     "Enlarge the region to hold the whole outline, try lines='bold', or give a seed inside the "
                     "shape (mode='enclosed').")


# ---------------- contour + line centre ----------------
_NB = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]  # (dy, dx), clockwise from up


def contour(mask: np.ndarray) -> np.ndarray:
    """Outer boundary pixels (x, y) of a single blob, Moore-neighbour tracing (Jacob's stop)."""
    ys, xs = np.nonzero(mask)
    i = int(np.lexsort((xs, ys))[0])
    start = (int(ys[i]), int(xs[i]))
    h, w = mask.shape
    pts = [start]
    cur, back, first = start, 6, None
    for _ in range(8 * int(mask.sum()) + 16):
        for k in range(8):
            d = (back + 1 + k) % 8
            ny, nx = cur[0] + _NB[d][0], cur[1] + _NB[d][1]
            if 0 <= ny < h and 0 <= nx < w and mask[ny, nx]:
                break
        else:
            break                            # a single pixel
        if first is None:
            first = (cur, d)
        elif (cur, d) == first:
            break
        back = (d + 4) % 8
        cur = (ny, nx)
        pts.append(cur)
    if len(pts) > 1 and pts[-1] == pts[0]:
        pts.pop()
    return np.array([(x, y) for y, x in pts], float)


def smooth_closed(P: np.ndarray, k: int) -> np.ndarray:
    n = len(P)
    idx = (np.arange(n)[:, None] + np.arange(-k, k + 1)[None, :]) % n
    return P[idx].mean(axis=1)


def _sample(img: np.ndarray, q: np.ndarray) -> np.ndarray:
    """Bilinear samples of img at points q[..., (x, y)]."""
    h, w = img.shape
    x = np.clip(q[..., 0], 0, w - 1.001)
    y = np.clip(q[..., 1], 0, h - 1.001)
    x0 = x.astype(int)
    y0 = y.astype(int)
    fx, fy = x - x0, y - y0
    return (img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x0 + 1] * fx * (1 - fy)
            + img[y0 + 1, x0] * (1 - fx) * fy + img[y0 + 1, x0 + 1] * fx * fy)


def refine(comp: np.ndarray, a: np.ndarray, thr: int, dil: int, mode: str) -> tuple[np.ndarray, int]:
    """Dense closed curve (region px, y down) on the centre of the drawn line around `comp`, + outlier count.
    Along each outward normal the FIRST ink run met from the shape's edge is the outline (lines further in /
    out are other lines); its darkness-weighted centre is the point."""
    h, w = a.shape
    comp = fill_holes(comp)
    cl = dil + 3
    comp = shrink(grow(comp, cl), cl)        # close small notches left by lines joining the outline
    C = contour(comp)
    if len(C) < 20:
        raise TraceError("The outline found is too small: make the region a box just around the shape.")
    Cs = smooth_closed(C, 4)
    T = np.roll(Cs, -2, 0) - np.roll(Cs, 2, 0)
    T /= np.hypot(T[:, 0], T[:, 1])[:, None] + 1e-9
    N = np.column_stack([T[:, 1], -T[:, 0]])
    probe = Cs + N * 3
    inside = comp[np.clip(probe[:, 1].astype(int), 0, h - 1), np.clip(probe[:, 0].astype(int), 0, w - 1)].mean()
    if inside > 0.5:
        N = -N                               # N points out of the shape
    reach = dil + 12
    if mode == "outer":                      # the line lies just inside the solid's edge
        offs = np.arange(2.0, -reach - 0.01, -0.25)
    else:                                    # the line lies just outside the enclosed area
        offs = np.arange(-2.0, reach + 0.01, 0.25)
    q = Cs[:, None, :] + offs[None, :, None] * N[:, None, :]
    lv = _sample(a, q)                       # (n, k) darkness along each normal, from the edge outwards
    on = lv < thr
    has = on.any(axis=1)
    idx = np.arange(len(offs))[None, :]
    f = np.argmax(on, axis=1)[:, None]
    g = np.argmax((~on) & (idx > f), axis=1)[:, None]
    g = np.where(((~on) & (idx > f)).any(axis=1)[:, None], g, len(offs))
    sel = (idx >= f - 1) & (idx <= g)        # the first run, one sample of edge blur each side
    wgt = np.clip(thr + 40 - lv, 0, None) * sel
    sw = wgt.sum(axis=1)
    ok = has & (sw > 0) & ((g - f)[:, 0] * 0.25 < 14)
    off = np.where(ok, (wgt * offs[None, :]).sum(axis=1) / np.where(sw > 0, sw, 1), 0.0)
    R = Cs + off[:, None] * N
    if not ok.all():                         # no line along this normal (a gap closed by growing): interpolate
        good = np.nonzero(ok)[0]
        if len(good) < 10:
            raise TraceError("The outline's line could not be followed: try lines='all' or another region.")
        n = len(R)
        bad = np.nonzero(~ok)[0]
        gx = np.concatenate([good - n, good, good + n])
        for c in (0, 1):
            R[bad, c] = np.interp(bad, gx, np.tile(R[good, c], 3))
    Rm = smooth_closed(R, 6)
    out = np.hypot(*(R - Rm).T) > 2.0        # a crossing line pulled the centre: use the neighbours
    R[out] = Rm[out]
    return smooth_closed(R, 3), int(out.sum() + (~ok).sum())


# ---------------- placing ----------------
def rotate(P: np.ndarray, deg: float) -> np.ndarray:
    """Counter-clockwise by deg (x right, y up)."""
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.column_stack([P[:, 0] * c - P[:, 1] * s, P[:, 0] * s + P[:, 1] * c])


def norm_angle(deg: float) -> float:
    """A line's direction in (-90, 90]."""
    a = ((float(deg) + 90.0) % 180.0) - 90.0
    return 90.0 if a == -90.0 else a


def auto_angle(V: np.ndarray) -> float:
    """Drawn angle of the smallest bounding rectangle with its long side horizontal (y up coords)."""
    P = V[:: max(1, len(V) // 1200)]

    def best(ts: np.ndarray) -> float:
        r = np.radians(ts)
        X = np.outer(P[:, 0], np.cos(r)) + np.outer(P[:, 1], np.sin(r))       # rotate by -t
        Y = -np.outer(P[:, 0], np.sin(r)) + np.outer(P[:, 1], np.cos(r))
        ex, ey = np.ptp(X, axis=0), np.ptp(Y, axis=0)
        area = np.where(ex >= ey, ex * ey, np.inf)
        return float(ts[int(np.argmin(area))])

    t = best(np.arange(-90.0, 90.0, 0.2))
    t = best(np.arange(t - 0.2, t + 0.2001, 0.01))
    return norm_angle(t)


def _closed_catmull_rom(P: np.ndarray, k: int = 16) -> np.ndarray:
    t = np.linspace(0, 1, k, endpoint=False)[None, :, None]
    p0, p1, p2, p3 = np.roll(P, 1, 0), P, np.roll(P, -1, 0), np.roll(P, -2, 0)
    p0, p1, p2, p3 = (x[:, None, :] for x in (p0, p1, p2, p3))
    c = 0.5 * (2 * p1 + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t ** 2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3)
    return c.reshape(-1, 2)


def _dist_to_polyline(Q: np.ndarray, L: np.ndarray) -> np.ndarray:
    """Distance of each point Q to the closed polyline L."""
    A, B = L, np.roll(L, -1, 0)
    AB = B - A
    den = (AB ** 2).sum(1) + 1e-12
    out = np.empty(len(Q))
    for i in range(0, len(Q), 500):
        q = Q[i:i + 500, None, :]
        t = np.clip(((q - A[None]) * AB[None]).sum(2) / den[None], 0, 1)
        d = np.hypot(*(q - (A[None] + t[..., None] * AB[None])).transpose(2, 0, 1))
        out[i:i + 500] = d.min(1)
    return out


def uniform(P: np.ndarray, step: float = 1.0) -> np.ndarray:
    """The closed curve P re-spaced evenly (about `step` apart), so turning is measured alike everywhere."""
    Q = np.vstack([P, P[:1]])
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(Q, axis=0).T))])
    m = max(20, int(s[-1] / step))
    t = np.linspace(0, s[-1], m, endpoint=False)
    return np.column_stack([np.interp(t, s, Q[:, 0]), np.interp(t, s, Q[:, 1])])


def resample(D: np.ndarray, n: int) -> np.ndarray:
    """n points by arc length, denser where the outline turns (capped), counter-clockwise."""
    m = len(D)
    Q = smooth_closed(D, 15) if m > 60 else D
    dd = np.diff(np.vstack([Q, Q[:1]]), axis=0)
    seg = np.hypot(dd[:, 0], dd[:, 1])
    th = np.unwrap(np.arctan2(dd[:, 1], dd[:, 0]))
    turn = np.abs(np.gradient(th))
    wgt = seg * (1 + 2.0 * np.minimum(turn / (turn.mean() + 1e-12), 4.0))
    cum = np.concatenate([[0], np.cumsum(wgt)])
    idx = (np.searchsorted(cum, np.linspace(0, cum[-1], n, endpoint=False), side="right") - 1) % m
    pts = D[idx]
    if _signed_area(pts) < 0:
        pts = pts[::-1]
    return pts


def _signed_area(P: np.ndarray) -> float:
    return 0.5 * float(np.dot(P[:, 0], np.roll(P[:, 1], -1)) - np.dot(P[:, 1], np.roll(P[:, 0], -1)))


# ---------------- whole trace ----------------
def trace(region: Region, *, width: float | None = None, height: float | None = None,
          units_per_px: float | None = None, units: str = "in", drawn_angle: float | str = 0,
          axis: list | None = None, seed: list[float] | None = None, mode: str = "outer", lines: str = "all",
          points: int = 60, hidden: dict | None = None) -> dict:
    """Trace the outline in `region`; sizes in `units` from width / height or units_per_px."""
    rgb = region.rgb
    a = ink_levels(rgb)
    seed_px = region.to_px(seed) if seed is not None else None
    bridge = None
    coverage = None
    if hidden:
        from .hidden import complete_hidden
        if seed_px is None:
            raise TraceError("hidden needs seed: a point inside the VISIBLE part of the shape.")
        S, thr, dil = find_shape(a, "enclosed", seed_px, "bold")
        O, _, _ = find_shape(a, "enclosed", region.to_px(hidden["behind"]), "bold")
        R, outliers = refine(S, a, thr, dil, "enclosed")
        through = np.array([region.to_px(p) for p in hidden["through"]])
        R, bridge, coverage = complete_hidden(a, thr, R, O, through, S, dil)
    else:
        comp, thr, dil = find_shape(a, mode, seed_px, lines)
        R, outliers = refine(comp, a, thr, dil, mode)
    R = uniform(R)

    V = np.column_stack([R[:, 0], -R[:, 1]])                # x right, y up (px)
    if axis is not None:
        p1, p2 = region.to_px(axis[0]), region.to_px(axis[1])
        if np.hypot(*(p2 - p1)) < 3:
            raise TraceError("The two axis points are the same point: give two points along the dimension line.")
        ang = norm_angle(math.degrees(math.atan2(-(p2[1] - p1[1]), p2[0] - p1[0])))
    elif isinstance(drawn_angle, str):
        ang = auto_angle(V)
    else:
        ang = norm_angle(drawn_angle)
    Vr = rotate(V, -ang)
    ex, ey = float(np.ptp(Vr[:, 0])), float(np.ptp(Vr[:, 1]))
    warnings: list[str] = []
    ratio = None
    if units_per_px is not None:
        sx = sy = units_per_px
    else:
        sx = width / ex if width else None
        sy = height / ey if height else None
        if sx and sy:
            ratio = (1 / sx) / (1 / sy)
            if abs(ratio - 1) > XY_WARN:
                warnings.append(f"x / y scales differ by {abs(ratio - 1) * 100:.1f} % (each axis was scaled to "
                                "its dimension): the dimensions may not both touch the outline, or the drawing is "
                                "not to scale. Pass only the dimension you trust.")
        sx = sx or sy
        sy = sy or sx
    mid = np.array([(Vr[:, 0].min() + Vr[:, 0].max()) / 2, (Vr[:, 1].min() + Vr[:, 1].max()) / 2])
    D = (Vr - mid) * np.array([sx, sy])
    pts = resample(D, points)
    curve = _closed_catmull_rom(pts)
    dense = D[:: max(1, len(D) // 1500)]
    dev = _dist_to_polyline(dense, curve)

    def to_px(P: np.ndarray) -> np.ndarray:
        Q = rotate(P / np.array([sx, sy]) + mid, ang)
        return np.column_stack([Q[:, 0], -Q[:, 1]])

    nd = 3 if units == "in" else 2
    size = [float(np.ptp(D[:, 0])), float(np.ptp(D[:, 1]))]
    fit_max = float(dev.max())
    if fit_max > 0.004 * max(size):
        warnings.append("The smooth curve through the points misses the trace by up to "
                        f"{fit_max:.{nd}f} {units}: pass more points (tight turns).")
    if outliers > 0.05 * len(R):
        warnings.append("Other lines touch or cross the outline in places: check the overlay there.")
    if coverage is not None and coverage < 0.15:
        warnings.append("The hidden line was hard to find: check the overlay; put the through points on the line.")
    res = {
        "points": [[round(float(x), nd), round(float(y), nd)] for x, y in pts],
        "size": [round(size[0], nd), round(size[1], nd)],
        "area": round(abs(_signed_area(D)), 1 if units == "in" else 0),
        "perimeter": round(float(np.hypot(*np.diff(np.vstack([D, D[:1]]), axis=0).T).sum()), nd - 1),
        "units": units,
        "px_per_unit": [round(1 / sx, 4), round(1 / sy, 4)],
        "drawn_angle_deg": round(ang, 2),
        "fit_mean": round(float(dev.mean()), nd),
        "fit_max": round(fit_max, nd),
        "settings": {"threshold": thr, "gap_closing_px": dil, "dpi": round(region.dpi, 1) if region.dpi else None,
                     "region_px": [int(rgb.shape[1]), int(rgb.shape[0])], "mode": "enclosed" if hidden else mode,
                     "lines": "bold" if hidden else lines},
        "warnings": warnings,
        "curve_px": to_px(curve),
        "points_px": to_px(pts),
    }
    if ratio is not None:
        res["xy_scale_ratio"] = round(ratio, 4)
    if bridge is not None:
        res["bridge_px"] = bridge
        res["hidden_coverage"] = round(float(coverage), 3)
    return res
