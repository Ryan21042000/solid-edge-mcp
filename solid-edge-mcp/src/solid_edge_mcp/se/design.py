"""Design-level tools on synchronous multi-body parts (2026-11-23):
  add_panels   - build a whole panel list in one call (each panel = Add Body + box), checked
  edit_body    - move / resize an existing body IN PLACE (synchronous face moves), checked
  check_design - envelope, overlaps between bodies, gaps between named pairs (read-only)
  set_dimensions_visible - show/hide the synchronous live 3D dimensions (PMI.ShowDimensions)

All geometry inputs/outputs here are in `units` ("mm" or "in"); SI only at the COM boundary.
Verified on scratch parts (explore/edit_spike3.py): Model.SyncLinearMove moves only the faces passed,
touching / coplanar faces of OTHER bodies do not follow (select-set precedence)."""
from __future__ import annotations

import math
from typing import Any

from . import part
from ..core.safety import quiet_alerts, screen_paused
from ..core.util import safe
from .visibility import is_visible, name_of, require_known, set_visible

UNITS = {"mm": 1.0, "in": 25.4}
igQueryAll = 1
EXTEND_TRIM, SELECT_SET_PRECEDENCE = 0, 1  # MoveConnectedFaceTypes / MovePrecedenceConstants
AXES = "xyz"
TOL_MM = 0.01


def _factor(units: str) -> float:
    f = UNITS.get((units or "mm").lower())
    if f is None:
        raise ValueError("units must be 'mm' or 'in'")
    return f


def _r(v_mm: float, f: float) -> float:
    return round(v_mm / f, 4)


def _box_mm(m: Any) -> tuple[list[float], list[float], float]:
    b = m.Body
    mn, mx = part.body_range(b)   # exact range (GetRange is loose on spline surfaces)
    return [v * 1000 for v in mn], [v * 1000 for v in mx], part.body_volume(b) * 1e9


def _all_boxes(doc: Any) -> dict[str, tuple[list[float], list[float], float]]:
    return {safe(lambda: m.BodyName): _box_mm(m) for m in part._design_models(doc)}


def _all_pieces(doc: Any) -> dict[str, dict | None]:
    """Per design body: its separate pieces (non-void shells, exact boxes in mm) and all shells for the
    inside test. Verified 2026-12-01 (explore/shell_overlap_spike.py): Body.Shells = one shell per disjoint
    piece; Shell.GetExactRange / IsPointInside / IsVoid. None when a body's shells can't be read."""
    out: dict[str, dict | None] = {}
    for m in part._design_models(doc):
        name = safe(lambda: m.BodyName)
        try:
            sh = m.Body.Shells
            shells = [sh.Item(k) for k in range(1, sh.Count + 1)]
            solid, voids = [], []
            for s in shells:
                if s.IsVoid:
                    voids.append(s)
                    continue
                lo, hi = s.GetExactRange([0.0] * 3, [0.0] * 3)[:2] if sh.Count > 1 else part.body_range(m.Body)
                solid.append(([v * 1000 for v in lo], [v * 1000 for v in hi], s))
            out[name] = {"pieces": solid, "voids": voids} if solid else None
        except Exception:  # noqa: BLE001 - fall back to the bounding box for this body
            out[name] = None
    return out


def _inside(body: dict, p_m: list[float]) -> bool:
    return any(s.IsPointInside(p_m) for _, _, s in body["pieces"]) and \
        not any(v.IsPointInside(p_m) for v in body["voids"])


def _solid_overlap(a: dict | None, b: dict | None, n: int = 6) -> dict | None:
    """Do two bodies' solids share space? For every pair of their pieces whose boxes overlap, sample an n x n x n
    grid of cell centres in the shared box and test each point inside both solids. Returns {} when they only
    touch / miss, {"size", "volume_mm3"} (shared region, sampled volume) when they overlap, None if unreadable."""
    if a is None or b is None:
        return None
    lo_all, hi_all, vol = None, None, 0.0
    for alo, ahi, _ in a["pieces"]:
        for blo, bhi, _ in b["pieces"]:
            lo = [max(alo[k], blo[k]) for k in range(3)]
            hi = [min(ahi[k], bhi[k]) for k in range(3)]
            if not all(h - l > TOL_MM for l, h in zip(lo, hi)):
                continue
            step = [(h - l) / n for l, h in zip(lo, hi)]
            hits = 0
            for i in range(n):
                for j in range(n):
                    for k in range(n):
                        p = [(lo[0] + (i + 0.5) * step[0]) / 1000, (lo[1] + (j + 0.5) * step[1]) / 1000,
                             (lo[2] + (k + 0.5) * step[2]) / 1000]
                        if _inside(a, p) and _inside(b, p):
                            hits += 1
            if hits:
                vol += hits / n ** 3 * math.prod(h - l for l, h in zip(lo, hi))
                lo_all = lo if lo_all is None else [min(x, y) for x, y in zip(lo_all, lo)]
                hi_all = hi if hi_all is None else [max(x, y) for x, y in zip(hi_all, hi)]
    if lo_all is None:
        return {}
    return {"size": [h - l for l, h in zip(lo_all, hi_all)], "volume_mm3": round(vol, 1)}


def _body_out(name: str, box: tuple, f: float) -> dict:
    mn, mx, vol = box
    return {"name": name, "min": [_r(v, f) for v in mn], "max": [_r(v, f) for v in mx],
            "size": [_r(b - a, f) for a, b in zip(mn, mx)], "volume_mm3": round(vol, 2)}


# ---- visibility of the live 3D dimensions ---------------------------------------
def set_dimensions_visible(doc: Any, visible: bool) -> dict:
    doc.PMI.ShowDimensions = bool(visible)
    return {"document": doc.FullName, "dimensions_visible": bool(doc.PMI.ShowDimensions)}


def set_sketches_visible(doc: Any, visible: bool) -> dict:
    """Show / hide every sketch profile of the part (display only: e.g. the outline a failed cut leaves on screen)."""
    changed, failed = 0, 0
    with screen_paused(doc.Application):
        for i in range(1, doc.ProfileSets.Count + 1):
            profs = doc.ProfileSets.Item(i).Profiles
            for k in range(1, profs.Count + 1):
                try:
                    p = profs.Item(k)
                    if bool(p.Visible) != bool(visible):
                        p.Visible = bool(visible)
                        changed += 1
                except Exception:  # noqa: BLE001  (some profiles refuse; count them)
                    failed += 1
    return {"document": doc.FullName, "sketches_visible": bool(visible), "changed": changed, "refused": failed}


def set_bodies_visible(doc: Any, bodies: list[str] | None = None, visible: bool = True,
                       only: bool = False) -> dict:
    """Show / hide design bodies (display only), in one redraw. bodies=None -> every body.
    only=True: the named bodies get `visible`, every other body the opposite (isolate / hide the rest)."""
    models = part._design_models(doc)
    wanted = {b.lower() for b in bodies} if bodies else {name_of(m).lower() for m in models}
    only = only and bool(bodies)
    if only and visible:
        require_known(models, bodies)

    def target(m: Any) -> bool:
        if name_of(m).lower() in wanted:
            return bool(visible)
        return not visible if only else is_visible(m)
    todo = [(m, target(m)) for m in models]
    with screen_paused(doc.Application):
        refused = set_visible(todo)
    out = {"document": doc.FullName, "visible": [name_of(m) for m in models if is_visible(m)],
           "hidden": [name_of(m) for m in models if not is_visible(m)]}
    if bodies:
        out["not_found"] = sorted(wanted - {name_of(m).lower() for m in models})
    if refused:
        out["refused"] = refused
    return out


# ---- add_panels -----------------------------------------------------------------
def add_panels(doc: Any, panels: list[dict], units: str = "mm", hide_dimensions: bool = True) -> dict:
    """Each panel: {name, x, y, z, width, depth, height} (corner + sizes along +X/+Y/+Z, in `units`).
    Builds them in order; stops at the first failure and reports what was built."""
    f = _factor(units)
    if not panels:
        raise ValueError("panels is empty.")
    names = [str(p.get("name", "")).strip() for p in panels]
    if any(not n for n in names):
        raise ValueError("Every panel needs a name.")
    dup = sorted({n for n in names if names.count(n) > 1})
    if dup:
        raise ValueError(f"Duplicate panel names: {dup}")
    known = part._bodies_snapshot(doc)
    clash = [n for n in names if n in known]
    if clash:
        raise ValueError(f"Bodies already exist: {clash}. Use edit_body to change them.")
    built, problems = [], []
    for p, name in zip(panels, names):
        try:
            x, y, z = (float(p[k]) * f for k in ("x", "y", "z"))
            w, d, h = (float(p[k]) * f for k in ("width", "depth", "height"))
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"Panel '{name}' needs numeric x, y, z, width, depth, height.") from None
        try:
            part.add_body(doc, name, known)
            r = part.add_panel(doc, x, y, z, w, d, h, known=known)
        except Exception as e:  # noqa: BLE001 - report progress, then re-raise with context
            part._PENDING_BODY.pop(doc.FullName, None)
            raise RuntimeError(f"Failed at panel '{name}' after building {len(built)} of {len(panels)} "
                               f"({[b['name'] for b in built]}): {e}") from e
        ok = r["placement_check"] == "ok"
        known[r["body"]["name"]] = r["body"]["volume_mm3"]
        built.append({"name": name, "check": "ok" if ok else "MISMATCH"})
        if not ok:
            problems.append({"name": name, "detail": r})
    moved = {n: d for n, d in part._changes(known, part._bodies_snapshot(doc))["volume_change_mm3"].items() if abs(d) > 0.01}
    if moved:
        problems.append({"name": "other bodies changed", "volume_change_mm3": moved})
    if hide_dimensions:
        set_dimensions_visible(doc, False)
    design = check_design(doc, units=units)
    return {"document": doc.FullName, "units": units, "built": len(built), "panels": built,
            "problems": problems, "overlaps": design["overlaps"], "envelope": design["envelope"],
            "dimensions_visible": not hide_dimensions}


# ---- edit_body --------------------------------------------------------------------
def _faces(m: Any) -> list[Any]:
    fs = m.Body.Faces(igQueryAll)
    return [fs.Item(i) for i in range(1, fs.Count + 1)]


def _faces_at(m: Any, axis: int, value_mm: float) -> list[Any]:
    """Planar faces of the body lying flat on `axis` at `value_mm` (the body's outer face on that side;
    several when a cut splits it)."""
    out = []
    for fc in _faces(m):
        mn, mx = fc.GetRange([0.0] * 3, [0.0] * 3)
        if abs(mn[axis] - mx[axis]) < 1e-9 and abs(mn[axis] * 1000 - value_mm) < 1e-4:
            out.append(fc)
    return out


def _move(m: Any, faces: list[Any], direction: list[float], dist_mm: float) -> None:
    """Synchronous face move. Popups suppressed: when Solid Edge refuses (design intent / live rules), it
    otherwise shows a modal 'Direct Modify' dialog that blocks the session; we report the error instead."""
    app = m.Application
    try:
        with quiet_alerts(app):
            m.SyncLinearMove(len(faces), faces, EXTEND_TRIM, SELECT_SET_PRECEDENCE, None, 0.0, 0.0, 0.0,
                             direction[0], direction[1], direction[2], None, dist_mm / 1000.0, False, False)
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(
            f"Solid Edge refused the face move ({e!r:.120}). Its design-intent rules block this change. "
            "Workaround: add material to the body with sketch + extrude(mode='add', body=...) and re-cut, "
            "or delete_body and recreate.") from e


def _move_side(m: Any, axis: int, cur_mm: float, new_mm: float, side: str) -> dict:
    delta = new_mm - cur_mm
    if abs(delta) < 1e-6:
        return {}
    faces = _faces_at(m, axis, cur_mm)
    if not faces:
        raise RuntimeError(f"Body has no flat {side}{AXES[axis]} face at {cur_mm:.3f} mm "
                           f"(curved or angled there); cannot resize along {AXES[axis]}.")
    direction = [0.0, 0.0, 0.0]
    direction[axis] = 1.0 if delta > 0 else -1.0
    _move(m, faces, direction, abs(delta))
    return {f"{side}{AXES[axis]}": round(delta, 4)}


def edit_body(doc: Any, body: str, units: str = "mm", move: list[float] | None = None,
              new_min: list[float | None] | None = None, new_max: list[float | None] | None = None) -> dict:
    """Move a whole body by `move` [dx, dy, dz], and/or set its bounding-box sides: new_min / new_max are
    [x, y, z] with null for 'leave as is'. Resizing moves only that side's face(s). Checks the result
    and that no other body changed."""
    part._require_sync(doc)
    # User rule (2026-11-23, again 2026-11-28 "turn that off for safer design process"): Design Intent (live rules)
    # OFF - and it STAYS off (it used to be switched back on after each edit).
    doc.SuspendLiveRules(True)
    before, steps0 = _all_boxes(doc), safe(lambda: int(doc.UndoTransactionCount()))
    try:
        return _edit_body(doc, body, units, move, new_min, new_max)
    except Exception as exc:
        note = _undo_failed_edit(doc, before, steps0)
        if note:
            raise RuntimeError(f"{exc} {note}") from exc
        raise


def _undo_failed_edit(doc: Any, before: dict, steps0: int | None) -> str | None:
    """A refused move can leave the part changed, once even without the body (user's pasted body, 2026-12-24). Undo
    only the steps this call added. None = nothing had changed."""
    changed = _changed_bodies(before, _all_boxes(doc), "")
    if not changed:
        return None
    steps = (safe(lambda: int(doc.UndoTransactionCount())) or 0) - (steps0 or 0)
    if steps0 is not None and steps > 0:
        safe(lambda: doc.Undo(steps))
        changed = _changed_bodies(before, _all_boxes(doc), "")
        if not changed:
            return "The part was put back as it was before this call."
    return (f"The refused change left these bodies changed or missing: {', '.join(changed)}. Tell the user; Undo "
            "(Ctrl+Z) in Solid Edge may bring them back.")


def _edit_body(doc: Any, body: str, units: str, move: list[float] | None,
               new_min: list[float | None] | None, new_max: list[float | None] | None) -> dict:
    f = _factor(units)
    m = part._model_named(doc, body)
    name = safe(lambda: m.BodyName)
    before_all = _all_boxes(doc)
    mn, mx, _ = before_all[name]
    exp_min, exp_max = list(mn), list(mx)
    steps: list[dict] = []

    if move and any(abs(v) > 0 for v in move):
        d_mm = [float(v) * f for v in move]
        dist = math.sqrt(sum(v * v for v in d_mm))
        _move(m, _faces(m), [v / dist for v in d_mm], dist)
        steps.append({"move": [round(v / f, 4) for v in d_mm]})
        exp_min = [a + d for a, d in zip(exp_min, d_mm)]
        exp_max = [a + d for a, d in zip(exp_max, d_mm)]

    for axis in range(3):
        cur_lo, cur_hi = exp_min[axis], exp_max[axis]
        lo = cur_lo if not new_min or new_min[axis] is None else float(new_min[axis]) * f
        hi = cur_hi if not new_max or new_max[axis] is None else float(new_max[axis]) * f
        if hi - lo <= 1e-6:
            raise ValueError(f"{AXES[axis]}: new max must be greater than new min.")
        if abs(lo - cur_lo) < 1e-6 and abs(hi - cur_hi) < 1e-6:
            continue
        if abs((hi - lo) - (cur_hi - cur_lo)) < 1e-6:  # same size: translate along this axis
            direction = [0.0, 0.0, 0.0]
            direction[axis] = 1.0 if lo > cur_lo else -1.0
            _move(m, _faces(m), direction, abs(lo - cur_lo))
            steps.append({f"move_{AXES[axis]}": round((lo - cur_lo) / f, 4)})
        else:
            # order so the body never inverts: grow first
            order = [("+", cur_hi, hi), ("-", cur_lo, lo)] if hi >= cur_hi else [("-", cur_lo, lo), ("+", cur_hi, hi)]
            for side, cur, new in order:
                s = _move_side(m, axis, cur, new, side)
                if s:
                    steps.append({k: round(v / f, 4) for k, v in s.items()})
        exp_min[axis], exp_max[axis] = lo, hi

    if not steps:
        raise ValueError("Nothing to change: give move and/or new_min / new_max.")
    after_all = _all_boxes(doc)
    amn, amx, avol = after_all[name]
    placed = all(abs(a - b) < TOL_MM for a, b in zip(amn + amx, exp_min + exp_max))
    others_changed = []
    for n, (omn, omx, ovol) in before_all.items():
        if n == name or n not in after_all:
            continue
        nmn, nmx, nvol = after_all[n]
        if any(abs(a - b) > TOL_MM for a, b in zip(omn + omx, nmn + nmx)) or abs(ovol - nvol) > 0.01:
            others_changed.append(n)
    return {"document": doc.FullName, "body": name, "units": units, "steps": steps,
            "before": _body_out(name, before_all[name], f), "after": _body_out(name, after_all[name], f),
            "expected_min": [_r(v, f) for v in exp_min], "expected_max": [_r(v, f) for v in exp_max],
            "check": "ok" if placed and not others_changed else "MISMATCH",
            "other_bodies_changed": others_changed}


# ---- set_length -------------------------------------------------------------------
# The user's way (2026-11-24): drag an end face along the body's axis, or type the length in the PMI box with
# the 3 direction buttons (one end / symmetric / other end). Done with face moves (edit_body), which work on
# round and hollow bodies too when live rules are suspended (explore/lengthen_spike.py).
_GROW = {"end": "end", "+": "end", "max": "end", "start": "start", "-": "start", "min": "start",
         "symmetric": "symmetric", "both": "symmetric", "center": "symmetric"}


def set_length(doc: Any, body: str, length: float, units: str = "mm", axis: str | None = None,
               grow: str = "end") -> dict:
    """Set a body's length along `axis` (x/y/z; default = its longest axis), keeping it in place:
    grow="end" moves the +axis end face (top / right / back), "start" moves the -axis end face,
    "symmetric" moves both ends by half. Shorter values shrink the same way."""
    f = _factor(units)
    g = _GROW.get((grow or "").strip().lower())
    if g is None:
        raise ValueError("grow must be 'end' (+axis end moves), 'start' (-axis end moves) or 'symmetric'.")
    if length is None or float(length) <= 0:
        raise ValueError("length must be positive.")
    m = part._model_named(doc, body)
    name = safe(lambda: m.BodyName)
    mn, mx, _ = _box_mm(m)
    sizes = [b - a for a, b in zip(mn, mx)]
    if axis:
        a = AXES.find(axis.strip().lower())
        if a < 0 or len(axis.strip()) != 1:
            raise ValueError("axis must be x, y or z.")
    else:
        a = max(range(3), key=lambda i: sizes[i])
    target = float(length) * f
    delta = target - sizes[a]
    new_min: list[float | None] = [None, None, None]
    new_max: list[float | None] = [None, None, None]
    if g == "end":
        new_max[a] = (mx[a] + delta) / f
    elif g == "start":
        new_min[a] = (mn[a] - delta) / f
    else:
        new_min[a], new_max[a] = (mn[a] - delta / 2) / f, (mx[a] + delta / 2) / f
    out = edit_body(doc, name, units, None, new_min, new_max)
    out.update({"axis": AXES[a], "grow": g, "length_before": _r(sizes[a], f), "length_after": out["after"]["size"][a],
                "length_requested": _r(target, f)})
    return out


# ---- add_holes (basic way: sketch circles + extruded cut) ---------------------------
# User 2026-11-24: holes the basic way first (sketch + extrude cut); the SE Hole command later.
# Verified by hand on 20261124_194147_holes_manual.par: grommet through TOP and a blind shelf-pin hole, exact volumes.
_FACE_ALIASES = {"top": "+z", "bottom": "-z", "right": "+x", "left": "-x", "back": "+y", "front": "-y"}
# Sketch plane per face axis: (default plane, world axis of sketch x, world axis of sketch y, plane normal sign).
# Verified mapping (tests/plane_axes_probe.py): top x->X y->Y n=+Z; right x->Y y->Z n=+X; front x->X y->Z n=-Y.
_FACE_PLANE = {2: ("top", 0, 1, 1.0), 0: ("right", 1, 2, 1.0), 1: ("front", 0, 2, -1.0)}


def _resolve_face(face: str, mn: list[float], mx: list[float]) -> tuple[int, int]:
    """face -> (axis, sign) where sign +1 = the body's max side on that axis, -1 = its min side.
    inside/outside: on the body's thinnest axis, the side facing / away from the model center (0)."""
    key = (face or "").strip().lower()
    key = _FACE_ALIASES.get(key, key)
    if key in ("inside", "outside"):
        sizes = [b - a for a, b in zip(mn, mx)]
        axis = min(range(3), key=lambda i: sizes[i])
        center = (mn[axis] + mx[axis]) / 2
        toward_origin = -1 if center > 0 else 1
        if abs(center) < 1e-6:
            raise ValueError("The body is centered on the model origin; say which face (+x, -x, ...) to drill.")
        return axis, toward_origin if key == "inside" else -toward_origin
    if len(key) == 2 and key[0] in "+-" and key[1] in AXES:
        return AXES.index(key[1]), 1 if key[0] == "+" else -1
    raise ValueError("face must be top, bottom, left, right, front, back, +x/-x/+y/-y/+z/-z, inside or outside.")


def _hole_setup(doc: Any, body: str, face: str, diameter: float, positions: list[list[float]],
                depth: float | None, through: bool, units: str, outer_d: float | None = None) -> dict:
    """Shared by add_holes / add_hole_feature: validates, resolves the face, its sketch plane, the cut direction
    and the hole centers (mm, sketch 2D = model coords on the face's two other axes). outer_d = the widest
    diameter at the face (counterbore / countersink) for the fits-on-the-face check."""
    part._require_sync(doc)
    f = _factor(units)
    if not diameter or diameter <= 0:
        raise ValueError("diameter must be positive.")
    if not positions:
        raise ValueError("positions is empty: give at least one [a, b] hole center.")
    if through == (depth is not None and depth > 0):
        raise ValueError("Give either depth (blind hole) or through=true, not both / neither.")
    m = part._model_named(doc, body)
    name = safe(lambda: m.BodyName)
    mn, mx, _ = _box_mm(m)
    axis, sign = _resolve_face(face, mn, mx)
    plane_key, ax_u, ax_v, n_sign = _FACE_PLANE[axis]
    thick = mx[axis] - mn[axis]
    r_mm = float(diameter) * f / 2
    r_fit = max(r_mm, (outer_d or 0) / 2)
    depth_mm = thick if through else float(depth) * f
    if not through and depth_mm > thick + 1e-6:
        raise ValueError(f"depth {_r(depth_mm, f)} is deeper than the body ({_r(thick, f)} along {AXES[axis]}); "
                         "use through=true.")
    centers = []
    for p in positions:
        if len(p) != 2:
            raise ValueError(f"Each position is [a, b] on the face's two other axes ({AXES[ax_u]}, {AXES[ax_v]} "
                             f"order by X/Y/Z); got {p}.")
        u, v = float(p[0]) * f, float(p[1]) * f
        if not (mn[ax_u] + r_fit - 1e-6 <= u <= mx[ax_u] - r_fit + 1e-6 and mn[ax_v] + r_fit - 1e-6 <= v
                <= mx[ax_v] - r_fit + 1e-6):
            raise ValueError(f"Hole at {p} ({AXES[ax_u]}, {AXES[ax_v]}) does not fit inside {name}'s face "
                             f"({AXES[ax_u]} {_r(mn[ax_u], f)}..{_r(mx[ax_u], f)}, "
                             f"{AXES[ax_v]} {_r(mn[ax_v], f)}..{_r(mx[ax_v], f)}).")
        centers.append((u, v))
    face_coord = mx[axis] if sign > 0 else mn[axis]
    rp, _ = part.resolve_plane(doc, plane_key, face_coord * n_sign)   # front plane: offset +d lands at y = -d
    side = part.igRight if -sign == n_sign else part.igLeft            # into the body; igRight = along normal
    face_desc = f"{'+' if sign > 0 else '-'}{AXES[axis]} face at {AXES[axis]} = {_r(face_coord, f)}"
    return {"f": f, "m": m, "name": name, "rp": rp, "side": side, "centers": centers, "r_mm": r_mm,
            "depth_mm": depth_mm, "thick": thick, "face_desc": face_desc, "axis": axis, "through": through,
            "span": (face_coord - depth_mm, face_coord) if sign > 0 else (face_coord, face_coord + depth_mm)}


def _length_inside(inside: Any, a: float, b: float, n: int = 40) -> float:
    """How much of the way from a to b lies in material (inside: coordinate -> bool); pieces thinner than (b - a) / n may be missed."""
    at = [a + (b - a) * (i + 0.5) / n for i in range(n)]
    on = [bool(inside(t)) for t in at]
    ends = [a] if on[0] else []
    for t0, t1, p, q in zip(at, at[1:], on, on[1:]):
        if p != q:
            for _ in range(20):
                mid = (t0 + t1) / 2
                t0, t1 = (mid, t1) if bool(inside(mid)) == p else (t0, mid)
            ends.append((t0 + t1) / 2)
    if on[-1]:
        ends.append(b)
    return sum(q - p for p, q in zip(ends[::2], ends[1::2]))


def _air(s: dict) -> float:
    """The holes' length (mm) that finds no material: through holes where the body is thinner than its box, blind ones on a curved face."""
    if (safe(lambda: s["m"].Body.Faces(1).Count) or 7) <= 6 and s["through"] or not s["through"] and not part.is_soft(s["m"].Body):
        return 0.0
    axis, (_, ax_u, ax_v, _) = s["axis"], _FACE_PLANE[s["axis"]]
    sh = s["m"].Body.Shells
    shells = [sh.Item(i) for i in range(1, sh.Count + 1)]
    out = 0.0
    for u, v in s["centers"]:
        def inside(t: float, u: float = u, v: float = v) -> bool:
            p = [0.0] * 3
            p[axis], p[ax_u], p[ax_v] = t / 1000, u / 1000, v / 1000
            hits = [x.IsVoid for x in shells if x.IsPointInside(p)]
            return bool(hits) and not any(hits)
        out += s["depth_mm"] - _length_inside(inside, *s["span"])
    return out if out > 0.01 else 0.0


def _hole_result(doc: Any, s: dict, before: dict, expected: float, units: str, extra: dict) -> dict:
    after = _all_boxes(doc)
    name, f = s["name"], s["f"]
    removed = before[name][2] - after[name][2]
    changed = [n for n in before if n != name and (n not in after or abs(before[n][2] - after[n][2]) > 0.01)]
    air = s.get("air", 0.0)                                  # a step or a groove on the way: the length is measured, not known
    expected -= math.pi * s["r_mm"] ** 2 * air
    soft = abs(removed - expected) < expected * 0.03 and part.is_soft(part._model_named(doc, name).Body)      # the hole's end on a curved face
    ok = (soft or abs(removed - expected) < max(0.5, expected * (5e-3 if air else 1e-6))) and not changed
    return {"document": doc.FullName, "body": name, "face": s["face_desc"], "holes": len(s["centers"]), **extra,
            "units": units, "removed_mm3": round(removed, 3), "expected_mm3": round(expected, 3),
            "check": "ok" if ok else "MISMATCH", "other_bodies_changed": changed,
            "note": None if ok else "Removed volume differs from the hand calculation: holes may overlap each "
                                    "other, run off an edge or hit an existing cutout. Look with capture_view."}


def add_holes(doc: Any, body: str, face: str, diameter: float, positions: list[list[float]],
              depth: float | None = None, through: bool = False, units: str = "mm") -> dict:
    """Round holes drilled into ONE body from one of its faces: circles sketched on that face, one extruded
    cut into the body (other bodies never touched). positions: model coordinates of the hole centers on the
    face's two other axes, in X, Y, Z order (x-face: [y, z]; y-face: [x, z]; z-face: [x, y])."""
    s = _hole_setup(doc, body, face, diameter, positions, depth, through, units)
    f, m, name, rp, side = s["f"], s["m"], s["name"], s["rp"], s["side"]
    r_mm, depth_mm, centers = s["r_mm"], s["depth_mm"], s["centers"]
    profs = []
    for u, v in centers:
        prof = doc.ProfileSets.Add().Profiles.Add(rp)
        prof.Circles2d.AddByCenterRadius(u / 1000, v / 1000, r_mm / 1000)
        status = prof.End(part.igProfileClosed)
        if status != 0:
            raise RuntimeError(f"Hole profile at {(u, v)} is not closed (Profile.End status={status}).")
        profs.append(prof)
    before = _all_boxes(doc)
    s["air"] = safe(lambda: _air(s)) or 0.0
    names0 = set(_feature_names(doc))
    coll = m.ExtrudedCutouts
    try:
        if through:
            coll.AddThroughAllMultiBody(len(profs), profs, part.igLeft, side, 1, [m.Body])
        else:
            coll.AddFiniteMultiBody(len(profs), profs, part.igLeft, side, depth_mm / 1000, 1, [m.Body])
    except Exception as e:  # noqa: BLE001
        for prof in profs:
            safe(lambda prof=prof: setattr(prof, "Visible", False))
        if not part._is_null_pointer(e):
            raise
        raise ValueError(f"The holes find no material: they start at the {s['face_desc']} of {s['name']}, the body is lower or open there. Nothing "
                         "was cut. Deeper, or on the lower step: sketch_circle at that height, then extrude(mode='cut').") from None
    for prof in profs:
        safe(lambda: setattr(prof, "Visible", False))
    expected = len(centers) * math.pi * r_mm ** 2 * depth_mm
    return _hole_result(doc, s, before, expected, units,
                        {"diameter": _r(2 * r_mm, f), "depth": "through" if through else _r(depth_mm, f),
                         "features_created": [n for n in _feature_names(doc) if n not in names0]})


# ---- add_hole_feature (the Solid Edge Hole command) -----------------------------------
# Verified explore/hole_spike.py 2026-11-24: HoleDataCollection.Add + Holes2d profile + Holes.AddSyncMultiBody cuts
# ONLY the listed bodies. Exact volumes: simple blind/through, flat or V-bottom (depth to the flat shoulder),
# counterbore, countersink. HoleData lengths in METERS, ANGLES IN DEGREES (CountersinkAngle default 82).
_HOLE_TYPES = {"simple": 33, "counterbore": 34, "countersink": 35}
igFinite, igThroughAll = 13, 16


def add_hole_feature(doc: Any, body: str, face: str, diameter: float | None, positions: list[list[float]],
                     hole_type: str = "simple", depth: float | None = None, through: bool = False,
                     counterbore_diameter: float | None = None, counterbore_depth: float | None = None,
                     countersink_diameter: float | None = None, countersink_angle: float = 82.0,
                     bottom_angle: float = 0.0, units: str = "mm", setting: str | None = None) -> dict:
    """Solid Edge Hole feature(s) in ONE body (same face / positions rules as add_holes).
    setting = a named preset from our hole settings profile (hole_settings.json): it supplies type, diameters,
    angles and depth/through; a depth or through=true given here overrides the preset's extent."""
    f = _factor(units)
    preset = None
    if setting:
        from . import hole_settings
        preset = hole_settings.find(setting)
        hole_type = preset["hole_type"]
        diameter = preset["diameter_mm"] / f
        if not (through or (depth is not None and depth > 0)):
            through = bool(preset["through"])
            depth = None if through else preset["depth_mm"] / f
        bottom_angle = 0.0 if through else float(preset.get("bottom_angle_deg") or 0.0)
        if hole_type == "counterbore":
            counterbore_diameter = preset["counterbore_diameter_mm"] / f
            counterbore_depth = preset["counterbore_depth_mm"] / f
        if hole_type == "countersink":
            countersink_diameter = preset["countersink_diameter_mm"] / f
            countersink_angle = float(preset.get("countersink_angle_deg") or 82.0)
    elif not diameter:
        raise ValueError("Give diameter (or setting='<preset name>').")
    key = (hole_type or "").strip().lower()
    if key not in _HOLE_TYPES:
        raise ValueError(f"hole_type must be one of {list(_HOLE_TYPES)}.")
    kw: dict[str, float] = {}
    outer = None
    r = float(diameter) * f / 2
    if key == "counterbore":
        if not counterbore_diameter or not counterbore_depth:
            raise ValueError("counterbore needs counterbore_diameter and counterbore_depth.")
        cbd, cbh = float(counterbore_diameter) * f, float(counterbore_depth) * f
        if cbd <= 2 * r:
            raise ValueError("counterbore_diameter must be larger than diameter.")
        kw = {"CounterboreDiameter": cbd / 1000, "CounterboreDepth": cbh / 1000}
        outer = cbd
    elif key == "countersink":
        if not countersink_diameter:
            raise ValueError("countersink needs countersink_diameter (and countersink_angle, default 82 deg).")
        csd = float(countersink_diameter) * f
        if csd <= 2 * r:
            raise ValueError("countersink_diameter must be larger than diameter.")
        if not 30 <= float(countersink_angle) <= 150:
            raise ValueError("countersink_angle is in DEGREES, 30..150 (e.g. 82 or 90).")
        kw = {"CountersinkDiameter": csd / 1000, "CountersinkAngle": float(countersink_angle)}
        outer = csd
    if bottom_angle and not 30 <= float(bottom_angle) <= 150:
        raise ValueError("bottom_angle is in DEGREES: 0 = flat bottom, or 30..150 (118 = drill point).")
    if bottom_angle and through:
        bottom_angle = 0.0
    s = _hole_setup(doc, body, face, diameter, positions, depth, through, units, outer_d=outer)
    m, rp, side, centers, depth_mm = s["m"], s["rp"], s["side"], s["centers"], s["depth_mm"]
    if key == "counterbore" and kw["CounterboreDepth"] * 1000 >= depth_mm - 1e-6:
        raise ValueError("counterbore_depth must be less than the hole depth / body thickness.")
    data = doc.HoleDataCollection.Add(_HOLE_TYPES[key], r * 2 / 1000, BottomAngle=float(bottom_angle or 0.0), **kw)
    # [LIVE] several Holes2d points in ONE profile cut only the first hole: one profile per hole instead.
    profs = []
    for u, v in centers:
        prof = doc.ProfileSets.Add().Profiles.Add(rp)
        prof.Holes2d.Add(u / 1000, v / 1000)
        status = prof.End(part.igProfileClosed)
        if status != 0:
            raise RuntimeError(f"Hole point profile at {(u, v)} is not valid (Profile.End status={status}).")
        profs.append(prof)
    before = _all_boxes(doc)
    s["air"] = safe(lambda: _air(s)) or 0.0
    names0 = set(_feature_names(doc))
    with quiet_alerts(doc.Application):
        m.Holes.AddSyncMultiBody(len(profs), profs, side, igThroughAll if through else igFinite,
                                 0.0 if through else depth_mm / 1000, data, 1, [m.Body])
    for prof in profs:
        safe(lambda: setattr(prof, "Visible", False))
    # hand calculation per hole
    one = math.pi * r * r * depth_mm
    if key == "counterbore":
        R, h = kw["CounterboreDiameter"] * 500, kw["CounterboreDepth"] * 1000
        one = math.pi * R * R * h + math.pi * r * r * (depth_mm - h)
    elif key == "countersink":
        R = kw["CountersinkDiameter"] * 500
        h = (R - r) / math.tan(math.radians(float(countersink_angle)) / 2)
        one += math.pi * h / 3 * (R * R + R * r + r * r) - math.pi * r * r * h
    if bottom_angle and not through:
        one += math.pi * r * r * (r / math.tan(math.radians(float(bottom_angle)) / 2)) / 3
    extra = {"hole_type": key, "diameter": _r(2 * r, f), "depth": "through" if through else _r(depth_mm, f),
             "features_created": [n for n in _feature_names(doc) if n not in names0]}
    if key == "counterbore":
        extra.update({"counterbore_diameter": _r(kw["CounterboreDiameter"] * 1000, f),
                      "counterbore_depth": _r(kw["CounterboreDepth"] * 1000, f)})
    if key == "countersink":
        extra.update({"countersink_diameter": _r(kw["CountersinkDiameter"] * 1000, f),
                      "countersink_angle_deg": float(countersink_angle)})
    if bottom_angle and not through:
        extra["bottom_angle_deg"] = float(bottom_angle)
    if preset is not None:
        extra["setting"] = preset["name"]
        if preset.get("note"):
            extra["setting_note"] = preset["note"]
    return _hole_result(doc, s, before, len(centers) * one, units, extra)


# ---- thin_wall --------------------------------------------------------------------
# The user's Thin Wall: activate the body, Thin Wall, click the faces to leave open (2026-11-24).
# [LIVE] Thinwalls.Add WITH OpenFaces threw 0x80010105 every time and then CRASHED Solid Edge (gotchas G24), so the
# open faces are made the safe way (user's choice): Thin Wall with NO open faces (works, exact) on the ACTIVE body,
# then each open face's wall is cut away with an extruded cut the size of the inside, only in this body.
igThinInside = 4


def _shape_of(mn: list[float], mx: list[float], vol: float) -> tuple[str, int | None]:
    """'box', ('round', axis) for a cylinder along an axis, or 'other'."""
    size = [b - a for a, b in zip(mn, mx)]
    if abs(vol - size[0] * size[1] * size[2]) < max(1.0, vol * 1e-6):
        return "box", None
    for a in range(3):
        o = [i for i in range(3) if i != a]
        if abs(size[o[0]] - size[o[1]]) < 1e-3 and abs(vol - math.pi / 4 * size[o[0]] ** 2 * size[a]) < max(1.0, vol * 1e-5):
            return "round", a
    return "other", None


def thin_wall(doc: Any, body: str, thickness: float, open_faces: list[str] | None = None,
              units: str = "mm") -> dict:
    """Hollow ONE body to wall `thickness` (inside the outer faces), leaving `open_faces` open
    (top/bottom/left/right/front/back/+x.../inside/outside). Boxes: any faces; round posts: the two end faces."""
    part._require_sync(doc)
    f = _factor(units)
    t = float(thickness or 0) * f
    if t <= 0:
        raise ValueError("thickness must be positive.")
    m = part._model_named(doc, body)
    name = safe(lambda: m.BodyName)
    mn, mx, vol0 = _box_mm(m)
    size = [b - a for a, b in zip(mn, mx)]
    shape, rax = _shape_of(mn, mx, vol0)
    opens: list[tuple[int, int]] = []
    for fc in open_faces or []:
        ax, sg = _resolve_face(fc, mn, mx)
        if (ax, sg) not in opens:
            opens.append((ax, sg))
    if opens and shape == "other":
        raise ValueError(f"'{name}' is not a plain box or round post, so open faces can't be made safely; use "
                         "open_faces=[] (closed shell) or open it with sketch + extrude cut.")
    if shape == "round" and any(ax != rax for ax, _ in opens):
        raise ValueError(f"'{name}' is a round post along {AXES[rax]}: only its end faces ({AXES[rax]}) can be open.")
    # inside region after opening: per axis, t in from each side unless that side is open (then to the outer face)
    lo = [mn[i] + (0 if (i, -1) in opens else t) for i in range(3)]
    hi = [mx[i] - (0 if (i, 1) in opens else t) for i in range(3)]
    # too thick = no inside left. Open sides have no wall (2026-11-30: a 1-1/2" top hollowed from the open bottom
    # with a 3/4" wall was refused by the old "2 x t < every size" check).
    radial_too_thick = shape == "round" and 2 * t >= size[(rax + 1) % 3] - 1e-6
    if radial_too_thick or any(hi[i] - lo[i] <= 1e-6 for i in range(3)):
        raise ValueError(f"thickness {_r(t, f)} is too thick for '{name}' (size {[_r(s, f) for s in size]}, "
                         f"open {[f'{chr(43) if sg > 0 else chr(45)}{AXES[ax]}' for ax, sg in opens]}).")
    if shape == "box":
        expected = vol0 - (hi[0] - lo[0]) * (hi[1] - lo[1]) * (hi[2] - lo[2])
    elif shape == "round":
        r_in = size[(rax + 1) % 3] / 2 - t
        expected = vol0 - math.pi * r_in ** 2 * (hi[rax] - lo[rax])
    else:
        expected = None
    before = _all_boxes(doc)
    cuts = [f"{'+' if sg > 0 else '-'}{AXES[ax]}" for ax, sg in opens]
    if not opens:
        # closed hollow shell: the real Thin Wall (works when the body is active; verified exact)
        m.ActivateBody()   # user rule: Thin Wall only works on the active body (not active: no error, no change)
        with quiet_alerts(doc.Application):
            m.Thinwalls.Add(igThinInside, t / 1000)
        method = "Thin Wall (body activated, no open faces)"
    else:
        # [LIVE] Thin Wall + open faces is unsafe through the API: OpenFaces -> server exceptions -> crash (G24), and
        # a cut through a wall of a thin-walled body is absorbed into the Thin Wall but ALSO throws 0x80010105.
        # So: ONE pocket cut into the solid body = the inside region [lo, hi], cut from the first open face
        # (same shape as Thin Wall with those faces open; the user's manual 'extrude cut' method).
        ax, sg = opens[0]
        plane_key, ax_u, ax_v, n_sign = _FACE_PLANE[ax]
        face_coord = mx[ax] if sg > 0 else mn[ax]
        rp, _ = part.resolve_plane(doc, plane_key, face_coord * n_sign)
        side = part.igRight if -sg == n_sign else part.igLeft
        prof = doc.ProfileSets.Add().Profiles.Add(rp)
        if shape == "round":
            cu, cv = (mn[ax_u] + mx[ax_u]) / 2, (mn[ax_v] + mx[ax_v]) / 2
            prof.Circles2d.AddByCenterRadius(cu / 1000, cv / 1000, (size[ax_u] / 2 - t) / 1000)
        else:
            pts = [(lo[ax_u], lo[ax_v]), (hi[ax_u], lo[ax_v]), (hi[ax_u], hi[ax_v]), (lo[ax_u], hi[ax_v])]
            lines = [prof.Lines2d.AddBy2Points(a[0] / 1000, a[1] / 1000, b[0] / 1000, b[1] / 1000)
                     for a, b in zip(pts, pts[1:] + pts[:1])]
            for i, ln in enumerate(lines):
                prof.Relations2d.AddKeypoint(ln, part.igLineEnd, lines[(i + 1) % 4], part.igLineStart)
        status = prof.End(part.igProfileClosed)
        if status != 0:
            raise RuntimeError(f"Pocket profile not closed (Profile.End status={status}).")
        depth = hi[ax] - lo[ax]
        coll = m.ExtrudedCutouts
        if (ax, -sg) in opens:   # both ends on this axis open: through
            coll.AddThroughAllMultiBody(1, [prof], part.igLeft, side, 1, [m.Body])
        else:
            coll.AddFiniteMultiBody(1, [prof], part.igLeft, side, depth / 1000, 1, [m.Body])
        safe(lambda: setattr(prof, "Visible", False))
        method = "pocket cut (inside region) from the open face; Thin Wall's open-face option is unsafe via API"
    safe(lambda: setattr(doc.PMI, "ShowDimensions", False))
    after = _all_boxes(doc)
    vol = after[name][2]
    changed = [n for n in before if n != name and (n not in after or abs(before[n][2] - after[n][2]) > 0.01)]
    box_same = all(abs(a - b) < TOL_MM for a, b in zip(after[name][0] + after[name][1], mn + mx))
    ok = (expected is None or abs(vol - expected) < max(0.5, expected * 1e-6)) and not changed and box_same
    return {"document": doc.FullName, "body": name, "shape": shape if shape != "round" else f"round along {AXES[rax]}",
            "thickness": _r(t, f), "units": units, "open_faces": cuts,
            "volume_before_mm3": round(vol0, 3), "volume_after_mm3": round(vol, 3),
            "expected_mm3": None if expected is None else round(expected, 3),
            "check": "ok" if ok else "MISMATCH", "outer_size_unchanged": box_same,
            "other_bodies_changed": changed, "method": method}


# ---- patterns ---------------------------------------------------------------------------
# Verified explore/pattern_spike.py + pattern_body_spike.py 2026-11-24:
#  - Model.Patterns.AddByRectangular(n, feats, plane, nx, ny, sx_m, sy_m, angle, 2 = fixed spacing, 1) and
#    AddByCircular(n, feats, plane, count, angle_RAD, [x, y, z]_m axis point, 2, 1, False) pattern features of a body
#    (cut / Hole features: exact volumes). Pattern X / Y = the plane's sketch x / y: top (X, Y), front (X, Z), right (Y, Z).
#  - Patterning a BODY's own features merges the copies into that body; each copy is then split off the user's way:
#    Model.Detach(copy faces) -> construction body -> Models.ToggleToDesigns -> rename (same as mirror_body).
_PATTERN_PLANES = {frozenset("x"): ("top", "x", "y"), frozenset("y"): ("top", "x", "y"),
                   frozenset("xy"): ("top", "x", "y"), frozenset("z"): ("front", "x", "z"),
                   frozenset("xz"): ("front", "x", "z"), frozenset("yz"): ("right", "y", "z")}


def _feature_names(doc: Any) -> list[str]:
    return [safe(lambda: f.Name) for f in doc.DesignEdgebarFeatures]


def _owned_features(doc: Any, name: str, wanted: list[str] | None) -> list[Any]:
    """Features of body `name` (all that belong ONLY to it, or the named ones), refusing shared features."""
    prints = {_fingerprint(x.Body): safe(lambda: x.BodyName) for x in part._design_models(doc)}
    known: dict[int, str] = {}
    out, shared, missing = [], [], list(wanted or [])
    for feat in list(doc.DesignEdgebarFeatures):
        fname = safe(lambda: feat.Name)
        if wanted is not None and fname not in wanted:
            continue
        owners = _feature_owners(feat, prints, known)
        if wanted is not None:
            missing.remove(fname)
        if not owners or name not in owners:
            if wanted is not None:
                raise ValueError(f"Feature '{fname}' does not belong to body '{name}' (owners: {sorted(owners or [])}).")
            continue
        if owners != {name}:
            shared.append({"feature": fname, "bodies": sorted(owners)})
            continue
        out.append(feat)
    if missing:
        raise ValueError(f"No feature named {missing}. Feature names come from add_holes / add_hole_feature "
                         "('features_created') or list_features.")
    if shared:
        raise ValueError(f"These features also shape other bodies, so patterning them would change those bodies: "
                         f"{shared}.")
    if not out:
        raise RuntimeError(f"No features found that belong only to '{name}'.")
    return out


def _pattern_axes(axis1: str, axis2: str | None) -> tuple[str, int, int]:
    """(plane, index of axis1 in the plane's (X, Y), index of axis2 or None)."""
    a1 = (axis1 or "").strip().lower()
    a2 = (axis2 or "").strip().lower() or None
    if a1 not in AXES or (a2 is not None and (a2 not in AXES or a2 == a1)):
        raise ValueError("axis1 / axis2 must be different axes among x, y, z.")
    key = frozenset(a1 + (a2 or ""))
    plane, px, py = _PATTERN_PLANES[key]
    return plane, (0 if a1 == px else 1), (None if a2 is None else (0 if a2 == px else 1))


def pattern_features(doc: Any, body: str, features: list[str], kind: str = "rectangular", axis1: str = "x",
                     count1: int = 2, spacing1: float = 0.0, axis2: str | None = None, count2: int = 1,
                     spacing2: float = 0.0, center: list[float] | None = None, axis: str = "z",
                     count: int = 0, angle_deg: float | None = None, units: str = "mm") -> dict:
    """Pattern features (holes, cutouts, ...) of ONE body: rectangular along axis1 (and axis2), or circular around
    the line through `center` parallel to `axis`. Copies stay in that body."""
    part._require_sync(doc)
    f = _factor(units)
    m = part._model_named(doc, body)
    name = safe(lambda: m.BodyName)
    if not features:
        raise ValueError("features is empty: give the feature names (e.g. from add_holes 'features_created').")
    feats = _owned_features(doc, name, list(features))
    kind = (kind or "").strip().lower()
    before = _all_boxes(doc)
    m.ActivateBody()
    if kind == "rectangular":
        if int(count1) < 2 and int(count2 or 1) < 2:
            raise ValueError("count1 (and/or count2) must be 2 or more (counts include the original).")
        if float(spacing1) <= 0 or (axis2 and int(count2) > 1 and float(spacing2) <= 0):
            raise ValueError("spacings must be positive: copies go toward +axis (start from the low end).")
        plane_key, i1, i2 = _pattern_axes(axis1, axis2 if int(count2 or 1) > 1 else None)
        n = [1, 1]
        s = [0.0, 0.0]
        n[i1], s[i1] = int(count1), float(spacing1) * f / 1000
        if i2 is not None:
            n[i2], s[i2] = int(count2), float(spacing2) * f / 1000
        plane, _ = part.resolve_plane(doc, plane_key, 0)
        with quiet_alerts(doc.Application):
            m.Patterns.AddByRectangular(len(feats), feats, plane, n[0], n[1], s[0], s[1], 0.0, 2, 1)
        instances = n[0] * n[1]
        desc = {"kind": "rectangular", "plane": plane_key, axis1: [int(count1), _r(float(spacing1) * f, f)]}
        if i2 is not None:
            desc[axis2] = [int(count2), _r(float(spacing2) * f, f)]
    elif kind == "circular":
        if int(count) < 2:
            raise ValueError("count must be 2 or more (includes the original).")
        if not center or len(center) != 3:
            raise ValueError("circular needs center=[x, y, z] (a point on the rotation axis, model coords).")
        ax = (axis or "z").strip().lower()
        plane_key = {"z": "top", "y": "front", "x": "right"}.get(ax)
        if plane_key is None:
            raise ValueError("axis must be x, y or z (the rotation axis direction).")
        step = float(angle_deg) if angle_deg else 360.0 / int(count)
        plane, _ = part.resolve_plane(doc, plane_key, 0)
        pt = [float(v) * f / 1000 for v in center]
        with quiet_alerts(doc.Application):
            m.Patterns.AddByCircular(len(feats), feats, plane, int(count), math.radians(step), pt, 2, 1, False)
        instances = int(count)
        desc = {"kind": "circular", "axis": ax, "center": [_r(float(v) * f, f) for v in center], "count": int(count),
                "angle_step_deg": step}
    else:
        raise ValueError("kind must be rectangular or circular.")
    after = _all_boxes(doc)
    changed = [n_ for n_ in before if n_ != name and (n_ not in after or abs(before[n_][2] - after[n_][2]) > 0.01)]
    return {"document": doc.FullName, "body": name, "features": [safe(lambda: x.Name) for x in feats], **desc,
            "instances": instances, "volume_change_mm3": round(after[name][2] - before[name][2], 3),
            "check_hint": "volume_change should be (instances - 1) x the volume one feature added/removed "
                          "(e.g. add_holes removed_mm3 / its hole count).", "other_bodies_changed": changed}


def pattern_body(doc: Any, body: str, axis: str, count: int, spacing: float, names: list[str] | None = None,
                 units: str = "mm") -> dict:
    """`count` - 1 copies of a body along +axis at `spacing`, each a new named design body (the source stays).
    [LIVE] 2026-11-29 (G38): ONE pattern feature per copy (count 2 at spacing x k). A single multi-copy pattern feature
    owned all its copies together: no copy could be deleted / rebuilt alone, and PartDocument.Break (E_INVALIDARG)
    can't undo that. With one feature per copy each copy is independently deletable (explore/break_spike3.py)."""
    count = int(count)
    if count < 2:
        raise ValueError("count is the total number including the original: 2 or more.")
    src = safe(lambda: part._model_named(doc, body).BodyName) or body
    names = list(names) if names else [f"{src} {k + 1}" for k in range(1, count)]
    if len(names) != count - 1:
        raise ValueError(f"names needs {count - 1} names (one per copy; the original keeps its name).")
    if len({n.lower() for n in names}) != len(names):
        raise ValueError(f"Duplicate copy names: {names}.")
    once = _copied if _from_cage(doc, src) else _pattern_body_once
    results = [once(doc, body, axis, 2, float(spacing) * k, [names[k - 1]], units) for k in range(1, count)]
    res = dict(results[-1])
    res.update({"count": count, "spacing": results[0]["spacing"],
                "copies": [c for r in results for c in r["copies"]],
                "source_unchanged": all(r["source_unchanged"] for r in results),
                "other_bodies_changed": sorted({n for r in results for n in r["other_bodies_changed"]} - set(names)),
                "construction_bodies_left": sum(r["construction_bodies_left"] for r in results),
                "independent_copies": True})
    res["check"] = "ok" if all(r["check"] == "ok" for r in results) else "MISMATCH"
    return res


def _from_cage(doc: Any, name: str) -> bool:
    """Was the body made with a subdivision cage? Solid Edge won't pattern those (E_FAIL), also not after they became normal bodies (G106)."""
    body = part._model_named(doc, name).Body
    return any("ubdivision" in str(safe(lambda f=f: f.Name)) for f in list(doc.DesignEdgebarFeatures)) and part.is_soft(body)


def _copied(doc: Any, body: str, axis: str, count: int, spacing: float, names: list[str], units: str = "mm") -> dict:
    """One copy by the steering wheel's copy move, with the result of _pattern_body_once."""
    from . import steering
    ax = (axis or "").strip().lower()
    if ax not in AXES:
        raise ValueError("axis must be x, y or z.")
    if spacing <= 0:
        raise ValueError("spacing must be positive: copies go toward +axis (start from the low end).")
    r = steering.move_faces(doc, body=body, whole_body=True, direction=[float(a == ax) for a in AXES], distance=spacing, copy_name=names[0],
                            units=units)
    return {"document": doc.FullName, "source": r["body"], "axis": ax, "count": count, "spacing": round(spacing, 4), "units": units,
            "copies": [{k: r["copy"][k] for k in ("name", "min", "max")} | {"ok": r["check"] == "ok"}], "source_unchanged": r["before"] == r["after"],
            "other_bodies_changed": r["other_bodies_changed"], "construction_bodies_left": 0, "check": r["check"]}


def _pattern_body_once(doc: Any, body: str, axis: str, count: int, spacing: float, names: list[str] | None = None,
                       units: str = "mm") -> dict:
    """One Pattern feature making `count` - 1 copies (pattern_body calls it with count 2 per copy)."""
    part._require_sync(doc)
    f = _factor(units)
    count = int(count)
    if count < 2:
        raise ValueError("count is the total number including the original: 2 or more.")
    ax = (axis or "").strip().lower()
    if ax not in AXES:
        raise ValueError("axis must be x, y or z.")
    a = AXES.index(ax)
    sp = float(spacing) * f
    m = part._model_named(doc, body)
    name = safe(lambda: m.BodyName)
    mn0, mx0, v0 = _box_mm(m)
    size = mx0[a] - mn0[a]
    if sp <= 0:
        raise ValueError("spacing must be positive: copies go toward +axis (start from the low end).")
    if sp <= size + 1e-6:
        raise ValueError(f"spacing {_r(sp, f)} must be larger than the body's size along {ax} ({_r(size, f)}): "
                         "touching or overlapping copies fuse into one solid and can't be split into bodies.")
    names = list(names) if names else [f"{name} {k + 1}" for k in range(1, count)]
    if len(names) != count - 1:
        raise ValueError(f"names needs {count - 1} names (one per copy; the original keeps its name).")
    existing = {(n or "").lower() for n in part._bodies_snapshot(doc)}
    clash = [n for n in names if n.lower() in existing] or [n for n in names if names.count(n) > 1]
    if clash:
        raise ValueError(f"Body names already used: {sorted(set(clash))}.")
    feats = _owned_features(doc, name, None)
    before = _all_boxes(doc)
    n_cons0 = doc.Constructions.Count
    plane_key, i1, _ = _pattern_axes(ax, None)
    n, s = [1, 1], [0.0, 0.0]
    n[i1], s[i1] = count, sp / 1000
    plane, _ = part.resolve_plane(doc, plane_key, 0)
    m.ActivateBody()
    with quiet_alerts(doc.Application):
        pat = m.Patterns.AddByRectangular(len(feats), feats, plane, n[0], n[1], s[0], s[1], 0.0, 2, 1)
    merged = _box_mm(part._model_named(doc, name))
    if abs(merged[2] - count * v0) > max(0.5, v0 * 1e-6) or abs(merged[1][a] - (mx0[a] + (count - 1) * sp)) > TOL_MM:
        safe(lambda: pat.Delete())
        raise RuntimeError(f"Pattern did not give {count} full copies along +{ax} (volume x{merged[2] / v0:.4f}, "
                           f"{ax} max {_r(merged[1][a], f)}); undone.")
    made = []
    for k in range(1, count):
        m = part._model_named(doc, name)
        lo = [v + (k * sp if i == a else 0) for i, v in enumerate(mn0)]
        hi = [v + (k * sp if i == a else 0) for i, v in enumerate(mx0)]
        faces = [fc for fc in _faces(m)
                 if (lambda r: all(lo[i] - 1e-3 <= r[0][i] * 1000 and r[1][i] * 1000 <= hi[i] + 1e-3
                                   for i in range(3)))(fc.GetRange([0.0] * 3, [0.0] * 3))]
        with quiet_alerts(doc.Application):
            m.Detach(len(faces), faces)
        con = doc.Constructions.Item(doc.Constructions.Count)
        known = set(_all_boxes(doc))
        doc.Models.ToggleToDesigns.Add(1, [con.Body])
        new = [x for x in _all_boxes(doc) if x not in known]
        if len(new) != 1:
            raise RuntimeError(f"Copy {k + 1}: expected one new design body after Toggle Design/Construction, got {new}.")
        part.give_name(doc, part._model_named(doc, new[0]), names[k - 1])
        made.append(names[k - 1])
    after = _all_boxes(doc)
    copies, ok = [], True
    for k, nm in enumerate(made, start=1):
        cmn, cmx, cv = after[nm]
        exp_mn = [v + (k * sp if i == a else 0) for i, v in enumerate(mn0)]
        same_vol = abs(cv - v0) < max(0.5, v0 * 1e-6)
        if not same_vol:   # approximate Body.Volume on sweeps / lofts (G47): compare exact shell sums
            es = part.body_volume(part._model_named(doc, name).Body, exact=True) * 1e9
            en = part.body_volume(part._model_named(doc, nm).Body, exact=True) * 1e9
            same_vol = abs(es - en) < max(0.5, es * 1e-7)
        good = same_vol and all(abs(p - q) < TOL_MM for p, q in zip(cmn, exp_mn))
        ok &= good
        copies.append({"name": nm, "min": [_r(v, f) for v in cmn], "max": [_r(v, f) for v in cmx], "ok": good})
    src_ok = abs(after[name][2] - v0) < max(0.5, v0 * 1e-6) and all(
        abs(p - q) < TOL_MM for p, q in zip(after[name][0] + after[name][1], mn0 + mx0))
    changed = [n_ for n_ in before if n_ != name and (n_ not in after or abs(before[n_][2] - after[n_][2]) > 0.01)]
    left = doc.Constructions.Count - n_cons0
    return {"document": doc.FullName, "source": name, "axis": ax, "count": count, "spacing": _r(sp, f),
            "units": units, "copies": copies, "source_unchanged": src_ok, "other_bodies_changed": changed,
            "construction_bodies_left": left,
            "check": "ok" if ok and src_ok and not changed and left == 0 else "MISMATCH"}


# ---- add_chamfer --------------------------------------------------------------------
# Verified explore/chamfer_spike.py 2026-11-24 (200x150x100 boxes, exact volumes):
#  - Chamfers.AddEqualSetback(n, [e1..en], d): ONE EDGE PER SET. As one set ([[e1..en]]) only ONE edge is chamfered,
#    silently (same trap as Rounds.Add, G16).
#  - AddUnequalSetback(refFace, n, edges, d1, d2): d1 lies on the reference face.
#  - AddSetbackAngle(refFace, n, edges, d, angle_RAD): d on the reference face, depth on the other face = d*tan(angle).
#  - 4 top edges of a W x D box, setbacks d1 (on the shared face) / d2: removed = d1 d2 (W + D) - 4 d1^2 d2 / 3,
#    i.e. per edge d1 d2 L / 2 minus d1^2 d2 / 3 per corner where two chamfered edges meet.

def _edge_info(e: Any) -> dict | None:
    ends = safe(lambda: e.GetEndPoints([0.0] * 3, [0.0] * 3))
    rng = safe(lambda: e.GetRange([0.0] * 3, [0.0] * 3))
    if not rng:
        return None
    info = {"min": [v * 1000 for v in rng[0]], "max": [v * 1000 for v in rng[1]], "straight_axis": None}
    if ends:
        p, q = [v * 1000 for v in ends[0]], [v * 1000 for v in ends[1]]
        info.update({"start": p, "end": q, "length": math.dist(p, q)})
        d = [b - a for a, b in zip(p, q)]
        n = math.sqrt(sum(v * v for v in d))
        if n > 1e-6:
            for k in range(3):
                if abs(d[k]) / n > 0.999999:
                    info["straight_axis"] = k
    return info


def add_chamfer(doc: Any, body: str, setback: float, setback2: float | None = None, angle_deg: float | None = None,
                reference_face: str | None = None, on_face: str | None = None, parallel_to: str | None = None,
                within_bbox: dict | None = None, units: str = "mm", dry_run: bool = True) -> dict:
    """Chamfer edges of ONE body. Equal setback (45 deg) by default; setback2 = unequal (setback on reference_face,
    setback2 on the other face); angle_deg = setback on reference_face + angle. Edges: AND of on_face (edges lying
    in that face of the body), parallel_to (x/y/z) and within_bbox ({min, max} in units)."""
    part._require_sync(doc)
    f = _factor(units)
    d1 = float(setback or 0) * f
    if d1 <= 0:
        raise ValueError("setback must be positive.")
    if setback2 is not None and angle_deg is not None:
        raise ValueError("Give setback2 (unequal setbacks) OR angle_deg, not both.")
    if setback2 is not None and float(setback2) <= 0:
        raise ValueError("setback2 must be positive.")
    if angle_deg is not None and not 1 <= float(angle_deg) <= 89:
        raise ValueError("angle_deg must be between 1 and 89 (degrees, measured from the reference face).")
    if not (on_face or parallel_to or within_bbox):
        raise ValueError("Pick the edges: give on_face and/or parallel_to and/or within_bbox_min/max.")
    m = part._model_named(doc, body)
    name = safe(lambda: m.BodyName)
    mn, mx, vol0 = _box_mm(m)
    box_mm = None
    if within_bbox:
        box_mm = {"min": [float(v) * f for v in within_bbox["min"]], "max": [float(v) * f for v in within_bbox["max"]]}
    found = part.find_edges(doc, name, parallel_to, box_mm)
    face_sel = None
    if on_face:
        ax, sg = _resolve_face(on_face, mn, mx)
        coord = mx[ax] if sg > 0 else mn[ax]
        face_sel = (ax, coord)
        found = [(e, d) for e, d in found
                 if (lambda r: r and abs(r[0][ax] * 1000 - coord) < 1e-4 and abs(r[1][ax] * 1000 - coord) < 1e-4)(
                     safe(lambda: e.GetRange([0.0] * 3, [0.0] * 3)))]
    ref = None
    unequal = setback2 is not None or angle_deg is not None
    if unequal:
        rf = reference_face or on_face
        if not rf:
            raise ValueError("Unequal / angle chamfers need reference_face (the face setback is measured on), "
                             "or on_face.")
        ax, sg = _resolve_face(rf, mn, mx)
        coord = mx[ax] if sg > 0 else mn[ax]
        faces = _faces_at(m, ax, coord)
        if len(faces) != 1:
            raise ValueError(f"The {rf} side of '{name}' is {len(faces)} faces (not one flat face); pick another "
                             "reference_face.")
        ref = faces[0]
        off = []
        for e, d in found:
            r = safe(lambda: e.GetRange([0.0] * 3, [0.0] * 3))
            if not r or abs(r[0][ax] * 1000 - coord) > 1e-4 or abs(r[1][ax] * 1000 - coord) > 1e-4:
                off.append(d)
        if off:
            raise ValueError(f"{len(off)} selected edge(s) are not on the reference face ({rf}): {off[:3]}. "
                             "Unequal / angle chamfers need every edge on that face.")
    d2 = (float(setback2) * f if setback2 is not None
          else d1 * math.tan(math.radians(float(angle_deg))) if angle_deg is not None else d1)
    infos = [_edge_info(e) for e, _ in found]
    # Expected removed volume, where it can be predicted exactly:
    #  - straight axis-aligned OUTER edges (on the body's outside box in both other axes -> two perpendicular faces):
    #    d1 d2 L / 2 each, minus d1^2 d2 / 3 per corner where exactly two chosen edges meet;
    #  - full circles lying in a face (post top, hole rim): Pappus pi d1 d2 (r -/+ d1/3), outer rim -, hole rim +
    #    (d1 = setback in the circle's face, i.e. on the reference face for unequal / angle).
    expected, why_not = 0.0, None
    vertex_count: dict[tuple, int] = {}
    for i in infos:
        if i is None:
            why_not = "an edge could not be measured"
            break
        ext = [b - a for a, b in zip(i["min"], i["max"])]
        closed = i.get("length", 1.0) < 1e-6
        if closed:
            flat = [k for k in range(3) if ext[k] < 1e-4]
            inplane = [k for k in range(3) if k not in flat]
            if len(flat) != 1 or abs(ext[inplane[0]] - ext[inplane[1]]) > 1e-3:
                why_not = "a closed curved edge that is not a circle in a face: volume not predicted"
                break
            r = ext[inplane[0]] / 2
            outer = all(abs(i["min"][k] - mn[k]) < 1e-3 and abs(i["max"][k] - mx[k]) < 1e-3 for k in inplane)
            expected += math.pi * d1 * d2 * (r - d1 / 3 if outer else r + d1 / 3)
            continue
        k = i.get("straight_axis")
        if k is None:
            why_not = "an open curved edge (arc) selected: volume not predicted"
            break
        others = [a for a in range(3) if a != k]
        on_box = all(abs(i["min"][a] - mn[a]) < 1e-3 or abs(i["max"][a] - mx[a]) < 1e-3 for a in others)
        if not on_box:
            why_not = "an inner straight edge (not on the body's outside): volume not predicted"
            break
        expected += d1 * d2 / 2 * i["length"]
        for p in (i["start"], i["end"]):
            key = tuple(round(v, 3) for v in p)
            vertex_count[key] = vertex_count.get(key, 0) + 1
    if why_not is None and any(c >= 3 for c in vertex_count.values()):
        why_not = "three chamfered edges meet at a corner: volume not predicted"
    if why_not is None:
        expected -= sum(1 for c in vertex_count.values() if c == 2) * d1 * d1 * d2 / 3
    else:
        expected = None
    plan = {"document": doc.FullName, "body": name, "units": units, "edge_count": len(found),
            "edges": [{"start": [_r(v, f) for v in i["start"]], "end": [_r(v, f) for v in i["end"]],
                       "length": _r(i["length"], f)} if i and "start" in i else {"curved_or_closed": True}
                      for i in infos],
            "chamfer": {"type": "unequal" if setback2 is not None else "angle" if angle_deg is not None else "equal",
                        "setback_on_reference_face": _r(d1, f), "setback_other_face": _r(d2, f),
                        "angle_deg": None if angle_deg is None else float(angle_deg),
                        "reference_face": (reference_face or on_face) if unequal else None},
            "expected_removed_mm3": None if expected is None else round(expected, 3)}
    if why_not:
        plan["expected_note"] = why_not
    if dry_run:
        plan["dry_run"] = True
        plan["note"] = "Nothing changed. Check edge_count / edges, then call again with dry_run=false."
        return plan
    if not found:
        raise ValueError("No edges matched the selectors; nothing to chamfer.")
    edges = [e for e, _ in found]
    before = _all_boxes(doc)
    m.ActivateBody()
    with quiet_alerts(doc.Application):
        if setback2 is not None:
            m.Chamfers.AddUnequalSetback(ref, len(edges), edges, d1 / 1000, d2 / 1000)   # one edge per set
        elif angle_deg is not None:
            m.Chamfers.AddSetbackAngle(ref, len(edges), edges, d1 / 1000, math.radians(float(angle_deg)))
        else:
            m.Chamfers.AddEqualSetback(len(edges), edges, d1 / 1000)
    after = _all_boxes(doc)
    removed = before[name][2] - after[name][2]
    changed = [n for n in before if n != name and (n not in after or abs(before[n][2] - after[n][2]) > 0.01)]
    if expected is not None:
        ok = abs(removed - expected) < max(0.01, expected * 1e-6) and not changed
        check = "ok" if ok else "MISMATCH (fewer edges chamfered than selected?)"
    else:
        check = "volume not predicted; look with capture_view" if removed > 0 and not changed else "MISMATCH"
    plan.update({"dry_run": False, "removed_mm3": round(removed, 3), "check": check,
                 "other_bodies_changed": changed})
    return plan


# ---- delete_body ------------------------------------------------------------------
def _fingerprint(body: Any) -> tuple:
    mn, mx = part.body_range(body)
    return (round(part.body_volume(body) * 1e9, 1),) + tuple(round(v * 1000, 3) for v in list(mn) + list(mx))


def _feature_owners(feat: Any, prints: dict[tuple, str], known: dict[int, str] | None = None) -> set[str] | None:
    """Names of the bodies the feature's faces belong to; None if the feature has no faces.
    known: Body.Tag -> name, filled on the way. Pass one dict for all features of a job: measuring a large sculpted body again for
    every face took minutes (2026-12-26, a sofa with 1,000 surfaces). Tags hold only as long as nothing is changed."""
    known = {} if known is None else known
    fs = safe(lambda: feat.Faces(igQueryAll))
    n = safe(lambda: fs.Count, 0) if fs is not None else 0
    if not n:
        return None
    owners = set()
    for i in range(1, n + 1):
        b = safe(lambda: fs.Item(i).Body)
        tag = safe(lambda: int(b.Tag)) if b is not None else None
        if tag is None or tag not in known:
            name = prints.get(safe(lambda: _fingerprint(b)) if b is not None else None, "?")
            if tag is None:
                owners.add(name)
                continue
            known[tag] = name
        owners.add(known[tag])
    return owners


def _delete_entities(doc: Any, objs: list[Any]) -> Any:
    """PartDocument.DeleteEntities([in,out] SAFEARRAY dispatch, [out] SAFEARRAY not deleted) through raw InvokeTypes
    (same pattern as _mirror_sync_ex). [LIVE] 2026-12-09 (explore/delete_body_spike8/9.py, G60): with [Body] it
    removes the WHOLE design body and its own features in ONE undo step; features it shares with other bodies
    stay for them; the other bodies are untouched; the part stays usable."""
    import pythoncom
    vt = pythoncom
    ole = doc._oleobj_
    dispid = ole.GetIDsOfNames("DeleteEntities")
    argtypes = ((vt.VT_ARRAY | vt.VT_DISPATCH | vt.VT_BYREF, 3), (vt.VT_ARRAY | vt.VT_DISPATCH | vt.VT_BYREF, 2))
    return ole.InvokeTypes(dispid, 0, pythoncom.DISPATCH_METHOD, (vt.VT_EMPTY, 0), argtypes,
                           [o._oleobj_ for o in objs], None)


def _changed_bodies(before: dict, after: dict, name: str) -> list[str]:
    return [n for n in before if n != name and (n not in after or any(
        abs(a - b) > TOL_MM for a, b in zip(before[n][0] + before[n][1], after[n][0] + after[n][1]))
        or abs(before[n][2] - after[n][2]) > 0.01)]


def delete_body(doc: Any, body: str, dry_run: bool = True) -> dict:
    """Delete ONE design body (= PathFinder delete): PartDocument.DeleteEntities([Body]).
    [LIVE] 2026-12-09 (G60): deleting the body's FEATURES one by one fails silently on a body made of several
    merged protrusions (a protrusion left with one face refuses Delete) and then only removes its cuts, so the body
    GREW. DeleteEntities removes the whole body; features shared with other bodies (a cut through several panels,
    the user's multi-body Face Set) stay for those bodies. Verified afterwards (body gone, every other body the
    same); anything else is undone (Undo of exactly the steps this call made) and reported.
    Subdivision bodies keep the verified feature delete (G34: the feature also removes the hidden cage)."""
    part._require_sync(doc)
    m = part._model_named(doc, body)
    name = safe(lambda: m.BodyName)
    if len(part._design_models(doc, every=True)) == 1:
        # [LIVE] 2026-11-23: after the last body of a synchronous part was deleted, every later extrude in
        # that part failed with E_FAIL (part unusable). Build the replacement first, then delete the old body.
        raise ValueError(f"'{name}' is the only body in the part. Create its replacement first (under a temporary "
                         "name), then delete this body and rename_body the new one.")
    prints = {_fingerprint(x.Body): safe(lambda: x.BodyName) for x in part._design_models(doc)}
    known: dict[int, str] = {}
    mine, shared, subd = [], [], []
    if len(prints) == len(part._design_models(doc)):      # else two identical bodies: features can't be told apart
        for feat in list(safe(lambda: [f for f in doc.DesignEdgebarFeatures], []) or []):
            owners = _feature_owners(feat, prints, known)
            if not owners or name not in owners:
                continue
            label = safe(lambda: feat.EdgebarName) or safe(lambda: feat.Name)
            if owners == {name}:
                mine.append(label)
            elif owners - {name} == {"?"} and safe(lambda: feat.GetSubdivisionBodies()) is not None:
                subd.append((label, feat))     # its other faces are the body's own hidden cage (G34)
            else:
                shared.append({"feature": label, "bodies": sorted(owners)})
    if dry_run:
        out = {"document": doc.FullName, "body": name, "dry_run": True,
               "would_delete_features": mine + [lbl for lbl, _ in subd],
               "note": "Repeat with dry_run=false to delete."}
        if shared:
            out["kept_for_other_bodies"] = shared
        return out

    before = _all_boxes(doc)
    steps0 = safe(lambda: int(doc.UndoTransactionCount()))
    error = None
    try:
        if subd:
            for _, feat in reversed(subd):
                feat.Delete()
        else:
            _delete_entities(doc, [m.Body])
    except Exception as exc:  # noqa: BLE001 - checked + undone below
        error = str(exc)
    after = _all_boxes(doc)
    changed = _changed_bodies(before, after, name)
    gone = name not in after
    out = {"document": doc.FullName, "body": name, "dry_run": False,
           "deleted_features": mine + [lbl for lbl, _ in subd], "body_removed": gone,
           "other_bodies_changed": changed, "remaining_bodies": sorted(after)}
    if shared:
        out["kept_for_other_bodies"] = shared
    if gone and not changed and error is None:
        out["check"] = "ok"
        return out
    # Not clean: put the part back exactly as it was (only the undo steps this call added).
    steps = (safe(lambda: int(doc.UndoTransactionCount())) or 0) - (steps0 or 0)
    undone = False
    if steps0 is not None and steps > 0:
        try:
            doc.Undo(steps)
            undone = True
        except Exception as exc:  # noqa: BLE001
            out["undo_error"] = str(exc)
    restored = _all_boxes(doc)
    out.update({"check": "FAILED, part restored" if undone and not _changed_bodies(before, restored, "") else
                "MISMATCH", "undone_steps": steps if undone else 0, "remaining_bodies": sorted(restored)})
    if error:
        out["error"] = error
    out["hint"] = "Hide the body (show_bodies) and ask the user to delete it in PathFinder."
    return out


# ---- mirror_body ------------------------------------------------------------------
# User's workflow (2026-11-24): Mirror with "Detach Faces" ON and "Persist Mirror Associativity" OFF -> the copy is a
# CONSTRUCTION body; then Toggle Design/Construction makes it a design body. Verified explore/mirror_spike2.py.
MIRROR_OPTION_DETACH = 2          # MirrorOptionConstants: Normal 1, Detach 2, Persist 4, RemoveOriginal 8
_MIRROR_PLANES = {"right": 0, "front": 1, "top": 2}   # default plane -> world axis that gets flipped


def _mirror_sync_ex(model: Any, objs: list[Any], plane: Any, option: int) -> Any:
    """MirrorCopies.AddSyncEx through raw InvokeTypes: the makepy wrapper crashes the process on its
    [in,out] SAFEARRAY argument (G21). Out array seeded with room to spare."""
    import pythoncom
    vt = pythoncom
    ole = model.MirrorCopies._oleobj_
    dispid = ole.GetIDsOfNames("AddSyncEx")
    argtypes = ((vt.VT_I4, 1), (vt.VT_ARRAY | vt.VT_DISPATCH | vt.VT_BYREF, 1), (vt.VT_DISPATCH, 1),
                (vt.VT_I4, 1), (vt.VT_I4 | vt.VT_BYREF, 2), (vt.VT_ARRAY | vt.VT_DISPATCH | vt.VT_BYREF, 3))
    return ole.InvokeTypes(dispid, 0, pythoncom.DISPATCH_METHOD, (vt.VT_EMPTY, 0), argtypes,
                           len(objs), [o._oleobj_ for o in objs], plane._oleobj_, option, 0, [None] * 16)


def _construction_bodies(doc: Any) -> list[Any]:
    out = []
    for i in range(1, doc.Constructions.Count + 1):
        c = doc.Constructions.Item(i)
        if safe(lambda: c.Body) is not None:
            out.append(c)
    return out


def mirror_pairs(bodies: Any, new_names: Any, existing: list[str]) -> list[tuple[str, str]]:
    """(body, new name) of a mirror of several bodies; everything that can be wrong is said before the first one is made."""
    a, b = ([x] if isinstance(x, str) else list(x or []) for x in (bodies, new_names))
    if not a or len(a) != len(b):
        raise ValueError(f"body has {len(a)} names, new_name has {len(b)}: they go in pairs, one new name per body.")
    have, low = {n.lower() for n in existing}, [n.strip().lower() for n in b]
    if "" in low:
        raise ValueError("new_name: an empty name.")
    missing = [n for n in a if n.lower() not in have]
    if missing:
        raise ValueError(f"No body named {missing}. Bodies: {existing}")
    if taken := [n for n in b if n.strip().lower() in have]:
        raise ValueError(f"Bodies named {taken} already exist.")
    if twice := sorted({n for n in b if low.count(n.strip().lower()) > 1}):
        raise ValueError(f"new_name: {twice} is there more than once.")
    return list(zip(a, (n.strip() for n in b)))


def mirror_bodies(doc: Any, bodies: Any, new_names: Any, plane: str = "right", at: float = 0.0, units: str = "mm") -> dict:
    """mirror_body for several bodies."""
    pairs = mirror_pairs(bodies, new_names, [n for n in part._bodies_snapshot(doc) if n])
    made = [mirror_body(doc, a, b, plane, at, units) for a, b in pairs]
    bad = [b for (_, b), r in zip(pairs, made) if r.get("check") != "ok"]
    return {"document": doc.FullName, "units": units, "mirrored": [
        {k: v for k, v in r.items() if k not in ("document", "units")} for r in made], "check": f"MISMATCH: {bad}" if bad else "ok"}


def mirror_body(doc: Any, body: str, new_name: str, plane: str = "right", at: float = 0.0,
                units: str = "mm") -> dict:
    """Mirror ONE design body into a NEW design body named `new_name`, like the user does it:
    Mirror (Detach Faces on, Persist off) -> Toggle Design/Construction -> rename.
    plane: "right" flips X (left <-> right), "front" flips Y (front <-> back), "top" flips Z (up <-> down).
    at: position of the mirror plane along that axis (0 = the default plane; models are centered on X = 0)."""
    part._require_sync(doc)
    f = _factor(units)
    key = (plane or "").strip().lower()
    if key not in _MIRROR_PLANES:
        raise ValueError(f"plane must be one of {list(_MIRROR_PLANES)} (right flips X, front flips Y, top flips Z)")
    axis = _MIRROR_PLANES[key]
    new_name = (new_name or "").strip()
    if not new_name:
        raise ValueError("new_name is required (e.g. 'RIGHT SIDE').")
    if doc.FullName in part._PENDING_BODY:
        raise ValueError(f"Body '{part._PENDING_BODY[doc.FullName]}' was added but has no geometry yet; "
                         "create it first.")
    src = part._model_named(doc, body)
    src_name = safe(lambda: src.BodyName)
    existing = {(n or "").lower() for n in part._bodies_snapshot(doc)}
    if new_name.lower() in existing:
        raise ValueError(f"A body named '{new_name}' already exists.")
    c_mm = float(at or 0.0) * f
    before = _all_boxes(doc)
    smn, smx, svol = before[src_name]
    exp_min, exp_max = list(smn), list(smx)
    exp_min[axis], exp_max[axis] = 2 * c_mm - smx[axis], 2 * c_mm - smn[axis]
    mplane = part._plane_at_world(doc, axis, c_mm)
    n_cons = len(_construction_bodies(doc))
    with quiet_alerts(doc.Application):
        _mirror_sync_ex(src, [src.Body], mplane, MIRROR_OPTION_DETACH)
    cons = _construction_bodies(doc)
    if len(cons) <= n_cons:
        raise RuntimeError("Mirror ran but no detached copy appeared (expected a new construction body).")
    copy = cons[-1]
    doc.Models.ToggleToDesigns.Add(1, [copy.Body])
    after = _all_boxes(doc)
    new = [n for n in after if n not in before]
    if len(new) != 1:
        raise RuntimeError(f"Expected one new design body after Toggle Design/Construction, found {new}.")
    part.give_name(doc, part._model_named(doc, new[0]), new_name)
    after = {new_name if n == new[0] else n: v for n, v in after.items()}
    nmn, nmx, nvol = after[new_name]
    vol_ok, vol_check = abs(nvol - svol) < 0.5, "Body.Volume"
    if not vol_ok:   # Body.Volume is approximate on sweeps / lofts (G47): settle it with the exact shell sums
        es = part.body_volume(part._model_named(doc, src_name).Body, exact=True) * 1e9
        en = part.body_volume(part._model_named(doc, new_name).Body, exact=True) * 1e9
        vol_ok, vol_check = abs(es - en) < max(0.5, es * 1e-7), f"exact shells {es:.1f} vs {en:.1f} mm3"
    placed = all(abs(a - b) < TOL_MM for a, b in zip(nmn + nmx, exp_min + exp_max)) and vol_ok
    changed = [n for n in before if n not in after or any(
        abs(a - b) > TOL_MM for a, b in zip(before[n][0] + before[n][1], after[n][0] + after[n][1]))
        or abs(before[n][2] - after[n][2]) > 0.01]
    left_over = len(_construction_bodies(doc)) - n_cons
    return {"document": doc.FullName, "source": src_name, "new_body": new_name, "units": units,
            "mirror_plane": f"{key} plane at {AXES[axis]} = {_r(c_mm, f)}",
            "source_box": _body_out(src_name, before[src_name], f),
            "new_box": _body_out(new_name, after[new_name], f),
            "expected_min": [_r(v, f) for v in exp_min], "expected_max": [_r(v, f) for v in exp_max],
            "check": "ok" if placed and not changed and left_over == 0 else "MISMATCH",
            "volume_check": vol_check,
            "other_bodies_changed": changed, "construction_bodies_left": left_over}


# ---- union ------------------------------------------------------------------------
# Verified 2026-12-07 (explore/union_spike.py, online unsaved part): Model.Unions.Add(1, [target.Body], n,
# [tool.Body...], TargetDesignBodyOption, 0) on the TARGET's model. Option 2 (igCreateSingleDesignBodyOnNonManifold)
# = one design body in every case: overlapping (volume counted once), touching (shared face), apart (one body,
# separate pieces) and several tools in one call. The target keeps its name; tool bodies leave the design bodies;
# no construction body is left. (G36 2026-11-28: option 1 left the target unreadable.)
UNION_SINGLE_BODY = 2


def _piece_count(m: Any) -> int | None:
    shells = safe(lambda: m.Body.Shells)
    if shells is None:
        return None
    n = safe(lambda: shells.Count, 0)
    return sum(1 for i in range(1, n + 1) if not safe(lambda: shells.Item(i).IsVoid, False))


def union(doc: Any, bodies: list[str], new_name: str | None = None, units: str = "mm") -> dict:
    """Combine design bodies into ONE (Solid Edge Union). The first body is the target: the others are merged into
    it and disappear; it keeps its name unless new_name is given. Overlaps count once; bodies that don't touch
    become separate pieces of the one body."""
    part._require_sync(doc)
    f = _factor(units)
    names = [str(n).strip() for n in (bodies or []) if str(n).strip()]
    if len(names) < 2:
        raise ValueError("Give at least 2 bodies: bodies=[\"KEEP THIS NAME\", \"MERGE 1\", ...] (the first one stays).")
    if len({n.lower() for n in names}) != len(names):
        raise ValueError(f"A body is listed twice: {names}")
    if doc.FullName in part._PENDING_BODY:
        raise ValueError(f"Body '{part._PENDING_BODY[doc.FullName]}' was added but has no geometry yet; "
                         "create it first.")
    models = [part._model_named(doc, n) for n in names]      # raises with the body list when a name is unknown
    real = [safe(lambda: m.BodyName) for m in models]
    target, tools = models[0], models[1:]
    new_name = (new_name or "").strip() or None
    if new_name and new_name.lower() not in {n.lower() for n in real}:
        if new_name.lower() in {(n or "").lower() for n in part._bodies_snapshot(doc)}:
            raise ValueError(f"A body named '{new_name}' already exists.")
    before = _all_boxes(doc)
    n_cons = len(_construction_bodies(doc))
    with quiet_alerts(doc.Application), part.used_up(tools):
        target.Unions.Add(1, [target.Body], len(tools), [m.Body for m in tools], UNION_SINGLE_BODY, 0)
    after = _all_boxes(doc)
    still = [n for n in real[1:] if n in after]
    if new_name and new_name != real[0]:
        part.give_name(doc, part._model_named(doc, real[0]), new_name)
        after = {(new_name if k == real[0] else k): v for k, v in after.items()}
    result = new_name or real[0]
    if result not in after:
        raise RuntimeError(f"Union ran but body '{real[0]}' is gone; bodies now: {sorted(after)}.")
    exp_min = [min(before[n][0][i] for n in real) for i in range(3)]
    exp_max = [max(before[n][1][i] for n in real) for i in range(3)]
    mn, mx, vol = after[result]
    vols = [before[n][2] for n in real]
    total = sum(vols)
    box_ok = all(abs(a - b) < TOL_MM for a, b in zip(mn + mx, exp_min + exp_max))
    vol_ok = part.volume_fits(part._model_named(doc, result).Body, max(vols), total)     # never smaller than its biggest part
    others = [n for n in before if n not in real]
    changed = [n for n in others if n not in after or any(
        abs(a - b) > TOL_MM for a, b in zip(before[n][0] + before[n][1], after[n][0] + after[n][1]))
        or abs(before[n][2] - after[n][2]) > 0.01]
    left_over = len(_construction_bodies(doc)) - n_cons
    ok = box_ok and vol_ok and not still and not changed and left_over == 0
    wrong = [t for t, bad in (("the box is not that of the parts together", not box_ok), ("the volume doesn't fit the parts", not vol_ok)) if bad]
    return {"document": doc.FullName, "body": result, "merged": real[1:], "units": units,
            "result_box": _body_out(result, after[result], f),
            "pieces": _piece_count(part._model_named(doc, result)),
            "volume_before_mm3": {n: round(v, 2) for n, v in zip(real, vols)},
            "volume_after_mm3": round(vol, 2), "overlap_removed_mm3": round(total - vol, 2),
            "check": "ok" if ok else "MISMATCH", **({"problems": wrong} if wrong else {}),
            "bodies_not_merged": still, "other_bodies_changed": changed, "construction_bodies_left": left_over,
            "remaining_bodies": sorted(after)}


# ---- scale body ------------------------------------------------------------------
# Model.ScaleBodyFeatures.Add(nBodies, [Body], sx, sy, sz[, RefKeyPoint]) (typelib 2026-12-13; trigger: a panel chat
# where an imported sink came in 1/25.4 size as a CONSTRUCTION body). Construction models have no ScaleBodyFeatures,
# so a construction body is first toggled to a design body (Models.ToggleToDesigns, as mirror_body does) and keeps
# its name. Whatever point Solid Edge keeps fixed, the body is then moved so the caller's point stays put.
SCALE_ABOUT = ("center", "min", "origin")


def _construction_named(doc: Any, name: str) -> Any | None:
    hits = [c for c in _construction_bodies(doc) if (safe(lambda: c.BodyName) or "").lower() == name.lower()]
    if len(hits) > 1:
        raise ValueError(f"Several construction bodies are named '{name}'.")
    return hits[0] if hits else None


def scale_body(doc: Any, body: str, factor: float | list[float], about: str | list[float] = "center",
               units: str = "mm") -> dict:
    """Scale ONE body by `factor` (one number = uniform, or [sx, sy, sz] along model X / Y / Z) about a fixed point:
    "center" (its box center), "min" (its box min corner, e.g. a part sitting on the floor), "origin" (0, 0, 0)
    or [x, y, z] in `units`. A construction body (e.g. an imported part) becomes a design body first."""
    part._require_sync(doc)
    f = _factor(units)
    fac = [float(factor)] * 3 if isinstance(factor, (int, float)) else [float(v) for v in (factor or [])]
    if len(fac) != 3 or any(not (v > 0) for v in fac):
        raise ValueError("factor must be a positive number or [sx, sy, sz] (all > 0), e.g. 25.4 for inch data "
                         "read as mm.")
    if all(abs(v - 1) < 1e-12 for v in fac):
        raise ValueError("factor 1 changes nothing.")
    if doc.FullName in part._PENDING_BODY:
        raise ValueError(f"Body '{part._PENDING_BODY[doc.FullName]}' was added but has no geometry yet; "
                         "create it first.")
    name = (body or "").strip()
    was_construction = False
    try:
        m = part._model_named(doc, name)
    except ValueError:
        con = _construction_named(doc, name)
        if con is None:
            raise
        real = safe(lambda: con.BodyName) or name
        before_names = set(_all_boxes(doc))
        with quiet_alerts(doc.Application):
            doc.Models.ToggleToDesigns.Add(1, [con.Body])
        new = [n for n in _all_boxes(doc) if n not in before_names]
        if len(new) != 1:
            raise RuntimeError(f"Expected one new design body after Toggle Design/Construction, found {new}.")
        part.give_name(doc, part._model_named(doc, new[0]), real)
        m, was_construction = part._model_named(doc, real), True
    name = safe(lambda: m.BodyName)
    before = _all_boxes(doc)
    mn, mx, vol0 = before[name]
    if isinstance(about, str):
        key = about.strip().lower()
        if key not in SCALE_ABOUT:
            raise ValueError(f"about must be one of {SCALE_ABOUT} or [x, y, z].")
        fixed = ([(a + b) / 2 for a, b in zip(mn, mx)] if key == "center" else list(mn) if key == "min"
                 else [0.0, 0.0, 0.0])
    else:
        if len(about or []) != 3:
            raise ValueError("about=[x, y, z] needs 3 numbers.")
        fixed = [float(v) * f for v in about]
        key = "point"
    exp_min = [p + s * (a - p) for p, s, a in zip(fixed, fac, mn)]
    exp_max = [p + s * (b - p) for p, s, b in zip(fixed, fac, mx)]
    with quiet_alerts(doc.Application):
        feat = m.ScaleBodyFeatures.Add(1, [m.Body], fac[0], fac[1], fac[2], None)   # omitted -> Type mismatch (G74)
    m = part._model_named(doc, name)
    smn, _, _ = _box_mm(m)
    delta = [e - a for e, a in zip(exp_min, smn)]
    dist = math.sqrt(sum(v * v for v in delta))
    if dist > TOL_MM:
        _move(m, _faces(m), [v / dist for v in delta], dist)
    after = _all_boxes(doc)
    amn, amx, vol = after[name]
    box_ok = all(abs(a - b) < max(TOL_MM, 1e-6 * abs(b)) for a, b in zip(amn + amx, exp_min + exp_max))
    exp_vol = vol0 * fac[0] * fac[1] * fac[2]
    vol_ok = abs(vol - exp_vol) <= max(0.5, exp_vol * 1e-4)    # Body.Volume is approximate on curved bodies (G47)
    changed = [n for n in before if n != name and (n not in after or any(
        abs(a - b) > TOL_MM for a, b in zip(before[n][0] + before[n][1], after[n][0] + after[n][1]))
        or abs(before[n][2] - after[n][2]) > 0.01)]
    return {"document": doc.FullName, "body": name, "units": units, "factor": fac,
            "about": key, "fixed_point": [_r(v, f) for v in fixed],
            "was_construction": was_construction, "feature": safe(lambda: feat.Name),
            "box_before": _body_out(name, before[name], f), "box_after": _body_out(name, after[name], f),
            "expected_min": [_r(v, f) for v in exp_min], "expected_max": [_r(v, f) for v in exp_max],
            "moved_back": [_r(v, f) for v in delta] if dist > TOL_MM else None,
            "volume_expected_mm3": round(exp_vol, 2),
            "check": "ok" if box_ok and vol_ok and not changed else "MISMATCH",
            "other_bodies_changed": changed}


# ---- hollow profiles -----------------------------------------------------------
# Generic: wall thickness is whatever the caller passes (standard walls per trade live in the client's skills).
HOLLOW_KINDS = ("tube", "boards")

# Sketch plane square to each run axis: (plane, sketch-x world axis, sketch-y world axis, offset sign, direction
# toward +axis). Verified mapping (tests/plane_axes_probe.py): top x->X y->Y n=+Z; right x->Y y->Z n=+X;
# front x->X y->Z n=-Y (so +Y is "reverse" and an offset of +d lands at world y = -d).
_RUN = {2: ("top", 0, 1, 1.0, "normal"), 0: ("right", 1, 2, 1.0, "normal"), 1: ("front", 0, 2, -1.0, "reverse")}
_BOARD_NAMES = {2: (("FRONT", "BACK"), ("LEFT", "RIGHT")),   # vertical: front/back full width, sides between
               0: (("TOP", "BOTTOM"), ("FRONT", "BACK")),   # along X: top/bottom full depth, front/back between
               1: (("TOP", "BOTTOM"), ("LEFT", "RIGHT"))}   # along Y: top/bottom full width, sides between


def add_hollow_profile(doc: Any, name: str, kind: str, axis: str, origin: list[float], size: list[float],
                       wall: float, units: str = "mm", corner_radius: float = 0.0) -> dict:
    """Hollow profile running along `axis`, occupying the box origin..origin+size (min corner + [sx, sy, sz]).
    kind="tube":   ONE body = outer rectangle (optional outer corner_radius; inner radius = radius - wall)
                   extruded the full length, inner rectangle cut out of that body only (open ends).
    kind="boards": FOUR plate bodies "<name> <SIDE>": one pair full width, the other pair between them."""
    part._require_sync(doc)
    f = _factor(units)
    kind = (kind or "").lower()
    if kind not in HOLLOW_KINDS:
        raise ValueError("kind must be 'tube' or 'boards'")
    ax = AXES.find((axis or "").lower())
    if ax < 0 or len(axis) != 1:
        raise ValueError("axis must be x, y or z (the direction the profile runs)")
    if len(origin) != 3 or len(size) != 3 or min(size) <= 0:
        raise ValueError("origin and size need 3 values; sizes must be positive")
    name = (name or "").strip()
    if not name:
        raise ValueError("name is required")
    o = [float(v) * f for v in origin]
    s = [float(v) * f for v in size]
    t = float(wall) * f
    plane, ia, ib, sign, toward_pos = _RUN[ax]
    a, b, length = s[ia], s[ib], s[ax]
    if 2 * t >= min(a, b) - 1e-6:
        raise ValueError(f"wall {wall} is too thick for a {a / f:g} x {b / f:g} section")
    before = part._bodies_snapshot(doc)
    created: list[str] = []

    if kind == "tube":
        r = float(corner_radius or 0.0) * f
        if r and 2 * r > min(a, b) + 1e-9:
            raise ValueError("corner_radius is larger than half the section")
        ri = max(r - t, 0.0)
        offset = sign * o[ax]
        part.add_body(doc, name)
        try:
            p = part.sketch_rectangle(doc, plane, o[ia], o[ib], a, b, offset, r)
            part.extrude(doc, p["profile_id"], length, toward_pos, "add")
        except Exception:
            part._PENDING_BODY.pop(doc.FullName, None)
            raise
        q = part.sketch_rectangle(doc, plane, o[ia] + t, o[ib] + t, a - 2 * t, b - 2 * t, offset, ri)
        part.extrude(doc, q["profile_id"], length, toward_pos, "cut", cut_bodies=[name])
        created = [name]
        corner = (4 - math.pi)
        exp_vol = ((a * b - corner * r * r) - ((a - 2 * t) * (b - 2 * t) - corner * ri * ri)) * length
        expected = {name: (o, [o[i] + s[i] for i in range(3)], exp_vol)}
    else:
        if corner_radius:
            raise ValueError("corner_radius applies to kind='tube' only")
        (full1, full2), (in1, in2) = _BOARD_NAMES[ax]
        # the "full" pair is thin along ib, spans all of ia; the "in" pair is thin along ia, between them on ib
        boards = []
        for nm, at_max in ((full1, False), (full2, True)):
            mn = list(o)
            sz = list(s)
            sz[ib] = t
            if at_max:
                mn[ib] = o[ib] + s[ib] - t
            boards.append((nm, mn, sz))
        for nm, at_max in ((in1, False), (in2, True)):
            mn = list(o)
            sz = list(s)
            sz[ia] = t
            sz[ib] = s[ib] - 2 * t
            mn[ib] = o[ib] + t
            if at_max:
                mn[ia] = o[ia] + s[ia] - t
            boards.append((nm, mn, sz))
        # TOP/BOTTOM naming: the board at the max of the vertical axis is TOP
        fixed = []
        for nm, mn, sz in boards:
            if nm in ("TOP", "BOTTOM"):
                nm = "TOP" if mn[2] > o[2] + 1e-6 else "BOTTOM"
            if nm in ("FRONT", "BACK"):
                nm = "FRONT" if mn[1] <= o[1] + 1e-6 else "BACK"
            if nm in ("LEFT", "RIGHT"):
                nm = "LEFT" if mn[0] <= o[0] + 1e-6 else "RIGHT"
            fixed.append((f"{name} {nm}", mn, sz))
        res = add_panels(doc, [{"name": n, "x": mn[0], "y": mn[1], "z": mn[2], "width": sz[0], "depth": sz[1],
                                "height": sz[2]} for n, mn, sz in fixed], "mm", hide_dimensions=True)
        if res["problems"]:
            raise RuntimeError(f"Board placement mismatch: {res['problems']}")
        created = [n for n, _, _ in fixed]
        expected = {n: (mn, [mn[i] + sz[i] for i in range(3)], sz[0] * sz[1] * sz[2]) for n, mn, sz in fixed}

    set_dimensions_visible(doc, False)
    after = _all_boxes(doc)
    checks = {}
    for n, (emn, emx, evol) in expected.items():
        amn, amx, avol = after[n]
        ok = all(abs(p - q) < TOL_MM for p, q in zip(amn + amx, emn + emx)) and abs(avol - evol) < 0.5
        checks[n] = {"check": "ok" if ok else "MISMATCH", "volume_mm3": round(avol, 2),
                     "expected_volume_mm3": round(evol, 2), "min": [_r(v, f) for v in amn],
                     "max": [_r(v, f) for v in amx]}
    others = part._changes(before, part._bodies_snapshot(doc))
    touched = [n for n in others["volume_change_mm3"]]
    return {"document": doc.FullName, "kind": kind, "units": units, "axis": AXES[ax], "wall": wall,
            "bodies": checks, "created": created, "other_bodies_changed": touched,
            "check": "ok" if all(c["check"] == "ok" for c in checks.values()) and not touched else "MISMATCH"}


# ---- check_design ---------------------------------------------------------------
def check_design(doc: Any, units: str = "mm", expected_size: list[float] | None = None,
                 pairs: list[list[str]] | None = None) -> dict:
    """Envelope, bounding-box overlaps between bodies, and per-axis gaps between named pairs.
    Gap per axis: positive = clearance, negative = overlap depth, 0 = touching."""
    f = _factor(units)
    boxes = _all_boxes(doc)
    if not boxes:
        return {"document": doc.FullName, "bodies": 0, "note": "No design bodies."}
    lo = [min(b[0][i] for b in boxes.values()) for i in range(3)]
    hi = [max(b[1][i] for b in boxes.values()) for i in range(3)]
    size = [_r(b - a, f) for a, b in zip(lo, hi)]
    env = {"min": [_r(v, f) for v in lo], "max": [_r(v, f) for v in hi], "size": size}
    if expected_size:
        env["expected_size"] = expected_size
        env["size_check"] = "ok" if all(abs(a - float(b)) * f < TOL_MM for a, b in zip(size, expected_size)) \
            else "MISMATCH"
    names = list(boxes)
    overlaps, touching = [], 0
    pieces = None
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            ov = [min(boxes[a][1][k], boxes[b][1][k]) - max(boxes[a][0][k], boxes[b][0][k]) for k in range(3)]
            if not all(o > TOL_MM for o in ov):
                continue
            if pieces is None:
                pieces = _all_pieces(doc)
            real = _solid_overlap(pieces.get(a), pieces.get(b))
            if real is None:            # shells unreadable: keep the bounding-box result
                overlaps.append({"a": a, "b": b, "overlap": [_r(o, f) for o in ov], "checked": "bounding box"})
            elif real:
                overlaps.append({"a": a, "b": b, "overlap": [_r(o, f) for o in real["size"]],
                                 "overlap_volume_mm3": real["volume_mm3"], "checked": "solid"})
            else:
                touching += 1
    gaps = []
    for pr in pairs or []:
        if len(pr) != 2 or pr[0] not in boxes or pr[1] not in boxes:
            gaps.append({"pair": pr, "error": f"unknown body; bodies: {names}"})
            continue
        (amn, amx, _), (bmn, bmx, _) = boxes[pr[0]], boxes[pr[1]]
        g = [max(bmn[k] - amx[k], amn[k] - bmx[k]) for k in range(3)]
        gaps.append({"pair": pr, "gap_xyz": [_r(v, f) for v in g]})
    return {"document": doc.FullName, "units": units, "bodies": len(boxes), "envelope": env,
            "overlaps": overlaps, "box_only_pairs": touching, "gaps": gaps,
            "note": "Overlaps are checked on the solids, per separate piece (a body may hold several): only "
                    "bodies whose material really shares space are listed (overlap = size of the shared region, "
                    "volume estimated by sampling). box_only_pairs = body pairs whose bounding boxes overlap but "
                    "whose solids only touch or miss (miters, multi-piece bodies) - not problems. Gaps use "
                    "bounding boxes: + clearance, - overlap, 0 touching.",
            "body_boxes": [_body_out(n, boxes[n], f) for n in names]}


# ---- measure_bodies --------------------------------------------------------------
def _fraction_in(v: float, denom: int = 32) -> str:
    """4.03125 -> '4 1/32"'. Marked '~' when the value is not on the 1/denom grid."""
    n = round(v * denom)
    whole, rem = divmod(abs(n), denom)
    g = denom
    while rem and rem % 2 == 0 and g > 1:
        rem //= 2
        g //= 2
    txt = ("-" if n < 0 else "") + (f"{whole} {rem}/{g}" if whole and rem else f"{rem}/{g}" if rem else f"{whole}")
    return ("" if abs(v * denom - n) < 1e-3 else "~") + txt + '"'


def _size_cell(v: float, units: str) -> str:
    """One table cell: inches = bold 1/32" fraction + exact decimal in parentheses only when it differs
    (53.9998 -> '**54"** (53.9998")'); mm = bold value ('**1371.6 mm**')."""
    if units.lower() != "in":
        return f"**{round(v, 2):g} mm**"
    frac = _fraction_in(v)
    return f"**{frac.lstrip('~')}**" + (f' ({round(v, 4):g}")' if frac.startswith("~") else "")


def size_reply(size: list[float] | None, units: str, hidden: list | None = None,
               not_found: list | None = None) -> str:
    """The user's measure format (user 2026-11-24): a 3-row W/D/H markdown table, then at most one line
    for hidden bodies skipped (and one for names not found). Nothing else."""
    if not size:
        lines = ["No bodies measured (nothing visible, or no body matched)."]
    else:
        lines = ["| | Size |", "|---|---|"]
        for label, v in zip(("Width (X)", "Depth (Y)", "Height (Z)"), size):
            lines.append(f"| **{label}** | {_size_cell(v, units)} |")
    if hidden:
        lines.append("")
        lines.append("Hidden, skipped: " + ", ".join(str(h) for h in hidden))
    if not_found:
        lines.append("Not found: " + ", ".join(not_found))
    return "\n".join(lines)


def measure_bodies(doc: Any, units: str = "mm", visible_only: bool = True,
                   bodies: list[str] | None = None, per_body: bool = False) -> dict:
    """Bounding-box size (along model X/Y/Z) of each design body, by default only the bodies shown on
    screen (Body.Visible), plus the overall envelope of the measured bodies. Read-only."""
    f = _factor(units)
    wanted = {b.lower() for b in bodies} if bodies else None
    measured, hidden, found = [], [], set()
    for m in part._design_models(doc):
        name = safe(lambda: m.BodyName)
        if wanted is not None:
            if (name or "").lower() not in wanted:
                continue
            found.add((name or "").lower())
        if visible_only and not safe(lambda: bool(m.Body.Visible), True):
            hidden.append(name)
            continue
        rec = _body_out(name, _box_mm(m), f)
        if units.lower() == "in":
            rec["size_fraction"] = [_fraction_in(v) for v in rec["size"]]
        measured.append(rec)
    out: dict = {"document": doc.FullName, "units": units, "visible_only": visible_only,
                 "measured": len(measured), "hidden_skipped": hidden, "bodies": measured}
    if wanted is not None:
        out["not_found"] = sorted(wanted - found)
    if measured:
        lo = [min(b["min"][i] for b in measured) for i in range(3)]
        hi = [max(b["max"][i] for b in measured) for i in range(3)]
        env = {"min": lo, "max": hi, "size": [round(b - a, 4) for a, b in zip(lo, hi)]}
        if units.lower() == "in":
            env["size_fraction"] = [_fraction_in(v) for v in env["size"]]
        out["envelope"] = env
    if not per_body:
        out["bodies"] = [b["name"] for b in measured]
    out["note"] = ("Sizes are axis-aligned bounding boxes along model X/Y/Z (exact for square panels; a rotated "
                   "or shaped body gives its enclosing box). Fractions are to the nearest 1/32\", '~' = not exact.")
    reply = size_reply(out.get("envelope", {}).get("size"), units, hidden, out.get("not_found"))
    return {"reply": reply, **out}
