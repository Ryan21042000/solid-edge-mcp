"""Subdivision modeling tools: smooth cage -> edge loops -> moves (tip / lift) -> creases -> named design body."""
from __future__ import annotations

from typing import Any

import numpy as np

from ..core.safety import quiet_alerts
from ..se import design
from ..se import subdivision as sd
from ..se.session import resolve_document
from ..app import READ_ONLY, WRITE, _run, _scratch_doc, _write, mcp

AXIS = {"x": 0, "y": 1, "z": 2}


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
                     shape: str = "cube", segments: list[int] | None = None, units: str = "mm") -> dict:
    """SUBDIVISION modeling, step 1: a CAGE; Solid Edge computes the smooth body from it. The body lies INSIDE a closed cage (like a sphere in a
    cube) and reaches it only where the grid is flat; loops near an edge (subd_loop_cut) make that edge tighter.
    shape: cube (all edges smooth) | sheet (one open layer U x V, size W ignored) | cylinder (size [diameter, same, height]) | torus (size
    [outer diameter, same, tube diameter]); for these two the size is the smooth body's. segments: even rows, cube [U, V, W], sheet [U, V], cylinder [around, high], torus [around the tube,
    around the ring]. size = [U, V, W] along u_dir, v_dir and w = u x v (x, y, z, -x, ... or [dx, dy, dz], perpendicular), centred at `center`.
    Returns the feature name for the next subd_* calls (they default to the newest feature).
    WAYS TO SHAPE IT: (a) by numbers: subd_start with segments -> subd_points -> subd_place (the smooth body goes through your points);
    (b) by hand: subd_loop_cut (all loops first) -> subd_move, subd_edit -> subd_crease; (c) from an existing body or mesh: subd_start round
    it -> subd_fit. Always last: subd_finish(name). Few points make smooth shapes: start coarse. Turns the part's live rules off."""
    f = design._factor(units) / 1000.0
    args = {"document": document, "center": center, "size": size, "u_dir": u_dir, "v_dir": v_dir, "shape": shape,
            "segments": segments, "units": units}

    def job(app: Any) -> dict:
        doc = _scratch_doc(app, document)
        with quiet_alerts(app):
            feat = sd.start_cage(doc, [c * f for c in center], [s * f for s in size], sd.direction(u_dir),
                                 sd.direction(v_dir), (shape or "cube").strip().lower(), segments)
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
    """Move cage FACES, EDGES or POINTS (kind) of a subdivision cage along `direction` (x, -z, ... or [dx, dy, dz]) by `distance`.
    mode "tip" = plain move (shape the body); mode "lift" = EXTRUDE the selected faces (several adjacent faces
    = one region; new side faces with `lift_segments` rows) - for walls, raised parts, extensions. Edges: tip, or lift the rim of an open
    cage (new faces grow from it). Points: tip only. Single points to exact places: subd_place.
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
    if kind == "points" and m == sd.LIFT:
        raise ValueError("points move with mode tip only")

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
            if kind == "edges" and m == sd.LIFT:
                sd.need_rim(feat, elems)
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
async def subd_finish(document: str, name: str, feature: str | None = None, thickness: float | None = None,
                      units: str = "mm") -> dict:
    """Finish subdivision modeling: the smooth body becomes a named DESIGN body (`name`; the cage stays as a
    hidden construction). Then it works with every other tool (measure, check_design, rounds-free booleans...).
    An OPEN cage (sheet, lifted rim) needs thickness: a shell that thick on the sheet's outer side, negative = on the other side."""
    f = design._factor(units) / 1000.0
    args = {"document": document, "name": name, "feature": feature, "thickness": thickness, "units": units}

    def job(app: Any) -> dict:
        doc = _scratch_doc(app, document)
        feat = sd.find_feature(doc, feature)
        with quiet_alerts(app):
            body = sd.to_design_body(doc, feat, name, _m(thickness, f))
        return {"document": doc.FullName, "feature": feat.Name, "design_body": body}
    return await _write(job, "subd_finish", args)


@mcp.tool(annotations=READ_ONLY)
async def subd_points(document: str | None = None, feature: str | None = None, select: list[dict] | None = None, faces: bool = False,
                      units: str = "mm") -> dict:
    """READ a subdivision cage as numbers. points = [[no, x, y, z, sx, sy, sz], ...]: the cage point and the place on the smooth body that
    belongs to it. select = regions as in subd_move (omitted = all points). faces=true adds the faces as point numbers. sharp = creased edges
    [a, b, value]; rims = open borders as point numbers. The numbers are the ones subd_place takes; they hold until loops are cut or faces are
    lifted, deleted, filled or bridged: then read again."""
    f = design._factor(units)

    def job(app: Any) -> dict:
        doc = resolve_document(app, document)
        feat = sd.find_feature(doc, feature)
        c = sd.read(feat)
        reg = _regions(select, f / 1000.0) if select else [{}]
        on = c.surface()
        pts = [[i, *(round(float(x) / f, 3) for x in (*p, *q))] for i, (p, q) in enumerate(zip(c.points, on))
               if any(sd._inside(list(p / 1000), r) for r in reg)]
        out = {"document": doc.FullName, **sd.stats(feat), "units": units, "count": len(c.points), "points": pts}
        if faces:
            out["faces"] = c.faces
        if c.creases:
            value = {steps: v for v, steps in sd.SHARP_STEPS.items()}
            out["sharp"] = [[a, b, value[s]] for (a, b), s in sorted(c.creases.items())]
        rims = sd.borders(c)
        if rims:
            out["rims"] = [sorted({v for e in r for v in e}) for r in rims]
        return out
    return await _run(job, "subd_points")


@mcp.tool(annotations=WRITE)
async def subd_place(document: str, points: list[list[float]], on: str = "surface", mirror: dict | None = None, feature: str | None = None,
                     units: str = "mm") -> dict:
    """Put cage points at EXACT places: points = [[no, x, y, z], ...] with the numbers from subd_points; null for a coordinate that stays.
    on="surface" (default): the SMOOTH BODY passes through your places (the cage points are worked out; all others stay). on="cage": the cage
    points themselves go there. mirror={"x": 0}: each point's mirror image about the plane x = 0 goes to the mirrored place too (y, z alike),
    so half the points are enough for a symmetrical shape. The way to sculpt by numbers: give every point its place from the drawing (heights,
    outline, crown) in ONE call, about 0.2 s per point. Places that jump from point to point make waves: keep them even.
    Returns the largest distance between the wanted and the reached place (off)."""
    f = design._factor(units)
    args = {"document": document, "points": points, "on": on, "mirror": mirror, "feature": feature, "units": units}
    if on not in ("surface", "cage"):
        raise ValueError('on must be "surface" or "cage"')
    if not points:
        raise ValueError("points: at least one [no, x, y, z]")
    if mirror is not None and (len(mirror) != 1 or next(iter(mirror)) not in AXIS):
        raise ValueError('mirror: one plane, e.g. {"x": 0}')

    def job(app: Any) -> dict:
        doc = _scratch_doc(app, document)
        feat = sd.find_feature(doc, feature)
        c = sd.read(feat)
        now = c.surface() if on == "surface" else c.points
        want = wanted(points, now, f, mirror)
        with quiet_alerts(app):
            done = sd.place(feat, sd.solve(c, want, on))
        c = sd.read(feat)
        now = c.surface() if on == "surface" else c.points
        off = max(float(np.linalg.norm(now[i] - p)) for i, p in want.items())
        return {"document": doc.FullName, "given": len(points), "placed": len(want), **done, "off": round(off / f, 4), **sd.stats(feat)}
    return await _write(job, "subd_place", args)


def wanted(points: list[list[Any]], now: np.ndarray, f: float, mirror: dict | None) -> dict[int, np.ndarray]:
    """{point number: its place in mm}, mirror images included."""
    want: dict[int, np.ndarray] = {}
    for row in points:
        if len(row) != 4 or row[0] != int(row[0]) or not 0 <= row[0] < len(now):
            raise ValueError(f"each point is [no, x, y, z] with a number from 0 to {len(now) - 1}; got {row}")
        i = int(row[0])
        if i in want:
            raise ValueError(f"point {i} is given twice")
        want[i] = np.array([now[i][k] if v is None else float(v) * f for k, v in enumerate(row[1:])])
    if mirror:
        (key, at), = mirror.items()
        ax, at = AXIS[key], float(at) * f
        twin = sd.twins(now, ax, at)
        lost = [i for i in want if twin[i] < 0]
        if lost:
            raise ValueError(f"no mirror image for point(s) {lost[:8]} about {key} = {mirror[key]}: the cage is not symmetrical there")
        for i in list(want):
            j, p = twin[i], want[i].copy()
            if j == i:
                want[i][ax] = at
            elif j not in want:
                p[ax] = 2 * at - p[ax]
                want[j] = p
    return want


ACTIONS = ("turn", "scale", "offset", "delete", "dissolve", "fill", "bridge")


@mcp.tool(annotations=WRITE)
async def subd_edit(document: str, action: str, select: list[dict], to: list[dict] | None = None, axis: Any = None,
                    about: list[float] | None = None, angle: float | None = None, factors: list[float] | None = None,
                    distance: float | None = None, lift: bool = False, segments: int = 1, feature: str | None = None, units: str = "mm") -> dict:
    """Other changes to a subdivision cage. `select` / `to` = regions as in subd_move.
    - turn: the selected cage points by `angle` degrees round `axis` (x / y / z or [dx, dy, dz], right-hand rule) through `about`
    - scale: the selected points by factors [fx, fy, fz] from `about` (taper an end, flatten a side with factor 0)
      (`about` omitted = the middle of the selected points)
    - offset: the selected faces along their own normals by `distance`; lift=true grows new faces (a rim, a wall) in `segments` rows
    - delete: the selected faces, leaves an open rim (deleting one end of a closed cage makes a shell)
    - dissolve: the selected edges, whole loops (fewer points, a smoother body)
    - fill: closes the open rims that have an edge in the selection, one face each
    - bridge: ONE selected face joined to ONE face in `to` by new faces in `segments` rows: joins two cages of a feature or makes a HOLE
      through one. The faces need the same number of corners.
    After offset with lift, delete, dissolve, fill, bridge the point numbers are new: read them with subd_points."""
    f = design._factor(units)
    args = {"document": document, "action": action, "select": select, "to": to, "axis": axis, "about": about, "angle": angle, "factors": factors,
            "distance": distance, "lift": lift, "segments": segments, "feature": feature, "units": units}
    act = (action or "").strip().lower()
    need = {"turn": {"axis": axis, "angle": angle}, "scale": {"factors": factors}, "offset": {"distance": distance}, "bridge": {"to": to}}
    if act not in ACTIONS:
        raise ValueError(f"action must be one of {', '.join(ACTIONS)}")
    missing = [k for k, v in need.get(act, {}).items() if v is None]
    if missing:
        raise ValueError(f"{act} needs {' and '.join(missing)}")
    if act == "scale" and len(factors) != 3:
        raise ValueError("factors: [fx, fy, fz]")
    reg = _regions(select, f / 1000.0)

    def job(app: Any) -> dict:
        doc = _scratch_doc(app, document)
        feat = sd.find_feature(doc, feature)
        out: dict = {"document": doc.FullName, "action": act}
        with quiet_alerts(app):
            if act in ("turn", "scale"):
                p = sd.read(feat).points
                idx = [i for i, q in enumerate(p) if any(sd._inside(list(q / 1000), r) for r in reg)]
                if not idx:
                    raise ValueError("no cage point in the selection (subd_points lists them)")
                c = np.array(about, float) * f if about else p[idx].mean(0)
                p[idx] = (sd.turned(p[idx], c, sd.direction(axis), float(angle)) if act == "turn"
                          else c + (p[idx] - c) * np.array(factors, float))
                out.update(sd.place(feat, p))
            elif act == "fill":
                out["filled"] = sd.fill(feat, reg)
            elif act == "bridge":
                sd.bridge(feat, reg, _regions(to, f / 1000.0), segments)
            else:
                kind = "edges" if act == "dissolve" else "faces"
                elems = sd.select(feat, kind, reg)
                if not elems:
                    raise ValueError(f"no cage {kind} in the selection (all their corners must lie inside one region)")
                out[kind] = len(elems)
                if act == "offset":
                    sd.offset(feat, elems, float(distance) * f / 1000.0, lift, segments)
                else:
                    feat.DeleteCageElements(len(elems), elems)
        out.update(sd.stats(feat))
        return out
    return await _write(job, "subd_edit", args)


@mcp.tool(annotations=WRITE)
async def subd_fit(document: str, body: str, from_document: str | None = None, feature: str | None = None, units: str = "mm",
                   dry_run: bool = False) -> dict:
    """WRAP a cage onto an existing body: the smooth body takes the shape of `body` (a design or construction body, exact or a triangle MESH
    such as a sculpted .obj / .stl; from_document = another open part, only read). The result is one light, editable shape with few points
    instead of thousands of facets. First make a cage round it with subd_start: about its box, a shape of the same kind (cube for a block or
    pad, cylinder or torus for round and ring shapes, sheet for a single skin) and 3 - 8 segments per direction, more only where it bends.
    Sharp edges: subd_crease before the fit. Returns largest and typical distance between the two shapes; too much = more segments or loops
    there, then fit again. dry_run=true works the distances out without moving a point (about 0.2 s per point otherwise)."""
    from ..se import mesh_copy, shape_read
    f = design._factor(units)
    args = {"document": document, "body": body, "from_document": from_document, "feature": feature, "units": units, "dry_run": dry_run}

    def job(app: Any) -> dict:
        doc = _scratch_doc(app, document)
        src = resolve_document(app, from_document) if from_document else doc
        feat = sd.find_feature(doc, feature)
        name, b = shape_read.find_body(src, body)
        to, off = sd.fit(feat, mesh_copy.triangles(b, .1))
        out = {"document": doc.FullName, "body": name, "units": units, "largest": round(off["largest"] / f, 3), "typical": round(off["typical"] / f, 3)}
        if not dry_run:
            with quiet_alerts(app):
                out.update(sd.place(feat, to))
        return {**out, **sd.stats(feat)}
    return await _write(job, "subd_fit", args)
