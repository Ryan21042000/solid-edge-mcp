"""Synchronous face edits (2026-12-13): offset_faces, resize_hole, resize_rounds, delete_faces, add_draft, thicken.

[LIVE] 2026-12-13 (explore/faces_spike*.py, offline scratch; G67):
- ONE such feature per COM job: a second face edit in the same job on handles read before the first finished fails
  (E_FAIL / "server threw an exception") - and the body volume updates only after the call returns. Every tool here
  makes one feature per call and reads the result afterwards.
- Body.CreateCollection(1 = face collection, n, [faces]) makes the face SET that DeleteFaces / DeleteBlends / Drafts
  take (a plain list -> "can't convert"). DeleteFaces.Add / DeleteBlends.Add then report E_NOINTERFACE
  (0x80004002) although the change IS made: verified by the volume, never by the return value.
- Drafts.Add(hinge plane, 1, [face set], [angle rad], side): exact (5 deg on a 40 mm face = 3499.5 mm3).
- ResizeRounds.Add(n, [round faces], r) works; ResizeHoles.Add crashes the call (0x80010105) -> holes and round bars
  are resized with Model.SyncRadiate(n, faces, delta_radius, False, 0, [], [], []) (+ = radius grows).
- FaceOffsets.Add / AddEx -> E_INVALIDARG with every argument tried -> planar faces are offset with SyncLinearMove
  along the face's outward normal (= move_faces), cylinders with SyncRadiate.
- Thickens.Add(side, d, n, faces) works but puts the material in the ACTIVE body (it landed in another body).
"""
from __future__ import annotations

import math
from typing import Any

from . import part
from .design import (EXTEND_TRIM, SELECT_SET_PRECEDENCE, TOL_MM, _all_boxes, _body_out, _changed_bodies, _factor,
                     _faces, _r)
from .steering import _faces_near, _pick
from ..core.safety import quiet_alerts
from ..core.util import safe

igPlane, igCylinder, igCone, igTorus = -1909484335, -114972029, -114972031, -114972025
FACE_SET = 1          # TopologyCollectionTypeConstants.seFaceCollection
# Draft direction = the SIGN of the angle (DraftSide 1 or 2 both lean inward, 2026-12-13)


def _kind(face: Any) -> str:
    t = safe(lambda: face.Geometry.Type)
    return {igPlane: "plane", igCylinder: "cylinder", igCone: "cone", igTorus: "torus"}.get(t, "other")


def _mid(face: Any) -> tuple[list[float], list[float]]:
    """(point m, unit normal) at the middle of the face's parameters; the normal points out of the material."""
    lo, hi = face.GetParamRange([0.0] * 2, [0.0] * 2)[:2]
    mid = [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2]
    pt = face.GetPointAtParam(1, mid, [0.0] * 3)
    pt = pt[-1] if isinstance(pt[0], (tuple, list)) else pt
    nm = face.GetNormal(1, mid, [0.0] * 3)
    nm = nm[-1] if isinstance(nm[0], (tuple, list)) else nm
    return [float(v) for v in pt], [float(v) for v in nm]


def _cyl(face: Any) -> tuple[list[float], list[float], float]:
    """(axis base point m, unit axis, radius m) of a cylindrical face."""
    r = face.Geometry.GetCylinderData([0.0] * 3, [0.0] * 3)
    base, axis, rad = r[0], r[1], r[2]
    return [float(v) for v in base], [float(v) for v in axis], float(rad)


def _convex(face: Any) -> bool:
    """True for an outer cylinder (a round bar: material inside), False for a hole."""
    base, axis, _ = _cyl(face)
    pt, nm = _mid(face)
    d = [p - b for p, b in zip(pt, base)]
    t = sum(a * b for a, b in zip(d, axis))
    radial = [x - t * a for x, a in zip(d, axis)]
    return sum(a * b for a, b in zip(radial, nm)) > 0


def _points(at: list | None) -> list[list[float]]:
    if at is None:
        return []
    if at and isinstance(at[0], (int, float)):
        return [list(at)]
    return [list(p) for p in at]


def _faces_for(m: Any, side: str | None, at: list | None, f: float, units: str, who: str) -> list[Any]:
    pts = _points(at)
    if side is not None and pts:
        raise ValueError(f"{who}: pass side OR at, not both.")
    if side is not None:
        return _pick(m, side, None, f, units, who)
    if not pts:
        raise ValueError(f"{who}: pass side (\"+x\" / \"top\" ...) or at=[x, y, z] (a point on the face; several "
                         "points = several faces).")
    out, seen = [], set()
    for p in pts:
        for fc in _pick(m, None, p, f, units, who):
            key = tuple(round(v, 7) for v in sum(fc.GetRange([0.0] * 3, [0.0] * 3), ()))
            if key not in seen:
                seen.add(key)
                out.append(fc)
    return out


def _start(doc: Any, body: str) -> tuple[Any, str, dict]:
    part._require_sync(doc)
    if doc.FullName in part._PENDING_BODY:
        raise ValueError(f"Body '{part._PENDING_BODY[doc.FullName]}' was added but has no geometry yet; "
                         "create it first.")
    m = part._model_named(doc, body)
    return m, safe(lambda: m.BodyName), _all_boxes(doc)


def _commit(doc: Any, name: str) -> None:
    """Apply a DEFERRED feature (Resize Rounds, Delete Faces / Rounds, Draft: G67, like Replace Face G49): nothing
    changes until the next synchronous edit, so a zero-distance move of a face of ANOTHER body (or of this body when
    it is the only one) follows at once."""
    other = next((x for x in part._design_models(doc) if safe(lambda x=x: x.BodyName) != name), None)
    tm = other if other is not None else part._model_named(doc, name)
    fc = _faces(tm)[0]
    with quiet_alerts(doc.Application):
        tm.SyncLinearMove(1, [fc], 0, SELECT_SET_PRECEDENCE, None, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, None, 0.0,
                          False, False)


def _activate(m: Any) -> None:
    """The edited body must be the ACTIVE body, else a deferred feature is consumed with no change (G49)."""
    safe(lambda: m.ActivateBody())


def _result(doc: Any, name: str, before: dict, f: float, units: str, extra: dict, want: str | None) -> dict:
    """want: "add" (volume must grow), "remove" (shrink), "change" or None."""
    after = _all_boxes(doc)
    if name not in after:
        raise RuntimeError(f"'{name}' is gone after the edit; bodies now: {sorted(after)}.")
    dv = after[name][2] - before[name][2]
    changed = [n for n in _changed_bodies(before, after, name)]
    moved = abs(dv) > 0.01 or any(abs(a - b) > TOL_MM for a, b in zip(before[name][0] + before[name][1],
                                                                      after[name][0] + after[name][1]))
    ok = moved and (want != "add" or dv > 0) and (want != "remove" or dv < 0) and not changed
    out = {"document": doc.FullName, "body": name, "units": units,
           "before": _body_out(name, before[name], f), "after": _body_out(name, after[name], f),
           "volume_change_mm3": round(dv, 2)}
    out.update(extra)
    out.update({"check": "ok" if ok else ("NO CHANGE" if not moved else "MISMATCH"),
                "other_bodies_changed": changed})
    return out


# ---- offset ------------------------------------------------------------------------
def offset_faces(doc: Any, body: str, distance: float, side: str | None = None, at: list | None = None,
                 units: str = "mm") -> dict:
    """Move faces along their own normal: distance > 0 = OUT of the material (the body grows: a flat face moves
    outward, a round bar gets thicker, a hole gets SMALLER), < 0 = into it. Flat faces and cylinders (holes / bars)."""
    f = _factor(units)
    m, name, before = _start(doc, body)
    d_mm = float(distance) * f
    if abs(d_mm) < 1e-6:
        raise ValueError("distance 0 changes nothing.")
    faces = _faces_for(m, side, at, f, units, "offset_faces")
    kinds = {_kind(fc) for fc in faces}
    if kinds == {"plane"}:
        normals = [_mid(fc)[1] for fc in faces]
        n0 = normals[0]
        if any(sum(a * b for a, b in zip(n0, n)) < 0.9999 for n in normals[1:]):
            raise ValueError("offset_faces: flat faces must face the same way in one call (one call per side).")
        sign = 1 if d_mm > 0 else -1
        with quiet_alerts(doc.Application):
            m.SyncLinearMove(len(faces), faces, EXTEND_TRIM, SELECT_SET_PRECEDENCE, None, 0.0, 0.0, 0.0,
                             sign * n0[0], sign * n0[1], sign * n0[2], None, abs(d_mm) / 1000.0, False, False)
        how = f"flat face(s) moved {_r(d_mm, f)} {units} along the normal {[round(v, 4) for v in n0]}"
    elif kinds == {"cylinder"}:
        convex = _convex(faces[0])
        delta = d_mm if convex else -d_mm
        with quiet_alerts(doc.Application):
            m.SyncRadiate(len(faces), faces, delta / 1000.0, False, 0, [], [], [])
        how = f"{'round bar' if convex else 'hole'} radius {'+' if delta > 0 else ''}{_r(delta, f)} {units}"
    else:
        raise ValueError(f"offset_faces works on flat faces or cylinders (holes / round bars); picked: {sorted(kinds)}.")
    return _result(doc, name, before, f, units, {"faces": len(faces), "offset": how},
                   "add" if d_mm > 0 else "remove")


def resize_hole(doc: Any, body: str, at: list, diameter: float, units: str = "mm") -> dict:
    """Set the diameter of a hole or a round bar (any cylindrical face) picked by at=[x, y, z] (a point on its axis
    inside the body, or on its surface)."""
    f = _factor(units)
    m, name, before = _start(doc, body)
    faces = [fc for fc in _faces_for(m, None, at, f, units, "resize_hole") if _kind(fc) == "cylinder"]
    if not faces:
        raise ValueError("resize_hole: no cylindrical face (hole / round bar) at that point.")
    r0 = _cyl(faces[0])[2] * 1000
    d_new = float(diameter) * f
    if d_new <= 0:
        raise ValueError("diameter must be > 0.")
    delta = d_new / 2 - r0
    if abs(delta) < 1e-6:
        raise ValueError(f"The diameter is already {_r(2 * r0, f)} {units}.")
    with quiet_alerts(doc.Application):
        m.SyncRadiate(len(faces), faces, delta / 1000.0, False, 0, [], [], [])
    m = part._model_named(doc, name)
    convex = None
    try:
        new_faces = [fc for fc in _faces_for(m, None, at, f, units, "resize_hole") if _kind(fc) == "cylinder"]
        r1 = _cyl(new_faces[0])[2] * 1000 if new_faces else None
        convex = _convex(new_faces[0]) if new_faces else None
    except ValueError:
        r1 = None
    out = _result(doc, name, before, f, units,
                  {"kind": None if convex is None else ("round bar" if convex else "hole"),
                   "diameter_before": _r(2 * r0, f), "diameter_after": _r(2 * r1, f) if r1 else None}, "change")
    if r1 is None or abs(2 * r1 - d_new) > 1e-3:
        out["check"] = "MISMATCH"
    return out


def _round_faces(m: Any) -> list[Any]:
    """Faces made by rounds: cylinder / torus faces that are only PART of a full turn (a hole or a bar is a full
    turn, usually two half faces closing the circle; a round is a quarter)."""
    out = []
    for fc in _faces(m):
        k = _kind(fc)
        if k == "torus":
            out.append(fc)
        elif k == "cylinder":
            lo, hi = fc.GetParamRange([0.0] * 2, [0.0] * 2)[:2]
            span = max(abs(hi[0] - lo[0]), abs(hi[1] - lo[1]))
            sweep = min(abs(hi[0] - lo[0]), abs(hi[1] - lo[1]))
            if sweep < math.pi * 0.75 and span > 0:  # a quarter / partial turn
                out.append(fc)
    return out


def resize_rounds(doc: Any, body: str, radius: float, at: list | None = None, units: str = "mm") -> dict:
    """Change the radius of rounds: the ones at the given point(s), or every round of the body (at omitted)."""
    f = _factor(units)
    m, name, before = _start(doc, body)
    faces = (_faces_for(m, None, at, f, units, "resize_rounds") if at is not None else _round_faces(m))
    faces = [fc for fc in faces if _kind(fc) in ("cylinder", "torus")]
    if not faces:
        raise ValueError("resize_rounds: no round faces found" + (" at that point." if at is not None else
                                                                   f" on '{name}'."))
    r_new = float(radius) * f
    if r_new <= 0:
        raise ValueError("radius must be > 0 (remove rounds with delete_faces(rounds=true)).")
    r0 = sorted({round(_cyl(fc)[2] * 1000, 4) for fc in faces if _kind(fc) == "cylinder"})
    _activate(m)
    with quiet_alerts(doc.Application):
        m.ResizeRounds.Add(len(faces), faces, r_new / 1000.0)
    _commit(doc, name)
    return _result(doc, name, before, f, units, {"round_faces": len(faces),
                                                  "radius_before": [_r(v, f) for v in r0],
                                                  "radius_after": _r(r_new, f)}, "change")


def delete_faces(doc: Any, body: str, side: str | None = None, at: list | None = None, rounds: bool = False,
                 units: str = "mm") -> dict:
    """Delete faces and HEAL the body (Solid Edge Delete Faces): a hole, a pocket, a notch, a boss face set.
    rounds=true: delete ROUNDS instead (Delete Rounds: the sharp edge comes back) - the ones at `at`, or every round
    of the body when `at` is omitted."""
    f = _factor(units)
    m, name, before = _start(doc, body)
    if rounds:
        faces = (_faces_for(m, None, at, f, units, "delete_faces") if at is not None else _round_faces(m))
        faces = [fc for fc in faces if _kind(fc) in ("cylinder", "torus")]
        if not faces:
            raise ValueError("delete_faces: no round faces found" + (" at that point." if at is not None else
                                                                      f" on '{name}'."))
    else:
        faces = _faces_for(m, side, at, f, units, "delete_faces")
    _activate(m)
    coll = m.Body.CreateCollection(FACE_SET, len(faces), faces)
    err = None
    try:
        with quiet_alerts(doc.Application):
            (m.DeleteBlends if rounds else m.DeleteFaces).Add(coll)
    except Exception as e:  # noqa: BLE001 - E_NOINTERFACE although it worked (G67); judged by the result
        err = e
    _commit(doc, name)
    out = _result(doc, name, before, f, units, {"faces": len(faces), "what": "rounds" if rounds else "faces"},
                  "change")
    if out["check"] != "ok" and err is not None:
        out["error"] = str(err)[:200]
        out["hint"] = ("Solid Edge could not heal the body without these faces (e.g. an outer side face). Pick "
                       "the faces of one hole / pocket / boss / round.")
    return out


# ---- draft -------------------------------------------------------------------------
def add_draft(doc: Any, body: str, angle: float, side: str | None = None, at: list | None = None,
              hinge: str = "z", hinge_at: float = 0.0, outward: bool = False, units: str = "mm") -> dict:
    """Tilt faces by `angle` degrees about their line on a hinge plane (Solid Edge Draft): the faces stay where they
    cross the hinge plane and lean away from it. hinge = "x" / "y" / "z" (the plane square to that axis at hinge_at,
    e.g. z at the bottom of a box) or a plane_id. outward=false: the faces lean INTO the body away from the hinge
    (material removed, a taper); true: out of it (material added)."""
    f = _factor(units)
    m, name, before = _start(doc, body)
    a = float(angle)
    if not 0 < abs(a) < 89:
        raise ValueError("angle must be between 0 and 89 degrees.")
    faces = _faces_for(m, side, at, f, units, "add_draft")
    key = (hinge or "z").strip().lower()
    if key in ("x", "y", "z"):
        plane = part._plane_at_world(doc, "xyz".index(key), float(hinge_at or 0.0) * f)
        hdesc = f"plane {key} = {hinge_at} {units}"
    else:
        plane, hdesc = part.resolve_plane(doc, hinge, float(hinge_at or 0.0) * f)
    if not outward:
        _activate(m)
        coll = m.Body.CreateCollection(FACE_SET, len(faces), faces)
        with quiet_alerts(doc.Application):
            m.Drafts.Add(plane, 1, [coll], [math.radians(abs(a))], 1)
        _commit(doc, name)
    else:
        # Drafts.Add only leans faces INTO the body (side 1 / 2 alike, a negative angle does nothing): outward =
        # the Steering Wheel ring, one SyncRotate per face about its line on the hinge plane (axis-aligned hinge).
        if key not in ("x", "y", "z"):
            raise ValueError("outward=true needs hinge = \"x\" / \"y\" / \"z\" (a plane square to an axis).")
        k = "xyz".index(key)
        c = float(hinge_at or 0.0) * f / 1000.0
        if any(_kind(fc) != "plane" for fc in faces):
            raise ValueError("outward drafts work on flat faces.")
        mids = [_mid(fc) for fc in faces]          # face handles go stale after each rotate: re-pick by point
        for pt, n in mids:
            hit = [x for x in _faces_near(m, [v * 1000 for v in pt]) if _kind(x) == "plane"]
            if not hit:
                raise RuntimeError("A face to draft could not be found again after the previous one turned.")
            fc = hit[0]
            ek = [1.0 if i == k else 0.0 for i in range(3)]
            d = [e - n[k] * nn for e, nn in zip(ek, n)]
            if abs(d[k]) < 1e-9:
                raise ValueError("A face parallel to the hinge plane can't be drafted from it.")
            t = (c - pt[k]) / d[k]
            p0 = [x + t * y for x, y in zip(pt, d)]
            u = [n[1] * ek[2] - n[2] * ek[1], n[2] * ek[0] - n[0] * ek[2], n[0] * ek[1] - n[1] * ek[0]]
            v = [x - y for x, y in zip(pt, p0)]
            uxv = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
            if sum(x * y for x, y in zip(uxv, n)) < 0:
                u = [-x for x in u]
            p1 = [x + y * 0.1 for x, y in zip(p0, u)]
            with quiet_alerts(doc.Application):
                m.SyncRotate(1, [fc], 0, SELECT_SET_PRECEDENCE, None, p0[0], p0[1], p0[2],
                             None, p1[0], p1[1], p1[2], math.radians(abs(a)), False, False)
            m = part._model_named(doc, name)
    return _result(doc, name, before, f, units, {"faces": len(faces), "angle_deg": abs(a), "hinge": hdesc,
                                                  "outward": outward},
                   "add" if outward else "remove")


# ---- thicken -----------------------------------------------------------------------
def thicken(doc: Any, body: str, thickness: float, new_body: str, side: str | None = None, at: list | None = None,
            inward: bool = False, units: str = "mm") -> dict:
    """Thicken faces of a body into a NEW body `new_body` (Solid Edge Thicken): a skin / plate that follows the
    faces (curved too), `thickness` thick, outward (default) or inward."""
    f = _factor(units)
    m, name, before = _start(doc, body)
    t = float(thickness) * f
    if t <= 0:
        raise ValueError("thickness must be > 0.")
    new_body = (new_body or "").strip()
    if not new_body:
        raise ValueError("new_body (a name) is required: the thickened faces become their own body.")
    if new_body.lower() in {n.lower() for n in before}:
        raise ValueError(f"A body named '{new_body}' already exists.")
    faces = _faces_for(m, side, at, f, units, "thicken")
    doc.Models.AddBody(part.igPartType, new_body)
    with quiet_alerts(doc.Application):
        m.Thickens.Add(1 if inward else 2, t / 1000.0, len(faces), faces)
    after = _all_boxes(doc)
    if new_body not in after:
        raise RuntimeError(f"Thicken ran but no body '{new_body}' appeared; bodies now: {sorted(after)}.")
    changed = _changed_bodies(before, after, "")
    return {"document": doc.FullName, "body": name, "new_body": new_body, "units": units, "faces": len(faces),
            "thickness": _r(t, f), "inward": inward, "new_box": _body_out(new_body, after[new_body], f),
            "check": "ok" if after[new_body][2] > 0 and not changed else "MISMATCH",
            "other_bodies_changed": changed}
