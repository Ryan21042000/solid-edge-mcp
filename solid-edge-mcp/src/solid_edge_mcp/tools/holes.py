"""Hole tools: simple holes, hole features, saved hole settings, feature patterns."""
from __future__ import annotations

from mcp.server.mcpserver.exceptions import ToolError

from ..se import design
from ..core.safety import log_action
from ..app import READ_ONLY, WRITE, _scratch_doc, _write, mcp


@mcp.tool(annotations=WRITE)
async def add_holes(document: str, body: str, face: str, diameter: float, positions: list[list[float]],
                    depth: float | None = None, through: bool = False, units: str = "mm") -> dict:
    """Drill round holes into ONE body of a scratch part (basic way: circles sketched on the face + one
    extruded cut; only this body is cut). Many holes in one call (e.g. a shelf-pin row).
    face: the side drilled from: top, bottom, left, right, front, back (= +z, -z, -x, +x, -y, +y), or
    inside / outside (on the panel's thin axis: the face toward / away from the model center X=0).
    positions: hole centers in MODEL coordinates on the face's two other axes, in X/Y/Z order:
      top/bottom face -> [x, y]; left/right/inside/outside of a side panel -> [y, z]; front/back -> [x, z].
    depth: blind hole depth, OR through=true for through the whole body. units: "mm" or "in".
    Returns removed vs expected volume (count x pi r^2 x depth) and check=ok/MISMATCH."""
    args = {"document": document, "body": body, "face": face, "diameter": diameter, "positions": positions,
            "depth": depth, "through": through, "units": units}
    return await _write(lambda app: design.add_holes(_scratch_doc(app, document), body, face, diameter, positions,
                                                     depth, through, units), "add_holes", args)


@mcp.tool(annotations=READ_ONLY)
async def list_hole_settings(filter_text: str | None = None) -> dict:
    """Named hole presets in our hole settings profile (hole_settings.json), seeded from the user's Solid Edge
    Hole 'Saved Settings' (e.g. "MINI-FIX-CAM", "2A_5 x 15 ADJ SHLF BORING", "SHLF PIN HOLE 1/4 X 7/16").
    filter_text narrows by name. Values in mm / degrees. Use a name as add_hole_feature(setting=...)."""
    from ..se import hole_settings
    return hole_settings.list_settings(filter_text)


@mcp.tool(annotations=WRITE)
async def save_hole_setting(name: str, hole_type: str, diameter: float, depth: float | None = None,
                            through: bool = False, bottom_angle: float = 0.0,
                            counterbore_diameter: float | None = None, counterbore_depth: float | None = None,
                            countersink_diameter: float | None = None, countersink_angle: float | None = None,
                            units: str = "mm", note: str | None = None, overwrite: bool = False) -> dict:
    """Add a named preset to OUR hole settings profile (hole_settings.json in the server folder; Solid Edge's
    own settings file is never touched). hole_type simple | counterbore | countersink; depth (blind) or
    through=true; angles in degrees; units mm or in. overwrite=true replaces a preset with the same name."""
    from ..se import hole_settings
    f = design._factor(units)
    mm = (lambda v: None if v is None else float(v) * f)
    args = {"name": name, "hole_type": hole_type, "diameter": diameter, "depth": depth, "through": through,
            "bottom_angle": bottom_angle, "counterbore_diameter": counterbore_diameter,
            "counterbore_depth": counterbore_depth, "countersink_diameter": countersink_diameter,
            "countersink_angle": countersink_angle, "units": units, "note": note, "overwrite": overwrite}
    try:
        out = hole_settings.save_setting(name, hole_type, mm(diameter), through, mm(depth), bottom_angle,
                                         mm(counterbore_diameter), mm(counterbore_depth), mm(countersink_diameter),
                                         countersink_angle, note, overwrite)
    except ValueError as e:
        log_action("save_hole_setting", args, str(hole_settings.OWN_FILE), "error", str(e))
        raise ToolError(str(e)) from e
    log_action("save_hole_setting", args, str(hole_settings.OWN_FILE), "ok", out["saved"])
    return out


@mcp.tool(annotations=WRITE)
async def add_hole_feature(document: str, body: str, face: str, positions: list[list[float]],
                           diameter: float | None = None, setting: str | None = None,
                           hole_type: str = "simple", depth: float | None = None, through: bool = False,
                           counterbore_diameter: float | None = None, counterbore_depth: float | None = None,
                           countersink_diameter: float | None = None, countersink_angle: float = 82.0,
                           bottom_angle: float = 0.0, units: str = "mm") -> dict:
    """Real Solid Edge HOLE features (the Hole command) in ONE body of a scratch part; many holes per call,
    only this body is cut. Use it for counterbores / countersinks / drill-point bottoms; for plain round
    holes add_holes (sketch + cut) works too.
    setting: name of a saved hole preset (list_hole_settings), e.g. "MINI-FIX-CAM": it supplies type, sizes and
    depth, so only body / face / positions are needed (a depth or through=true here overrides its extent).
    face / positions: same rules as add_holes (top/bottom/left/right/front/back/+x.../inside/outside;
    positions = model coordinates on the face's two other axes, X/Y/Z order).
    hole_type: "simple" | "counterbore" (needs counterbore_diameter + counterbore_depth) |
    "countersink" (needs countersink_diameter; countersink_angle in DEGREES, default 82).
    depth (blind, measured from the face to the flat shoulder) OR through=true.
    bottom_angle (blind only, degrees): 0 = flat bottom (default), 118 = drill point.
    Returns removed vs hand-calculated volume and check=ok/MISMATCH."""
    args = {"document": document, "body": body, "face": face, "diameter": diameter, "positions": positions,
            "hole_type": hole_type, "depth": depth, "through": through,
            "counterbore_diameter": counterbore_diameter, "counterbore_depth": counterbore_depth,
            "countersink_diameter": countersink_diameter, "countersink_angle": countersink_angle,
            "bottom_angle": bottom_angle, "units": units, "setting": setting}
    return await _write(lambda app: design.add_hole_feature(
        _scratch_doc(app, document), body, face, diameter, positions, hole_type, depth, through,
        counterbore_diameter, counterbore_depth, countersink_diameter, countersink_angle, bottom_angle, units,
        setting), "add_hole_feature", args)


@mcp.tool(annotations=WRITE)
async def pattern_features(document: str, body: str, features: list[str], kind: str = "rectangular",
                           axis1: str = "x", count1: int = 2, spacing1: float = 0.0, axis2: str | None = None,
                           count2: int = 1, spacing2: float = 0.0, center: list[float] | None = None,
                           axis: str = "z", count: int = 0, angle_deg: float | None = None,
                           units: str = "mm") -> dict:
    """PATTERN features (holes, cutouts, slots...) of ONE body of a scratch part; the copies stay in that body.
    features: feature names, e.g. the 'features_created' that add_holes / add_hole_feature return (or list_features).
    kind="rectangular": count1 copies along axis1 (x/y/z) at spacing1, optionally count2 along axis2 at spacing2.
      Counts include the original; copies go toward +axis (put the original at the low end).
    kind="circular": `count` copies around the line through center=[x, y, z] parallel to `axis` (z = around a
      vertical axis); angle_deg = step between copies (default 360/count).
    Returns instances and volume_change_mm3: it should equal (instances - 1) x one feature's volume."""
    args = {"document": document, "body": body, "features": features, "kind": kind, "axis1": axis1,
            "count1": count1, "spacing1": spacing1, "axis2": axis2, "count2": count2, "spacing2": spacing2,
            "center": center, "axis": axis, "count": count, "angle_deg": angle_deg, "units": units}
    return await _write(lambda app: design.pattern_features(
        _scratch_doc(app, document), body, features, kind, axis1, count1, spacing1, axis2, count2, spacing2, center,
        axis, count, angle_deg, units), "pattern_features", args)
