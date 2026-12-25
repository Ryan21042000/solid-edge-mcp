"""Shape builders: traced profiles (corners + radii), profile bodies, scaled profile lofts, rods."""
from __future__ import annotations

from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

from ..se import bars, design
from ..se import shapes
from ..app import WRITE, _scratch_doc, _write, mcp
from ..core.safety import quiet_alerts
from .bodies import add_body, list_bodies, mirror_body
from .finishing import add_round
from .sketches import extrude, loft, sketch_from_points


# ---- shape builders: data in (corners, stations), no point lists ------------------------------------------------
_PLANE_AXIS = {"right": 0, "front": 1, "top": 2}


def _corners_mm(corners: list[list[float]], f: float) -> list[list[float]]:
    out = []
    for c in corners:
        if len(c) not in (2, 3):
            raise ValueError("Each corner is [a, b] or [a, b, radius].")
        out.append([float(c[0]) * f, float(c[1]) * f, (float(c[2]) * f if len(c) == 3 else 0.0)])
    return out


# Point spacing of sketch_profile outlines (straights, arcs). EVEN 2 mm spacing: with 25.4 / 7.6 the smooth spline
# overshot where the spacing jumped (a 30" bar came out 30.05 long and 0.12 below its base line); 2 mm keeps it
# within 0.001" (gotchas G42, 2026-11-30).
STEP_MM, ARC_STEP_MM = 2.0, 2.0


@mcp.tool(annotations=WRITE)
async def sketch_profile(document: str, plane: str, corners: list[list[float]], offset: float = 0.0,
                         units: str = "mm", exact: bool = False) -> dict:
    """SMOOTH closed profile from SHARP CORNERS + RADIUS each - the way you trace an outline from a drawing view:
    corners = [[a, b, r], ...] in the plane's sketch axes (right plane: a = Y, b = Z; front: a = X, b = Z; top:
    a = X, b = Y), r = 0 for a sharp corner; a large radius on a near-straight corner gives a gentle curve. One
    smooth spline can't make a truly sharp corner: an r = 0 corner bulges ~0.2 mm past its point; where the exact
    size matters, give such corners a small radius (e.g. 4 mm / 0.15"). Keep
    every CONVEX corner radius > 1.5 x any edge round you will add later (else the round degenerates). The server
    builds the points (no point lists needed) and draws one smooth closed spline. offset moves the plane (right
    plane: offset = X; top: offset = Z; front: offset = -Y). units: mm or in. Returns profile_id (for extrude /
    loft) and the point count. exact=true draws TRUE straight lines and tangent ARCS instead (sharp corners stay
    sharp, a radius is a real arc: rounded corner cuts, fillet shapes, machined parts); a concave corner's radius
    is an inside arc. For a CUT, let the outline run ~0.5 mm past the body's faces (an outline ending exactly on
    a face, e.g. a corner arc tangent to both faces, makes Solid Edge cut the wrong side; extrude then warns).
    Returns lines / arcs counts and expected_area_mm2 then."""
    f = design._factor(units)
    if exact:
        from ..app import _scratch_doc, _write
        from ..se import sketch_exact
        cmm = _corners_mm(corners, f)
        args = {"document": document, "plane": plane, "corners": corners, "offset": offset, "units": units,
                "exact": True}
        return await _write(lambda app: sketch_exact.draw(_scratch_doc(app, document), plane, cmm, offset * f),
                            "sketch_profile", args)
    pts = shapes.rounded_outline(_corners_mm(corners, f), step=STEP_MM, arc_step=ARC_STEP_MM)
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
    (mirror_plane right/front/top). For any body defined by one view's outline. units: mm or in.
    Returns the body box(es)."""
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
async def profile_loft(document: str, name: str, plane: str, corners: list[list[float]],
                       anchor: list[list[float]], stations: list[dict], units: str = "mm") -> dict:
    """ONE named body as a smooth LOFT through scaled copies of a single traced profile (see sketch_profile for
    `corners`) - tapered, crowned or soft-ended shapes without writing sections point by point.
    anchor: two points [[a0, b0], [a1, b1]] (sketch coordinates) on a straight line of the profile; scaling
    happens toward that line. stations: [{"offset": o, "scale": k, "stretch": s}, ...] in loft order, at least 2:
      offset  = model coordinate along the plane's normal (right -> X, front -> Y, top -> Z), strictly
                increasing or decreasing;
      scale   = distance from the anchor line x k (1 = the profile as traced, smaller = thinner toward the line);
      stretch = size along the anchor line x s about the profile's middle (optional, default 1).
    Every section gets the same point structure, so the loft does not twist. The loft ends flat at the first
    and last station; small scale / stretch at the end stations gives soft, rounded ends. units: mm or in
    (offsets and anchor). Returns the body volume + box; ~0.5 s per station."""
    f = design._factor(units)
    key = (plane or "").strip().lower()
    if key not in _PLANE_AXIS:
        raise ToolError("profile_loft: plane must be right, front or top.")
    try:
        secs = shapes.scaled_sections(_corners_mm(corners, f), [[float(p[0]) * f, float(p[1]) * f] for p in anchor],
                                      [{**s, "offset": float(s["offset"]) * f} for s in stations],
                                      step=25.4, arc_step=7.6)
    except (KeyError, TypeError, ValueError) as e:
        raise ToolError(f"profile_loft: {e}") from None
    await add_body(document, name)
    ids = []
    for s in secs:
        off = -s["offset"] if key == "front" else s["offset"]   # sketch offset: front plane's normal is -Y
        r = await sketch_from_points(document, key, s["points"], off, True, [s["split"]])
        ids.append(r["profile_id"])
    r = await loft(document, ids, None)
    b = next((x for x in r.get("bodies", []) if x.get("name") == name), {})
    return {"document": document, "body": name, "sections": len(secs), "volume_mm3": b.get("volume_mm3"),
            "bbox_min_mm": b.get("bbox_min_mm") or b.get("min"), "bbox_max_mm": b.get("bbox_max_mm") or b.get("max")}


@mcp.tool(annotations=WRITE)
async def add_rod(document: str, name: str, start: list[float], end: list[float], diameter: float,
                  end_diameter: float | None = None, mirror_name: str | None = None, mirror_plane: str = "right",
                  units: str = "mm") -> dict:
    """ROUND ROD / BAR / PIN between two model points (x, y, z), upright or leaning, as one native body. The ends are square to x, y
    or z, whichever the rod runs along most (an upright leaning one stands flat). diameter is measured square to the rod;
    end_diameter = a tapered rod (diameter at start, end_diameter at end). mirror_name makes a mirrored copy (mirror_plane
    right/front/top). Bent, hollow, square or curved: add_bar."""
    args = {"document": document, "name": name, "start": start, "end": end, "diameter": diameter, "end_diameter": end_diameter,
            "mirror_name": mirror_name, "mirror_plane": mirror_plane, "units": units}

    def job(app: Any) -> dict:
        doc = _scratch_doc(app, document)
        d = [abs(b - a) for a, b in zip(start, end)]
        with quiet_alerts(app):
            out = bars.add_bar(doc, name, [start, end], sizes=[diameter, end_diameter or diameter], ends="xyz"[d.index(max(d))], units=units)
            if mirror_name:
                m = design.mirror_body(doc, name, mirror_name, mirror_plane)
                out["mirror"] = {"body": mirror_name, "check": m["check"]}
        return out
    return await _write(job, "add_rod", args)
