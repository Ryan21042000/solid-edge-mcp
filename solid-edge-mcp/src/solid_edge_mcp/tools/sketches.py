"""Sketch tools: reference planes, sketches, extrude / revolve / loft / sweep."""
from __future__ import annotations

from ..se import design
from ..se import part
from ..app import WRITE, _scratch_doc, _write, mcp


@mcp.tool(annotations=WRITE)
async def add_plane(document: str, base: str | None = None, offset: float = 0.0, tilt_deg: float = 0.0,
                    tilt_axis: str | None = None, hinge: float = 0.0, point: list[float] | None = None,
                    normal: list[float] | None = None, x_dir: list[float] | None = None, units: str = "mm") -> dict:
    """Reference plane for ANGLED / TILTED panels, posts, holes and cuts in a scratch part (the user's way: create a
    plane at the right angle, then model on it). Returns `plane_id` (e.g. "PL1") to pass as `plane` to
    sketch_rectangle / sketch_circle / sketch_from_points, then extrude (extrudes along the tilted normal).
    ANY direction: point [x, y, z] (= sketch 0,0) + normal [x, y, z], and x_dir [x, y, z] = the sketch's x axis
    (optional; leave base out). Example: a post leaning along [0.1, 0, 1]: point = its foot, normal = [0.1, 0, 1].
    Or tilt a default plane: base: top | front | right; offset: parallel distance along the base plane's normal axis
    (+Z / +Y / +X world coordinate: offset 380 on front = the plane y = 380).
    tilt_deg about a hinge line parallel to world axis tilt_axis (right-hand rule about +axis, -89..89),
    lying in the offset plane at `hinge` along the plane's other in-plane axis.
    Example: back panel leaning back 10 deg from vertical, hinged at its bottom edge (y=380, z=0):
      base="front", offset=380, tilt_deg=..., tilt_axis="x", hinge=0  (check `normal` in the result).
    Returns the plane frame in model mm: origin (sketch 0,0), sketch_x, sketch_y, normal; a sketch point (a, b)
    lands at origin + a*sketch_x + b*sketch_y."""
    f = design._factor(units)
    args = {"document": document, "base": base, "offset": offset, "tilt_deg": tilt_deg, "tilt_axis": tilt_axis,
            "hinge": hinge, "point": point, "normal": normal, "x_dir": x_dir, "units": units}

    def job(app):
        doc = _scratch_doc(app, document)
        if point or normal:
            if base or offset or tilt_deg:
                raise ValueError("Give either point + normal (and x_dir), or base with offset / tilt_deg.")
            if not (point and normal):
                raise ValueError("point and normal go together.")
            return part.add_plane_at(doc, [float(v) * f for v in point], normal, x_dir)
        return part.add_plane(doc, base, offset * f, tilt_deg, tilt_axis, hinge * f)
    return await _write(job, "add_plane", args)


@mcp.tool(annotations=WRITE)
async def revolve(document: str, plane: str, points: list[list[float]], axis: list[list[float]],
                  angle_deg: float = 360.0, mode: str = "add", body: str | None = None,
                  cut_bodies: list[str] | None = None, offset: float = 0.0, units: str = "mm") -> dict:
    """REVOLVE a closed outline about an axis (turned parts, shafts, knobs, rings, grooves) in a scratch part.
    points: the HALF cross-section as a closed outline of [a, b] sketch points on `plane` (top/front/right or a
    plane_id from add_plane; axis mapping as in sketch_rectangle: front -> a = X, b = Z). It must lie on one
    side of the axis (touching it is fine). [a, b, bulge] = a true arc to the next point (see sketch_from_points).
    axis: two [a, b] points on the axis line, e.g. a vertical axis at x = 0 on the front plane:
    axis=[[0, 0], [0, 100]]. angle_deg: 360 = full turn (less for a partial revolve).
    mode="add": into the NEW body started with add_body (or into existing `body`); mode="cut": removes
    material only from cut_bodies (e.g. a groove). units: mm or in (points, axis, offset).
    Returns volume vs Pappus hand calculation (area x centroid distance x angle) and check."""
    f = design._factor(units)
    pts = [[float(p[0]) * f, float(p[1]) * f, *map(float, p[2:3])] for p in points]
    ax = [[float(p[0]) * f, float(p[1]) * f] for p in axis]
    args = {"document": document, "plane": plane, "points": points, "axis": axis, "angle_deg": angle_deg,
            "mode": mode, "body": body, "cut_bodies": cut_bodies, "offset": offset, "units": units}
    return await _write(lambda app: part.revolve(_scratch_doc(app, document), plane, pts, ax, angle_deg, mode, body,
                                                 cut_bodies, offset * f), "revolve", args)


@mcp.tool(annotations=WRITE)
async def loft(document: str, profile_ids: list[str], body: str | None = None) -> dict:
    """LOFT a solid through 2 or more cross-sections, in order (tapers, square-to-round transitions, flared
    shapes). Make each section first with sketch_rectangle / sketch_circle / sketch_from_points on
    parallel or angled planes (offset / add_plane), then loft(profile_ids=["P1", "P2", ...]).
    The solid goes into the NEW body started with add_body (or into existing `body`). Sections are lined up
    from their first corner (rectangles: their (x, y) corner; sketch_from_points: its first point), so draw
    them the same way round to avoid twist.
    Organic / free-form shapes: use sketch_from_points(smooth=true) sections -> smooth surface, no facets.
    Deep U-shaped sections: give each section split_at at matching points (bottom centre, rim tips /
    outermost points, inner centre). If a long loft fails, loft it in parts INTO the same body
    (body=...); tiny end sections (a nose) may need 2 sections per loft.
    Returns the new body's volume and box: compare with a hand calculation where one exists (e.g. frustum
    h/3 (A1 + A2 + sqrt(A1 A2)) for similar sections). Raises if the loft made no material."""
    args = {"document": document, "profile_ids": profile_ids, "body": body}
    return await _write(lambda app: part.loft(_scratch_doc(app, document), profile_ids, body), "loft", args)


@mcp.tool(annotations=WRITE)
async def sweep(document: str, plane: str, path: list[list[float]], section_profile_id: str,
                bend_radius: float = 0.0, offset: float = 0.0, body: str | None = None, units: str = "mm") -> dict:
    """SWEEP a cross-section along a path (bent tubes, rails, mouldings / profiles along an edge, frames).
    path: an OPEN polyline of [a, b] sketch points on `plane` (top/front/right or add_plane's plane_id; offset
    moves the plane); bend_radius rounds every corner (a bent tube), 0 = sharp corners.
    section_profile_id: a CLOSED profile from sketch_circle / sketch_rectangle / sketch_from_points drawn on a
    plane SQUARE to the path at its FIRST point (e.g. path starting along +X on the front plane -> draw the
    section on the right plane offset to the start's x). Into the NEW body from add_body, or existing `body`.
    units: mm or in (path, bend_radius, offset). Returns path_length_mm and volume (= area x length)."""
    f = design._factor(units)
    pts = [[float(p[0]) * f, float(p[1]) * f] for p in path]
    args = {"document": document, "plane": plane, "path": path, "section_profile_id": section_profile_id,
            "bend_radius": bend_radius, "offset": offset, "body": body, "units": units}
    return await _write(lambda app: part.sweep(_scratch_doc(app, document), plane, pts, section_profile_id,
                                               bend_radius * f, offset * f, body), "sweep", args)


@mcp.tool(annotations=WRITE)
async def sketch_rectangle(document: str, plane: str, x: float, y: float, width: float, height: float,
                           offset: float = 0.0, corner_radius: float = 0.0, units: str = "mm") -> dict:
    """Closed rectangle profile on a reference plane of a scratch part; returns `profile_id` for extrude.
    units: "mm" or "in" for every length here (inch drawings: pass inches, no conversion).
    corner_radius > 0 rounds all four corners. (x, y) is the corner in the
    sketch plane's 2D axes. Verified mapping to model axes:
      top:   sketch x -> +X, sketch y -> +Y, normal -> +Z
      front: sketch x -> +X, sketch y -> +Z, normal -> -Y   (note: normal points to -Y)
      right: sketch x -> +Y, sketch y -> +Z, normal -> +X
    offset creates a parallel plane that far along the plane normal (negative = opposite side).
    plane may also be a plane_id from add_plane (angled / tilted plane): coordinates are then in that plane's
    sketch axes, see the frame add_plane returned."""
    f = design._factor(units)
    args = {"document": document, "plane": plane, "x": x, "y": y, "width": width, "height": height,
            "offset": offset, "corner_radius": corner_radius, "units": units}
    return await _write(lambda app: part.sketch_rectangle(_scratch_doc(app, document), plane, x * f, y * f,
                                                          width * f, height * f, offset * f, corner_radius * f),
                        "sketch_rectangle", args)


@mcp.tool(annotations=WRITE)
async def sketch_shape(document: str, plane: str, kind: str, center: list[float], sides: int | None = None,
                       radius: float | None = None, across_flats: float | None = None, width: float | None = None,
                       height: float | None = None, rotation_deg: float = 0.0, offset: float = 0.0,
                       units: str = "mm") -> dict:
    """Closed REGULAR POLYGON or ELLIPSE profile centred at center=[a, b] in the sketch plane's 2D axes; returns
    `profile_id` for extrude / revolve. kind="polygon": sides (>= 3) + radius (centre to corner) or across_flats
    (flat to flat, e.g. a hex); kind="ellipse": width + height (full sizes). rotation_deg turns it in the plane.
    Plane, offset and axis mapping as in sketch_rectangle (slots = sketch_rectangle with corner_radius = half the
    width). units: "mm" or "in". Returns expected_area_mm2 to check the extruded volume."""
    from ..se import sketch_shapes
    f = design._factor(units)
    args = {"document": document, "plane": plane, "kind": kind, "center": center, "sides": sides, "radius": radius,
            "across_flats": across_flats, "width": width, "height": height, "rotation_deg": rotation_deg,
            "offset": offset, "units": units}
    return await _write(lambda app: sketch_shapes.sketch_shape(_scratch_doc(app, document), plane, kind, center, sides,
                                                               radius, across_flats, width, height, rotation_deg,
                                                               offset, f), "sketch_shape", args)


@mcp.tool(annotations=WRITE)
async def sketch_circle(document: str, plane: str, cx: float, cy: float, diameter: float,
                        offset: float = 0.0, units: str = "mm") -> dict:
    """Closed circle profile (a round bar, pin or hole) centred at (cx, cy) in the sketch plane's
    2D axes; returns `profile_id` for extrude. Plane, offset and axis mapping as in sketch_rectangle.
    units: "mm" or "in" for every length here."""
    f = design._factor(units)
    args = {"document": document, "plane": plane, "cx": cx, "cy": cy, "diameter": diameter, "offset": offset,
            "units": units}
    return await _write(lambda app: part.sketch_circle(_scratch_doc(app, document), plane, cx * f, cy * f,
                                                       diameter * f, offset * f), "sketch_circle", args)


@mcp.tool(annotations=WRITE)
async def sketch_from_points(document: str, plane: str, points: list[list[float]],
                             offset: float = 0.0, smooth: bool = False,
                             split_at: list[int] | None = None, splines: list[dict] | None = None,
                             units: str = "mm") -> dict:
    """Closed profile through points [[x, y], ...] (closed automatically) on a reference plane of a scratch
    part; returns `profile_id` for extrude / loft. plane, offset and the sketch-to-model axis mapping are the
    same as in sketch_rectangle. units: "mm" or "in" for points and offset.
    smooth=false (default): straight lines between the points (polygon, at least 3 points). A point [x, y, bulge]
      starts a TRUE ARC to the next point: bulge = tan(arc angle / 4), + = counter-clockwise (quarter circle
      0.41421, half circle 1); this is what read_shape returns.
    smooth=true: a SMOOTH curve through the points (B-spline, at least 4 points) - free-form and organic
      outlines: no facets. Give ~30-80 points, denser where the outline turns tightly.
    split_at (smooth only): point indices where the curve is split into separate smooth pieces joined end to
      end (index 0 is always a split). Use it for loft sections that must match point-to-point, e.g. a
      U-shaped section: [index of inner centre] or [right rim tip, inner centre, left rim tip].
    splines: EXACT curves instead of straight segments (read_shape gives them): [{at, degree, poles [[x, y], ...],
      knots, weights}]; `at` = index of the point where that segment starts, first / last pole = its two points."""
    f = design._factor(units)
    pts = [[float(p[0]) * f, float(p[1]) * f, *map(float, p[2:3])] for p in points]
    exact = [{**s, "poles": [[float(v) * f for v in p[:2]] for p in s["poles"]]} for s in splines or []]
    args = {"document": document, "plane": plane, "points": points, "offset": offset,
            "smooth": smooth, "split_at": split_at, "splines": splines, "units": units}
    return await _write(lambda app: part.sketch_from_points(_scratch_doc(app, document), plane, pts, offset * f, smooth,
                                                            split_at, exact), "sketch_from_points", args)


@mcp.tool(annotations=WRITE)
async def extrude(document: str, profile_id: str, distance: float | None = None,
                  direction: str = "normal", mode: str = "add", through_all: bool = False,
                  body: str | None = None, cut_bodies: list[str] | None = None, units: str = "mm") -> dict:
    """Extrude a profile from sketch_*. units: "mm" or "in" for distance.
    mode="add": the material becomes the NEW body started with add_body, or is added to the existing body
    named in `body` (exactly one of the two).
    mode="cut": removes material ONLY from the bodies listed in cut_bodies (names); other bodies are never
    touched. through_all=true (cuts only) ignores distance.
    direction: normal (along the plane normal, e.g. +Z for top), reverse, or symmetric (add only).
    Returns `changes` (created / volume change per body / unchanged, in mm3) plus every body's box (mm):
    check them."""
    f = design._factor(units)
    args = {"document": document, "profile_id": profile_id, "distance": distance,
            "direction": direction, "mode": mode, "through_all": through_all, "body": body,
            "cut_bodies": cut_bodies, "units": units}
    return await _write(lambda app: part.extrude(_scratch_doc(app, document), profile_id,
                                                 distance * f if distance else distance,
                                                 direction, mode, through_all, body, cut_bodies),
                        "extrude", args)
