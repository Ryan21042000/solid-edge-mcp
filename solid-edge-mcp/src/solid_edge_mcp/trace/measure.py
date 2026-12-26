"""measure_drawing: the lines, arcs and curves of one view of a PDF drawing in real units (called in a thread by tools/trace.py).

A drawing out of a CAD system keeps its lines as vectors: what no dimension says (a crown, a corner radius, how far a leg leans) can be
measured off them to about 0.01-0.03 in.
1. strokes(): every line of the page as points on the displayed page (points = 1/72 in, x right, y down).
2. find_scale(): the dimension texts and the lines they stand on give the view's scale, by vote.
3. chains(): curve pieces that run on into each other become one curve; as_arcs() writes it as straight lines and arcs.
4. crossings(): where the lines cross a given x or y - the height of a silhouette at any place."""
from __future__ import annotations

import ctypes
import math
import re
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

from . import TraceError
from .load import _pdf_page, _source, check_fracs, load_view
from .overlay import _font, _name, traces_dir
from .scale import parse_scale
from ..pdf import LOCK

JOIN = 0.35            # pt: ends this close belong together
STRAIGHT = 0.02        # pt: a curve that stays this close to its chord is a straight line
MOST_CURVES = 24       # curves written out, the longest first
MOST_LINES = 120       # places of straight lines in one list
PIECES = 4000          # curve pieces that are chained


# ---- the lines of the page -------------------------------------------------------
def _affine(o: Any) -> np.ndarray:
    m = o.get_matrix()
    a = np.array([[m.a, m.b, 0], [m.c, m.d, 0], [m.e, m.f, 1]])
    return a @ _affine(o.container) if getattr(o, "container", None) is not None else a


def _display(page: Any) -> tuple[np.ndarray, float, float]:
    """Page coordinates -> points on the page as it is shown (rotation, crop box), y down; and its size."""
    import pypdfium2.raw as c
    w, h = page.get_size()
    big = 10_000_000

    def at(x: float, y: float) -> list[float]:
        px, py = ctypes.c_int(), ctypes.c_int()
        c.FPDF_PageToDevice(page, 0, 0, big, big, 0, x, y, px, py)
        return [px.value * w / big, py.value * h / big]
    o, x, y = (np.array(at(*p)) for p in ((0, 0), (1000, 0), (0, 1000)))
    return np.array([[*((x - o) / 1000), 0], [*((y - o) / 1000), 0], [*o, 1]]), w, h


def _segments(raw: Any, m: np.ndarray) -> list[tuple[np.ndarray, bool]]:
    """The sub-paths of a path object, cut where a straight line and a curve meet: (points, straight)."""
    import pypdfium2.raw as c
    out: list[tuple[np.ndarray, bool]] = []
    cur, start, handles = None, None, []
    for i in range(c.FPDFPath_CountSegments(raw)):
        s = c.FPDFPath_GetPathSegment(raw, i)
        x, y = ctypes.c_float(), ctypes.c_float()
        c.FPDFPathSegment_GetPoint(s, x, y)
        p = (np.array([x.value, y.value, 1.0]) @ m)[:2]
        kind = c.FPDFPathSegment_GetType(s)
        if kind == c.FPDF_SEGMENT_MOVETO:
            cur, start, handles = p, p, []
        elif cur is None:
            continue
        elif kind == c.FPDF_SEGMENT_LINETO:
            out.append((np.array([cur, p]), True))
            cur = p
        else:
            handles.append(p)
            if len(handles) == 3:
                t = np.linspace(0, 1, 25)[:, None]
                q = (1 - t) ** 3 * cur + 3 * (1 - t) ** 2 * t * handles[0] + 3 * (1 - t) * t ** 2 * handles[1] + t ** 3 * handles[2]
                out.append((q, bool(_off_chord(q) < STRAIGHT)))
                cur, handles = p, []
        if c.FPDFPathSegment_GetClose(s) and start is not None and cur is not None:
            if np.linalg.norm(cur - start) > 1e-3:
                out.append((np.array([cur, start]), True))
            cur = start
    return [(q[[0, -1]] if flat else q, flat) for q, flat in out if np.linalg.norm(np.ptp(q, axis=0)) > 1e-3]


def _off_chord(p: np.ndarray) -> float:
    d = p[-1] - p[0]
    n = float(np.linalg.norm(d))
    return float("inf") if n < 1e-9 else float(np.abs((p[:, 0] - p[0, 0]) * d[1] - (p[:, 1] - p[0, 1]) * d[0]).max() / n)


def strokes(page: Any) -> list[dict]:
    """Every drawn line: points (display, pt), straight, look = (colour, width, dashed)."""
    import pypdfium2.raw as c
    show, _, _ = _display(page)
    out = []
    for o in page.get_objects(filter=[c.FPDF_PAGEOBJ_PATH]):
        fill, stroke = ctypes.c_int(), ctypes.c_int()
        c.FPDFPath_GetDrawMode(o.raw, fill, stroke)
        if not stroke.value:
            continue                                         # arrow heads, letters, hatches made of filled areas
        m = _affine(o)
        r, g, b, a = (ctypes.c_uint() for _ in range(4))
        c.FPDFPageObj_GetStrokeColor(o.raw, r, g, b, a)
        w = ctypes.c_float()
        c.FPDFPageObj_GetStrokeWidth(o.raw, w)
        look = ((r.value, g.value, b.value), round(w.value * math.sqrt(abs(np.linalg.det(m[:2, :2]))), 2),
                c.FPDFPageObj_GetDashCount(o.raw) > 0)
        out += [{"p": p, "straight": s, "look": look} for p, s in _segments(o.raw, m @ show)]
    return out


# ---- the scale -------------------------------------------------------------------
_NUMBER = re.compile(r"""^[\[(]?\s*(?:(\d+)\s*'\s*-?\s*)?(?:(\d+(?:\.\d+)?|\.\d+)(?:\s*[- ]\s*(\d+)\s*/\s*(\d+))?|(\d+)\s*/\s*(\d+))?\s*
                         (?:"|''|”|in\.?|mm)?\s*[\])]?$""", re.X)


def number_in(text: str) -> float | None:
    """The length in a dimension text (22.500, 3-1/2", 2'-6"); None for radii, diameters, angles, words."""
    m = _NUMBER.match(text.strip())
    if not m or not any(m.groups()):
        return None
    ft, whole, a, b, c, d = m.groups()
    v = float(ft or 0) * 12 + float(whole or 0)
    for p, q in ((a, b), (c, d)):
        if p and float(q):
            v += float(p) / float(q)
    return v or None


def texts(page: Any) -> list[tuple[str, np.ndarray]]:
    """Texts with their box on the displayed page [x0, y0, x1, y1] (pt)."""
    show, _, _ = _display(page)
    tp = page.get_textpage()
    out = []
    for i in range(tp.count_rects()):
        l, b, r, t = tp.get_rect(i)
        q = np.array([[l, b, 1], [r, t, 1]]) @ show
        out.append((tp.get_text_bounded(l, b, r, t).strip(), np.r_[q[:, :2].min(0), q[:, :2].max(0)]))
    return out


def dimension_look(ins: list[dict], words: list[tuple[str, np.ndarray]]) -> tuple | None:
    """The line type that the dimension texts stand on."""
    flat = [s for s in ins if s["straight"] and np.abs(s["p"][-1] - s["p"][0]).min() < 0.1]
    seg = np.array([[*s["p"][0], *s["p"][-1]] for s in flat]).reshape(-1, 4)
    votes: Counter = Counter()
    for text, box in words:
        if number_in(text) is None or not len(seg):
            continue
        size = min(box[2] - box[0], box[3] - box[1])
        mid, lo, hi = (box[:2] + box[2:]) / 2, np.minimum(seg[:, :2], seg[:, 2:]), np.maximum(seg[:, :2], seg[:, 2:])
        for ax in (0, 1):                                    # a line at the height of the text that ends close to it
            o = 1 - ax
            near = (hi[:, o] - lo[:, o] < 0.1) & (np.abs(lo[:, o] - mid[o]) < size) & (hi[:, ax] - lo[:, ax] > 2) \
                & (lo[:, ax] < box[ax + 2] + size) & (hi[:, ax] > box[ax] - size)
            votes.update({flat[k]["look"] for k in np.flatnonzero(near)})
    return votes.most_common(1)[0][0] if votes else None


def find_scale(lines: list[np.ndarray], words: list[tuple[str, np.ndarray]], sheet: list[float] = ()) -> tuple[float, list[float]] | None:
    """Points per real unit, and the dimensions that agree. Each dimension votes for the distances between the ends of the lines it
    stands on, where a line across meets them (an extension line, or the part itself); the right scale is the one most dimensions
    share. sheet: scales written on the sheet, as points per unit: with one of them a single dimension is enough."""
    seg = np.array([[*p[0], *p[-1]] for p in lines]).reshape(-1, 4)
    if not len(seg):
        return None
    votes = []                                               # (log of points per unit, value, distance)
    for text, box in words:
        v = number_in(text)
        if v is None:
            continue
        for ax in (0, 1):                                    # along x, along y
            o = 1 - ax
            size = min(box[2] - box[0], box[3] - box[1])
            mid = (box[:2] + box[2:]) / 2
            flat = np.abs(seg[:, o] - seg[:, o + 2]) < 0.1
            on = seg[flat & (np.abs(seg[:, o] - mid[o]) < 1.2 * size)]
            for level in {round(float(q), 1) for q in on[:, o]}:
                mine = on[np.abs(on[:, o] - level) < 0.15]
                tips = np.unique(np.round(mine[:, [ax, ax + 2]].ravel(), 1))
                across = seg[(np.abs(seg[:, ax] - seg[:, ax + 2]) < 0.1) & (np.minimum(seg[:, o], seg[:, o + 2]) < level + 0.5)
                             & (np.maximum(seg[:, o], seg[:, o + 2]) > level - 0.5)][:, ax]
                tips = [x for x in tips if len(across) and np.abs(across - x).min() < 0.4]
                for p in [x for x in tips if x < mid[ax] + size][-3:]:
                    for q in [x for x in tips if x > mid[ax] - size][:3]:
                        if q - p > 3:
                            votes.append((math.log((q - p) / v), v, q - p))
    if not votes:
        return None
    votes.sort()
    x = np.array([q[0] for q in votes])
    best: tuple = (0, 0)
    for i in range(len(x)):
        j = int(np.searchsorted(x, x[i] + 0.005, "right"))
        n = len({q[1] for q in votes[i:j]})                  # different values: five times the same one is one witness
        n += 1.5 * any(x[i] - 0.003 < math.log(s) < x[i] + 0.008 for s in sheet)
        if (n, j - i) > best[:2]:
            best = (n, j - i, i, j)
    if best[0] < 2:
        return None
    mine = votes[best[2]:best[3]]
    return float(sum(q[2] for q in mine) / sum(q[1] for q in mine)), sorted({q[1] for q in mine}, reverse=True)


# ---- curves ----------------------------------------------------------------------
def _ends(p: np.ndarray) -> list[tuple[np.ndarray, np.ndarray]]:
    """Both ends of a polyline with the direction it runs out in."""
    out = []
    for q in (p[::-1], p):
        i = len(q) - 2
        while i > 0 and np.linalg.norm(q[-1] - q[i]) < 0.5:
            i -= 1
        v = q[-1] - q[i]
        out.append((q[-1], v / max(float(np.linalg.norm(v)), 1e-12)))
    return out


def chains(pieces: list[np.ndarray], gap: float = JOIN, turn: float = 25.0) -> list[np.ndarray]:
    """Pieces that run on into each other: ends within `gap`, each joined to its straightest neighbour, up to `turn` degrees; and round
    a corner where only two ends meet. Double lines count once."""
    seen, ps = set(), []
    for p in pieces:
        a, b, c = (tuple(np.round(q, 1)) for q in (p[0], p[-1], p.mean(0)))
        if (a, b, c) not in seen and (b, a, c) not in seen:
            seen.add((a, b, c))
            ps.append(p)
    tips = [(*e, i, k) for i, p in enumerate(ps) for k, e in enumerate(_ends(p))]
    grid = defaultdict(list)
    for n, (at, *_x) in enumerate(tips):
        grid[tuple(np.floor(at / gap).astype(int))].append(n)
    pairs, corners, others = [], [], Counter()
    for n, (at, d, i, _k) in enumerate(tips):
        cx, cy = np.floor(at / gap).astype(int)
        for m in (m for ax in (-1, 0, 1) for ay in (-1, 0, 1) for m in grid.get((cx + ax, cy + ay), ())):
            if m > n and (tips[m][2] != i or len(ps[i]) > 6):
                far = float(np.linalg.norm(tips[m][0] - at))
                bend = math.degrees(math.acos(float(np.clip(-(d @ tips[m][1]), -1, 1))))
                if far <= gap:
                    others.update((n, m))
                    (pairs if bend < turn else corners).append((bend + 10 * far, n, m))
    mate: dict[int, int] = {}
    for _, n, m in sorted(pairs) + [q for q in sorted(corners) if others[q[1]] == others[q[2]] == 1]:
        if n not in mate and m not in mate:
            mate[n], mate[m] = m, n
    out, used = [], set()
    first = [n for n in range(len(tips)) if n not in mate] + list(range(len(tips)))   # open ends first, then the rings
    for n in first:
        if tips[n][2] in used:
            continue
        run: list[np.ndarray] = []
        while n is not None and tips[n][2] not in used:
            i, k = tips[n][2], tips[n][3]
            used.add(i)
            q = ps[i] if k == 0 else ps[i][::-1]             # k = the end it is entered at
            run.append(q if not run else q[1:])
            n = mate.get(2 * i + 1 - k)
        out.append(np.concatenate(run))
    return out


def _bulge(p: np.ndarray) -> float:
    """The arc from the first to the last point that fits the points between them: tan(angle / 4), + = counter-clockwise (y up)."""
    u, v = p[1:-1] - p[0], p[-1] - p[1:-1]
    w = np.minimum(np.linalg.norm(u, axis=1), np.linalg.norm(v, axis=1))
    ok = w > 1e-9
    if not ok.any():
        return 0.0
    half = np.arctan2(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0], (u * v).sum(1))[ok]
    return math.tan(float(np.average(half, weights=w[ok])) / 2)


def _miss(p: np.ndarray, b: float) -> float:
    """How far the points are from the arc with bulge b between the first and the last."""
    if abs(b) < 1e-6:
        return _off_chord(p)
    d = p[-1] - p[0]
    c = (p[0] + p[-1]) / 2 + np.array([-d[1], d[0]]) * (1 - b * b) / (4 * b)
    r = float(np.linalg.norm(p[0] - c))
    return float(np.abs(np.linalg.norm(p - c, axis=1) - r).max())


def _fit(q: np.ndarray, tol: float) -> tuple[float, float] | None:
    """(bulge, miss) of the line, else the arc, that q lies on within tol."""
    for b in (0.0, _bulge(q)):
        if abs(b) < 1.05 and (m := _miss(q, b)) <= tol:
            return b, m
    return None


def as_arcs(p: np.ndarray, tol: float, settle: bool = True) -> tuple[list[list[float]], float]:
    """A curve as corners [x, y, bulge of the way to the next one] with every point within tol; and the worst miss."""
    at, i, n = [0], 0, len(p)
    while i < n - 1:
        good, step = i + 1, 1
        while good < n - 1:                                  # as far as one line or arc reaches: double the step, then halve it
            k = min(good + step, n - 1)
            if _fit(p[i:k + 1], tol):
                good, step = k, step * 2
            elif step > 1:
                step = max(step // 4, 1)
            else:
                break
        at.append(good)
        i = good
    if settle:                                               # the first run goes on past the end of a line as far as tol allows: each
        for _ in range(3):                                   # corner moves to where the pieces on both sides fit best
            for c in range(1, len(at) - 1):
                lo, hi = at[c - 1] + 1, at[c + 1] - 1
                best = None
                for grid in (range(lo, hi + 1, max(1, (hi - lo) // 24)), None):
                    grid = grid or range(max(lo, best[1] - (hi - lo) // 24), min(hi, best[1] + (hi - lo) // 24) + 1)
                    for k in grid:
                        fits = [_fit(p[at[c - 1]:k + 1], tol), _fit(p[k:at[c + 1] + 1], tol)]
                        if all(fits) and (best is None or max(m for _, m in fits) < best[0] - 1e-9):
                            best = (max(m for _, m in fits), k)
                    if best is None:
                        break
                if best:
                    at[c] = best[1]
    fits = [_fit(p[a:b + 1], tol) or (0.0, 0.0) for a, b in zip(at, at[1:])]
    out = [[float(p[a, 0]), float(p[a, 1]), b] for a, (b, _) in zip(at, fits)] + [[float(p[-1, 0]), float(p[-1, 1])]]
    return out, max(m for _, m in fits)


def evenly(p: np.ndarray, n: int) -> np.ndarray:
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    t = np.linspace(0, s[-1], n)
    return np.stack([np.interp(t, s, p[:, k]) for k in (0, 1)], 1)


# ---- straight lines, crossings ---------------------------------------------------
def _merged(iv: list[tuple[float, float]], gap: float) -> list[list[float]]:
    out: list[list[float]] = []
    for a, b in sorted(iv):
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def straights(lines: list[tuple[np.ndarray, str]], tol: float, gap: dict[str, float], least: float) -> tuple[dict, dict, list]:
    """{x: {class: [[from, to], ...]}} for upright lines, {y: ...} for level ones, and the slanted ones."""
    up, level, slant = defaultdict(list), defaultdict(list), []
    for p, cl in lines:
        d = np.abs(p[-1] - p[0])
        if d.max() < least:
            continue
        if d[0] <= tol:
            up[round(float(p[:, 0].mean()) / tol) * tol, cl].append(tuple(sorted(p[[0, -1], 1])))
        elif d[1] <= tol:
            level[round(float(p[:, 1].mean()) / tol) * tol, cl].append(tuple(sorted(p[[0, -1], 0])))
        else:
            slant.append((p, cl))
    out = []
    for table in (up, level):
        t: dict[float, dict[str, list]] = {}
        for (at, cl), iv in sorted(table.items()):
            m = [q for q in _merged(iv, gap[cl]) if q[1] - q[0] >= least]
            if m:
                t.setdefault(at, {})[cl] = m
        out.append(t)
    return out[0], out[1], slant


def crossings(lines: list[tuple[np.ndarray, str]], axis: int, at: float) -> dict[str, list[float]]:
    """Where the lines of each class cross x = at (axis 0; gives y) or y = at (axis 1; gives x)."""
    got = defaultdict(set)
    for p, cl in lines:
        a, b = p[:-1], p[1:]
        lo, hi = np.minimum(a[:, axis], b[:, axis]), np.maximum(a[:, axis], b[:, axis])
        for k in np.flatnonzero((lo <= at) & (hi >= at) & (hi - lo > 1e-9)):
            t = (at - a[k, axis]) / (b[k, axis] - a[k, axis])
            got[cl].add(round(float(a[k, 1 - axis] + t * (b[k, 1 - axis] - a[k, 1 - axis])), 3))
    out = {}
    for cl in sorted(got):
        v = sorted(got[cl])
        out[cl] = [x for i, x in enumerate(v) if not i or x - v[i - 1] > 0.0015]
    return out


# ---- the whole call --------------------------------------------------------------
COLOURS = {(0, 0, 0): "black", (255, 0, 0): "red", (0, 0, 255): "blue", (0, 255, 0): "green", (255, 255, 255): "white"}


def _look(k: tuple) -> str:
    rgb, w, dashed = k
    name = COLOURS.get(rgb) or ("grey" if max(rgb) - min(rgb) < 12 else "rgb " + "/".join(map(str, rgb)))
    return f"{name} {w} pt{' dashed' if dashed else ''}"


def run(source: str, page: int = 1, region: list[float] | None = None, scale: str | None = None, width: float | None = None,
        height: float | None = None, units: str = "in", zero: str = "center bottom", lines: list[str] | None = None,
        at_x: list[float] | None = None, at_y: list[float] | None = None, tolerance: float | None = None, points: int = 0,
        out_dir: str | Path | None = None) -> tuple[Path, dict]:
    """-> (picture, result). See the tool's description for the arguments."""
    t0 = time.perf_counter()
    if units not in ("in", "mm"):
        raise TraceError('units must be "in" or "mm".')
    if region is None:
        raise TraceError("Give the region: [left, top, right, bottom] page fractions (0-1) around ONE view. trace_outline(source, page) "
                         "shows the page with a grid to read them from.")
    if scale is not None and (width or height):
        raise TraceError("Pass scale OR width / height, not both.")
    if points and not 3 <= points <= 200:
        raise TraceError("points must be 3 to 200.")
    want = zero.lower().replace("centre", "center").split()
    if len(want) != 2 or want[0] not in ("left", "center", "right") or want[1] not in ("bottom", "center", "top"):
        raise TraceError('zero must be "left" / "center" / "right" and "bottom" / "center" / "top", like "center bottom".')
    path = _source(source)
    if path.suffix.lower() != ".pdf":
        raise TraceError("measure_drawing reads the lines of a PDF; a picture has none: trace_outline follows an outline in a picture.")
    l, t, r, b = check_fracs(region)
    with LOCK:
        doc, pg, _n = _pdf_page(path, page)
        try:
            w, h = pg.get_size()
            every, words = strokes(pg), texts(pg)
        finally:
            doc.close()
    lo, hi = np.array([l * w, t * h]) - 0.5, np.array([r * w, b * h]) + 0.5
    ins = [s for s in every if (s["p"].min(0) >= lo).all() and (s["p"].max(0) <= hi).all()]
    if not ins:
        raise TraceError("No lines in this region" + (" (the whole page has none: a scan? trace_outline follows an outline in a picture)." if not
                         every else ": a line counts when it lies inside the region completely; make it a little larger."))
    total: Counter = Counter()
    for s in ins:
        total[s["look"]] += float(np.linalg.norm(np.diff(s["p"], axis=0), axis=1).sum())
    looks = [k for k, _ in total.most_common(12)]
    names = {k: chr(65 + i) for i, k in enumerate(sorted(looks, key=lambda k: (k[2], -k[1], -total[k])))}
    if lines:
        bad = [x for x in lines if x not in names.values()]
        if bad:
            raise TraceError(f"No line type {bad}: this region has " + ", ".join(f"{v} = {_look(k)}" for k, v in names.items()))
    body = [k for k in names if not k[2] and k[0] != (255, 255, 255)] or list(names)
    chosen = [k for k in names if names[k] in lines] if lines else body[:1]
    if not lines:                                            # the object: the widest solid line that is a fair part of the drawing
        most = max(total[k] for k in body)
        chosen = [next(k for k in body if total[k] > 0.08 * most)]
    frame = np.concatenate([s["p"] for s in ins if s["look"] in chosen])
    a, c = frame.min(0), frame.max(0)

    info: dict[str, Any] = {"source": source, "page": page, "region": [l, t, r, b], "units": units}
    per = None                                               # points per real unit
    if scale is not None:
        per = 72 / parse_scale(scale) / (25.4 if units == "mm" else 1)
        info["scale"] = scale
    elif width or height:
        got = [(c[k] - a[k]) / v for k, v in enumerate((width, height)) if v]
        per = float(np.mean(got))
        if len(got) == 2 and abs(got[0] / got[1] - 1) > 0.005:
            info["warning"] = (f"width and height give scales {abs(got[0] / got[1] - 1) * 100:.1f} % apart: does the outline (line types "
                               f"{[names[k] for k in chosen]}) end where these dimensions do? Pass the one you trust.")
        info["scale"] = "from width / height"
    else:
        near = [q for q in words if (q[1][:2] >= lo).all() and (q[1][2:] <= hi).all()]
        said = {m for q, _box in words for m in re.findall(r"(?<![\d:])1\s*:\s*(\d+(?:\.\d+)?)(?![\d:])", q)}
        sheet = [72 / float(m) / (25.4 if units == "mm" else 1) for m in said if float(m)]
        found = find_scale([s["p"] for s in ins if s["straight"]], near, sheet)
        if found is None:
            raise TraceError("The dimensions in this region don't give a scale (too few, or drawn as lines). Pass width and / or height = the "
                             "real size of the outline, or scale (\"1:8\").")
        per = found[0]
        info["scale"] = f"found: 1:{72 / per / (25.4 if units == 'mm' else 1):.4g}"
        info["dimensions_that_agree"] = found[1]
        if len(found[1]) < 3 and not any(abs(per / s - 1) < 0.008 for s in sheet):
            info["warning"] = "few dimensions agree on this scale: compare a size you know with `outline` before you use the numbers"
    org = np.array([{"left": a[0], "center": (a[0] + c[0]) / 2, "right": c[0]}[want[0]],
                    {"top": a[1], "center": (a[1] + c[1]) / 2, "bottom": c[1]}[want[1]]])

    def real(p: np.ndarray) -> np.ndarray:
        return (p - org) * [1, -1] / per
    nd = 3 if units == "in" else 2
    rnd = lambda q: [round(float(v), nd) + 0.0 for v in q]   # noqa: E731
    dims = None if lines else dimension_look(ins, words)
    dims = None if dims in chosen else dims
    keep = [s for s in ins if s["look"] in names and s["look"] != dims and (not lines or s["look"] in chosen)]
    use = [(real(s["p"]), names[s["look"]]) for s in keep]
    unit = 1.0 if units == "in" else 25.4
    tol = tolerance or 0.01 * unit
    cut = {names[k]: (0.12 * 72 if k[2] else JOIN) / per for k in names}

    curved, straight, done = [], [], set()
    for cl in sorted({names[s["look"]] for s in keep}):      # a hidden line on top of a visible one: the visible one counts
        parts = []
        for s in keep:
            ends = tuple(sorted(tuple(np.round(q, 1)) for q in s["p"][[0, -1]])) + tuple(np.round(s["p"].mean(0), 1))
            if names[s["look"]] == cl and ends not in done:
                done.add(ends)
                parts.append(s["p"])
        if len(parts) > PIECES:
            info["note"] = f"line type {cl} has {len(parts)} pieces: only the {PIECES} longest are read (make the region smaller)"
            parts = sorted(parts, key=lambda p: -np.linalg.norm(np.ptp(p, axis=0)))[:PIECES]
        for p in chains(parts):
            bent = len(p) > 2 and _off_chord(p) > 2 * STRAIGHT
            if bent and any(len(v) > 2 and v[2] for v in as_arcs(p, tol * per, False)[0]):
                curved.append((p, cl))
                d = np.linalg.norm(np.diff(p, axis=0), axis=1)
                straight += [(p[k:k + 2], cl) for k in np.flatnonzero(d > max(0.25 * unit * per, 4 * np.median(d)))]
            else:
                straight += [(p[k:k + 2], cl) for k in range(len(p) - 1)] if bent else [(p[[0, -1]], cl)]
    size = lambda p: float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum()) / per   # noqa: E731
    curved.sort(key=lambda q: -size(q[0]))
    shown = [(p, cl) for p, cl in curved if size(p) > 0.1 * unit][:MOST_CURVES]
    out_curves = []
    for i, (p, cl) in enumerate(shown):
        q = real(p)
        closed = bool(np.linalg.norm(q[0] - q[-1]) < 2 * JOIN / per)
        if closed and np.sum(q[:-1, 0] * q[1:, 1] - q[1:, 0] * q[:-1, 1]) < 0 or not closed and q[0, 0] > q[-1, 0]:
            q = q[::-1]                                      # closed: counter-clockwise; open: from left to right
        one: dict[str, Any] = {"id": f"c{i + 1}", "type": cl, "length": round(size(p), nd), "box": [rnd(q.min(0)), rnd(q.max(0))]}
        arcs, miss = as_arcs(q, tol)
        if closed:
            one["closed"] = True
            arcs = arcs[:-1]
        hit = _round(q)
        if hit is not None:
            one["center"], one["radius"] = rnd(hit[0]), round(hit[1], nd)
        if points:
            one["points"] = [rnd(v) for v in evenly(q, points)]
        elif len(arcs) <= 40:
            one["arcs"] = [[*rnd(v[:2]), *([round(v[2], 5)] if len(v) > 2 and v[2] else [])] for v in arcs]
            one["off_by"] = round(miss, 4)
        else:
            one["points"] = [rnd(v) for v in evenly(q, 40)]
        out_curves.append(one)

    up, level, slant = straights([(real(p), cl) for p, cl in straight], 0.004 * unit, cut, 0.04 * unit)

    def table(t: dict) -> dict:
        big = sorted(t, key=lambda at: -max(q[1] - q[0] for iv in t[at].values() for q in iv))[:MOST_LINES]
        return {f"{at:.{nd}f}": " ".join(f"{cl}[" + ", ".join(f"{q[0]:.{nd}f}..{q[1]:.{nd}f}" for q in iv[:8]) + (f", +{len(iv) - 8}" if
                len(iv) > 8 else "") + "]" for cl, iv in t[at].items()) for at in sorted(big)}
    size_now = real(np.array([a, c]))
    info.update(line_types={v: _look(k) + (" = outline" if k in chosen else " = dimensions, left out" if k == dims else "") for k, v in sorted(names.items(), key=lambda x: x[1])},
                outline=[round(float(abs(v)), nd) for v in size_now[1] - size_now[0]], zero=" ".join(want))
    if at_x or at_y:
        info["at_x"] = {str(v): crossings(use, 0, float(v)) for v in at_x or []}
        info["at_y"] = {str(v): crossings(use, 1, float(v)) for v in at_y or []}
    if not (at_x or at_y) or points:
        info["curves"] = out_curves
        if len(curved) > len(shown):
            info["curves_not_shown"] = len(curved) - len(shown)
    if not (at_x or at_y):
        info["upright_lines"], info["level_lines"] = table(up), table(level)
        far = sorted(slant, key=lambda q: -np.linalg.norm(q[0][-1] - q[0][0]))
        info["slanted_lines"] = [{"type": cl, "from": rnd(s[0]), "to": rnd(s[-1]), "angle": round(math.degrees(math.atan2(
            s[-1, 1] - s[0, 1], s[-1, 0] - s[0, 0])), 2)} for s, cl in ((q if q[0, 0] <= q[-1, 0] else q[::-1], cl) for q, cl in far[:40])
            if np.linalg.norm(s[-1] - s[0]) >= 0.04 * unit]
        if len(far) > 40:
            info["slanted_not_shown"] = len(far) - 40
    pic = _picture(source, page, [l, t, r, b], shown, org, per, at_x or [], at_y or [], out_dir)
    info["picture"] = str(pic)
    info["elapsed_s"] = round(time.perf_counter() - t0, 2)
    return pic, info


def _round(q: np.ndarray) -> tuple[np.ndarray, float] | None:
    """Centre and radius, when all points lie on one circle."""
    m = q.mean(0)
    p = q - m
    s = np.linalg.lstsq(np.c_[2 * p, np.ones(len(p))], (p ** 2).sum(1), rcond=None)[0]
    r = math.sqrt(max(s[2] + s[0] ** 2 + s[1] ** 2, 0))
    return (s[:2] + m, r) if np.abs(np.linalg.norm(p - s[:2], axis=1) - r).max() < 0.001 * r + 1e-3 else None


def _picture(source: str, page: int, region: list[float], shown: list, org: np.ndarray, per: float, at_x: list, at_y: list,
             out_dir: Any) -> Path:
    """The view with a ruler in real units, the numbered curves in red and the asked positions in blue."""
    reg = load_view(source, page, region)
    img = Image.fromarray(reg.rgb).convert("RGB")
    wide, high = img.size
    f = reg.dpi / 72
    dr, font = ImageDraw.Draw(img), _font(17)
    px = lambda p: (p[0] * f - reg.origin[0], p[1] * f - reg.origin[1])   # noqa: E731  display points -> pixels
    span = max(wide, high) / f / per
    step = next(s for k in range(-3, 6) for s in (10.0 ** k, 2 * 10.0 ** k, 5 * 10.0 ** k) if span / s <= 14)
    for ax, n in ((0, wide), (1, high)):
        s = 1 if ax == 0 else -1
        ends = sorted((((v + reg.origin[ax]) / f - org[ax]) * s / per) for v in (0, n))
        for k in range(math.ceil(ends[0] / step), math.floor(ends[1] / step) + 1):
            v = (org[ax] + s * k * step * per) * f - reg.origin[ax]
            dr.line([(v, 0), (v, high)] if ax == 0 else [(0, v), (wide, v)], fill=(170, 200, 255) if k else (90, 140, 255), width=1)
            dr.text((v + 3, 2) if ax == 0 else (3, v + 2), f"{k * step:g}", fill=(0, 70, 220), font=font)
    for v in at_x:
        x = px((org[0] + v * per, 0))[0]
        dr.line([(x, 0), (x, high)], fill=(0, 0, 255), width=2)
    for v in at_y:
        y = px((0, org[1] - v * per))[1]
        dr.line([(0, y), (wide, y)], fill=(0, 0, 255), width=2)
    for i, (p, _cl) in enumerate(shown):
        q = [px(v) for v in p]
        dr.line(q, fill=(255, 0, 0), width=2)
        x, y = q[len(q) // 2]
        dr.text((x + 4, y - 18), f"c{i + 1}", fill=(200, 0, 0), font=font, stroke_width=2, stroke_fill=(255, 255, 255))
    path = traces_dir(out_dir) / _name("measure")
    img.save(path)
    return path
