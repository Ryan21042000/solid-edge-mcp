"""Shape builders: traced profiles (corners + radii), profile bodies, cushion lofts, rods."""
from __future__ import annotations

from mcp.server.mcpserver.exceptions import ToolError

from ..se import design
from ..se import shapes
from ..app import WRITE, mcp
from .bodies import add_body, list_bodies, mirror_body
from .finishing import add_round
from .sketches import extrude, loft, sketch_circle, sketch_from_points


# ---- shape builders (seating restructure 2026-11-28: proven skill recipes as tools, data in, no per-piece code) --
_PLANE_AXIS = {"right": 0, "front": 1, "top": 2}


def _corners_mm(corners: list[list[float]], f: float) -> list[list[float]]:
    out = []
    for c in corners:
        if len(c) not in (2, 3):
            raise ValueError("Each corner is [a, b] or [a, b, radius].")
        out.append([float(c[0]) * f, float(c[1]) * f, (float(c[2]) * f if len(c) == 3 else 0.0)])
    return out


@mcp.tool(annotations=WRITE)
async def sketch_profile(document: str, plane: str, corners: list[list[float]], offset: float = 0.0,
                         units: str = "mm") -> dict:
    """SMOOTH closed profile from SHARP CORNERS + RADIUS each - the way you trace a side view: corners =
    [[a, b, r], ...] in the plane's sketch axes (right plane: a = Y, b = Z; front: a = X, b = Z; top: a = X,
    b = Y), r = 0 for a sharp corner. Typical upholstery: waterfall front r 2-2.5", soft crown = a near-straight
    corner with r 15-25", concave crease r 0.5-1". Keep every CONVEX corner radius > 1.5 x any edge round you
    will add later (else the round degenerates). The server builds the points (no point lists needed) and draws
    one smooth closed spline. offset moves the plane (right plane: offset = X; top: offset = Z; front: offset = -Y).
    units: mm or in. Returns profile_id (for extrude / loft) and the point count."""
    f = design._factor(units)
    pts = shapes.rounded_outline(_corners_mm(corners, f), step=25.4, arc_step=7.6)
    r = await sketch_from_points(document, plane, [[round(a, 3), round(b, 3)] for a, b in pts], offset * f,
                                 True, None)
    r["points_generated"] = len(pts)
    return r


@mcp.tool(annotations=WRITE)
async def profile_body(document: str, name: str, plane: str, corners: list[list[float]], thickness: float,
                       start: float | None = None, edge_round: float = 0.0, round_faces: str = "both",
                       mirror_name: str | None = None, mirror_plane: str = "right", units: str = "mm") -> dict:
    """ONE named body from a traced profile (see sketch_profile for `corners`), extruded `thickness` along the
    plane's normal axis (right -> X, front -> Y, top -> Z): from model coordinate `start` toward +axis, or
    symmetric about 0 when start is omitted. edge_round rounds the outline edges of the two side faces
    (round_faces: both | start (min face) | end (max face) | none). mirror_name makes a mirrored copy
    (mirror_plane right/front/top). Use it for tailored upholstery panels, end frames, track arms, any
    side-view-defined body. units: mm or in. Returns the body box(es)."""
    f = design._factor(units)
    key = (plane or "").strip().lower()
    if key not in _PLANE_AXIS:
        raise ToolError("profile_body: plane must be right, front or top.")
    ax = _PLANE_AXIS[key]
    out: dict = {"document": document, "body": name}
    await add_body(document, name)
    if start is None:
        prof = await sketch_profile(document, key, corners, 0.0, units)
        await extrude(document, prof["profile_id"], thickness * f, "symmetric", "add")
    else:
        off = -start if key == "front" else start
        prof = await sketch_profile(document, key, corners, off, units)
        await extrude(document, prof["profile_id"], thickness * f, "reverse" if key == "front" else "normal", "add")
    out["points"] = prof.get("points_generated")
    boxes = {b["name"]: b for b in (await list_bodies(document))["design_bodies"]}
    b = boxes[name]
    lo, hi = b["bbox_min_mm"], b["bbox_max_mm"]
    rf = (round_faces or "both").lower()
    if edge_round and rf != "none":
        faces = {"both": (lo[ax], hi[ax]), "start": (lo[ax],), "end": (hi[ax],)}[rf]
        out["rounds"] = []
        for v in faces:
            mn = [c - 2.0 for c in lo]
            mx = [c + 2.0 for c in hi]
            mn[ax], mx[ax] = v - 2.0, v + 2.0
            try:
                r = await add_round(document, name, edge_round * f, None, mn, mx, False)
                out["rounds"].append({"face_mm": round(v, 2), "edges": r.get("edge_count")})
            except ToolError as e:
                out.setdefault("round_errors", []).append({"face_mm": round(v, 2), "error": str(e)[:200]})
    if mirror_name:
        await mirror_body(document, name, mirror_name, mirror_plane)
        out["mirror"] = mirror_name
    boxes = {b["name"]: b for b in (await list_bodies(document))["design_bodies"]}
    out["boxes_mm"] = {n: [boxes[n]["bbox_min_mm"], boxes[n]["bbox_max_mm"]] for n in (name, mirror_name) if n}
    return out


@mcp.tool(annotations=WRITE)
async def cushion_loft(document: str, name: str, corners: list[list[float]], ref_face: list[list[float]],
                       width: float, center: float = 0.0, closure: float = 1.0, crown: float = 0.05,
                       k_min: float = 0.55, corner: float = 1.0, units: str = "in") -> dict:
    """TIGHT CUSHION (seat / back) as ONE smooth side-to-side loft - the seating skill's accepted recipe
    (MODEL, 2026-11-28). corners = the cushion's SIDE profile traced from the side view (right-plane [Y, Z, r],
    see sketch_profile). ref_face = two points [[y0, z0], [y1, z1]] on the cushion's straight HIDDEN face (seat:
    the underside; back: the rear face): the crown across the width and the end closures shrink toward it.
    width across X centred on `center`; closure = length of the soft end roll (1" -> sides touch the end
    frames); crown = drop across the width (0.05 = 5 % of the thickness); k_min = thickness kept at the very
    side (keep the side's flat part BELOW the end frame's top, else it shows as a trench: 0.55 typical);
    corner = plan / front-view corner size. The profile stays exact at the centre. units: in or mm.
    Returns the body volume + box; 6-10 s."""
    f = design._factor(units)
    pc = _corners_mm(corners, f)
    rf = [[float(p[0]) * f, float(p[1]) * f] for p in ref_face]
    secs = shapes.cushion_sections(pc, rf, center * f, width * f, closure * f, crown, k_min, corner * f,
                                   unit=25.4, step=25.4, arc_step=7.6)
    await add_body(document, name)
    ids = []
    for s in secs:
        r = await sketch_from_points(document, "right", s["points"], s["c"], True, [s["split"]])
        ids.append(r["profile_id"])
    r = await loft(document, ids, None)
    b = next((x for x in r.get("bodies", []) if x.get("name") == name), {})
    return {"document": document, "body": name, "sections": len(secs), "volume_mm3": b.get("volume_mm3"),
            "bbox_min_mm": b.get("bbox_min_mm") or b.get("min"), "bbox_max_mm": b.get("bbox_max_mm") or b.get("max")}


@mcp.tool(annotations=WRITE)
async def add_rod(document: str, name: str, start: list[float], end: list[float], diameter: float,
                  mirror_name: str | None = None, mirror_plane: str = "right", units: str = "mm") -> dict:
    """ROUND ROD / TUBE / LEG between two model points (x, y, z) - vertical or leaning legs, glides, round bars,
    stretchers. Built as a loft between two circles on planes square to the rod's main axis (a leaning rod keeps
    round horizontal sections: fine for the small lean of chair legs). Hollow it afterwards with thin_wall if
    needed. mirror_name makes a mirrored copy (mirror_plane right/front/top). units: mm or in."""
    f = design._factor(units)
    p0 = [float(v) * f for v in start]
    p1 = [float(v) * f for v in end]
    d = [b - a for a, b in zip(p0, p1)]
    ax = max(range(3), key=lambda i: abs(d[i]))
    if abs(d[ax]) < 1e-6:
        raise ToolError("add_rod: start and end are the same point.")
    plane = {0: "right", 1: "front", 2: "top"}[ax]

    def sk(p):   # (sketch a, b, offset) for the plane square to the main axis
        if ax == 0:
            return p[1], p[2], p[0]
        if ax == 1:
            return p[0], p[2], -p[1]
        return p[0], p[1], p[2]
    await add_body(document, name)
    ids = []
    for p in (p0, p1):
        a, b, off = sk(p)
        ids.append((await sketch_circle(document, plane, a, b, diameter * f, off))["profile_id"])
    r = await loft(document, ids, None)
    out = {"document": document, "body": name, "axis": "xyz"[ax],
           "volume_mm3": next((x.get("volume_mm3") for x in r.get("bodies", []) if x.get("name") == name), None)}
    if mirror_name:
        await mirror_body(document, name, mirror_name, mirror_plane)
        out["mirror"] = mirror_name
    return out
