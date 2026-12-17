"""Drawing layout maths (no COM): fit-to-page scale, the free area beside the title block, view centres.

Sheet units are mm, origin bottom-left. Model size = (W along X, D along Y, H along Z). Third angle: FRONT shows
W x H, TOP (folded up) W x D above it, RIGHT (folded right) D x H beside it; the DIMETRIC sits in the corner right
of the top view and above the right view. A view's box on the sheet = geometry * scale + BORDER (Solid Edge adds
6.35 mm each side, gotchas G18).
"""
from __future__ import annotations

import math

BORDER = 12.7
GAP = 25.0                # room for dimensions between views
VIEWS = ("top", "front", "right", "dimetric")
DIMETRIC_SHARE = 0.6      # the dimetric gets a corner big enough for ~0.6x the orthographic scale
DIMETRIC_NUDGE = 0.5      # share of the way from its even slot to the area's top-right corner


def _ceil_2sig(r: float) -> float:
    e = math.floor(math.log10(r)) - 1
    n = math.ceil(r / 10 ** e - 1e-9)
    return n / 10 ** -e if e < 0 else n * 10 ** e


def _floor_2sig(r: float) -> float:
    e = math.floor(math.log10(r)) - 1
    n = math.floor(r / 10 ** e + 1e-9)
    return n / 10 ** -e if e < 0 else n * 10 ** e


def fit_scale(fit: float) -> float:
    """Scale to fit the page, readable: 1 : (1/fit rounded UP to 2 significant figures); fit >= 1 rounded down."""
    if fit <= 0:
        raise ValueError("Nothing fits: the free area is smaller than the view borders.")
    return _floor_2sig(fit) if fit >= 1 else 1 / _ceil_2sig(1 / fit)


def parse_scale(scale: str | float) -> float:
    """'1:8' -> 0.125, '2:1' -> 2.0, 0.125 -> 0.125."""
    if isinstance(scale, str):
        parts = scale.replace(" ", "").split(":")
        try:
            value = float(parts[0]) / float(parts[1]) if len(parts) == 2 else float(parts[0])
        except (ValueError, ZeroDivisionError):
            raise ValueError(f"Scale '{scale}' not understood: give '1:8' or a factor like 0.125.") from None
    else:
        value = float(scale)
    if not value > 0:
        raise ValueError(f"Scale must be positive, got {scale!r}.")
    return value


def scale_text(s: float | None) -> str | None:
    """0.1 -> '1:10', 2.0 -> '2:1'."""
    if not s:
        return None
    if s >= 1:
        n = round(s, 3)
        return f"{int(n) if n == int(n) else n}:1"
    n = round(1 / s, 3)
    return f"1:{int(n) if n == int(n) else n}"


Box = tuple[float, float, float, float]


def inset(area: Box, room: float) -> Box:
    """`area` shrunk by `room` on every side (never below a 10 % strip of it)."""
    x0, y0, x1, y1 = area
    rx = min(max(0.0, room), (x1 - x0) * 0.45)
    ry = min(max(0.0, room), (y1 - y0) * 0.45)
    return (x0 + rx, y0 + ry, x1 - rx, y1 - ry)


def free_area(sheet_w: float, sheet_h: float, title_boxes: list[Box], margin: float = 10.0) -> Box:
    """The sheet minus a margin, minus the title block (union of `title_boxes`): the largest strip beside it."""
    x0, y0, x1, y1 = margin, margin, sheet_w - margin, sheet_h - margin
    if not title_boxes:
        return (x0, y0, x1, y1)
    ux0 = min(b[0] for b in title_boxes)
    uy0 = min(b[1] for b in title_boxes)
    ux1 = max(b[2] for b in title_boxes)
    uy1 = max(b[3] for b in title_boxes)
    candidates = [(x0, y0, min(x1, ux0 - margin), y1), (max(x0, ux1 + margin), y0, x1, y1),
                  (x0, y0, x1, min(y1, uy0 - margin)), (x0, max(y0, uy1 + margin), x1, y1)]
    return max(candidates, key=lambda b: max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1]))


def _dimetric_span(W: float, D: float, H: float) -> tuple[float, float]:
    """Rough size of a TopFrontRight dimetric at scale 1 (explore/make_draft.py)."""
    return 0.94 * W + 0.47 * D, 0.97 * H + 0.35 * (W + D)


def _check_views(views: list[str]) -> set[str]:
    want = set(views)
    unknown = want - set(VIEWS)
    if unknown or not want:
        raise ValueError(f"views must be from {list(VIEWS)}, got {views}.")
    if want & {"top", "right"} and "front" not in want:
        raise ValueError("top and right are folded from the front view: include 'front'.")
    return want


def plan_views(size_mm: tuple[float, float, float], area: Box, views: list[str], scale: float | None = None,
               gap: float = GAP, border: float = BORDER) -> dict:
    """Scale + view centres (sheet mm). Without `scale` the orthographic block (and room for the dimetric) is fit
    to the area with fit_scale."""
    W, D, H = (max(float(v), 1e-6) for v in size_mm)
    want = _check_views(views)
    ax0, ay0, ax1, ay1 = area
    aw, ah = ax1 - ax0, ay1 - ay0
    dw, dh = _dimetric_span(W, D, H)
    has_dim = "dimetric" in want
    if "front" not in want:          # dimetric only: it gets the whole area
        s_d = scale or fit_scale(min((aw - border) / dw, (ah - border) / dh))
        return {"scale": s_d, "dimetric_scale": s_d, "centers": {"dimetric": ((ax0 + ax1) / 2, (ay0 + ay1) / 2)}}
    d_right = D if "right" in want else 0.0
    d_top = D if "top" in want else 0.0
    n_cols = 1 + bool(d_right)
    n_rows = 1 + bool(d_top)

    def fit(width: float, height: float, cols: int, rows: int) -> float:
        return min((aw - cols * border - (cols - 1) * gap) / width, (ah - rows * border - (rows - 1) * gap) / height)

    # dimetric in the top-right CORNER (right of the top view, above the right view) ...
    corner = fit(W + max(d_right, DIMETRIC_SHARE * dw if has_dim else 0.0),
                 H + max(d_top, DIMETRIC_SHARE * dh if has_dim else 0.0),
                 max(n_cols, 1 + has_dim), max(n_rows, 1 + has_dim))
    # ... or in its own COLUMN right of the right view (tall / long parts): the layout with the larger scale wins
    column = (fit(W + d_right + DIMETRIC_SHARE * dw, max(H + d_top, DIMETRIC_SHARE * dh), n_cols + 1, n_rows)
              if has_dim else 0.0)
    in_column = column > corner
    if scale is None:
        scale = fit_scale(max(corner, column))
    s = scale
    fw, fh = W * s + border, H * s + border
    rw, th = D * s + border, D * s + border
    s_d = None
    if has_dim:   # dimetric scale from the room left by the packed orthographic block
        if in_column:
            cw = aw - fw - gap - ((rw + gap) if d_right else 0.0)
            ch = ah
        else:
            cw, ch = aw - fw - gap, ah - fh - gap
        s_d = min(s, fit_scale(min((cw - border) / dw, (ch - border) / dh)))
    dmw, dmh = dw * (s_d or 0) + border, dh * (s_d or 0) + border

    # neat: spread the spare room evenly (margins = gaps between columns / rows, never below `gap`)
    if in_column:
        cols = [fw] + ([rw] if d_right else []) + [dmw]
        row2 = th if d_top else 0.0
    else:
        col2 = max(rw if d_right else 0.0, dmw if has_dim else 0.0)
        cols = [fw] + ([col2] if col2 else [])
        row2 = max(th if d_top else 0.0, dmh if has_dim else 0.0)
    xs = _spread(cols, ax0, ax1, gap)
    rows = [fh] + ([row2] if row2 else [])
    ys = _spread(rows, ay0, ay1, gap)
    fx0, fy0 = xs[0], ys[0]
    row2_y0 = ys[1] if len(ys) > 1 else fy0 + fh + gap
    centers: dict[str, tuple[float, float]] = {"front": (fx0 + fw / 2, fy0 + fh / 2)}
    if "top" in want:   # bottom of the second row, right above the front
        centers["top"] = (fx0 + fw / 2, row2_y0 + th / 2)
    if "right" in want:   # left of the second column, beside the front
        centers["right"] = (xs[1] + rw / 2, fy0 + fh / 2)
    if has_dim:
        if in_column:     # own column, centred on the page height (the block left of it is centred too)
            centers["dimetric"] = (xs[-1] + dmw / 2, (ay0 + ay1) / 2)
        else:             # corner: above the right view, bottom in line with the top view
            centers["dimetric"] = (xs[1] + dmw / 2, row2_y0 + dmh / 2)
        # then halfway toward the area's top-right corner (user 2026-12-08); its slot runs to that corner
        cx, cy = centers["dimetric"]
        centers["dimetric"] = (cx + max(0.0, (ax1 - dmw / 2 - cx) * DIMETRIC_NUDGE),
                               cy + max(0.0, (ay1 - dmh / 2 - cy) * DIMETRIC_NUDGE))
    return {"scale": s, "dimetric_scale": s_d, "centers": centers}


def _spread(sizes: list[float], lo: float, hi: float, gap: float) -> list[float]:
    """Start of each item along one axis, with equal room before, between and after them; the room between
    is never below `gap` (then the margins take what is left, centring the group)."""
    spare = hi - lo - sum(sizes)
    n = len(sizes)
    between = max(gap, spare / (n + 1)) if n > 1 else 0.0
    margin = max(0.0, (spare - (n - 1) * between) / 2)
    out, pos = [], lo + margin
    for size in sizes:
        out.append(pos)
        pos += size + between
    return out


def view_sizes(size_mm: tuple[float, float, float], plan: dict, border: float = BORDER) -> dict[str, tuple[float, float]]:
    """Expected box size (w, h) on the sheet of every planned view (the dimetric is an estimate)."""
    W, D, H = (float(v) for v in size_mm)
    s, s_d = plan["scale"], plan.get("dimetric_scale")
    dw, dh = _dimetric_span(W, D, H)
    full = {"front": (W * s, H * s), "top": (W * s, D * s), "right": (D * s, H * s),
            "dimetric": (dw * (s_d or s), dh * (s_d or s))}
    return {n: (w + border, h + border) for n, (w, h) in full.items() if n in plan["centers"]}


def view_boxes(size_mm: tuple[float, float, float], plan: dict) -> dict[str, Box]:
    """Planned boxes (x0, y0, x1, y1) on the sheet."""
    out = {}
    for n, (w, h) in view_sizes(size_mm, plan).items():
        cx, cy = plan["centers"][n]
        out[n] = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
    return out


def boxes_overlap(a: Box, b: Box) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def overlaps(boxes: list[Box]) -> bool:
    """True if any two boxes overlap (touching edges don't count)."""
    return any(boxes_overlap(a, b) for i, a in enumerate(boxes) for b in boxes[i + 1:])


def table_page_box(origin: tuple[float, float], width: float, height: float, anchor: int) -> Box:
    """Box of a table page on the sheet from its origin, size and the table's AnchorPoint (0 = top-left,
    1 = top-right, verified on a real template; anything else: a box covering every corner, to be safe)."""
    x, y = origin
    if anchor == 0:
        return (x, y - height, x + width, y)
    if anchor == 1:
        return (x - width, y - height, x, y)
    return (x - width, y - height, x + width, y + height)


def avoid(area: Box, obstacles: list[Box], margin: float = 10.0) -> Box:
    """Shrink `area` so it clears every obstacle in it (tables, notes on the working sheet): for each one, keep the
    largest of the four strips beside it."""
    a = tuple(area)
    for ob in obstacles:
        if not boxes_overlap(a, ob):
            continue
        x0, y0, x1, y1 = a
        candidates = [(x0, y0, min(x1, ob[0] - margin), y1), (max(x0, ob[2] + margin), y0, x1, y1),
                      (x0, y0, x1, min(y1, ob[1] - margin)), (x0, max(y0, ob[3] + margin), x1, y1)]
        a = max(candidates, key=lambda b: max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1]))
    return a


# ---- placing one more view (sections / details, 2026-12-09) -----------------------------------------------------
def _clear(box: Box, obstacles: list[Box], gap: float) -> bool:
    x0, y0, x1, y1 = box
    grown = (x0 - gap + 1e-9, y0 - gap + 1e-9, x1 + gap - 1e-9, y1 + gap - 1e-9)
    return not any(boxes_overlap(grown, ob) for ob in obstacles)


def find_spot(area: Box, obstacles: list[Box], size: tuple[float, float], near: tuple[float, float],
              gap: float = GAP, lock: tuple[str, float] | None = None) -> tuple[float, float] | None:
    """Centre of a `size` (w, h) box inside `area`, at least `gap` from every obstacle, nearest to `near`; None if
    nothing fits. Candidates: the box against the area's edges or `gap` beside an obstacle's edge. lock = ("x" or
    "y", value): the centre must sit on that line (a view aligned to its source)."""
    w, h = size
    ax0, ay0, ax1, ay1 = area
    xs = {ax0, ax1 - w} | {v for ob in obstacles for v in (ob[2] + gap, ob[0] - gap - w)}
    ys = {ay0, ay1 - h} | {v for ob in obstacles for v in (ob[3] + gap, ob[1] - gap - h)}
    if lock and lock[0] == "x":
        xs = {lock[1] - w / 2}
    elif lock and lock[0] == "y":
        ys = {lock[1] - h / 2}
    best = None
    for x in xs:
        for y in ys:
            if x < ax0 - 1e-9 or y < ay0 - 1e-9 or x + w > ax1 + 1e-9 or y + h > ay1 + 1e-9:
                continue
            if not _clear((x, y, x + w, y + h), obstacles, gap):
                continue
            c = (x + w / 2, y + h / 2)
            d = math.hypot(c[0] - near[0], c[1] - near[1])
            if best is None or d < best[0] - 1e-9:
                best = (d, c)
    return best[1] if best else None


def _shift(b: Box, dx: float, dy: float) -> Box:
    return (b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy)


def _outside(b: Box, area: Box) -> float:
    """How far a box sticks out of the area (sum over the four sides, mm)."""
    return (max(0.0, area[0] - b[0]) + max(0.0, area[1] - b[1]) + max(0.0, b[2] - area[2])
            + max(0.0, b[3] - area[3]))


def slide_plan(area: Box, group: dict[str, Box], fixed: list[Box], size: tuple[float, float],
               near: tuple[float, float], gap: float = GAP, lock: tuple[str, float] | None = None) -> dict | None:
    """Move the whole `group` of views (rigid, layout kept) toward an edge / corner of `area` so a `size` box fits.
    The smallest move that works wins; the group never lands on a `fixed` box and no view ends up further outside
    the area than it already was (a hand-placed view below / beside the area is never pushed off the paper or onto
    the title block). None: sliding can't make room."""
    boxes = list(group.values())
    ux0, uy0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    ux1, uy1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    dxs = sorted({area[0] - ux0, 0.0, area[2] - ux1}, key=abs)
    dys = sorted({area[1] - uy0, 0.0, area[3] - uy1}, key=abs)
    shifts = sorted(((dx, dy) for dx in dxs for dy in dys if (dx, dy) != (0.0, 0.0)),
                    key=lambda s: abs(s[0]) + abs(s[1]))
    for dx, dy in shifts:
        moved = [_shift(b, dx, dy) for b in boxes]
        if any(boxes_overlap(m, f) for m in moved for f in fixed):
            continue
        if any(_outside(m, area) > _outside(b, area) + 1e-6 for m, b in zip(moved, boxes)):
            continue
        moved_lock = (lock[0], lock[1] + (dx if lock[0] == "x" else dy)) if lock else None
        c = find_spot(area, moved + list(fixed), size, (near[0] + dx, near[1] + dy), gap, moved_lock)
        if c is not None:
            return {"dx": dx, "dy": dy, "center": c}
    return None


def shrink_steps(scale: float, floor: float) -> list[float]:
    """Smaller readable scales to try, largest first (10 % steps of `scale`), none below `floor`."""
    out: list[float] = []
    k = 0.9
    while k > 0.05:
        s = fit_scale(scale * k)
        if s < floor - 1e-12:
            break
        if s < scale - 1e-12 and (not out or s < out[-1] - 1e-12):
            out.append(s)
        k -= 0.1
    return out


def _bands(spans: dict[str, tuple[float, float]]) -> list[tuple[float, float, list[str]]]:
    """Views grouped into bands (columns along x / rows along y) whose spans overlap: (lo, hi, names)."""
    out: list[tuple[float, float, list[str]]] = []
    for n, (lo, hi) in sorted(spans.items(), key=lambda kv: kv[1][0]):
        if out and lo < out[-1][1]:
            blo, bhi, names = out[-1]
            out[-1] = (blo, max(bhi, hi), names + [n])
        else:
            out.append((lo, hi, [n]))
    return out


def _scale_axis(spans: dict[str, tuple[float, float]], start: float, f: float, border: float) -> dict[str, tuple[float, float]]:
    """New spans along one axis: each band (column / row) shrinks, the gaps between bands stay, views keep their
    place inside their band (aligned views stay aligned); the first band keeps its distance from `start`."""
    out: dict[str, tuple[float, float]] = {}
    pos, prev_hi = None, None
    for lo, hi, names in _bands(spans):
        new_lo = start + (lo - start) if pos is None else pos + (lo - prev_hi)
        for n in names:
            a, b = spans[n]
            w = (b - a - border) * f + border
            c = new_lo + border / 2 + ((a + b) / 2 - lo - border / 2) * f
            out[n] = (c - w / 2, c + w / 2)
        pos = new_lo + (hi - lo - border) * f + border
        prev_hi = hi
    return out


def scale_group(group: dict[str, Box], anchor: tuple[float, float], f: float, border: float = BORDER) -> dict[str, Box]:
    """Boxes after scaling the drawn geometry by `f`: every view shrinks, the GAPS between columns / rows of views
    stay (room for dimensions), aligned views stay aligned, the group stays put at `anchor` side (its corner)."""
    xs = _scale_axis({n: (b[0], b[2]) for n, b in group.items()}, anchor[0], f, border)
    ys = _scale_axis({n: (b[1], b[3]) for n, b in group.items()}, anchor[1], f, border)
    return {n: (xs[n][0], ys[n][0], xs[n][1], ys[n][1]) for n in group}


def cut_line(outline: Box, cut: str, at: float | None, overhang: float = 5.0) -> tuple[float, float, float, float]:
    """Section line across `outline` (sheet mm): 'vertical' at `at` mm from its left, 'horizontal' from its bottom
    (None = the middle), running `overhang` past both sides."""
    x0, y0, x1, y1 = outline
    if cut not in ("vertical", "horizontal"):
        raise ValueError(f"cut must be 'vertical' or 'horizontal', got {cut!r}.")
    span = (x1 - x0) if cut == "vertical" else (y1 - y0)
    pos = span / 2 if at is None else float(at)
    if not 0 < pos < span:
        raise ValueError(f"The cut position {pos:g} is outside the outline (0..{span:g} on the sheet).")
    if cut == "vertical":
        return (x0 + pos, y0 - overhang, x0 + pos, y1 + overhang)
    return (x0 - overhang, y0 + pos, x1 + overhang, y0 + pos)


def plan_room(area: Box, views: dict[str, tuple[Box, bool]], size: tuple[float, float], near: tuple[float, float],
              scale: float | None = None, gap: float = GAP, lock: tuple[str, str, float] | None = None) -> dict | None:
    """Where a new `size` view goes, and how existing views move first (user 2026-12-09: slide first, shrink only
    if it still doesn't fit). views = name -> (box, rescalable). Planned in full before anything is touched.
    Returns {"center", "shrink" (factor on the rescalable views' scale, 1.0 = none), "moves": name -> (new box,
    factor)}, only views that change; None when not even half the scale makes room. lock = ("x" / "y", view
    name, offset): the new view stays aligned with that view (its centre on that view's centre line + offset,
    wherever that view ends up)."""
    boxes = {n: b for n, (b, _) in views.items()}

    def lock_at(bx: dict[str, Box]) -> tuple[str, float] | None:
        if not lock:
            return None
        b = bx[lock[1]]
        return (lock[0], ((b[0] + b[2]) / 2 if lock[0] == "x" else (b[1] + b[3]) / 2) + lock[2])
    c = find_spot(area, list(boxes.values()), size, near, gap, lock_at(boxes))
    if c is not None:
        return {"center": c, "shrink": 1.0, "moves": {}}
    if boxes:
        sp = slide_plan(area, boxes, [], size, near, gap, lock_at(boxes))
        if sp is not None:
            return {"center": sp["center"], "shrink": 1.0,
                    "moves": {n: (_shift(b, sp["dx"], sp["dy"]), 1.0) for n, b in boxes.items()}}
    base = scale or 1.0
    resc = {n: b for n, (b, r) in views.items() if r}
    if not resc:
        return None
    for s in shrink_steps(base, base / 2):
        f = s / base
        scaled = scale_group(resc, (min(b[0] for b in resc.values()), min(b[1] for b in resc.values())), f)
        combined = {**boxes, **scaled}
        factor = {n: (f if n in scaled else 1.0) for n in combined}
        if overlaps(list(combined.values())):   # a shrunk view would land on a fixed one: a slide keeps that
            continue
        c = find_spot(area, list(combined.values()), size, near, gap, lock_at(combined))
        if c is not None:
            return {"center": c, "shrink": f,
                    "moves": {n: (b, factor[n]) for n, b in combined.items() if n in scaled}}
        sp = slide_plan(area, combined, [], size, near, gap, lock_at(combined))
        if sp is not None:
            return {"center": sp["center"], "shrink": f,
                    "moves": {n: (_shift(b, sp["dx"], sp["dy"]), factor[n]) for n, b in combined.items()}}
    return None
