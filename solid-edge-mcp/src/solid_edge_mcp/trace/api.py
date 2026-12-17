"""trace_outline: argument checks, preview or trace, picture, result (called in a thread by tools/trace.py)."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from . import TraceError
from .load import load_region, load_view
from .outline import trace
from .overlay import save_overlay, save_preview
from .scale import parse_scale


def _point(v: Any, what: str) -> list[float]:
    try:
        x, y = (float(c) for c in v)
    except (TypeError, ValueError):
        raise TraceError(f"{what} must be [x, y] page fractions (0-1).") from None
    if not (-0.05 <= x <= 1.05 and -0.05 <= y <= 1.05):
        raise TraceError(f"{what} must be [x, y] page FRACTIONS (0-1), not pixels or inches.")
    return [x, y]


def run(source: str, page: int = 1, region: list[float] | None = None, width: float | None = None,
        height: float | None = None, scale: str | None = None, units: str = "in",
        drawn_angle: float | str = 0, axis: list | None = None, seed: list[float] | None = None,
        mode: str = "outer", lines: str = "all", hidden: dict | None = None, points: int = 60,
        preview: bool = False, out_dir: str | Path | None = None) -> tuple[Path, dict]:
    """-> (picture path, result). See the tool's description for the arguments."""
    t0 = time.perf_counter()
    if units not in ("in", "mm"):
        raise TraceError('units must be "in" or "mm".')
    if region is None or preview:
        reg = load_view(source, page, region)
        path, step = save_preview(reg, zoom=region is not None, out_dir=out_dir)
        info: dict[str, Any] = {"preview": True, "source": source, "page": page, "page_count": reg.page_count,
                                "region": list(reg.fracs) if region is not None else None,
                                "grid_step": step, "image_path": str(path)}
        if reg.page_size_in:
            info["page_size_in"] = [round(reg.page_size_in[0], 2), round(reg.page_size_in[1], 2)]
        info["next"] = ("Read a box just around the outline off the grid (page fractions, top-left 0, 0), then "
                        "trace_outline(source, page, region=[left, top, right, bottom], width / height = the drawn "
                        "overall dimensions). preview=true with a region zooms in to place seed / axis / hidden "
                        "points.")
        info["elapsed_s"] = round(time.perf_counter() - t0, 2)
        return path, info

    if mode not in ("outer", "enclosed"):
        raise TraceError('mode must be "outer" or "enclosed".')
    if lines not in ("all", "bold"):
        raise TraceError('lines must be "all" or "bold".')
    if not isinstance(points, int) or not 20 <= points <= 200:
        raise TraceError("points must be a whole number from 20 to 200.")
    for name, v in (("width", width), ("height", height)):
        if v is not None and not (isinstance(v, (int, float)) and v > 0):
            raise TraceError(f"{name} must be a positive number (in {units}).")
    if scale is not None and (width or height):
        raise TraceError("Pass width / height OR scale, not both.")
    if scale is None and not (width or height):
        raise TraceError("Give the size: width and / or height (the shape's overall dimensions as drawn, in "
                         f"{units}), or scale (the drawing scale, PDF only).")
    if isinstance(drawn_angle, str):
        if drawn_angle.strip().lower() != "auto":
            try:
                drawn_angle = float(drawn_angle)
            except ValueError:
                raise TraceError('drawn_angle must be degrees or "auto".') from None
    if seed is not None:
        seed = _point(seed, "seed")
    if axis is not None:
        if not isinstance(axis, (list, tuple)) or len(axis) != 2:
            raise TraceError("axis must be two page points [[x1, y1], [x2, y2]] along the width dimension line.")
        axis = [_point(axis[0], "axis point"), _point(axis[1], "axis point")]
    if hidden is not None:
        if not isinstance(hidden, dict) or "behind" not in hidden or not hidden.get("through"):
            raise TraceError('hidden must be {"behind": [x, y], "through": [[x, y], ...]} (1-3 through points).')
        through = hidden["through"]
        if not isinstance(through, (list, tuple)) or not 1 <= len(through) <= 3:
            raise TraceError("hidden.through must be 1-3 page points on the hidden (dashed) line.")
        hidden = {"behind": _point(hidden["behind"], "hidden.behind"),
                  "through": [_point(p, "hidden.through point") for p in through]}

    reg = load_region(source, page, region)
    units_per_px = None
    if scale is not None:
        if reg.dpi is None:
            raise TraceError("scale needs a PDF (an image has no paper size): pass width / height instead.")
        units_per_px = parse_scale(scale) / reg.dpi * (25.4 if units == "mm" else 1.0)
    res = trace(reg, width=width, height=height, units_per_px=units_per_px, units=units, drawn_angle=drawn_angle,
                axis=axis, seed=seed, mode=mode, lines=lines, points=points, hidden=hidden)
    path = save_overlay(reg, res.pop("curve_px"), res.pop("points_px"), res.pop("bridge_px", None), out_dir)
    res["overlay_path"] = str(path)
    res["next"] = ("Check the overlay (red = trace on the drawing's line, blue = points), then "
                   f"sketch_from_points(document, plane, points, smooth=true, units=\"{units}\") and extrude.")
    res["elapsed_s"] = round(time.perf_counter() - t0, 2)
    return path, res
