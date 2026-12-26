"""Body booleans besides union (2026-12-13): subtract, intersect, split_body. Synchronous parts.

[LIVE] 2026-12-13 (explore/bool2_spike.py, bool3_spike.py, offline scratch part; G66):
- Subtracts.Add(1, [target.Body], 1, [tool.Body], [0], 1, 0) on the TARGET model: exact (box 100x50x20 minus the
  12000 mm3 overlap = 88000); the TOOL BODY STAYS. Direction [1] / [2] (surface tools, G36) fail with E_FAIL on a
  body tool; option 2 -> E_INVALIDARG.
- Intersects.Add(1, [target.Body], 1, [tool.Body], 1, 0): the target becomes the common volume (exact); the TOOL
  BODY IS CONSUMED (gone from the design bodies). Option 2 -> E_INVALIDARG.
- Splits.Add(1, [body.Body], 1, [RefPlane], 0, 0): the body keeps one piece, every other piece becomes a NEW
  design body ("Design Body_n"); exact volumes; no construction body left.
"""
from __future__ import annotations

import math
from typing import Any

from . import part
from .design import AXES, TOL_MM, _all_boxes, _body_out, _changed_bodies, _delete_entities, _factor, _r
from ..core.safety import quiet_alerts
from ..core.util import safe

SUBTRACT_BODY_TOOL = 1   # TargetDesignBodyOption that works with a BODY tool (G36 / G66)
INTERSECT_OPTION = 1


def _names(doc: Any, names: list[str] | str | None, what: str, minimum: int = 1) -> list[Any]:
    lst = [names] if isinstance(names, str) else list(names or [])
    lst = [str(n).strip() for n in lst if str(n).strip()]
    if len(lst) < minimum:
        raise ValueError(f"{what}: give at least {minimum} body name(s).")
    if len({n.lower() for n in lst}) != len(lst):
        raise ValueError(f"{what}: a body is listed twice: {lst}")
    return [part._model_named(doc, n) for n in lst]


def _pending_check(doc: Any) -> None:
    if doc.FullName in part._PENDING_BODY:
        raise ValueError(f"Body '{part._PENDING_BODY[doc.FullName]}' was added but has no geometry yet; "
                         "create it first.")


def _others_changed(before: dict, after: dict, touched: set[str]) -> list[str]:
    return [n for n in _changed_bodies(before, after, "") if n not in touched]


def _cut_at_once(doc: Any, target: str, tools: list[str], had: float) -> float | None:
    """All tools out of one target in one feature: the volume removed (mm3); None = Solid Edge won't, nothing is changed."""
    tm = part._model_named(doc, target)
    try:
        tm.Subtracts.Add(1, [tm.Body], len(tools), [part._model_named(doc, k).Body for k in tools], [0] * len(tools),
                         SUBTRACT_BODY_TOOL, 0)
    except Exception:  # noqa: BLE001 - one that only touches stops all of them: then one by one
        return None
    left = safe(lambda: part.body_volume(part._model_named(doc, target).Body))
    return None if left is None else round(had - left * 1e9, 2)


def subtract(doc: Any, targets: list[str] | str, tools: list[str] | str, keep_tools: bool = True,
             units: str = "mm") -> dict:
    """Remove the volume of every tool body from every target body. Tools stay unless keep_tools=False (then they
    are deleted afterwards, like a cutter used once)."""
    part._require_sync(doc)
    _pending_check(doc)
    f = _factor(units)
    tms = _names(doc, targets, "targets")
    kms = _names(doc, tools, "tools")
    tnames = [safe(lambda m=m: m.BodyName) for m in tms]
    knames = [safe(lambda m=m: m.BodyName) for m in kms]
    if {n.lower() for n in tnames} & {n.lower() for n in knames}:
        raise ValueError("A body can't be both a target and a tool.")
    before = _all_boxes(doc)
    per = {}
    with quiet_alerts(doc.Application):
        for t in tnames:
            near = []
            for k in knames:
                if any(a >= d or c >= b for a, b, c, d in zip(*before[t][:2], *before[k][:2])):
                    per[f"{t} - {k}"] = "no change: the tool does not reach the target"
                else:
                    near.append(k)
            if len(near) > 1:                                # [LIVE 2026-12-26] 8 tools in one cut 0.27 s, one by one 0.8 s each
                removed = _cut_at_once(doc, t, near, before[t][2])
                if removed is not None:
                    per[f"{t} - {', '.join(near)}"] = removed
                    continue
            for k in near:
                tm, km = part._model_named(doc, t), part._model_named(doc, k)
                v0 = part.body_volume(tm.Body)
                try:
                    tm.Subtracts.Add(1, [tm.Body], 1, [km.Body], [0], SUBTRACT_BODY_TOOL, 0)
                    per[f"{t} - {k}"] = round((v0 - part.body_volume(part._model_named(doc, t).Body)) * 1e9, 2)
                except Exception as e:  # noqa: BLE001 - a tool that misses the target errors; report, go on
                    per[f"{t} - {k}"] = ("no change: the tool does not reach the target" if "-2147467259" in str(e)
                                         else f"no change: {str(e)[:120]}")
    deleted = []
    if not keep_tools:
        try:
            _delete_entities(doc, [part._model_named(doc, k).Body for k in knames])
            deleted = list(knames)
        except Exception:  # noqa: BLE001 - not all at once: one by one
            for k in knames:
                if any(m for m in part.items(doc.Models) if safe(lambda m=m: m.BodyName) == k and safe(lambda m=m: m.Body) is not None):
                    _delete_entities(doc, [part._model_named(doc, k).Body])
                deleted.append(k)
    after = _all_boxes(doc)
    removed = {t: round(before[t][2] - after[t][2], 2) + 0.0 for t in tnames if t in after}
    changed = _others_changed(before, after, set(tnames) | set(deleted))
    tools_gone = [k for k in knames if k not in after]
    ok = all(v > 0 for v in removed.values()) and not changed and (keep_tools or len(tools_gone) == len(knames))
    out = {"document": doc.FullName, "targets": tnames, "tools": knames, "units": units,
           "removed_mm3": removed, "per_pair_mm3": per,
           "result": {t: _body_out(t, after[t], f) for t in tnames if t in after},
           "tools_kept": keep_tools, "tools_deleted": deleted,
           "check": "ok" if ok else "MISMATCH" if changed else "NO CHANGE for some target (tool does not reach it)",
           "other_bodies_changed": changed}
    if not keep_tools and len(tools_gone) != len(knames):
        out["tools_not_deleted"] = [k for k in knames if k in after]
    return out


def cut_boxes(doc: Any, targets: list[str] | str, boxes: list[dict], units: str = "mm") -> dict:
    """Take box-shaped volumes out of bodies: notches, grooves, rebates, openings."""
    part._require_sync(doc)
    _pending_check(doc)
    f = _factor(units)
    names = [safe(lambda m=m: m.BodyName) for m in _names(doc, targets, "targets")]
    if not boxes:
        raise ValueError("boxes is empty.")
    sizes = []
    for i, b in enumerate(boxes, 1):
        try:
            v = [float(b[k]) * f for k in ("x", "y", "z", "width", "depth", "height")]
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"Box {i} needs numeric x, y, z, width, depth, height.") from None
        if not all(math.isfinite(q) for q in v) or min(v[3:]) <= 0:
            raise ValueError(f"Box {i}: width, depth and height must be more than 0.")
        sizes.append(v)
    have = _all_boxes(doc)
    miss = [i for i, v in enumerate(sizes, 1) if not any(all(p < hi and p + s > lo for p, s, lo, hi in zip(v[:3], v[3:], *have[n][:2]))
                                                         for n in names)]
    if len(miss) == len(sizes):
        raise ValueError(f"No box reaches any of {names}: nothing was cut. Check corners, sizes and units.")
    tools = []
    known = {n: b[2] for n, b in have.items()}               # one look at all bodies, not one per box
    try:
        for i, v in enumerate(sizes, 1):
            if i in miss:
                continue
            tools.append(f"BOX CUTTER {i}")
            part.add_body(doc, tools[-1], known)
            known[tools[-1]] = part.add_panel(doc, *v, known=known)["body"]["volume_mm3"]
        out = subtract(doc, names, tools, False, units)
    except Exception:
        part._PENDING_BODY.pop(doc.FullName, None)
        for n in tools:
            safe(lambda n=n: _delete_entities(doc, [part._model_named(doc, n).Body]))
        raise
    for k in ("tools", "tools_kept", "tools_deleted", "per_pair_mm3"):
        out.pop(k, None)
    return {**out, "boxes": len(sizes), **({"boxes_that_reach_nothing": miss} if miss else {})}


def intersect(doc: Any, target: str, tools: list[str] | str, units: str = "mm") -> dict:
    """Keep only the volume the target and every tool have in common, one tool after the other."""
    names = [safe(lambda m=m: m.BodyName) for m in _names(doc, [target, *([tools] if isinstance(tools, str) else tools)], "intersect", 2)]
    out, before = {}, None
    for tool in names[1:]:
        out = _intersect(doc, names[0], tool, units)
        before = out["volume_before_mm3"] if before is None else before
        if out["check"] != "ok":
            break
    return {**out, "volume_before_mm3": before}


def _intersect(doc: Any, target: str, tool: str, units: str = "mm") -> dict:
    """Keep only the volume the target and the tool have in common (Solid Edge Intersect). The tool body is used
    up (it disappears); the target keeps its name."""
    part._require_sync(doc)
    _pending_check(doc)
    f = _factor(units)
    tm, km = _names(doc, [target, tool], "intersect", 2)
    t, k = safe(lambda: tm.BodyName), safe(lambda: km.BodyName)
    before = _all_boxes(doc)
    tmn, tmx, _ = before[t]
    kmn, kmx, _ = before[k]
    exp_min = [max(a, b) for a, b in zip(tmn, kmn)]
    exp_max = [min(a, b) for a, b in zip(tmx, kmx)]
    if any(hi - lo <= TOL_MM for lo, hi in zip(exp_min, exp_max)):
        raise ValueError(f"'{t}' and '{k}' do not overlap (their boxes don't share any volume): nothing would be "
                         "left.")
    with quiet_alerts(doc.Application), part.used_up([km]):
        tm.Intersects.Add(1, [tm.Body], 1, [km.Body], INTERSECT_OPTION, 0)
    after = _all_boxes(doc)
    if t not in after:
        raise RuntimeError(f"Intersect ran but '{t}' is gone; bodies now: {sorted(after)}.")
    mn, mx, vol = after[t]
    inside = all(a >= b - TOL_MM for a, b in zip(mn, exp_min)) and all(a <= b + TOL_MM for a, b in zip(mx, exp_max))
    changed = _others_changed(before, after, {t, k})
    ok = inside and vol > 0 and part.volume_fits(tm.Body, 0.0, min(before[t][2], before[k][2])) and not changed
    return {"document": doc.FullName, "body": t, "tool": k, "tool_consumed": k not in after, "units": units,
            "volume_before_mm3": round(before[t][2], 2), "volume_after_mm3": round(vol, 2),
            "result_box": _body_out(t, after[t], f),
            "common_box_max": {"min": [_r(v, f) for v in exp_min], "max": [_r(v, f) for v in exp_max]},
            "check": "ok" if ok else "MISMATCH", "other_bodies_changed": changed}


def _split_tool(doc: Any, plane: str | None, at: float | None, surface_id: str | None, f: float) -> tuple[Any, str, int | None]:
    """(tool entity, description, normal axis or None)."""
    if surface_id:
        from . import surfacing
        feat, cm, _ = surfacing.surface(doc, surface_id)
        if cm is None:
            raise ValueError(f"surface {surface_id} has no construction body")
        return cm.Body, f"surface {surface_id}", None
    key = (plane or "").strip().lower()
    by_axis = {"x": 0, "y": 1, "z": 2, "right": 0, "front": 1, "top": 2}
    if key in by_axis:
        ax = by_axis[key]
        c = float(at or 0.0) * f
        return part._plane_at_world(doc, ax, c), f"plane {AXES[ax]} = {_r(c, f)}", ax
    if plane:
        rp, desc = part.resolve_plane(doc, plane, float(at or 0.0) * f)
        return rp, desc, None
    raise ValueError("Give the cut: axis + at (plane='x' / 'y' / 'z' at a model coordinate), a plane_id from "
                     "add_plane, or surface_id.")


def split_body(doc: Any, body: str, plane: str | None = None, at: float | None = None,
               surface_id: str | None = None, names: list[str] | None = None, units: str = "mm") -> dict:
    """Split ONE design body into separate design bodies at a plane or a surface. names: names for the pieces in
    order from the low side to the high side along the plane's axis, for a tilted plane along its normal (default: the body keeps its name for the first
    piece, the others get "<body> 2", "<body> 3" ...)."""
    part._require_sync(doc)
    _pending_check(doc)
    f = _factor(units)
    m = part._model_named(doc, body)
    name = safe(lambda: m.BodyName)
    before = _all_boxes(doc)
    tool, desc, ax = _split_tool(doc, plane, at, surface_id, f)
    if ax is not None:
        c = float(at or 0.0) * f
        lo, hi = before[name][0][ax], before[name][1][ax]
        if not lo + TOL_MM < c < hi - TOL_MM:
            raise ValueError(f"The cut at {AXES[ax]} = {_r(c, f)} {units} does not cross '{name}' "
                             f"({AXES[ax]} {_r(lo, f)} .. {_r(hi, f)}).")
    with quiet_alerts(doc.Application):
        m.Splits.Add(1, [m.Body], 1, [tool], 0, 0)
    after = _all_boxes(doc)
    new = [n for n in after if n not in before]
    pieces = ([name] if name in after else []) + new
    if len(pieces) < 2:
        raise RuntimeError(f"Split ran but made no new body (the cut may miss '{name}'); bodies now: {sorted(after)}.")
    way = [float(i == ax) for i in range(3)]
    if ax is None:                                           # a plane at an angle: along its normal; a surface: the longest side
        long = max(range(3), key=lambda i: before[name][1][i] - before[name][0][i])
        way = (None if surface_id else safe(lambda: list(tool.GetNormal([0.0] * 3)))) or [float(i == long) for i in range(3)]
    pieces.sort(key=lambda n: sum((a + b) * w for a, b, w in zip(*after[n][:2], way)))
    want = [str(n).strip() for n in (names or []) if str(n).strip()]
    if want and len(want) != len(pieces):
        raise ValueError(f"The split made {len(pieces)} pieces but {len(want)} names were given; the pieces exist "
                         f"now as {pieces} - rename them with rename_body.")
    if not want:
        want = [name] + [f"{name} {i}" for i in range(2, len(pieces) + 1)]
    taken = {n.lower() for n in after if n not in pieces}
    clash = [w for w in want if w.lower() in taken]
    if clash:
        raise ValueError(f"Names already used by other bodies: {clash}; the pieces exist now as {pieces}.")
    # rename through temporary names so a swap (piece 2 wants the original name) never collides
    models = {n: part._model_named(doc, n) for n in pieces}
    for i, n in enumerate(pieces):
        models[n].BodyName = f"__split_tmp_{i}"
    for i, n in enumerate(pieces):
        part.give_name(doc, models[n], want[i])
    final = _all_boxes(doc)
    total = sum(final[w][2] for w in want)
    changed = _others_changed(before, final, {name} | set(want))
    # Body.Volume is approximate on curved faces, rounds included (G47): allow 0.1 %; soft bodies 1 % (0.19 % seen, G106)
    room = 1e-2 if any(part.is_soft(part._model_named(doc, w).Body) for w in want) else 1e-3
    ok = abs(total - before[name][2]) <= max(0.5, before[name][2] * room) and not changed
    return {"document": doc.FullName, "body": name, "cut": desc, "units": units,
            "pieces": [_body_out(w, final[w], f) for w in want],
            "volume_before_mm3": round(before[name][2], 2), "volume_pieces_mm3": round(total, 2),
            "check": "ok" if ok else "MISMATCH", "other_bodies_changed": changed}
