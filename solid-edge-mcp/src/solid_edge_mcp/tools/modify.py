"""Modify tools (2026-12-13): body booleans (subtract / intersect / split) and synchronous face edits."""
from __future__ import annotations

from ..se import booleans
from ..app import READ_ONLY, WRITE, _run, _scratch_doc, _write, mcp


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
async def cut_boxes(document: str, targets: list[str], boxes: list[dict], units: str = "mm") -> dict:
    """CUT box-shaped volumes out of bodies in one step: notches, grooves, rebates, rectangular openings and pockets.
    targets: the bodies to cut (only these are touched). boxes: [{"x", "y", "z" (lowest corner), "width" (X), "depth" (Y),
    "height" (Z)}, ...] in model coordinates; every box is taken out of every target it reaches. Let a box stand out
    past an open side, so that no thin skin is left. Rounded or tilted cuts: sketch + extrude(mode="cut").
    Returns removed_mm3 per body, the result boxes and check (ok / MISMATCH / NO CHANGE for a body no box reaches)."""
    args = {"document": document, "targets": targets, "boxes": boxes, "units": units}
    return await _write(lambda app: booleans.cut_boxes(_scratch_doc(app, document), targets, boxes, units), "cut_boxes", args)


@mcp.tool(annotations=WRITE)
async def intersect(document: str, target: str, tools: list[str] | str | None = None, tool: str | None = None,
                    units: str = "mm") -> dict:
    """INTERSECT bodies (Solid Edge Intersect): the TARGET keeps only the volume it shares with every body in `tools`
    (e.g. a plan-view outline body intersected with a side-view outline body = a shape cut in two views). The tool
    bodies are USED UP (they disappear); the target keeps its name. Refused when they don't overlap. units: "mm" / "in".
    Returns the volume before / after, the result box, check (ok / MISMATCH) and other_bodies_changed.
    tool: the old name of `tools`, one body."""
    names = [tools] if isinstance(tools, str) else list(tools or []) + ([tool] if tool else [])
    args = {"document": document, "target": target, "tools": names, "units": units}
    return await _write(lambda app: booleans.intersect(_scratch_doc(app, document), target, names, units),
                        "intersect", args)


@mcp.tool(annotations=WRITE)
async def split_body(document: str, body: str, plane: str | None = None, at: float | None = None,
                     surface_id: str | None = None, names: list[str] | None = None, units: str = "mm") -> dict:
    """SPLIT one body into separate bodies (Solid Edge Split). THE CUT: plane = "x" / "y" / "z" (a plane square to
    that axis) at model coordinate `at`; or plane = a plane_id from add_plane (at = optional offset); or
    surface_id = a surface from the surfacing tools that crosses the body. names: one name per piece, in order from
    the low side to the high side of the cut, for a tilted plane along its normal (default: the first piece keeps the body's name, the others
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


# ---- Face Relate (one-shot), design / construction, material, colors -------------------------
@mcp.tool(annotations=WRITE)
async def align_faces(document: str, body: str, relation: str, side: str | None = None, at: list | None = None,
                      to_body: str | None = None, to_side: str | None = None, to_at: list | None = None,
                      to_plane: str | None = None, offset: float = 0.0, units: str = "mm") -> dict:
    """FACE RELATE, applied once: move / turn face(s) of `body` so they are coplanar / offset / parallel /
    perpendicular / concentric to a TARGET. relation: "coplanar" (flat face onto the target's plane), "offset"
    (coplanar + `offset`, + = out of the body), "parallel" / "perpendicular" (turn the face; neighbours follow),
    "concentric" (a hole / round moves so its axis lines up with the target's). FACE: side ("+x" / "top" ...) or
    at=[x, y, z] (a hole: a point on its axis inside the body). TARGET: to_body + to_side / to_at (a face of another or
    the same body), or to_plane ("top" / "front" / "right" or a plane_id). No relationship is stored (moving the
    target later does not move the face). Extend a face UP TO an angled face = replace_face. units: "mm" / "in".
    Returns what moved / turned, before / after, check and other_bodies_changed."""
    from ..se import relate
    args = {"document": document, "body": body, "relation": relation, "side": side, "at": at, "to_body": to_body,
            "to_side": to_side, "to_at": to_at, "to_plane": to_plane, "offset": offset, "units": units}
    return await _write(lambda app: relate.align_faces(_scratch_doc(app, document), body, relation, side, at, to_body,
                                                       to_side, to_at, to_plane, offset, units), "align_faces", args)


@mcp.tool(annotations=WRITE)
async def toggle_construction(document: str, body: str, to: str = "construction") -> dict:
    """Toggle Design / Construction: to="construction" turns a design body into a CONSTRUCTION body (kept as a
    reference: not part of the solid, mass or drawings' parts lists); to="design" turns a construction body (e.g. an
    imported or copied part) back into a design body with the same name. Returns the design bodies after."""
    from ..se import relate
    args = {"document": document, "body": body, "to": to}
    return await _write(lambda app: relate.toggle_construction(_scratch_doc(app, document), body, to),
                        "toggle_construction", args)


@mcp.tool(annotations=READ_ONLY)
async def list_materials(document: str | None = None, library: str | None = None) -> dict:
    """Material libraries and their materials (Solid Edge Material Table), and the part's current material.
    library: only that library. Read-only. Assign one with set_material."""
    from ..se import appearance
    from ..se.session import resolve_document

    def job(app):
        doc = None
        try:
            doc = resolve_document(app, document)
        except Exception:  # noqa: BLE001 - no document open is fine for the library list
            doc = None
        return appearance.list_materials(app, doc, library)
    return await _run(job, "list_materials")


@mcp.tool(annotations=WRITE)
async def set_material(document: str, material: str, library: str | None = None) -> dict:
    """Assign a MATERIAL to the part (Solid Edge Material Table: the part's density and face style come with it).
    material: a name from list_materials (case ignored); library: needed only when the name is in several
    libraries. The material library itself is never changed. Returns material_before / material and check."""
    from ..se import appearance
    args = {"document": document, "material": material, "library": library}
    return await _write(lambda app: appearance.set_material(_scratch_doc(app, document), material, library),
                        "set_material", args)


@mcp.tool(annotations=WRITE)
async def set_color(document: str, body: str, style: str | None = None, rgb: list[float] | None = None,
                    side: str | None = None, at: list | None = None, units: str = "mm", finish: str | None = None) -> dict:
    """COLOR a body or some of its faces (Part Painter): style = a face style of the part ("Red", "Blue (clear)",
    "Chrome" ...; an unknown name lists them) or rgb=[r, g, b] (0..255; a style "RGB r g b" is made in the part).
    finish (with rgb): "matte" for fabric and other dull surfaces, "satin", "gloss" (default: bright highlights, like plastic or lacquer).
    Whole body by default; only some faces with side ("+x" / "top" ...) or at=[x, y, z] (list = several)."""
    from ..se import appearance
    args = {"document": document, "body": body, "style": style, "rgb": rgb, "side": side, "at": at, "units": units,
            "finish": finish}
    return await _write(lambda app: appearance.set_color(_scratch_doc(app, document), body, style, rgb, side, at,
                                                         units, finish), "set_color", args)


# ---- reference geometry and attributes ------------------------------------------------
@mcp.tool(annotations=WRITE)
async def add_coordinate_system(document: str, origin: list[float], rotation_deg: list[float] | None = None,
                                units: str = "mm") -> dict:
    """Add a COORDINATE SYSTEM to the part at `origin` [x, y, z], turned by rotation_deg [rx, ry, rz] (degrees about
    model X, Y, Z). Used as a reference (e.g. for mass properties or a customer's datum). Returns its name."""
    from ..se import reference
    args = {"document": document, "origin": origin, "rotation_deg": rotation_deg, "units": units}
    return await _write(lambda app: reference.add_coordinate_system(_scratch_doc(app, document), origin, rotation_deg,
                                                                    units), "add_coordinate_system", args)


@mcp.tool(annotations=WRITE)
async def set_attributes(document: str, body: str, values: dict, set_name: str = "Attributes") -> dict:
    """Store ATTRIBUTES (name -> value: text, number or true / false) on a body, in an attribute set `set_name`
    (made if missing; a name already in the set is overwritten). Read them back with get_attributes."""
    from ..se import reference
    args = {"document": document, "body": body, "values": values, "set_name": set_name}
    return await _write(lambda app: reference.set_attributes(_scratch_doc(app, document), body, values, set_name),
                        "set_attributes", args)


@mcp.tool(annotations=READ_ONLY)
async def get_attributes(document: str | None = None, body: str | None = None) -> dict:
    """Attribute sets stored on the part's bodies (all bodies, or one). Read-only; any part."""
    from ..se import reference
    from ..se.session import PART_TYPES, resolve_document
    from ..app import _require_type

    def job(app):
        doc = resolve_document(app, document)
        _require_type(doc, PART_TYPES, "get_attributes works on parts")
        return reference.get_attributes(doc, body)
    return await _run(job, "get_attributes")


# ---- solid features: slot, groove, variable round (se/features.py) -------------------------
@mcp.tool(annotations=WRITE)
async def add_slot(document: str, body: str, path: list[list[float]], width: float, depth: float, plane: str = "z",
                   at: float | None = None, ends: str = "round", units: str = "mm") -> dict:
    """SLOT: cut a slot of constant `width` and `depth` into a flat face along a polyline `path` (a groove, a track,
    a keyway). plane = "x" / "y" / "z": the face is square to that axis at model coordinate `at` (default: the
    body's +side, e.g. its top for "z"); path = [[a, b], ...] in that plane's model axes (z: [x, y]; x: [y, z];
    y: [x, z]). ends: "round" (default, like a router bit) or "square". units: "mm" / "in". Returns
    volume_change_mm3 vs expected_removed_mm3, check and other_bodies_changed."""
    from ..se import features
    args = {"document": document, "body": body, "path": path, "width": width, "depth": depth, "plane": plane,
            "at": at, "ends": ends, "units": units}
    return await _write(lambda app: features.add_slot(_scratch_doc(app, document), body, path, width, depth, plane, at,
                                                      ends, units), "add_slot", args)


@mcp.tool(annotations=WRITE)
async def add_groove(document: str, body: str, width: float, depth: float, side: str | None = None,
                     at: list | None = None, units: str = "mm") -> dict:
    """GROOVE (Lip command, groove type) around ALL edges of one flat face: a rabbet-like step `width` in from the
    edges and `depth` down. FACE: side ("top" / "+x" ...) or at=[x, y, z]. units: "mm" / "in". Returns
    volume_change_mm3, check and other_bodies_changed."""
    from ..se import features
    args = {"document": document, "body": body, "width": width, "depth": depth, "side": side, "at": at,
            "units": units}
    return await _write(lambda app: features.add_groove(_scratch_doc(app, document), body, width, depth, side, at,
                                                        units), "add_groove", args)


@mcp.tool(annotations=WRITE)
async def add_variable_round(document: str, body: str, at: list[float], start_radius: float, end_radius: float,
                             units: str = "mm") -> dict:
    """VARIABLE ROUND on ONE edge picked by at=[x, y, z] (a point on the edge): the radius goes from start_radius
    at the edge's start point to end_radius at its end point (both reported). Constant rounds: add_round.
    units: "mm" / "in". Returns volume_change_mm3, the edge's end points, check and other_bodies_changed."""
    from ..se import features
    args = {"document": document, "body": body, "at": at, "start_radius": start_radius, "end_radius": end_radius,
            "units": units}
    return await _write(lambda app: features.add_variable_round(_scratch_doc(app, document), body, at, start_radius,
                                                                end_radius, units), "add_variable_round", args)
