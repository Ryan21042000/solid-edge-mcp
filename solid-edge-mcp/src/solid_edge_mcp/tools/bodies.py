"""Body tools: new part, bodies, boxes, hollow sections, edit / delete / rename, mirror, pattern, checks."""
from __future__ import annotations

from typing import Any

from ..se import design
from ..se import part
from ..se import steering
from ..se.session import PART_TYPES, resolve_document
from ..app import READ_ONLY, WRITE, _require_type, _run, _scratch_doc, _write, mcp
from .info import list_templates


# ---- Phase 3: write tools (scratch documents only) ------------------------------
@mcp.tool(annotations=WRITE)
async def new_part(template: str | None = None, name: str = "part") -> dict:
    """Create a new synchronous part from a template. Next step: add_body(name).
    OFFLINE (Teamcenter off): local template; saved at once as a new file in the scratch folder; returns
    `document` = full path. ONLINE (Teamcenter on): Teamcenter-stored template; the part stays UNSAVED in memory
    (the user saves it into Teamcenter); returns `document` = its name, e.g. "Part4". Pass `document` to every
    following write tool. `template`: full path, path relative to the template folder ("MyCompany\\Part.par")
    or a unique file name ("Part.par"). There is NO default template: if `template` is omitted this returns
    the list of part templates so you can ask the user which one to use."""
    if not template:
        return {"needs_template": True, "message": "Ask the user which template to use.",
                "templates": await list_templates("part")}
    args = {"template": template, "name": name}
    return await _write(lambda app: part.new_part(app, template, name), "new_part", args)


@mcp.tool(annotations=WRITE)
async def add_body(document: str, name: str) -> dict:
    """Start a new design body named `name` in a scratch part, like clicking Add Body and typing the name.
    The body is created by its first geometry: call add_panel, or sketch_* + extrude(mode="add"), next.
    Names come from the user or their drawing / BOM; ask rather than invent."""
    args = {"document": document, "name": name}
    return await _write(lambda app: part.add_body(_scratch_doc(app, document), name), "add_body", args)


@mcp.tool(annotations=WRITE)
async def add_panel(document: str, x_mm: float, y_mm: float, z_mm: float, width_mm: float, depth_mm: float,
                    height_mm: float) -> dict:
    """Create the geometry of the body just started with add_body as a box: corner at (x, y, z) model mm,
    extending +X by width_mm, +Y by depth_mm, +Z by height_mm. For any rectangular plate, block or bar.
    Returns the body's volume/box and a placement_check against the requested numbers."""
    args = {"document": document, "x_mm": x_mm, "y_mm": y_mm, "z_mm": z_mm, "width_mm": width_mm,
            "depth_mm": depth_mm, "height_mm": height_mm}
    return await _write(lambda app: part.add_panel(_scratch_doc(app, document), x_mm, y_mm, z_mm, width_mm,
                                                   depth_mm, height_mm), "add_panel", args)


@mcp.tool(annotations=WRITE)
async def add_panels(document: str, panels: list[dict], units: str = "mm", hide_dimensions: bool = True) -> dict:
    """Build a whole list of box bodies in ONE call (prefer this over add_body + add_panel per box).
    panels: [{"name": "PLATE A", "x": 0, "y": 0, "z": 0, "width": 1, "depth": 24, "height": 36}, ...]
    Each is a new named body: a box from corner (x, y, z) extending +X width, +Y depth, +Z height.
    units: "mm" or "in" (for inch drawings pass inches directly; no conversion needed).
    Returns per-panel check (exact volume + placement), real (solid) overlaps between ALL bodies, and the
    overall envelope. Stops at the first failure and says which panels were built. Live dimensions are
    hidden afterwards unless hide_dimensions=false. Use sketch_* + extrude for shaped parts."""
    args = {"document": document, "panels": panels, "units": units, "hide_dimensions": hide_dimensions}
    return await _write(lambda app: design.add_panels(_scratch_doc(app, document), panels, units,
                                                      hide_dimensions), "add_panels", args)


@mcp.tool(annotations=WRITE)
async def add_hollow_profile(document: str, name: str, kind: str, axis: str, origin: list[float],
                             size: list[float], wall: float, units: str = "mm",
                             corner_radius: float = 0.0) -> dict:
    """Hollow rectangular section running along `axis` (x, y or z), filling the box from `origin`
    (min corner [x, y, z]) to origin + `size` ([sx, sy, sz]; the size along `axis` is the length).
    kind="tube": ONE body: outer rectangle minus inner (wall thickness `wall`), open ends; optional outer
      corner_radius (inner radius = radius - wall).
    kind="boards": FOUR plate bodies "<name> FRONT/BACK/LEFT/RIGHT/TOP/BOTTOM" (wall thick): one pair full
      width, the other pair fitted between them.
    Returns per-body check vs. the expected box + exact volume, and other_bodies_changed (must be empty)."""
    args = {"document": document, "name": name, "kind": kind, "axis": axis, "origin": origin, "size": size,
            "wall": wall, "units": units, "corner_radius": corner_radius}
    return await _write(lambda app: design.add_hollow_profile(_scratch_doc(app, document), name, kind, axis,
                                                              origin, size, wall, units, corner_radius),
                        "add_hollow_profile", args)


@mcp.tool(annotations=WRITE)
async def delete_body(document: str, body: str, dry_run: bool = True) -> dict:
    """Delete ONE design body from a scratch part (to remove a wrong body without making a new file).
    Defaults to dry_run=true: lists the features that would be deleted; repeat with dry_run=false.
    The whole body goes (like deleting it in PathFinder), also bodies made of many merged features or edited
    by hand. Features that also shape other bodies (e.g. one cut through several panels) stay for those bodies
    (kept_for_other_bodies). Verifies afterwards that the body is gone and every other body is unchanged;
    otherwise the part is put back as it was (check "FAILED, part restored") with a hint."""
    args = {"document": document, "body": body, "dry_run": dry_run}
    return await _write(lambda app: design.delete_body(_scratch_doc(app, document), body, dry_run),
                        "delete_body", args)


@mcp.tool(annotations=WRITE)
async def edit_body(document: str, body: str, units: str = "mm", move: list[float] | None = None,
                    new_min: list[float | None] | None = None,
                    new_max: list[float | None] | None = None) -> dict:
    """Change an existing body IN PLACE (synchronous face moves): no rebuild, other bodies untouched.
    move: [dx, dy, dz] shifts the whole body.
    new_min / new_max: [x, y, z] target bounding-box sides, null = keep. Changing one side moves only that
    face, so the body grows or shrinks on that side (e.g. new_min=[null, null, 4.0] raises the bottom face
    to z=4.0; new_max=[null, null, 4.75] sets the top). Same size + new position = a move.
    units: "mm" or "in". Returns before/after box, the steps applied, check=ok/MISMATCH and
    other_bodies_changed (must be empty). Works on flat sides; a curved side cannot be resized."""
    args = {"document": document, "body": body, "units": units, "move": move, "new_min": new_min,
            "new_max": new_max}
    return await _write(lambda app: design.edit_body(_scratch_doc(app, document), body, units, move,
                                                     new_min, new_max), "edit_body", args)


@mcp.tool(annotations=WRITE)
async def set_length(document: str, body: str, length: float, units: str = "mm", axis: str | None = None,
                     grow: str = "end") -> dict:
    """Lengthen or shorten a body IN PLACE, like dragging its end face or typing in the dimension box with
    the 3 direction buttons. Works on panels, round bars and hollow tubes.
    length: the new total length along `axis` (x, y or z; default = the body's longest axis).
    grow: "end" = the +axis end moves (top / right / back end), "start" = the -axis end moves
    (bottom / left / front end), "symmetric" = both ends move by half (middle stays put).
    units: "mm" or "in". Returns length_before / length_after, check=ok/MISMATCH and
    other_bodies_changed (must be empty; touching bodies such as caps do not follow)."""
    args = {"document": document, "body": body, "length": length, "units": units, "axis": axis, "grow": grow}
    return await _write(lambda app: design.set_length(_scratch_doc(app, document), body, length, units, axis, grow),
                        "set_length", args)


@mcp.tool(annotations=WRITE)
async def move_faces(document: str, body: str | None = None, side: str | None = None, whole_body: bool = False,
                     use_selection: bool = False, direction: list[float] | None = None,
                     distance: float | None = None, angle: float | None = None,
                     axis: str | None = None, axis_start: list[float] | None = None,
                     axis_end: list[float] | None = None, copy_name: str | None = None,
                     connected: str = "extend_trim", units: str = "mm",
                     at: list[float] | None = None) -> dict:
    """The Steering Wheel: move or rotate faces or a whole body IN PLACE (synchronous), any direction / axis.
    WHAT: use_selection=true = the face(s) or body the user selected in Solid Edge ("this face", "this hole",
      "this part"); or body + side ("+x" / "-z" / "top" / "front" ...: that flat OUTER side face); or body + at
      ([x, y, z]: the face at that point - a HOLE = any point on its axis inside the body, or a point on an inner /
      angled / curved face; picks it without the user's selection); or body + whole_body=true.
    MOVE (arrow / plane): direction [dx, dy, dz] (any, normalised) + distance (> 0). One face = that face moves
      (resize / reshape); a hole's face = the hole moves; whole body = the body moves.
    ROTATE (ring): angle (deg) about axis_start -> axis_end (two [x, y, z] points; right-hand rule), or
      axis="x"/"y"/"z" through the centre of the moved faces. One face = tilt it (taper, splay), whole body = turn.
    copy_name: copy the whole body to the moved / rotated place as a new body with this name (Ctrl-drag copy).
    connected: how neighbouring faces follow: "extend_trim" (default), "tip" or "lift".
    units: "mm" or "in". Returns before / after, check (ok / MISMATCH / NO CHANGE) and other_bodies_changed
    (must be empty). Need to stop AT another face (extend up to it, angled too)? Use replace_face."""
    args = {"document": document, "body": body, "side": side, "whole_body": whole_body,
            "use_selection": use_selection, "direction": direction, "distance": distance, "angle": angle,
            "axis": axis, "axis_start": axis_start, "axis_end": axis_end, "copy_name": copy_name,
            "connected": connected, "units": units, "at": at}
    return await _write(lambda app: steering.move_faces(_scratch_doc(app, document), body, side, whole_body,
                                                        use_selection, direction, distance, axis_start, axis_end,
                                                        axis, angle, copy_name, connected, units, at),
                        "move_faces", args)


@mcp.tool(annotations=WRITE)
async def replace_face(document: str, body: str, side: str | None = None, at: list[float] | None = None,
                       to_body: str | None = None, to_side: str | None = None, to_at: list[float] | None = None,
                       to_plane: str | None = None, to_offset: float = 0.0, units: str = "mm") -> dict:
    """Replace Face: EXTEND (or trim) a face of a body UP TO another face or a plane - no distance needed, and the
    target may be ANGLED (the face takes the target's slope). E.g. a panel end up to another panel's inner face, a
    block up to a tilted face, a top face up to the underside of another body.
    FACE: body + side ("+x" / "top" ...: its flat outer side face) or body + at ([x, y, z]: a point on the face).
    TARGET: to_body + to_side / to_at (a face of another body; its whole surface counts, so it may be smaller than
      the face), or to_plane ("top" / "front" / "right" or a plane_id from add_plane) + to_offset.
    Only the face's body changes; the target body stays, and no link remains (moving the target later does not
    move the face). units: "mm" or "in". Returns before / after, volume_change_mm3, check (ok / NO CHANGE /
    FAILED / MISMATCH) and other_bodies_changed (must be empty)."""
    args = {"document": document, "body": body, "side": side, "at": at, "to_body": to_body, "to_side": to_side,
            "to_at": to_at, "to_plane": to_plane, "to_offset": to_offset, "units": units}
    return await _write(lambda app: steering.replace_face(_scratch_doc(app, document), body, side, at, to_body,
                                                          to_side, to_at, to_plane, to_offset, units),
                        "replace_face", args)


@mcp.tool(annotations=WRITE)
async def stretch(document: str, axis: str, new_size: float | None = None, change: float | None = None,
                  keep: str = "center", cut: float | list[float] | None = None, bodies: list[str] | None = None,
                  units: str = "mm") -> dict:
    """Make the WHOLE part longer / shorter along one axis in ONE call - the Steering Wheel way: box-select
    everything past a cut at one end of the part and drag it, then the other end. Every face lying entirely past
    the cut moves (faces of ALL bodies together): a separate piece past it slides whole (one piece of a multi-piece
    body too; slanted / mitered ends keep their shape), a body crossing it gets longer / shorter, bodies between
    the cuts stay. Use it to resize a part ("make it 64 wide", "2 in taller"), never body by body or face by face.
    axis: x / y / z (or width / depth / height). Exactly one of new_size (the overall size wanted along the
    axis) or change (+ longer / - shorter).
    keep: "center" (default: both ends move half), or the end that stays: "min" / "max" or a side (left / right /
    front / back / bottom / top); the other end then moves the whole change.
    cut: where the part is cut, model coordinate(s) along the axis. Default per moving end: the longest open span
    (no face starts or ends there) in that end's half of the part - so details near the ends move whole and a
    shrink never makes faces pass each other. With keep="center": one value = one cut for both ends, or [low-end
    cut, high-end cut]. A cut must lie in an open span longer than the shrink there; the error lists the spans.
    bodies: only these bodies (default: every visible body; hidden ones stay and are listed). units: "mm" / "in".
    Returns size_before / size_after, per end the cut, the move and the bodies moved, per body moved / pieces
    moved (separate pieces each slid whole) / longer / shorter / unchanged, check (ok / MISMATCH) and
    other_bodies_changed (must be empty). Run check_design after."""
    args = {"document": document, "axis": axis, "new_size": new_size, "change": change, "keep": keep, "cut": cut,
            "bodies": bodies, "units": units}
    return await _write(lambda app: steering.stretch(_scratch_doc(app, document), axis, new_size, change, keep, cut,
                                                     bodies, units),
                        "stretch", args)


@mcp.tool(annotations=WRITE)
async def pattern_body(document: str, body: str, axis: str, count: int, spacing: float,
                       names: list[str] | None = None, units: str = "mm") -> dict:
    """PATTERN a whole BODY of a scratch part: `count` bodies in total (the original + count-1 copies) along +axis
    (x / y / z) at `spacing` (centre to centre), each copy its OWN named design body with everything the original
    has (holes, cuts...). E.g. pattern_body(body="RIB 1", axis="y", count=10, spacing=90).
    names: one name per copy (default "<body> 2", "<body> 3", ...). spacing must exceed the body's size along the axis
    (touching copies would fuse). Done the user's way: Pattern, then Detach each copy + Toggle Design/Construction.
    Returns each copy's box, check=ok/MISMATCH, source_unchanged, construction_bodies_left (must be 0)."""
    args = {"document": document, "body": body, "axis": axis, "count": count, "spacing": spacing, "names": names,
            "units": units}
    return await _write(lambda app: design.pattern_body(_scratch_doc(app, document), body, axis, count, spacing,
                                                        names, units), "pattern_body", args)


@mcp.tool(annotations=WRITE)
async def mirror_body(document: str, body: str | list[str], new_name: str | list[str], plane: str = "right",
                      at: float = 0.0, units: str = "mm") -> dict:
    """Mirror a design body into a NEW design body (e.g. LEFT SIDE -> RIGHT SIDE); several in one call: body and new_name as
    lists of the same length, in the same order (then `mirrored` has one entry per body),
    the user's way: Mirror with Detach Faces on / Persist Mirror Associativity off, then Toggle
    Design/Construction, then rename. Cuts and notches are mirrored too; the source is untouched.
    plane: "right" flips X (left <-> right), "front" flips Y (front <-> back), "top" flips Z.
    at: where the mirror plane sits along that axis (default 0, so for a model centred on X = 0 a left/right
    mirror is just plane="right"). Returns the new box vs the expected one, check=ok/MISMATCH,
    other_bodies_changed (must be empty) and construction_bodies_left (must be 0)."""
    args = {"document": document, "body": body, "new_name": new_name, "plane": plane, "at": at, "units": units}
    def job(app: Any) -> dict:
        doc = _scratch_doc(app, document)
        if isinstance(body, str) and isinstance(new_name, str):
            return design.mirror_body(doc, body, new_name, plane, at, units)
        return design.mirror_bodies(doc, body, new_name, plane, at, units)
    return await _write(job, "mirror_body", args)


@mcp.tool(annotations=WRITE)
async def mirror_part(source: str, template: str | None = None, plane: str = "right", at: float = 0.0,
                      ordered: bool = True, name: str = "part", units: str = "mm") -> dict:
    """OPPOSITE-HANDED copy of a WHOLE part in one call: a NEW part from `template` with every design body of `source`
    mirrored, bodies kept separate with their names (Solid Edge: Part Copy with a mirror plane). source = an open,
    saved part; it is only read. plane: "right" flips X (left <-> right), "front" flips Y, "top" flips Z; at =
    where that plane sits (default 0, the middle of a centred model). ordered=true makes the new part Ordered
    (the modeling tools then refuse it); false = synchronous, when the copy is to be edited further. template as
    in new_part (omitted = the list). ONLINE the new part stays unsaved: the user saves it, and only then can a
    drawing show it (add_drawing_view with model=<its file name> links it). Returns `document`, bodies, matched,
    renamed (unnamed bodies get new default names) and check (ok / MISMATCH against the mirrored source)."""
    if not template:
        return {"needs_template": True, "message": "Ask the user which template to use.",
                "templates": await list_templates("part")}
    from ..se import mirror_part as mp
    args = {"source": source, "template": template, "plane": plane, "at": at, "ordered": ordered, "name": name,
            "units": units}

    def job(app: Any) -> dict:
        src = resolve_document(app, source)
        _require_type(src, PART_TYPES, "mirror_part mirrors parts")
        return mp.mirror_part(app, src, template, plane, at, name, ordered, units)
    return await _write(job, "mirror_part", args)


@mcp.tool(annotations=WRITE)
async def union(document: str, bodies: list[str], new_name: str | None = None, units: str = "mm") -> dict:
    """UNION: combine design bodies into ONE body (Solid Edge Union), e.g. a top + its edge band + cleats that
    should be one part. bodies: 2 or more names; the FIRST one stays (keeps its name, or gets new_name) and the
    others are merged into it and disappear as bodies. Overlapping material counts once; bodies that only touch
    fuse at the shared face; bodies that don't touch become separate pieces of the one body. Can't be split
    again by the server (rebuild or undo in Solid Edge). units: "mm" or "in" (for the returned box).
    Returns the result box (= the box around all of them), pieces, volume before / after, overlap_removed_mm3,
    check (ok / MISMATCH), bodies_not_merged and other_bodies_changed (both must be empty)."""
    args = {"document": document, "bodies": bodies, "new_name": new_name, "units": units}
    return await _write(lambda app: design.union(_scratch_doc(app, document), bodies, new_name, units),
                        "union", args)


@mcp.tool(annotations=WRITE)
async def scale_body(document: str, body: str, factor: float | list[float], about: str | list[float] = "center",
                     units: str = "mm") -> dict:
    """SCALE one body (Solid Edge Scale Body): factor = one number (uniform, e.g. 25.4 for an imported part whose
    inch values were read as mm, 1/25.4 the other way) or [sx, sy, sz] along model X / Y / Z. about = the point
    that stays put: "center" (default, the body's box center), "min" (its box min corner, e.g. a piece sitting on
    the floor at the back left), "origin", or [x, y, z] in `units`. Works on a design body or a CONSTRUCTION body
    (an imported / copied part: it becomes a design body with the same name). Holes and cuts scale with it.
    Returns the box before / after vs the expected one, the volume check, check (ok / MISMATCH) and
    other_bodies_changed (must be empty)."""
    args = {"document": document, "body": body, "factor": factor, "about": about, "units": units}
    return await _write(lambda app: design.scale_body(_scratch_doc(app, document), body, factor, about, units),
                        "scale_body", args)


@mcp.tool(annotations=READ_ONLY)
async def check_design(document: str | None = None, units: str = "mm", expected_size: list[float] | None = None,
                       pairs: list[list[str]] | None = None) -> dict:
    """Design check of a multi-body part (read-only, any part): overall envelope (optionally against
    expected_size [W, D, H]), overlaps between every pair of bodies checked on the SOLIDS per separate piece
    (bodies that only touch, mitered joints and multi-piece bodies are not reported; box_only_pairs counts
    them), and per-axis bounding-box gaps for the named pairs, e.g. pairs=[["PLATE A", "PLATE B"],
    ["COVER", "FRAME"]] (gap + = clearance, - = overlap, 0 = touching). Use it after building and after
    every edit."""
    def job(app: Any) -> dict:
        doc = resolve_document(app, document)
        _require_type(doc, PART_TYPES, "check_design works on parts")
        return design.check_design(doc, units, expected_size, pairs)
    return await _run(job, "check_design")


@mcp.tool(annotations=READ_ONLY)
async def measure_bodies(document: str | None = None, units: str = "mm", visible_only: bool = True,
                         bodies: list[str] | None = None, per_body: bool = False) -> dict:
    """Overall size (W x D x H along model X/Y/Z) of everything SHOWN on screen in a part, measured as
    one piece: the envelope of all visible bodies together. `reply` = a ready-to-show Width/Depth/Height
    table (plus a hidden-bodies line when bodies were skipped). per_body=true adds each body's size.
    Hidden bodies are skipped and listed in hidden_skipped (visible_only=false measures all).
    bodies=["A", "B"] limits it to those names.
    units "mm" (default) or "in" (fractions to 1/32"). Read-only; works on any part,
    Teamcenter included. Axis-aligned boxes: exact for square pieces, enclosing box otherwise."""
    def job(app: Any) -> dict:
        doc = resolve_document(app, document)
        _require_type(doc, PART_TYPES, "measure_bodies works on parts")
        return design.measure_bodies(doc, units, visible_only, bodies, per_body)
    return await _run(job, "measure_bodies")


@mcp.tool(annotations=WRITE)
async def rename_body(document: str, old_name: str, new_name: str) -> dict:
    """Rename a design body of a scratch part."""
    args = {"document": document, "old_name": old_name, "new_name": new_name}
    return await _write(lambda app: part.rename_body(_scratch_doc(app, document), old_name, new_name),
                        "rename_body", args)


@mcp.tool(annotations=READ_ONLY)
async def list_bodies(document: str | None = None, include_construction: bool = False) -> dict:
    """Design bodies of a part (as in PathFinder 'Design Bodies'): name, volume mm3, bounding box and size
    along model X/Y/Z, which one is active. include_construction=true adds construction bodies. Read-only;
    works on any part, Teamcenter included. Not needed between your own edits: every write result carries
    bodies_now (each body's box); call this at the start of a chat or after changed_outside_server."""
    def job(app: Any) -> dict:
        doc = resolve_document(app, document)
        _require_type(doc, PART_TYPES, "list_bodies works on parts")
        return part.list_bodies(doc, include_construction)
    return await _run(job, "list_bodies")
