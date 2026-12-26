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
from .design import AXES, _all_boxes, _body_out, _construction_bodies, _factor, _faces, _faces_at, _fingerprint, _r, TOL_MM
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


def _construction_tags(doc: Any) -> set:
    return {safe(lambda c=c: c.Body.Tag) for c in _construction_bodies(doc)}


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
                raise ValueError(f"Body has no flat {side} face (curved or angled there, e.g. a miter): pass "
                                 "at=[x, y, z] = a point on that end face (a miter: the middle of the slanted "
                                 "face). Making the whole part longer / shorter: use stretch (one call for all "
                                 "bodies).")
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
    hidden = _construction_tags(doc) if copy else set()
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
        late = [c for c in _construction_bodies(doc) if safe(lambda c=c: c.Body.Tag) not in hidden] if not new_bodies else []
        if len(late) == 1:                  # a soft body, with another one in the part that still follows its subdivision cage (G106)
            doc.Models.ToggleToDesigns.Add(1, [late[0].Body])
            after = _all_boxes(doc)
            new_bodies = [n for n in after if n not in before]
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


# ---- stretch: make the whole part longer / shorter along one axis -------------------------------------------------
# The user's way (video 2026-12-04): in a side view box-select everything at ONE end (faces of all bodies), Steering
# Wheel, drag the axis arrow and type the distance; then the other end. [LIVE 2026-12-04, explore/stretch_probe.py,
# gotchas G50] ONE Model.SyncLinearMove takes faces of SEVERAL design bodies (called on any of their models): every
# face entirely past the cut moves together, so a separate piece past it slides whole (one piece of a multi-piece
# body too), a body crossing it gets longer / shorter, a mitered end keeps its angle. A 76" -> 64" panel with mitered
# ends + a two-piece end body + a cleat: 2 calls, volumes exact. (Before: 26 face-by-face calls with a piece
# blowing up to 43" tall in between.)

_AXIS_WORDS = {"x": 0, "y": 1, "z": 2, "width": 0, "depth": 1, "height": 2}
_KEEP = {"center": "center", "centre": "center", "middle": "center", "min": "min", "max": "max"}
_KEEP_SIDES = {"left": (0, "min"), "right": (0, "max"), "front": (1, "min"), "back": (1, "max"),
               "bottom": (2, "min"), "top": (2, "max")}


def _open_spans(face_ends: list[tuple[float, float]], lo: float, hi: float) -> list[tuple[float, float]]:
    """Open spans along the axis (mm): stretches between consecutive face ends, where no face starts or ends. Every
    cut inside one span moves the same faces; a shrink must stay inside its span (or faces would pass each other)."""
    vals = sorted(min(max(v, lo), hi) for a, b in face_ends for v in (a, b))
    ev: list[float] = []
    for v in [lo] + vals + [hi]:
        if not ev or v - ev[-1] > TOL_MM:
            ev.append(v)
        else:
            ev[-1] = max(ev[-1], v)
    return [(a, b) for a, b in zip(ev, ev[1:]) if b - a > 2 * TOL_MM]


def _spans_text(spans: list[tuple[float, float]], f: float, units: str, n: int = 6) -> str:
    top = sorted(spans, key=lambda g: g[0] - g[1])[:n]
    return ", ".join(f"{_r(a, f)}..{_r(b, f)} ({_r(b - a, f)} long)" for a, b in sorted(top)) + f" {units}"


def _pick_cuts(spans: list[tuple[float, float]], lo: float, hi: float, m_lo: float, m_hi: float,
               cut: list[float] | None, f: float = 1.0, units: str = "mm") -> tuple[float | None, float | None]:
    """Where to cut for the low and the high end (mm; None = that end stays). m_lo / m_hi = signed move of each end
    along the axis. Default per moving end: the LONGEST open span in that end's half of the part (ties: nearer the
    middle), long enough for the shrink; the cut is its middle. Raises ValueError with the open spans when no cut
    works."""
    sh_hi, sh_lo = max(0.0, -m_hi), max(0.0, m_lo)          # how far each end moves inward (shrink)
    mid = (lo + hi) / 2
    where = f" Open spans (no face starts or ends there): {_spans_text(spans, f, units)}." if spans else ""

    def span_of(c: float) -> tuple[float, float] | None:
        return next((g for g in spans if g[0] + TOL_MM < c < g[1] - TOL_MM), None)

    if cut is not None:
        vals = [float(v) * f for v in cut]
        if m_lo and m_hi:
            if len(vals) not in (1, 2):
                raise ValueError("cut: one value (one cut for both ends) or [low-end cut, high-end cut].")
            c_lo, c_hi = vals[0], vals[-1]
            if c_lo > c_hi + TOL_MM:
                raise ValueError("cut: give [low-end cut, high-end cut] (the lower value first).")
        else:
            if len(vals) != 1:
                raise ValueError("cut: one value (only one end moves).")
            c_lo, c_hi = (None, vals[0]) if m_hi else (vals[0], None)
        g_lo = span_of(c_lo) if c_lo is not None else None
        g_hi = span_of(c_hi) if c_hi is not None else None
        for c, g in ((c_lo, g_lo), (c_hi, g_hi)):
            if c is not None and g is None:
                raise ValueError(f"cut at {_r(c, f)} {units} lies on a face end (a face starts or ends there) or "
                                 f"outside the part: put it inside an open span.{where}")
    else:
        def best(cands: list[tuple[float, float]]) -> tuple[float, float]:
            return max(cands, key=lambda g: (round(g[1] - g[0], 2), -abs((g[0] + g[1]) / 2 - mid)))

        g_lo = g_hi = None
        if m_hi:
            ok = [g for g in spans if g[1] - g[0] > sh_hi + 2 * TOL_MM]
            if not ok:
                raise ValueError(f"No open span is longer than the {_r(sh_hi, f)} {units} shrink at the high end: "
                                 f"faces would pass each other.{where}")
            g_hi = best([g for g in ok if g[1] > mid + TOL_MM] or ok)
        if m_lo:
            ok = [g for g in spans if g[1] - g[0] > sh_lo + 2 * TOL_MM]
            if not ok:
                raise ValueError(f"No open span is longer than the {_r(sh_lo, f)} {units} shrink at the low end: "
                                 f"faces would pass each other.{where}")
            g_lo = best([g for g in ok if g[0] < mid - TOL_MM] or ok)
        if g_lo and g_hi and g_lo[0] > g_hi[0]:
            raise ValueError(f"No cut places found for both ends; pass cut.{where}")
        c_hi = (g_hi[0] + g_hi[1]) / 2 if g_hi else None
        c_lo = (g_lo[0] + g_lo[1]) / 2 if g_lo else None
        if g_lo and g_lo == g_hi:
            c_lo = c_hi
    # room for the shrink: the faces past each cut must not pass the faces on the other side of its span
    if g_lo is not None and g_lo == g_hi:
        if g_lo[1] - g_lo[0] <= sh_lo + sh_hi + 2 * TOL_MM:
            raise ValueError(f"The open span {_r(g_lo[0], f)}..{_r(g_lo[1], f)} {units} is not longer than the "
                             f"{_r(sh_lo + sh_hi, f)} {units} shrink: cut each end in its own span "
                             f"(cut=[low, high]).{where}")
    else:
        for g, sh, end in ((g_lo, sh_lo, "low"), (g_hi, sh_hi, "high")):
            if g is not None and g[1] - g[0] <= sh + 2 * TOL_MM:
                raise ValueError(f"The {end}-end cut's open span {_r(g[0], f)}..{_r(g[1], f)} {units} is not longer "
                                 f"than the {_r(sh, f)} {units} shrink there: faces would pass each other.{where}")
    return c_lo, c_hi


def _move_together(named: dict[str, Any], sel: list[tuple[str, Any]], ax: int, mv: float) -> str:
    """One synchronous move of faces of several bodies (the user's box selection + drag). If Solid Edge refuses the
    single move, body by body."""
    d = [0.0, 0.0, 0.0]
    d[ax] = 1.0 if mv > 0 else -1.0
    owner = named[sel[0][0]]
    app = owner.Application

    def go(m: Any, faces: list[Any]) -> None:
        with quiet_alerts(app):
            m.SyncLinearMove(len(faces), faces, CONNECTED["extend_trim"], SELECT_SET_PRECEDENCE, None, 0.0, 0.0, 0.0,
                             d[0], d[1], d[2], None, abs(mv) / 1000.0, False, False)

    try:
        go(owner, [fc for _, fc in sel])
        return "one move"
    except Exception as e:  # noqa: BLE001
        first = e
    groups: dict[str, list[Any]] = {}
    for n, fc in sel:
        groups.setdefault(n, []).append(fc)
    done: list[str] = []
    for n, faces in groups.items():
        try:
            go(named[n], faces)
            done.append(n)
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"Solid Edge refused the move ({first!r:.120}); body by body it moved {done} and "
                               f"refused '{n}' ({e!r:.120}). Check the part (capture_view) before going on.") from e
    return f"one move per body (the single move was refused: {first!r:.100})"


def stretch(doc: Any, axis: str, new_size: float | None = None, change: float | None = None, keep: str = "center",
            cut: float | list[float] | None = None, bodies: list[str] | None = None, units: str = "mm") -> dict:
    part._require_sync(doc)
    f = _factor(units)
    ax = _AXIS_WORDS.get((axis or "").strip().lower())
    if ax is None:
        raise ValueError("axis must be x / y / z (or width / depth / height).")
    k = (keep or "center").strip().lower()
    if k in _KEEP_SIDES:
        kax, k = _KEEP_SIDES[k]
        if kax != ax:
            raise ValueError(f"keep='{keep}' is a side on {AXES[kax]}; along {AXES[ax]} use 'min', 'max' or 'center'.")
    elif k in _KEEP:
        k = _KEEP[k]
    else:
        raise ValueError("keep must be 'center' (both ends move half), 'min' / 'max' (that end stays) or a side "
                         "(left / right / front / back / bottom / top).")
    if (new_size is None) == (change is None):
        raise ValueError("Give exactly one of new_size (the overall size wanted along the axis) or change "
                         "(+ longer / - shorter).")
    if cut is not None and not isinstance(cut, (list, tuple)):
        cut = [cut]

    named = {safe(lambda m=m: m.BodyName): m for m in part._design_models(doc)}
    if bodies:
        chosen = list(dict.fromkeys(bodies))
        missing = [b for b in chosen if b not in named]
        if missing:
            raise ValueError(f"No design body named {missing}. Bodies: {sorted(named)}.")
        hidden: list[str] = []
    else:
        chosen = [n for n, m in named.items() if safe(lambda m=m: bool(m.Body.Visible), True)]
        hidden = [n for n in named if n not in chosen]
    if not chosen:
        raise ValueError("No visible design body to stretch.")

    before = _all_boxes(doc)
    lo = min(before[n][0][ax] for n in chosen)
    hi = max(before[n][1][ax] for n in chosen)
    size = hi - lo
    delta = float(new_size) * f - size if new_size is not None else float(change) * f
    if abs(delta) < TOL_MM:
        raise ValueError(f"Already {_r(size, f)} {units} along {AXES[ax]}: nothing to change.")
    if size + delta <= TOL_MM:
        raise ValueError(f"The part is {_r(size, f)} {units} along {AXES[ax]}; it can't get {_r(-delta, f)} shorter.")
    m_hi, m_lo = {"center": (delta / 2, -delta / 2), "min": (delta, 0.0), "max": (0.0, -delta)}[k]

    def face_ends() -> list[tuple[str, Any, float, float]]:
        out = []
        for n in chosen:
            for fc in _faces(named[n]):
                r = safe(lambda fc=fc: fc.GetRange([0.0] * 3, [0.0] * 3))
                if r:
                    out.append((n, fc, r[0][ax] * 1000, r[1][ax] * 1000))
        return out

    faces = face_ends()
    spans = _open_spans([(a, b) for _, _, a, b in faces], lo, hi)
    c_lo, c_hi = _pick_cuts(spans, lo, hi, m_lo, m_hi, cut, f, units)
    # bodies with a face across a cut get longer / shorter; the others only move (whole pieces): same volume
    crossing = {n for n, _, a, b in faces
                if (m_hi and a < c_hi < b) or (m_lo and a < c_lo < b)}

    doc.SuspendLiveRules(True)  # user rule: design intent OFF
    ends: list[dict] = []
    for end, mv, c in (("+", m_hi, c_hi), ("-", m_lo, c_lo)):
        if not mv:
            continue
        if ends:                    # faces read again after the first end moved
            faces = face_ends()
        sel = [(n, fc) for n, fc, a, b in faces if (a > c + TOL_MM if end == "+" else b < c - TOL_MM)]
        if not sel:
            raise RuntimeError(f"No face lies past the cut at {_r(c, f)} {units}" +
                               (f"; the {ends[0]['end']} end already moved." if ends else "."))
        try:
            how = _move_together(named, sel, ax, mv)
        except RuntimeError as e:
            if ends:
                raise RuntimeError(f"{e} The {ends[0]['end']} end already moved {ends[0]['move']} {units}.") from e
            raise
        ends.append({"end": f"{end}{AXES[ax]}", "cut_at": _r(c, f), "move": _r(mv, f), "faces": len(sel),
                     "bodies": sorted({n for n, _ in sel}), "how": how})

    # ---- check: every body as expected (ends past a cut shifted, pieces past it moved whole), others unchanged --
    after = _all_boxes(doc)

    def shift(v: float) -> float:
        if m_hi and v > c_hi + TOL_MM:
            return m_hi
        if m_lo and v < c_lo - TOL_MM:
            return m_lo
        return 0.0

    rows, mismatches = [], []
    for n in chosen:
        mn, mx, vol = before[n]
        if n not in after:
            mismatches.append(f"{n}: gone")
            continue
        emn, emx = list(mn), list(mx)
        s0, s1 = shift(mn[ax]), shift(mx[ax])
        emn[ax] += s0
        emx[ax] += s1
        amn, amx, avol = after[n]
        if s0 == s1:
            label = "unchanged" if s0 == 0.0 else "moved"
        elif n not in crossing:
            label = "pieces moved"          # e.g. one piece past each cut: each slid whole
        else:
            label = "longer" if s1 - s0 > 0 else "shorter"
        bad = [i for i in range(3) if abs(amn[i] - emn[i]) > 2 * TOL_MM or abs(amx[i] - emx[i]) > 2 * TOL_MM]
        if bad or label in ("unchanged", "moved", "pieces moved") and abs(avol - vol) > max(0.5, 1e-6 * vol):
            mismatches.append(f"{n}: expected {AXES[ax]} {_r(emn[ax], f)}..{_r(emx[ax], f)}, got "
                              f"{_r(amn[ax], f)}..{_r(amx[ax], f)}" + (f" (also changed on {[AXES[i] for i in bad]})"
                                                                     if any(i != ax for i in bad) else ""))
        rows.append({"name": n, "result": label, "size_before": _r(mx[ax] - mn[ax], f),
                     "size_after": _r(amx[ax] - amn[ax], f)})
    others = []
    for n, (mn, mx, vol) in before.items():
        if n in chosen:
            continue
        if n not in after or any(abs(x - y) > TOL_MM for x, y in zip(mn + mx, after[n][0] + after[n][1])) or \
                abs(vol - after[n][2]) > 0.5:
            others.append(n)
    new_lo = min(after[n][0][ax] for n in chosen if n in after)
    new_hi = max(after[n][1][ax] for n in chosen if n in after)
    out = {"document": doc.FullName, "units": units, "axis": AXES[ax], "keep": k,
           "size_before": _r(size, f), "size_after": _r(new_hi - new_lo, f), "expected_size": _r(size + delta, f),
           "range_after": [_r(new_lo, f), _r(new_hi, f)], "ends": ends, "bodies": rows,
           "hidden_not_moved": hidden, "other_bodies_changed": others}
    size_ok = abs((new_hi - new_lo) - (size + delta)) <= 2 * TOL_MM
    out["check"] = "ok" if size_ok and not mismatches and not others else "MISMATCH"
    if mismatches:
        out["mismatches"] = mismatches
    if out["check"] != "ok":
        out["note"] = "Check the result (capture_view, check_design) before going on."
    return out
