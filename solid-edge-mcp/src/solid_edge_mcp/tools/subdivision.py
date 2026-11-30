"""Subdivision modeling tools: smooth cage -> edge loops -> moves (tip / lift) -> creases -> named design body."""
from __future__ import annotations

from typing import Any

from ..core.safety import quiet_alerts
from ..se import design
from ..se import subdivision as sd
from ..app import WRITE, _scratch_doc, _write, mcp

def _m(v: float | None, f: float) -> float | None:
    return None if v is None else float(v) * f   # f = units -> m


def _regions(select: list[dict], f: float) -> list[dict]:
    if not select:
        raise ValueError("select: give at least one region")
    out = []
    for r in select:
        bad = set(r) - {"x", "y", "z"}
        if bad:
            raise ValueError(f"region keys are x, y, z; got {sorted(bad)}")
        out.append({k: [_m(b[0], f), _m(b[1], f)] for k, b in r.items() if b is not None})
    return out


@mcp.tool(annotations=WRITE)
async def subd_start(document: str, center: list[float], size: list[float], u_dir: Any = "x", v_dir: Any = "y",
                     units: str = "mm") -> dict:
    """SUBDIVISION modeling, step 1: a smooth cube CAGE (6 faces, all edges smooth). The smooth body computed from
    the cage lies INSIDE it (like a sphere in a cube); it reaches the cage where a face's grid is flat, so add
    support loops (subd_loop_cut) near the edges to make it fill the box. size = [U, V, W] along u_dir, v_dir and
    w = u x v (u_dir / v_dir: x, y, z, -x, ... or [dx, dy, dz], perpendicular), centred at `center`.
    Returns the feature name for the next subd_* calls (they default to the newest feature).
    Workflow: subd_start -> subd_loop_cut (ALL loops first, exact positions) -> subd_move (lift / tip)
    -> subd_crease (optional) -> subd_finish(name). Live rules (Design Intent) are turned off for the part."""
    f = design._factor(units) / 1000.0
    args = {"document": document, "center": center, "size": size, "u_dir": u_dir, "v_dir": v_dir, "units": units}

    def job(app: Any) -> dict:
        doc = _scratch_doc(app, document)
        with quiet_alerts(app):
            feat = sd.start_cage(doc, [c * f for c in center], [s * f for s in size], sd.direction(u_dir),
                                 sd.direction(v_dir))
        return {"document": doc.FullName, **sd.stats(feat)}
    return await _write(job, "subd_start", args)


@mcp.tool(annotations=WRITE)
async def subd_loop_cut(document: str, axis: Any, at: list[float], feature: str | None = None,
                        units: str = "mm") -> dict:
    """Cut EDGE LOOPS into a subdivision cage: one closed loop around the body on each plane {P . axis = a} for a in
    `at` (axis x / y / z or [dx, dy, dz]; for x/y/z `at` is simply that model coordinate). Every cage face the plane
    crosses is split (whole loops, never single faces: no n-gons). Loops close to an edge make it TIGHTER (the gap
    ~ the edge's radius); loops also create the cells you move later. Cut every loop BEFORE lifting."""
    f = design._factor(units) / 1000.0
    args = {"document": document, "axis": axis, "at": at, "feature": feature, "units": units}

    def job(app: Any) -> dict:
        doc = _scratch_doc(app, document)
        feat = sd.find_feature(doc, feature)
        with quiet_alerts(app):
            cuts = sd.loop_cuts(feat, sd.direction(axis), [a * f for a in at])
        return {"document": doc.FullName, "loops": cuts, **sd.stats(feat)}
    return await _write(job, "subd_loop_cut", args)


@mcp.tool(annotations=WRITE)
async def subd_move(document: str, select: list[dict], direction: Any, distance: float, kind: str = "faces",
                    mode: str = "tip", lift_segments: int = 1, feature: str | None = None, dry_run: bool = False,
                    units: str = "mm") -> dict:
    """Move cage FACES or EDGES of a subdivision cage along `direction` (x, -z, ... or [dx, dy, dz]) by `distance`.
    mode "tip" = plain move (shape the body); mode "lift" = EXTRUDE the selected faces (several adjacent faces
    = one region; new side faces with `lift_segments` rows) - for walls, raised parts, extensions. Edges: tip only.
    `select` = a list of REGIONS; an element is picked when ALL its corners lie inside ANY region. A region
    is {"x": [min, max], "y": [min, max], "z": [min, max]} in model coordinates (`units`); a missing axis or a null
    bound is open. Equal min and max pick on a plane: {"z": [400, 400]} = the cage faces lying at z 400.
    dry_run=true lists what the selection picks (count + centres) without moving."""
    f = design._factor(units) / 1000.0
    args = {"document": document, "select": select, "direction": direction, "distance": distance, "kind": kind,
            "mode": mode, "lift_segments": lift_segments, "feature": feature, "dry_run": dry_run, "units": units}
    m = {"tip": sd.TIP, "lift": sd.LIFT}.get((mode or "").lower())
    if m is None:
        raise ValueError("mode must be tip or lift")
    if kind == "edges" and m == sd.LIFT:
        raise ValueError("edges move with mode tip only")

    def job(app: Any) -> dict:
        doc = _scratch_doc(app, document)
        feat = sd.find_feature(doc, feature)
        elems = sd.select(feat, kind, _regions(select, f))
        out: dict = {"document": doc.FullName, "selected": len(elems)}
        if dry_run or not elems:
            out["centres_mm"] = sd.describe(elems, kind)
            if not elems:
                out["problems"] = ["nothing selected: check the regions (list the cage with dry_run)"]
            return out
        with quiet_alerts(app):
            if m == sd.LIFT:
                sd.set_lift_segments(feat, lift_segments)
            sd.move(feat, elems, sd.direction(direction), distance * f, m)
        out.update(sd.stats(feat))
        return out
    return await _write(job, "subd_move", args)


@mcp.tool(annotations=WRITE)
async def subd_crease(document: str, select: list[dict], value: int = 0, feature: str | None = None,
                      units: str = "mm") -> dict:
    """Edge sharpness of selected cage EDGES: 0 = sharp crease, 1 / 2 in between, 3 = smooth (the default of a
    subd_start cage). A crease ring makes e.g. a flat, sharp-edged face on a soft body.
    `select` = regions as in subd_move ({"x": [min, max], "y": ..., "z": ...}; an edge is picked when both ends
    lie inside any region)."""
    f = design._factor(units) / 1000.0
    args = {"document": document, "select": select, "value": value, "feature": feature, "units": units}

    def job(app: Any) -> dict:
        doc = _scratch_doc(app, document)
        feat = sd.find_feature(doc, feature)
        with quiet_alerts(app):
            n = sd.crease(feat, _regions(select, f), value)
        return {"document": doc.FullName, "edges": n, "value": value, **sd.stats(feat)}
    return await _write(job, "subd_crease", args)


@mcp.tool(annotations=WRITE)
async def subd_finish(document: str, name: str, feature: str | None = None) -> dict:
    """Finish subdivision modeling: the smooth body becomes a named DESIGN body (`name`; the cage stays as a
    hidden construction). Then it works with every other tool (measure, check_design, rounds-free booleans...)."""
    args = {"document": document, "name": name, "feature": feature}

    def job(app: Any) -> dict:
        doc = _scratch_doc(app, document)
        feat = sd.find_feature(doc, feature)
        with quiet_alerts(app):
            body = sd.to_design_body(doc, feat, name)
        return {"document": doc.FullName, "feature": feat.Name, "design_body": body}
    return await _write(job, "subd_finish", args)


@mcp.tool(annotations=WRITE)
async def soft_block(document: str, name: str, corner: list[float], size: list[float], u_dir: Any = "x",
                     v_dir: Any = "y", loops: list[float] | None = None, dome: float = 0.0,
                     dome_extra_v0: float = 0.0, bulge_u: float = 0.0, bulge_v0: float = 0.0, bulge_v1: float = 0.0,
                     taper: float = 0.0, taper_side: str = "max", units: str = "mm") -> dict:
    """ONE named soft body in one call (subdivision): a block with rounded edges, an optional DOMED top and
    softly BULGED sides - for soft, padded or organic block shapes.
    Box: from `corner` (its min corner in the frame) with size [U, V, W] along u_dir, v_dir and w = u x v (the
    dome is on the +w face; u_dir / v_dir: x, y, z, -x... or [dx, dy, dz] for tilted blocks).
    loops = [s_u, s_v0, s_v1, s_w_base, s_w_top] support-loop distances from the edges (smaller = tighter edge;
    s_v0 / s_v1 = the v = 0 / v = V sides; default 25.4, 25.4, 25.4, 15.2, 25.4 mm).
    dome: the top's perimeter drops by this while its centre stays at W (+ dome_extra_v0 more along v = 0).
    bulge_u / bulge_v0 / bulge_v1: the side faces' centre pushes out (u sides / v = 0 / v = V); the body then
    reaches about the box + bulge, so shrink the box by the bulge to land on a target outline.
    taper: the u = U side ("max") or u = 0 side ("min") narrows by taper x (1 - v / V).
    Returns the design body's volume and box."""
    f = design._factor(units) / 1000.0
    args = {"document": document, "name": name, "corner": corner, "size": size, "u_dir": u_dir, "v_dir": v_dir,
            "loops": loops, "dome": dome, "dome_extra_v0": dome_extra_v0, "bulge_u": bulge_u,
            "bulge_v0": bulge_v0, "bulge_v1": bulge_v1, "taper": taper, "taper_side": taper_side, "units": units}
    if loops is None:
        lp = [x / 1000.0 for x in (25.4, 25.4, 25.4, 15.2, 25.4)]
    elif len(loops) == 5:
        lp = [x * f for x in loops]
    else:
        raise ValueError("loops = [s_u, s_v0, s_v1, s_w_base, s_w_top]")
    if taper_side not in ("min", "max"):
        raise ValueError("taper_side must be min or max")

    def job(app: Any) -> dict:
        doc = _scratch_doc(app, document)
        fr = sd.Frame([c * f for c in corner], sd.direction(u_dir), sd.direction(v_dir))
        with quiet_alerts(app):
            out = sd.soft_block(doc, name, fr, [s * f for s in size], lp, dome * f, dome_extra_v0 * f,
                                bulge_u * f, bulge_v0 * f, bulge_v1 * f, taper * f, taper_side)
        return {"document": doc.FullName, **out}
    return await _write(job, "soft_block", args)
