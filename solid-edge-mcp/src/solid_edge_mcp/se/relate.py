"""Face Relate as one-shot moves + design / construction toggle (2026-12-13).

Solid Edge's persistent Face Relate relationships (coplanar, parallel, concentric ...) are NOT in the API (no add
method in any typelib, G68). align_faces gives the same RESULT once: it moves / turns the face(s) with the verified
Steering-Wheel calls (SyncLinearMove / SyncRotate, G48) so the relation holds; no relationship is stored.
"""
from __future__ import annotations

import math
from typing import Any

from . import part
from .design import SELECT_SET_PRECEDENCE, TOL_MM, _all_boxes, _body_out, _changed_bodies, _factor, _r
from .faces import _cyl, _faces_for, _kind, _mid
from .steering import _face_print
from ..core.safety import quiet_alerts
from ..core.util import safe

RELATIONS = ("coplanar", "offset", "parallel", "perpendicular", "concentric")


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _unit(v):
    n = math.sqrt(_dot(v, v))
    return [x / n for x in v] if n > 1e-12 else v


def _target_face(doc: Any, to_body: str | None, to_side: str | None, to_at: list | None, to_plane: str | None,
                 f: float, units: str) -> tuple[str, list[float], list[float], Any]:
    """(kind, point m, unit normal or axis, face) of the target."""
    if to_plane:
        rp, _ = part.resolve_plane(doc, to_plane, 0.0)
        n = [float(v) for v in rp.GetNormal([0.0] * 3)]
        rng = safe(lambda: rp.GetRange([0.0] * 3, [0.0] * 3))
        pt = [(a + b) / 2 for a, b in zip(rng[0], rng[1])] if rng else [0.0, 0.0, 0.0]
        return "plane", pt, n, None
    if not to_body:
        raise ValueError("Give the target: to_body + to_side / to_at (a face of a body), or to_plane.")
    tm = part._model_named(doc, to_body)
    tf = _faces_for(tm, to_side, to_at, f, units, "align_faces (target)")[0]
    k = _kind(tf)
    if k == "plane":
        pt, n = _mid(tf)
        return "plane", pt, n, tf
    if k == "cylinder":
        base, axis, _ = _cyl(tf)
        return "cylinder", base, axis, tf
    raise ValueError(f"The target face is a {k}; use a flat face or a cylinder.")


def align_faces(doc: Any, body: str, relation: str, side: str | None = None, at: list | None = None,
                to_body: str | None = None, to_side: str | None = None, to_at: list | None = None,
                to_plane: str | None = None, offset: float = 0.0, units: str = "mm") -> dict:
    part._require_sync(doc)
    rel = (relation or "").strip().lower()
    if rel not in RELATIONS:
        raise ValueError(f"relation must be one of {RELATIONS}.")
    f = _factor(units)
    m = part._model_named(doc, body)
    name = safe(lambda: m.BodyName)
    before = _all_boxes(doc)
    prints0 = _face_print(m)
    faces = _faces_for(m, side, at, f, units, "align_faces")
    tkind, tpt, tvec, _ = _target_face(doc, to_body, to_side, to_at, to_plane, f, units)
    action: dict[str, Any] = {}
    app = doc.Application
    if rel in ("coplanar", "offset"):
        if tkind != "plane" or any(_kind(fc) != "plane" for fc in faces):
            raise ValueError(f"{rel}: the faces and the target must be flat.")
        pt, n = _mid(faces[0])
        if abs(abs(_dot(n, tvec)) - 1) > 1e-6:
            raise ValueError(f"{rel}: the face is not parallel to the target (make it parallel first: "
                             "relation='parallel').")
        # signed distance along the target normal from the face to the target plane (+ the offset, measured along
        # the face's own outward normal: + = out of the target's material side toward the face's outside)
        d = _dot([a - b for a, b in zip(tpt, pt)], tvec)
        move = [d * x for x in tvec]
        if rel == "offset":
            o = float(offset) * f / 1000.0
            move = [mv + o * nx for mv, nx in zip(move, n)]
        dist = math.sqrt(_dot(move, move))
        if dist * 1000 < 1e-6:
            raise ValueError("The face is already there.")
        u = [x / dist for x in move]
        with quiet_alerts(app):
            m.SyncLinearMove(len(faces), faces, 0, SELECT_SET_PRECEDENCE, None, 0.0, 0.0, 0.0, u[0], u[1], u[2],
                             None, dist, False, False)
        action = {"moved": [_r(x * 1000, f) for x in move]}
    elif rel in ("parallel", "perpendicular"):
        if any(_kind(fc) != "plane" for fc in faces):
            raise ValueError(f"{rel}: the faces must be flat.")
        if tkind != "plane":
            raise ValueError(f"{rel}: the target must be a flat face or a plane.")
        pt, n = _mid(faces[0])
        c = max(-1.0, min(1.0, _dot(n, tvec)))
        if rel == "parallel":
            # turn the shortest way onto +target or -target normal
            want = tvec if c >= 0 else [-x for x in tvec]
        else:
            # perpendicular: the face normal must end up square to the target normal -> project n onto the target
            proj = [a - c * b for a, b in zip(n, tvec)]
            if math.sqrt(_dot(proj, proj)) < 1e-9:
                raise ValueError("perpendicular: the face is parallel to the target; the turn direction is not "
                                 "defined - give an axis with move_faces(angle=90, axis=...).")
            want = _unit(proj)
        axis = _cross(n, want)
        s = math.sqrt(_dot(axis, axis))
        ang = math.atan2(s, _dot(n, want))
        if ang < 1e-9:
            raise ValueError(f"The face is already {rel}.")
        axis = [x / s for x in axis]
        p1 = [a + b * 0.1 for a, b in zip(pt, axis)]
        with quiet_alerts(app):
            m.SyncRotate(len(faces), faces, 0, SELECT_SET_PRECEDENCE, None, pt[0], pt[1], pt[2], None, p1[0], p1[1],
                         p1[2], ang, False, False)
        action = {"turned_deg": round(math.degrees(ang), 4), "about_axis": [round(x, 4) for x in axis],
                  "through_mm": [_r(x * 1000, f) for x in pt]}
    else:   # concentric
        cyl = [fc for fc in faces if _kind(fc) == "cylinder"]
        if not cyl or tkind != "cylinder":
            raise ValueError("concentric: pick a hole / round face (at = a point on its axis inside the body) and a "
                             "cylindrical target (to_at on the target hole / bar).")
        base, axis, _ = _cyl(cyl[0])
        if abs(abs(_dot(axis, tvec)) - 1) > 1e-6:
            raise ValueError("concentric: the two axes are not parallel.")
        d = [a - b for a, b in zip(tpt, base)]
        move = [x - _dot(d, axis) * a for x, a in zip(d, axis)]       # only across the axis
        dist = math.sqrt(_dot(move, move))
        if dist * 1000 < 1e-6:
            raise ValueError("The axes already line up.")
        u = [x / dist for x in move]
        with quiet_alerts(app):
            m.SyncLinearMove(len(cyl), cyl, 0, SELECT_SET_PRECEDENCE, None, 0.0, 0.0, 0.0, u[0], u[1], u[2],
                             None, dist, False, False)
        action = {"moved": [_r(x * 1000, f) for x in move]}
    after = _all_boxes(doc)
    changed = _changed_bodies(before, after, name)
    moved = any(abs(a - b) > TOL_MM for a, b in zip(before[name][0] + before[name][1], after[name][0] + after[name][1])) \
        or abs(after[name][2] - before[name][2]) > 0.01 or _face_print(part._model_named(doc, name)) != prints0
    return {"document": doc.FullName, "body": name, "relation": rel, "faces": len(faces), "units": units,
            **action, "before": _body_out(name, before[name], f), "after": _body_out(name, after[name], f),
            "volume_change_mm3": round(after[name][2] - before[name][2], 2),
            "check": "ok" if moved and not changed else ("NO CHANGE" if not moved else "MISMATCH"),
            "other_bodies_changed": changed,
            "note": "One-shot: no relationship is stored (moving the target later does not move this face)."}


def toggle_construction(doc: Any, body: str, to: str = "construction") -> dict:
    """Design body -> construction body (hidden from mass / BOM, kept as a reference) or back."""
    from .design import _construction_named
    part._require_sync(doc)
    to = (to or "").strip().lower()
    if to not in ("construction", "design"):
        raise ValueError("to must be 'construction' or 'design'.")
    if to == "construction":
        m = part._model_named(doc, body)
        name = safe(lambda: m.BodyName)
        if len(part._design_models(doc)) == 1:
            raise ValueError(f"'{name}' is the only design body; the part would have none.")
        doc.Constructions.ToggleToConstructions.Add(1, [m.Body])
        ok = name not in _all_boxes(doc) and _construction_named(doc, name) is not None
        return {"document": doc.FullName, "body": name, "now": "construction", "check": "ok" if ok else "MISMATCH",
                "design_bodies": sorted(_all_boxes(doc))}
    con = _construction_named(doc, body)
    if con is None:
        raise ValueError(f"No construction body named '{body}' (list_bodies include_construction=true).")
    name = safe(lambda: con.BodyName) or body
    before = set(_all_boxes(doc))
    doc.Models.ToggleToDesigns.Add(1, [con.Body])
    new = [n for n in _all_boxes(doc) if n not in before]
    note = None
    if len(new) == 1 and new[0] != name:
        try:
            part.give_name(doc, part._model_named(doc, new[0]), name)
        except Exception:  # noqa: BLE001 - mesh bodies refuse the rename (0x80004005); the toggle itself worked
            note = f"Solid Edge kept its own name '{new[0]}' (it refuses renaming this body, e.g. a mesh body)."
            name = new[0]
    ok = name in _all_boxes(doc)
    out = {"document": doc.FullName, "body": name, "now": "design", "check": "ok" if ok else "MISMATCH",
           "design_bodies": sorted(_all_boxes(doc))}
    if note:
        out["note"] = note
    return out
