"""trace_outline: a closed free-form outline from a drawing (PDF / image) -> points for sketch_from_points.
measure_drawing: the lines and arcs of a view of a PDF drawing in real units.

Read-only and COM-free: runs in a worker thread, never on the Solid Edge COM thread (works without Solid Edge).
The numpy / pillow / pypdfium2 code (package solid_edge_mcp.trace) is imported on the first call only."""
from __future__ import annotations

import asyncio
import importlib
import json
import time
from typing import Any

from mcp.server.mcpserver import Image
from mcp.server.mcpserver.exceptions import ToolError

from ..app import READ_ONLY, _elapsed, _log_call, _log_problem, _tool_error, mcp


@mcp.tool(annotations=READ_ONLY, structured_output=False)
async def trace_outline(source: str, page: int = 1, region: list[float] | None = None,
                        width: float | None = None, height: float | None = None, scale: str | None = None,
                        units: str = "in", drawn_angle: float | str = 0, axis: list[list[float]] | None = None,
                        seed: list[float] | None = None, mode: str = "outer", lines: str = "all",
                        hidden: dict[str, Any] | None = None, points: int = 60, preview: bool = False) -> list:
    """Trace ONE closed free-form (curved / organic) outline from a drawing view - a PDF page (vector or scanned)
    or a PNG / JPG - into points in real units for sketch_from_points(smooth=true). Read-only, no Solid Edge
    needed; its pictures go to <scratch>\\traces. All positions are FRACTIONS of the page as displayed (0-1,
    top-left = 0, 0).
    1. No region = PREVIEW: the page with a 10 % grid; read a box just around the outline off it (leave out
       dimension text where you can). preview=true WITH a region = that box zoomed with a finer grid, to place
       seed / axis / hidden points.
    2. trace_outline(source, page, region=[left, top, right, bottom], width and / or height = the shape's overall
       dimensions as drawn, units "in" | "mm") - or scale="1:16" / "3/4\\"=1'-0\\"" on a PDF instead.
       Returns points (origin = centre of the shape's box, x right, y up, counter-clockwise), size, area, fit_mean /
       fit_max, warnings and an overlay (red = trace, blue = points): CHECK that the red line sits on the drawn
       line before modeling. Width and height both given = each axis scaled to its dimension; xy_scale_ratio
       off by > 0.5 % gives a warning (pass only the dimension you trust).
    Options: seed=[x, y] a point inside the wanted shape. mode "outer" = the outside edge (lines inside ignored);
    "enclosed" = the area around seed bounded by lines (one of two touching / overlapping shapes). lines "bold" =
    ignore thin lines (dashed / centre lines next to a bold outline). drawn_angle = degrees the shape is drawn
    rotated (counter-clockwise +) or "auto" (smallest box; fine for symmetric shapes); axis=[[x1, y1], [x2, y2]] =
    two points on the width dimension line: the exact angle (use it for tapered shapes). hidden={"behind": [x, y]
    inside the covering shape, "through": [[x, y], ...] 1-3 rough points on the dashed line of the hidden part}
    when the outline runs behind another shape (needs seed in the visible part). points 20-200 (default 60).
    One outline per call; holes inside a shape are not traced."""
    args = {"source": source, "page": page, "region": region, "width": width, "height": height, "scale": scale,
            "units": units, "drawn_angle": drawn_angle, "axis": axis, "seed": seed, "mode": mode, "lines": lines,
            "hidden": hidden, "points": points, "preview": preview}
    return await _picture_and_numbers("trace_outline", "solid_edge_mcp.trace.api", args)


@mcp.tool(annotations=READ_ONLY, structured_output=False)
async def measure_drawing(source: str, region: list[float], page: int = 1, units: str = "in", zero: str = "center bottom",
                          scale: str | None = None, width: float | None = None, height: float | None = None,
                          at_x: list[float] | None = None, at_y: list[float] | None = None, lines: list[str] | None = None,
                          points: int = 0, tolerance: float | None = None) -> list:
    """MEASURE what a drawing doesn't dimension: the lines, arcs and curves of ONE view of a PDF in real units, read from the
    drawing's own vector lines (good to about 0.01-0.03 in). Read-only, no Solid Edge needed. A dimension on the drawing always
    wins over a measured value.
    region = [left, top, right, bottom] around the view WITH its dimensions, page fractions (0-1, top-left = 0, 0; read them off
    trace_outline(source, page)). The scale is found from the dimensions in the region and reported with the ones that agree; not
    found or wrong: scale ("1:12"), or width / height = the real size of the outline. units = those of the dimensions.
    zero: where x = 0, y = 0 is on the outline: "left" | "center" | "right" + "bottom" | "center" | "top". y runs up.
    Returns a picture with a ruler and the numbered curves (LOOK: which line belongs to which part), and
    - line_types: A, B, ... (outline, thin, dashed = hidden); the dimension lines are left out. lines=["A"]: only these types.
    - curves: each as tangent `arcs` [x, y, bulge], ready for sketch_from_points, soft_block, add_bar (off_by = worst miss; a circle also has
      center, radius), or with points=N as N points spread evenly along it. tolerance: how close the arcs follow (default 0.01 in).
    - upright_lines {x: from..to}, level_lines {y: from..to}, slanted_lines with their angle.
    at_x / at_y = [positions]: ONLY where the lines cross these: heights of a silhouette, thickness of a section, how far a
    crown drops.
    A scan has no lines: read its dimensions from the picture, or trace_outline for an outline."""
    return await _picture_and_numbers("measure_drawing", "solid_edge_mcp.trace.measure", {
        "source": source, "page": page, "region": region, "scale": scale, "width": width, "height": height, "units": units, "zero": zero,
        "lines": lines, "at_x": at_x, "at_y": at_y, "tolerance": tolerance, "points": points})


async def _picture_and_numbers(tool: str, module: str, args: dict[str, Any]) -> list:
    t0 = time.perf_counter()
    try:
        try:
            run = importlib.import_module(module).run
        except ImportError as e:
            raise RuntimeError(f"{tool} needs numpy, pillow and pypdfium2 ({e.name} is missing): reinstall "
                               "the server.") from None
        path, info = await asyncio.to_thread(run, **args)
    except ToolError:
        raise
    except Exception as e:  # noqa: BLE001
        _log_call(tool, "read", _elapsed(t0)[0], False)
        _log_problem(e, tool, args)
        raise _tool_error(e, tool) from None
    _log_call(tool, "read", _elapsed(t0)[0], True)
    return [Image(path=str(path)), json.dumps(info)]
