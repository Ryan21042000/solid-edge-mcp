"""Modify tools (2026-12-13): body booleans (subtract / intersect / split) and synchronous face edits."""
from __future__ import annotations

from ..se import booleans
from ..app import WRITE, _scratch_doc, _write, mcp


@mcp.tool(annotations=WRITE)
async def subtract(document: str, targets: list[str], tools: list[str], keep_tools: bool = True,
                   units: str = "mm") -> dict:
    """SUBTRACT bodies (Solid Edge Subtract): remove the volume of every TOOL body from every TARGET body, e.g. a
    block used as a cutter through several plates. targets / tools: body names. The tools stay as bodies unless
    keep_tools=false (then they are deleted afterwards). A tool that doesn't reach a target leaves it unchanged
    (reported per pair). units: "mm" or "in" (for the returned boxes). Returns removed_mm3 per target, per_pair_mm3,
    the result boxes, check (ok / MISMATCH / NO CHANGE ...) and other_bodies_changed (must be empty)."""
    args = {"document": document, "targets": targets, "tools": tools, "keep_tools": keep_tools, "units": units}
    return await _write(lambda app: booleans.subtract(_scratch_doc(app, document), targets, tools, keep_tools,
                                                      units), "subtract", args)


@mcp.tool(annotations=WRITE)
async def intersect(document: str, target: str, tool: str, units: str = "mm") -> dict:
    """INTERSECT two bodies (Solid Edge Intersect): the TARGET keeps only the volume it shares with the TOOL (e.g. a
    plan-view outline body intersected with a side-view outline body = a shape cut in two views). The tool body is
    USED UP (it disappears); the target keeps its name. Refused when the two don't overlap. units: "mm" / "in".
    Returns the volume before / after, the result box, check (ok / MISMATCH) and other_bodies_changed."""
    args = {"document": document, "target": target, "tool": tool, "units": units}
    return await _write(lambda app: booleans.intersect(_scratch_doc(app, document), target, tool, units),
                        "intersect", args)


@mcp.tool(annotations=WRITE)
async def split_body(document: str, body: str, plane: str | None = None, at: float | None = None,
                     surface_id: str | None = None, names: list[str] | None = None, units: str = "mm") -> dict:
    """SPLIT one body into separate bodies (Solid Edge Split). THE CUT: plane = "x" / "y" / "z" (a plane square to
    that axis) at model coordinate `at`; or plane = a plane_id from add_plane (at = optional offset); or
    surface_id = a surface from the surfacing tools that crosses the body. names: one name per piece, in order from
    the low side to the high side of the cut (default: the first piece keeps the body's name, the others
    "<body> 2", ...). units: "mm" / "in". Returns each piece's box, the volume check (pieces add up to the body),
    check (ok / MISMATCH) and other_bodies_changed (must be empty)."""
    args = {"document": document, "body": body, "plane": plane, "at": at, "surface_id": surface_id, "names": names,
            "units": units}
    return await _write(lambda app: booleans.split_body(_scratch_doc(app, document), body, plane, at, surface_id,
                                                        names, units), "split_body", args)


# ---- synchronous face edits (se/faces.py) ------------------------------------------


@mcp.tool(annotations=WRITE)
async def offset_faces(document: str, body: str, distance: float, side: str | None = None,
                       at: list | None = None, units: str = "mm") -> dict:
    """OFFSET FACE: move faces along their OWN normal by `distance` (flat faces, angled ones too, and cylinders).
    distance > 0 = out of the material (the body grows: a flat face moves outward, a round bar gets thicker, a hole
    gets SMALLER); < 0 = into the material. FACE: side ("+x" / "top" ...: the flat outer side face) or at=[x, y, z]
    (a point on the face; a hole: a point on its axis inside the body; a list of points = several faces facing the
    same way). units: "mm" / "in". Returns before / after, volume_change_mm3, check and other_bodies_changed."""
    from ..se import faces
    args = {"document": document, "body": body, "distance": distance, "side": side, "at": at, "units": units}
    return await _write(lambda app: faces.offset_faces(_scratch_doc(app, document), body, distance, side, at, units),
                        "offset_faces", args)


@mcp.tool(annotations=WRITE)
async def resize_hole(document: str, body: str, at: list[float], diameter: float, units: str = "mm") -> dict:
    """RESIZE a hole or a round bar to a new `diameter` (any cylindrical face; the axis stays). at=[x, y, z]: a point
    on the hole's axis inside the body (or on its surface). units: "mm" / "in". Returns diameter_before / _after,
    volume_change_mm3, check (ok / MISMATCH) and other_bodies_changed."""
    from ..se import faces
    args = {"document": document, "body": body, "at": at, "diameter": diameter, "units": units}
    return await _write(lambda app: faces.resize_hole(_scratch_doc(app, document), body, at, diameter, units),
                        "resize_hole", args)


@mcp.tool(annotations=WRITE)
async def resize_rounds(document: str, body: str, radius: float, at: list | None = None, units: str = "mm") -> dict:
    """RESIZE ROUNDS: give rounds a new `radius` - the round(s) at at=[x, y, z] (a point on the round face; a list =
    several), or EVERY round of the body when `at` is omitted. units: "mm" / "in". Returns radius_before / _after,
    volume_change_mm3, check and other_bodies_changed. Remove rounds: delete_faces(rounds=true)."""
    from ..se import faces
    args = {"document": document, "body": body, "radius": radius, "at": at, "units": units}
    return await _write(lambda app: faces.resize_rounds(_scratch_doc(app, document), body, radius, at, units),
                        "resize_rounds", args)


@mcp.tool(annotations=WRITE)
async def delete_faces(document: str, body: str, side: str | None = None, at: list | None = None,
                       rounds: bool = False, units: str = "mm") -> dict:
    """DELETE FACES and heal the body (Solid Edge Delete Faces / Delete Holes / Delete Rounds): removes a hole, a
    pocket, a notch or a boss and closes the body as if it was never there. Pick with at=[x, y, z] (a point on the
    face; a hole: a point on its axis inside the body; a list of points = several faces, e.g. all faces of a pocket)
    or side. rounds=true: delete ROUNDS (the sharp edge comes back) - the ones at `at`, or EVERY round of the body
    when `at` is omitted. units: "mm" / "in". Returns before / after, volume_change_mm3, check (ok / NO CHANGE) and
    other_bodies_changed."""
    from ..se import faces
    args = {"document": document, "body": body, "side": side, "at": at, "rounds": rounds, "units": units}
    return await _write(lambda app: faces.delete_faces(_scratch_doc(app, document), body, side, at, rounds, units),
                        "delete_faces", args)


@mcp.tool(annotations=WRITE)
async def add_draft(document: str, body: str, angle: float, side: str | None = None, at: list | None = None,
                    hinge: str = "z", hinge_at: float = 0.0, outward: bool = False, units: str = "mm") -> dict:
    """DRAFT: tilt faces by `angle` degrees (a taper). The faces keep their line on the HINGE plane and lean away
    from it: hinge = "x" / "y" / "z" = the plane square to that axis at model coordinate hinge_at (e.g. hinge="z",
    hinge_at=<bottom of the body> keeps the bottom edges and leans the sides in toward the top), or a plane_id.
    outward=false (default): the faces lean INTO the body (material removed); true: outward (material added).
    FACE: side ("+x" ...) or at=[x, y, z] (list = several). units: "mm" / "in". Returns volume_change_mm3, check,
    other_bodies_changed."""
    from ..se import faces
    args = {"document": document, "body": body, "angle": angle, "side": side, "at": at, "hinge": hinge,
            "hinge_at": hinge_at, "outward": outward, "units": units}
    return await _write(lambda app: faces.add_draft(_scratch_doc(app, document), body, angle, side, at, hinge,
                                                    hinge_at, outward, units), "add_draft", args)


@mcp.tool(annotations=WRITE)
async def thicken(document: str, body: str, thickness: float, new_body: str, side: str | None = None,
                  at: list | None = None, inward: bool = False, units: str = "mm") -> dict:
    """THICKEN faces of a body into a NEW body named `new_body`: a skin / plate `thickness` thick that follows the
    faces (curved ones too), outward (default) or inward. FACE: side ("+x" / "top" ...) or at=[x, y, z] (list =
    several). The source body is unchanged. units: "mm" / "in". Returns the new body's box, check and
    other_bodies_changed."""
    from ..se import faces
    args = {"document": document, "body": body, "thickness": thickness, "new_body": new_body, "side": side, "at": at,
            "inward": inward, "units": units}
    return await _write(lambda app: faces.thicken(_scratch_doc(app, document), body, thickness, new_body, side, at,
                                                  inward, units), "thicken", args)
