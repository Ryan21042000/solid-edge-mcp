"""move_faces: the Steering Wheel as a tool (user 2026-12-01).

[LIVE 2026-12-01, gotchas G48, explore/steering_wheel_probe*.py] Arrow = Model.SyncLinearMove, ring =
Model.SyncRotate (axis by two points, angle in radians, right-hand rule about start -> end), bCopy = Ctrl-drag copy
(a new design body "Design Body_N"). Planar move = a linear move in a direction inside the plane, so not separate.
NOT used: bDetach (COM error, then the part's bodies read empty) and keypoint extents (moved 1 m instead of to the
vertex) - distances are computed from coordinates instead.
"""
from __future__ import annotations

import math
from typing import Any

from . import part
from .design import AXES, _all_boxes, _body_out, _factor, _faces, _faces_at, _fingerprint, _r, TOL_MM
from ..core.safety import quiet_alerts
from ..core.util import safe

SELECT_SET_PRECEDENCE = 1
CONNECTED = {"extend_trim": 0, "extend": 0, "tip": 1, "lift": 2}
_SIDE_ALIASES = {"top": "+z", "bottom": "-z", "right": "+x", "left": "-x", "back": "+y", "front": "-y"}


def _side(spec: str) -> tuple[int, int]:
    s = _SIDE_ALIASES.get(spec.strip().lower(), spec.strip().lower())
    if len(s) != 2 or s[0] not in "+-" or s[1] not in AXES:
        raise ValueError("side must be +x / -x / +y / -y / +z / -z or top / bottom / left / right / front / back. "
                         "A hole, a curved / angled / inner face: pass at=[x, y, z] (a point on it; a hole: on its "
                         "axis inside the body) instead of side.")
    return AXES.index(s[1]), 1 if s[0] == "+" else -1


def _from_selection(doc: Any) -> tuple[Any, list[Any], bool, str]:
    """(model, faces, whole_body, how) from the user's selection: faces of ONE body, or one body."""
    models = part._design_models(doc)
    by_print = {safe(lambda m=m: _fingerprint(m.Body)): m for m in models}
    ss = doc.SelectSet
    if ss.Count == 0:
        raise ValueError("Nothing is selected in Solid Edge. Ask the user to select the face(s) or body, "
                         "or pass body + side / whole_body.")
    owner, faces, whole = None, [], False
    for i in range(1, ss.Count + 1):
        it = ss.Item(i)
        bn = safe(lambda: it.BodyName)
        if bn:                                       # a design body picked in PathFinder
            m, whole = part._model_named(doc, bn), True
        else:
            kind = safe(lambda: it._oleobj_.GetTypeInfo().GetDocumentation(-1)[0]) or "?"
            b = it if kind == "Body" else safe(lambda: it.Body)
            m = by_print.get(safe(lambda: _fingerprint(b))) if b is not None else None
            if m is None:
                raise ValueError(f"Selected item {i} ({kind}) is not a face or body of a design body.")
            if kind == "Body":
                whole = True
            else:
                faces.append(it)
        if owner is not None and safe(lambda: owner.BodyName) != safe(lambda: m.BodyName):
            raise ValueError("The selection spans several bodies; move_faces works on one body at a time.")
        owner = m
    if whole:
        return owner, _faces(owner), True, "selection (whole body)"
    return owner, faces, False, f"selection ({len(faces)} face(s))"


def _faces_near(m: Any, point_mm: list[float], tol_mm: float = 0.05) -> list[Any]:
    """Faces of body m whose box contains `point_mm` (within tol); of those, the SMALLEST (by box diagonal; up to
    1.5x the smallest, so a hole split into two half faces comes as a pair). A point on a hole's axis inside the body
    picks the hole, not the big flat faces around it; a point on a flat face picks that face."""
    cands = []
    for fc in _faces(m):
        r = safe(lambda fc=fc: fc.GetRange([0.0] * 3, [0.0] * 3))
        if not r:
            continue
        lo, hi = [v * 1000 for v in r[0]], [v * 1000 for v in r[1]]
        gap = math.sqrt(sum(max(lo[i] - point_mm[i], 0.0, point_mm[i] - hi[i]) ** 2 for i in range(3)))
        if gap <= tol_mm:
            cands.append((math.dist(lo, hi), fc))
    if not cands:
        return []
    smallest = min(d for d, _ in cands)
    return [fc for d, fc in cands if d <= 1.5 * smallest + tol_mm]


def _face_print(m: Any) -> list[tuple]:
    """The body's faces as sorted ranges (mm, 0.01): shows a change that keeps box and volume (a moved hole)."""
    out = []
    for fc in _faces(m):
        r = safe(lambda fc=fc: fc.GetRange([0.0] * 3, [0.0] * 3))
        if r:
            out.append(tuple(round(v * 1000, 2) for v in list(r[0]) + list(r[1])))
    return sorted(out)


def move_faces(doc: Any, body: str | None = None, side: str | None = None, whole_body: bool = False,
               use_selection: bool = False, direction: list[float] | None = None, distance: float | None = None,
               axis_start: list[float] | None = None, axis_end: list[float] | None = None,
               axis: str | None = None, angle: float | None = None, copy_name: str | None = None,
               connected: str = "extend_trim", units: str = "mm", at: list[float] | None = None) -> dict:
    part._require_sync(doc)
    f = _factor(units)
    mode = CONNECTED.get((connected or "").strip().lower())
    if mode is None:
        raise ValueError("connected must be 'extend_trim', 'tip' or 'lift'.")
    linear = distance is not None
    rotate = angle is not None
    if linear == rotate:
        raise ValueError("Give EITHER direction + distance (move) OR angle + an axis (rotate).")

    # ---- which faces -------------------------------------------------------------------------------------
    if use_selection:
        if body or side or whole_body or at:
            raise ValueError("use_selection=true takes the faces from the selection; don't pass body / side / at.")
        m, faces, whole, how = _from_selection(doc)
    else:
        if not body:
            raise ValueError("Pass body (+ side, at or whole_body=true), or use_selection=true.")
        m = part._model_named(doc, body)
        if sum([bool(whole_body), bool(side), at is not None]) != 1:
            raise ValueError("Pass exactly one of side (one flat side face), at ([x, y, z]: the face at that "
                             "point, e.g. a point on a hole's axis) or whole_body=true.")
        if whole_body:
            faces, whole, how = _faces(m), True, "whole body"
        elif at is not None:
            if len(at) != 3:
                raise ValueError("at must be a point [x, y, z].")
            p = [float(v) * f for v in at]
            faces = _faces_near(m, p)
            if not faces:
                raise ValueError(f"No face of '{body}' at {list(at)} {units}. For a hole give a point on its axis "
                                 "inside the body; for a flat face a point on it.")
            whole, how = False, f"face(s) at {[float(v) for v in at]}"
        else:
            ax, sign = _side(side)
            mn, mx = part.body_range(m.Body)
            val = (mx[ax] if sign > 0 else mn[ax]) * 1000
            faces = _faces_at(m, ax, val)
            if not faces:
                raise ValueError(f"Body has no flat {side} face (curved or angled there); select the face in "
                                 "Solid Edge and use use_selection=true.")
            whole, how = False, f"{('+' if sign > 0 else '-')}{AXES[ax]} side face(s)"
    name = safe(lambda: m.BodyName)
    if copy_name is not None and not whole:
        raise ValueError("copy_name copies a WHOLE body: use whole_body=true or select the body.")
    if copy_name is not None and not copy_name.strip():
        raise ValueError("copy_name must not be empty.")

    # ---- the move ----------------------------------------------------------------------------------------
    before = _all_boxes(doc)
    faces_before = _face_print(m)
    if copy_name and copy_name.strip() in before:
        raise ValueError(f"A body named '{copy_name.strip()}' already exists.")
    doc.SuspendLiveRules(True)  # user rule: design intent OFF
    copy = copy_name is not None
    if linear:
        d = [float(v) for v in (direction or [])]
        n = math.sqrt(sum(v * v for v in d)) if len(d) == 3 else 0.0
        if n < 1e-12:
            raise ValueError("direction must be [dx, dy, dz] (not all zero).")
        if float(distance) <= 0:
            raise ValueError("distance must be positive (reverse the direction to go the other way).")
        u, dist_mm = [v / n for v in d], float(distance) * f
        action = {"move": {"direction": [round(v, 6) for v in u], "distance": _r(dist_mm, f)}}
        call = lambda: m.SyncLinearMove(len(faces), faces, mode, SELECT_SET_PRECEDENCE, None, 0.0, 0.0, 0.0,  # noqa: E731
                                        u[0], u[1], u[2], None, dist_mm / 1000.0, copy, False)
    else:
        if axis:
            a = AXES.find(axis.strip().lower())
            if a < 0 or len(axis.strip()) != 1:
                raise ValueError("axis must be x, y or z (through the centre of the moved faces).")
            if axis_start or axis_end:
                raise ValueError("Pass axis OR axis_start + axis_end, not both.")
            lo = [min(fc.GetRange([0.0] * 3, [0.0] * 3)[0][i] for fc in faces) * 1000 for i in range(3)]
            hi = [max(fc.GetRange([0.0] * 3, [0.0] * 3)[1][i] for fc in faces) * 1000 for i in range(3)]
            p0 = [(x + y) / 2 for x, y in zip(lo, hi)]
            p1 = list(p0)
            p1[a] += 100.0
        else:
            if not axis_start or not axis_end or len(axis_start) != 3 or len(axis_end) != 3:
                raise ValueError("Rotation needs axis_start + axis_end ([x, y, z] points) or axis='x'/'y'/'z'.")
            p0, p1 = [float(v) * f for v in axis_start], [float(v) * f for v in axis_end]
            if math.dist(p0, p1) < 1e-6:
                raise ValueError("axis_start and axis_end must differ.")
        ang = float(angle)
        if abs(ang) < 1e-9:
            raise ValueError("angle must not be 0.")
        action = {"rotate": {"angle_deg": ang, "axis_start": [_r(v, f) for v in p0], "axis_end": [_r(v, f) for v in p1],
                             "rule": "right-hand about axis_start -> axis_end"}}
        call = lambda: m.SyncRotate(len(faces), faces, mode, SELECT_SET_PRECEDENCE,  # noqa: E731
                                    None, p0[0] / 1000, p0[1] / 1000, p0[2] / 1000,
                                    None, p1[0] / 1000, p1[1] / 1000, p1[2] / 1000, math.radians(ang), copy, False)
    try:
        with quiet_alerts(doc.Application):
            call()
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"Solid Edge refused the move ({e!r:.140}). Try connected='tip' or 'lift', a smaller "
                           "step, or move the whole body.") from e

    # ---- check -------------------------------------------------------------------------------------------
    after = _all_boxes(doc)
    new_bodies = [n for n in after if n not in before]
    copied = None
    if copy:
        if len(new_bodies) != 1:
            raise RuntimeError(f"Copy expected one new body, found {new_bodies}.")
        part.rename_body(doc, new_bodies[0], copy_name.strip())
        after = _all_boxes(doc)
        copied = copy_name.strip()
    changed = []
    for n, (mn, mx, vol) in before.items():
        if n not in after:
            changed.append(n)
            continue
        amn, amx, avol = after[n]
        if any(abs(x - y) > TOL_MM for x, y in zip(mn + mx, amn + amx)) or abs(vol - avol) > 0.5:
            changed.append(n)
    if name not in changed and name in after and _face_print(part._model_named(doc, name)) != faces_before:
        changed.append(name)   # faces moved inside the same box and volume (e.g. a hole)
    others = [n for n in changed if n != name]
    removed = [n for n in before if n not in after]
    out = {"document": doc.FullName, "body": name, "faces": how, "face_count": len(faces), "units": units,
           "connected": connected, **action,
           "before": _body_out(name, before[name], f),
           "after": _body_out(name, after[name], f) if name in after else None,
           "other_bodies_changed": others, "bodies_removed": removed}
    expected = None
    if linear and whole and not copy:   # a whole-body move keeps size and shifts the box exactly
        mn, mx, _ = before[name]
        sh = [v * dist_mm for v in u]
        expected = ([a + s for a, s in zip(mn, sh)], [a + s for a, s in zip(mx, sh)])
    if copy:
        out["copy"] = _body_out(copied, after[copied], f)
        src_ok = name not in changed
        cvol, svol = after[copied][2], after[name][2]
        out["check"] = "ok" if src_ok and not others and abs(cvol - svol) <= max(0.5, 1e-4 * svol) else "MISMATCH"
    elif expected:
        amn, amx, _ = after[name]
        ok = all(abs(x - y) < TOL_MM for x, y in zip(expected[0] + expected[1], amn + amx))
        out["check"] = "ok" if ok and not others and not removed else "MISMATCH"
    else:
        out["check"] = "ok" if name in changed and not others and not removed else (
            "NO CHANGE" if name not in changed else "MISMATCH")
        out["volume_change_mm3"] = round(after[name][2] - before[name][2], 2) if name in after else None
    if out["check"] != "ok":
        out["note"] = "Check the result (capture_view) before going on; other bodies must not change."
    return out


# ---- replace_face: extend / trim a face UP TO another face or a plane ---------------------------------------------
# [LIVE 2026-12-03, gotchas G49, explore/replace_face_probe*.py] Model.ReplaceFaces.Add(face, target) takes one face
# and a face of ANY body (or a RefPlane). The result is DEFERRED: nothing changes until the next synchronous edit
# (or a save), so a zero-distance SyncLinearMove of another face of the same body follows at once. After that the
# ReplaceFace feature is gone (Model.ReplaceFaces.Count = 0): no link stays to the target (it moved later, the face
# stayed). The target's whole surface counts (an infinite plane for a flat face), so a smaller target works.
# The face's body must be the ACTIVE body (user tip 2026-12-03): otherwise the feature is consumed with no change
# (the first replace in a new part, a body that was not last edited) or the next one errors -2147467259.

def _pick(m: Any, side: str | None, at: list[float] | None, f: float, units: str, who: str) -> list[Any]:
    """Faces of model m by side (flat outer side face) or at (a point on the face)."""
    if (side is None) == (at is None):
        raise ValueError(f"{who}: pass exactly one of side or at.")
    if at is not None:
        if len(at) != 3:
            raise ValueError(f"{who}: at must be a point [x, y, z].")
        faces = _faces_near(m, [float(v) * f for v in at])
        if not faces:
            raise ValueError(f"{who}: no face of '{safe(lambda: m.BodyName)}' at {list(at)} {units}.")
        return faces
    ax, sign = _side(side)
    mn, mx = part.body_range(m.Body)
    faces = _faces_at(m, ax, (mx[ax] if sign > 0 else mn[ax]) * 1000)
    if not faces:
        raise ValueError(f"{who}: '{safe(lambda: m.BodyName)}' has no flat {side} face (angled / curved there): "
                         "pass at=[x, y, z], a point on the face.")
    return faces


def replace_face(doc: Any, body: str, side: str | None = None, at: list[float] | None = None,
                 to_body: str | None = None, to_side: str | None = None, to_at: list[float] | None = None,
                 to_plane: str | None = None, to_offset: float = 0.0, units: str = "mm") -> dict:
    part._require_sync(doc)
    f = _factor(units)
    m = part._model_named(doc, body)
    faces = _pick(m, side, at, f, units, "face")
    # ---- target -------------------------------------------------------------------------------------------
    if (to_body is None) == (to_plane is None):
        raise ValueError("Pass the target: to_body (+ to_side or to_at) OR to_plane (+ to_offset).")
    if to_body is not None:
        tm = part._model_named(doc, to_body)
        tfs = _pick(tm, to_side, to_at, f, units, "target")
        target = max(tfs, key=lambda fc: safe(lambda: fc.Area) or 0.0)
        tname = safe(lambda: tm.BodyName)
        if tname == safe(lambda: m.BodyName) and any(target is fc for fc in faces):
            raise ValueError("The target is the face itself.")
        to = {"body": tname, "face": to_side or f"at {[float(v) for v in to_at]}"}
    else:
        if to_side or to_at:
            raise ValueError("to_side / to_at go with to_body, not with to_plane.")
        target, label = part.resolve_plane(doc, to_plane, float(to_offset or 0.0) * f)
        to = {"plane": label}
    name = safe(lambda: m.BodyName)
    before = _all_boxes(doc)
    prints = {tuple(round(v * 1000, 2) for v in sum(map(list, fc.GetRange([0.0] * 3, [0.0] * 3)), [])) for fc in faces}
    doc.SuspendLiveRules(True)   # user rule: design intent OFF
    was_active = next((safe(lambda x=x: x.BodyName) for x in part._design_models(doc)
                       if safe(lambda x=x: x.IsBodyActive, False)), None)
    def attempt() -> None:
        mm = part._model_named(doc, name)
        fs = [fc for fc in _faces(mm) if tuple(round(v * 1000, 2) for v in sum(
            map(list, fc.GetRange([0.0] * 3, [0.0] * 3)), [])) in prints]
        with quiet_alerts(doc.Application):
            mm.ActivateBody()   # Replace Face applies only on the ACTIVE body (user 2026-12-03)
            for fc in fs:
                mm.ReplaceFaces.Add(fc, target)
            # deferred until the next synchronous edit: a zero move of a face of ANOTHER body applies it
            tm_ = next((x for x in part._design_models(doc) if safe(lambda x=x: x.BodyName) != name), None)
            if tm_ is not None:
                other = _faces(tm_)[0]
            else:
                tm_ = part._model_named(doc, name)
                other = next(fc for fc in _faces(tm_) if tuple(round(v * 1000, 2) for v in sum(
                    map(list, fc.GetRange([0.0] * 3, [0.0] * 3)), [])) not in prints)
            tm_.SyncLinearMove(1, [other], 0, SELECT_SET_PRECEDENCE, None, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, None, 0.0,
                               False, False)

    def unchanged() -> bool:
        mn, mx, vol = _all_boxes(doc)[name]
        b = before[name]
        return (all(abs(x - y) <= TOL_MM for x, y in zip(b[0] + b[1], mn + mx)) and abs(b[2] - vol) <= 0.5
                and _face_print(part._model_named(doc, name)) == faces_before)

    faces_before = _face_print(m)
    retried = False
    try:
        attempt()
        if unchanged() and not _drop_pending(doc, name):
            attempt()           # the FIRST replace in a new part is consumed with no change: once more works
            retried = True
    except Exception as e:  # noqa: BLE001
        _drop_pending(doc, name)
        if was_active and was_active != name:
            safe(lambda: part._model_named(doc, was_active).ActivateBody())
        raise RuntimeError(f"Solid Edge refused the replace face ({e!r:.140}). Check that the target faces the "
                           "face and the body can reach it; or use move_faces with a distance.") from e
    left = _drop_pending(doc, name)
    if was_active and was_active != name:   # give the user back the body they had active
        safe(lambda: part._model_named(doc, was_active).ActivateBody())
    after = _all_boxes(doc)
    changed = [n for n, (mn, mx, vol) in before.items() if n not in after or
               any(abs(x - y) > TOL_MM for x, y in zip(mn + mx, after[n][0] + after[n][1])) or abs(vol - after[n][2]) > 0.5]
    others = [n for n in changed if n != name]
    out = {"document": doc.FullName, "body": name, "face": side or f"at {[float(v) for v in at]}",
           "face_count": len(faces), "to": to, "units": units,
           "before": _body_out(name, before[name], f),
           "after": _body_out(name, after[name], f) if name in after else None,
           "volume_change_mm3": round(after[name][2] - before[name][2], 2) if name in after else None,
           "other_bodies_changed": others, "retried": retried}
    if left:
        out["check"] = "FAILED"
        out["note"] = ("Solid Edge did not apply the replace face (removed it again). The target must face the "
                       "face; or use move_faces with a distance.")
    elif name not in changed:
        out["check"] = "NO CHANGE"
        out["note"] = "The face already lies on the target, or Solid Edge kept it: check with capture_view."
    else:
        out["check"] = "ok" if not others and name in after else "MISMATCH"
    return out


def _drop_pending(doc: Any, name: str) -> int:
    """Delete ReplaceFace features still waiting on the body (not applied); returns how many."""
    m = safe(lambda: part._model_named(doc, name))
    n = safe(lambda: m.ReplaceFaces.Count) or 0
    for i in range(n, 0, -1):
        safe(lambda i=i: m.ReplaceFaces.Item(i).Delete())
    return n
