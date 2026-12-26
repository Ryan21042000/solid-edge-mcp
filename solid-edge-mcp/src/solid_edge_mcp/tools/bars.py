"""Bars along a path (add_bar) and bodies through cross-sections (section_body)."""
from __future__ import annotations

from typing import Any

from ..app import WRITE, _scratch_doc, _write, mcp
from ..core.safety import quiet_alerts
from ..se import bars


@mcp.tool(annotations=WRITE)
async def add_bar(document: str, name: str, path: list[list[float]], size: Any = None, sizes: list | None = None, section: Any = "round",
                  turn: float | list[float] = 0.0, smooth: bool = False, bend_radius: float | list[float] = 0.0, up: Any = None,
                  ends: Any = "square", wall: float = 0.0, round_edges: float = 0.0, round_ends: float | list[float] = 0.0,
                  units: str = "mm") -> dict:
    """BAR ALONG A PATH in one call, one named native body: rods, tapered posts, bent or hollow tubes, mitred frames, curved rails whose
    section grows, leans or twists on the way.
    path: the middle line [[x, y, z], ...]. 2 points = straight. More points: corners rounded with bend_radius (one, or one per inner
    corner; 0 = mitred), or smooth=true = one smooth curve through all points (long stretches between tight corners: bend_radius is
    better). Last point = first point: a closed ring.
    section: "round" or "rect" with size = diameter or [width, height]; sizes = one per path point (a taper; with smooth=true any change
    along the way). Or an own outline [[a, b] or [a, b, bulge], ...] around the path, without size; or a list of outlines, one per path
    point. Looking along the path, width / a runs to the right and height / b up; up = that direction (default z; y for an upright bar).
    turn: degrees clockwise, seen the same way; one, or one per path point.
    ends: "square" to the path, "level", or the direction the end face looks (x, y, z or [dx, dy, dz]); [start, end] for two different
    ones. The path's end points lie in the end faces. Cut to fit a round tube: {"at": [x, y, z] on the tube's axis, "axis": direction,
    "diameter": d} for that end; the bar is made longer or shorter until it meets the tube.
    wall: hollow, with this wall. round_edges: radius of the edges along the bar; round_ends: around the end faces, one or [start, end].
    With wall, an end with a radius is closed: a rounded cap as thick as the wall.
    Returns the real `box`, the number of `faces` and `check`: "LOOK" lists what differs in `problems`."""
    shape = {"path": path, "size": size, "sizes": sizes, "section": section, "turn": turn, "smooth": smooth, "bend_radius": bend_radius,
             "up": up, "ends": ends, "wall": wall, "round_edges": round_edges, "round_ends": round_ends, "units": units}

    def job(app: Any) -> dict:
        doc = _scratch_doc(app, document)
        with quiet_alerts(app):
            return bars.add_bar(doc, name, **shape)
    return await _write(job, "add_bar", {"document": document, "name": name, **shape})


@mcp.tool(annotations=WRITE)
async def section_body(document: str, name: str, sections: list[list[list[float]]], corners: list[int] | None = None, loop: bool = False,
                       round_edges: float = 0.0, round_ends: float | list[float] = 0.0, units: str = "mm") -> dict:
    """BODY THROUGH CROSS-SECTIONS: one smooth, named, native body through 2 or more closed outlines anywhere in space: shells, curved
    panels, any shape that changes along the way.
    sections: [[[x, y, z], ...], ...]; every section has the same number of points, in the same order, from the same starting place: point
    k of one section runs to point k of the next: space them alike. The body passes through all points.
    corners: the indices (from 0) of the points where an edge runs along the body; between two corners the outline is one smooth curve.
    []: smooth outlines all around; left out: the same, but 3- and 4-point sections have an edge at every point.
    A flat section makes a flat end face; one that isn't flat needs 4 corners.
    loop=true, or the first section once more at the end: a ring. round_edges / round_ends: radii of the edges along the body / around the
    two end faces (one or [first, last]). A bar along a path with a simple section: add_bar.
    Returns the real `box`, the number of `faces` and `check`: "LOOK" lists what differs in `problems`."""
    args = {"document": document, "name": name, "sections": sections, "corners": corners, "loop": loop, "round_edges": round_edges,
            "round_ends": round_ends, "units": units}

    def job(app: Any) -> dict:
        doc = _scratch_doc(app, document)
        with quiet_alerts(app):
            return bars.section_body(doc, name, sections, corners, loop, round_edges, round_ends, units)
    return await _write(job, "section_body", args)
