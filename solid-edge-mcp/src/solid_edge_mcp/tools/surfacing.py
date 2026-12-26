"""Surfacing tools: 3D curves -> surfaces -> solid (curve / surface network method)."""
from __future__ import annotations

from typing import Any

from ..core.safety import quiet_alerts
from ..se import design, skin, spline_surface
from ..se import surfacing as sf
from ..se.session import resolve_document
from ..app import READ_ONLY, WRITE, _run, _scratch_doc, _write, mcp


def _pts(points: list[list[float]], f: float, dim: int) -> list[list[float]]:
    out = []
    for p in points:
        if len(p) != dim:
            raise ValueError(f"each point needs {dim} coordinates, got {p}")
        out.append([float(c) * f for c in p])
    return out


def _job(document: str, fn) -> Any:
    def job(app: Any) -> dict:
        doc = _scratch_doc(app, document)
        with quiet_alerts(app):
            out = fn(doc)
        return {"document": doc.FullName, **out}
    return job


@mcp.tool(annotations=WRITE)
async def curve_3d(document: str, points: list[list[float]], units: str = "mm") -> dict:
    """SURFACING, step 1: a smooth 3D curve through points [[x, y, z], ...] (model coordinates). Use for boundary
    edges and guide wires of surface_patch. Curves that should meet must use EXACTLY the same corner points.
    Returns curve_id (C1, C2 ... valid until the server restarts) and the end points.
    Surfacing workflow: curves (curve_3d / cross_curve) -> surfaces (surface_patch / extrude_surface /
    skin_surface) -> surfaces_to_solid (named design body) or cut_with_surface (shape an existing body)."""
    f = design._factor(units) / 1000.0
    args = {"document": document, "points": points, "units": units}
    p = _pts(points, f, 3)
    return await _write(_job(document, lambda doc: sf.curve_3d(doc, p)), "curve_3d", args)


@mcp.tool(annotations=WRITE)
async def cross_curve(document: str, view1: str, points1: list[list[float]], view2: str,
                      points2: list[list[float]], units: str = "mm") -> dict:
    """A 3D curve from TWO VIEWS of it (like a projected curve): its outline in one view (e.g. top: the plan
    shape) combined with its outline in another (e.g. right: the side profile). Points are 2D in each view's
    model axes: top = [x, y], front = [x, z], right = [y, z]. The two outlines must overlap along the axis they
    share (top + right share y). Returns curve_id."""
    f = design._factor(units) / 1000.0
    args = {"document": document, "view1": view1, "points1": points1, "view2": view2, "points2": points2,
            "units": units}
    p1, p2 = _pts(points1, f, 2), _pts(points2, f, 2)
    return await _write(_job(document, lambda doc: sf.cross_curve(doc, view1, p1, view2, p2)), "cross_curve", args)


@mcp.tool(annotations=WRITE)
async def surface_patch(document: str, boundary: list[str], guides: list[str] | None = None) -> dict:
    """A surface bounded by 3+ curves (curve_ids) forming a CLOSED loop in order (their ends must meet exactly).
    guides = curve_ids of guide wires inside the loop (ends on the boundary): the surface passes through them
    (e.g. a crown along the middle). One smooth face. Returns surface_id (S1 ...), area, range and the normal at
    its middle (the side reference for cut_with_surface)."""
    args = {"document": document, "boundary": boundary, "guides": guides}
    return await _write(_job(document, lambda doc: sf.surface_patch(doc, boundary, guides or [])),
                        "surface_patch", args)


@mcp.tool(annotations=WRITE)
async def extrude_surface(document: str, profile_id: str, distance: float, direction: str = "normal",
                          units: str = "mm") -> dict:
    """A surface swept straight from a sketch profile (profile_id from sketch_profile / sketch_from_points /
    sketch_rectangle ...): e.g. the walls of a plan outline as one surface tube. direction: normal | reverse |
    symmetric (along the sketch plane's normal). The profile is used up. Returns surface_id."""
    f = design._factor(units) / 1000.0
    args = {"document": document, "profile_id": profile_id, "distance": distance, "direction": direction,
            "units": units}
    return await _write(_job(document, lambda doc: sf.extrude_surface(doc, profile_id, distance * f, direction)),
                        "extrude_surface", args)


@mcp.tool(annotations=WRITE)
async def skin_surface(document: str, sections: list, guides: list[list[list[float]]] | None = None, closed: bool = False,
                       extend: float = 0.0, units: str = "mm") -> dict:
    """A smooth SKIN through 2 or more curves, one after the other, exact at every point given.
    sections = [[[x, y, z], ...], ...]: each a curve anywhere in space, in order; the counts may differ, equal counts with points that
    belong together give the most even skin. closed=true: every section is a closed loop. extend: how far the skin runs on past its
    open sides, for cut_with_surface or surfaces_to_solid.
    guides (only for exactly 2 sections, each {"plane": "front" | "right" | "top", "points": [[x, y, z], ...]} lying in a plane parallel
    to that base plane): [[[x, y, z], ...], ...] curves between them, each starting exactly on a point of section 1 and ending on one of
    section 2, not at the sections' ends.
    Returns surface_id. A closed solid through sections in one call: section_body."""
    f = design._factor(units)
    args = {"document": document, "sections": sections, "guides": guides, "closed": closed, "extend": extend, "units": units}
    if guides:
        secs = []
        for s in sections:
            plane = (s.get("plane") or "").strip().lower() if isinstance(s, dict) else ""
            if plane not in ("front", "right", "top"):
                raise ValueError('with guides each section is {"plane": "front" | "right" | "top", "points": [...]}')
            secs.append((plane, _pts(s.get("points") or [], f / 1000, 3)))
        gs = [_pts(g, f / 1000, 3) for g in guides]
        return await _write(_job(document, lambda doc: sf.skin_surface(doc, secs, gs)), "skin_surface", args)
    skinned = skin.skin([_pts(s.get("points") or [] if isinstance(s, dict) else s, f, 3) for s in sections], closed)
    return await _write(_job(document, lambda doc: spline_surface.spline_surface(doc, skinned, extend * f, "skin")), "skin_surface", args)


@mcp.tool(annotations=WRITE)
async def surfaces_to_solid(document: str, surfaces: list[str], name: str, method: str = "intersect") -> dict:
    """Surfaces (surface_ids) -> ONE named design body.
    method "intersect": OVERSIZED surfaces that cross each other completely (e.g. a wall tube from
    extrude_surface + a crowned top patch + a bottom patch, each reaching past the others) are trimmed against
    each other automatically - no exact boundaries needed.
    method "stitch": a CLOSED set of surfaces whose edges meet exactly (patches built from shared curves).
    The surfaces are hidden afterwards. Returns the body's volume and box."""
    args = {"document": document, "surfaces": surfaces, "name": name, "method": method}
    return await _write(_job(document, lambda doc: sf.surfaces_to_solid(doc, surfaces, name, method)),
                        "surfaces_to_solid", args)


@mcp.tool(annotations=WRITE)
async def cut_with_surface(document: str, body: str, surface: str, remove_toward: list[float]) -> dict:
    """Shape a design body with a surface: removes the material on one side of `surface` (surface_id; it must
    cross the body completely). remove_toward = a direction [dx, dy, dz] pointing to the side to REMOVE, e.g.
    [0, 0, 1] = everything above a crowned surface (the top follows the surface). Returns removed volume."""
    args = {"document": document, "body": body, "surface": surface, "remove_toward": remove_toward}
    if len(remove_toward) != 3:
        raise ValueError("remove_toward = [dx, dy, dz]")
    return await _write(_job(document, lambda doc: sf.cut_with_surface(doc, body, surface,
                                                                       [float(v) for v in remove_toward])),
                        "cut_with_surface", args)


@mcp.tool(annotations=READ_ONLY)
async def list_surfaces(document: str | None = None) -> dict:
    """Curves and surfaces made in this server session for a part (ids, ends, areas, normals). Read-only."""
    return await _run(lambda app: {"document": resolve_document(app, document).FullName,
                                   **sf.registry(resolve_document(app, document))}, "list_surfaces")


@mcp.tool(annotations=WRITE)
async def revolve_surface(document: str, plane: str, points: list[list[float]], axis: list[list[float]],
                          angle_deg: float = 360.0, offset: float = 0.0, units: str = "mm") -> dict:
    """A REVOLVED SURFACE: an open polyline `points` ([[a, b], ...] in the plane's sketch axes, as for revolve) turned
    about the axis line through axis[0] -> axis[1] by angle_deg (a lampshade, a dome skin, a cone). plane: top / front
    / right or a plane_id; offset moves it along its normal. Returns surface_id (for surfaces_to_solid /
    cut_with_surface / split_body). Solid revolves: revolve."""
    f = design._factor(units)
    args = {"document": document, "plane": plane, "points": points, "axis": axis, "angle_deg": angle_deg,
            "offset": offset, "units": units}
    pts = [[float(v) * f for v in p] for p in points]
    ax = [[float(v) * f for v in p] for p in axis]
    return await _write(_job(document, lambda doc: sf.revolve_surface(doc, plane, pts, ax, angle_deg, offset * f)),
                        "revolve_surface", args)


@mcp.tool(annotations=WRITE)
async def copy_surface(document: str, body: str, side: str | None = None, at: list | None = None,
                       units: str = "mm") -> dict:
    """COPY SURFACE: copy faces of a body as a construction surface (the body is unchanged), e.g. to split /
    cut another body with exactly that shape. FACE: side ("+x" / "top" ...) or at=[x, y, z] (list = several).
    Returns surface_id."""
    from ..se import faces as se_faces, part as se_part
    f = design._factor(units)
    args = {"document": document, "body": body, "side": side, "at": at, "units": units}

    def run(doc):
        m = se_part._model_named(doc, body)
        return sf.copy_surface(doc, se_faces._faces_for(m, side, at, f, units, "copy_surface"))
    return await _write(_job(document, run), "copy_surface", args)
