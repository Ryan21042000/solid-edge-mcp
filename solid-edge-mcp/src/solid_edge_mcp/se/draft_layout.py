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
    fx0, fy0 = ax0, ay0
    centers: dict[str, tuple[float, float]] = {"front": (fx0 + fw / 2, fy0 + fh / 2)}
    if "top" in want:
        centers["top"] = (fx0 + fw / 2, fy0 + fh + gap + (D * s + border) / 2)
    if "right" in want:
        centers["right"] = (fx0 + fw + gap + (D * s + border) / 2, fy0 + fh / 2)
    s_d = None
    if has_dim:
        if in_column:
            cx0 = fx0 + fw + gap + ((D * s + border + gap) if d_right else 0.0)
            cy0 = ay0
        else:
            cx0, cy0 = fx0 + fw + gap, fy0 + fh + gap
        cw, ch = ax1 - cx0, ay1 - cy0
        s_d = min(s, fit_scale(min((cw - border) / dw, (ch - border) / dh)))
        centers["dimetric"] = (cx0 + cw / 2, cy0 + ch / 2)
    return {"scale": s, "dimetric_scale": s_d, "centers": centers}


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
