"""Padded shapes: soft_block (a block with crowned faces and rounded edges), dome_face (a crown on one face), pad_face (an
even layer on a face of another body)."""
from __future__ import annotations

from typing import Any

from ..app import WRITE, _scratch_doc, _write, mcp
from ..core.safety import quiet_alerts
from ..se import dome, pads


@mcp.tool(annotations=WRITE)
async def soft_block(document: str, name: str, corner: list[float], size: list[float] | float, u_dir: Any = "x", v_dir: Any = "y",
                     outline: list[list[float]] | None = None, bow: float | list[float] = 0.0, end_height: float | None = None,
                     dome_top: float = 0.0, dome_bottom: float = 0.0, dome_sides: float | list[float] = 0.0, edge: Any = 0.0,
                     round_corners: float | list[float] = 0.0, round_top: float | list[float] = 0.0,
                     round_bottom: float | list[float] = 0.0, units: str = "mm") -> dict:
    """PADDED BLOCK in one call: a box, or an outline run up to a height, with gently CROWNED faces and rounded edges. One named,
    native body. The crowns lie INSIDE the size: the overall size comes out exactly as given.
    Place: `corner` + directions u_dir, v_dir (x, y, z, -x ... or [dx, dy, dz] for a leaning block); w = u x v is its top side.
    Shape: size = [U, V, W], or outline = [[u, v] or [u, v, bulge], ...] (sharp corners; bulge = tan(arc angle / 4), + =
    counter-clockwise, curves that side) with size = the height. bow: a box's sides curved outwards inside that size (< 0: pulled in
    between the corners). end_height: another height at the largest v (a wedge).
    dome_top / dome_bottom / dome_sides: how far the edges of that face lie below its middle. edge: 0 = one full crown, soft all
    over; > 0 = level in the middle, falling off within about this distance from the edges (firm padding); or the profile itself:
    [[0, drop at the edge], [distance from the edge, drop below the middle], ..., [distance, 0]], for a fall that starts steeply. Its drops
    are scaled to each dome's height, on the sides its distances shrink to half their height.
    round_corners (upright edges) / round_top / round_bottom: edge radii.
    bow, dome_sides and the radii take one number, or one per side / corner: side i runs from point i to point i + 1; sides that run
    smoothly into each other take one crown together: give them the same number. A box starts
    at (0, 0): sides v = 0, u = U, v = V, u = 0; corners (0, 0), (U, 0), (U, V), (0, V).
    Domes or radii that don't fit are refused with the limit. Returns the real `box`, `sharp_edges_left` and `check`: "LOOK" lists
    what differs from the request in `problems`. Later changes: move_faces, resize_rounds, dome_face."""
    crowns = {"dome_top": dome_top, "dome_bottom": dome_bottom, "dome_sides": dome_sides, "edge": edge,
              "round_corners": round_corners, "round_top": round_top, "round_bottom": round_bottom}
    args = {"document": document, "name": name, "corner": corner, "size": size, "u_dir": u_dir, "v_dir": v_dir, "outline": outline,
            "bow": bow, "end_height": end_height, **crowns, "units": units}

    def job(app: Any) -> dict:
        doc = _scratch_doc(app, document)
        with quiet_alerts(app):
            return dome.soft_block(doc, name, corner, size, outline, u_dir, v_dir, bow, end_height, units, **crowns)
    return await _write(job, "soft_block", args)


@mcp.tool(annotations=WRITE)
async def dome_face(document: str, body: str, at: list, height: float, edge: Any = 0.0, units: str = "mm") -> dict:
    """CROWN a face of a body (flat, cylindrical or free-form): the middle of the face stays where it is, its edges drop by
    `height`, exact and smooth like an evenly padded skin. at: a point [x, y, z] on the face, or a list of points (several faces,
    same height). edge: 0 = one full crown; > 0 = level in the middle, falling off within about this distance from the edges;
    or a profile [[0, drop], [distance from the edge, drop], ..., [distance, 0]], scaled to height.
    Crown first, round the edges after it: `edges` in the result has a point on every edge around the crown, for
    add_round(near=...). A whole block with crowns and rounds: soft_block."""
    args = {"document": document, "body": body, "at": at, "height": height, "edge": edge, "units": units}

    def job(app: Any) -> dict:
        doc = _scratch_doc(app, document)
        with quiet_alerts(app):
            return dome.dome_face(doc, body, at, height, edge, units)
    return await _write(job, "dome_face", args)


@mcp.tool(annotations=WRITE)
async def pad_face(document: str, body: str, at: list[float], name: str, thickness: float, crown: float = 0.0, edge: Any = 0.0,
                   inset: float = 0.0, round_top: float = 0.0, round_bottom: float = 0.0, round_corners: float = 0.0,
                   units: str = "mm") -> dict:
    """PAD on a face: an even layer that follows the face of another body (flat, cylindrical or free-form), as its own named body.
    The body below stays as it is; the pad's sides stand square on the face, along its outline.
    at: a point [x, y, z] on that face. thickness: at the middle of the pad.
    crown: how much thinner the pad is along its outline than in the middle; edge: 0 = one full crown, > 0 = level in the middle,
    falling off within about this distance from the outline, or a profile [[0, drop], [distance, drop], ..., [distance, 0]] scaled to crown.
    inset: the pad ends this far inside the face's edges.
    round_top / round_bottom / round_corners (upright edges): edge radii.
    Returns the pad's `box`, `top_at` (its highest point), `sharp_edges_left` and `check`: "LOOK" lists what is wrong in `problems`."""
    args = {"document": document, "body": body, "at": at, "name": name, "thickness": thickness, "crown": crown, "edge": edge,
            "inset": inset, "round_top": round_top, "round_bottom": round_bottom, "round_corners": round_corners, "units": units}

    def job(app: Any) -> dict:
        doc = _scratch_doc(app, document)
        with quiet_alerts(app):
            return pads.pad_face(doc, body, at, name, thickness, crown, edge, inset, round_top, round_bottom, round_corners, units)
    return await _write(job, "pad_face", args)
