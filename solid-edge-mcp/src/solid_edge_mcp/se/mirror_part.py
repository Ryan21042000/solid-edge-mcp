"""Opposite-handed copy of a whole part: a new part holding the source's design bodies, mirrored (Part Copy with a
mirror plane). User's sequence 2026-12-22: new part -> Ordered -> Part Copy -> mirror plane -> save."""
from __future__ import annotations

from typing import Any

from ..core.safety import quiet_alerts
from ..core.util import safe
from . import design, part

_AXES = {"right": 0, "front": 1, "top": 2}   # default plane -> model axis that gets flipped
_ORDERED = 2                                 # ModelingMode: 1 synchronous, 2 ordered
Box = tuple[list[float], list[float], float]


def mirrored(boxes: dict[str, Box], axis: int, at_mm: float = 0.0) -> dict[str, Box]:
    """The boxes (min, max, volume) after a mirror about the plane at `at_mm` along `axis`."""
    out = {}
    for name, (mn, mx, vol) in boxes.items():
        lo, hi = list(mn), list(mx)
        lo[axis], hi[axis] = 2 * at_mm - mx[axis], 2 * at_mm - mn[axis]
        out[name] = (lo, hi, vol)
    return out


def match(expected: dict[str, Box], found: dict[str, Box]) -> dict:
    """Pair bodies by box and volume (a copy renames unnamed bodies). Body.Volume is approximate on sweeps / lofts
    (G47), so volumes may differ by 0.1 %."""
    left, extra, renamed = dict(expected), [], {}
    for name, (mn, mx, vol) in found.items():
        fits = [n for n, (a, b, w) in left.items()
                if all(abs(p - q) < design.TOL_MM for p, q in zip(mn + mx, a + b)) and abs(vol - w) <= max(1.0, w * 1e-3)]
        if not fits:
            extra.append(name)
            continue
        hit = name if name in fits else fits[0]
        left.pop(hit)
        if hit != name:
            renamed[hit] = name
    return {"matched": len(expected) - len(left), "missing": list(left), "unexpected": extra, "renamed": renamed}


def mirror_part(app: Any, src: Any, template: str, plane: str = "right", at: float = 0.0, name: str = "part",
                ordered: bool = True, units: str = "mm") -> dict:
    """A NEW part with every design body of `src` mirrored, still separate bodies. `src` is only read.

    Models.AddCopiedPart(Ex) takes a mirror plane too but always merges the bodies into one (G79); a construction
    copy keeps them apart, then Toggle Design/Construction makes them design bodies."""
    key = (plane or "").strip().lower()
    if key not in _AXES:
        raise ValueError(f"plane must be one of {list(_AXES)} (right flips X, front flips Y, top flips Z)")
    f = design._factor(units)
    if not src.Path:
        raise ValueError(f"'{src.Name}' has never been saved: the copy links to a file. Save the part first.")
    axis, at_mm = _AXES[key], float(at or 0.0) * f
    want = mirrored(design._all_boxes(src), axis, at_mm)
    if not want:
        raise ValueError(f"'{src.Name}' has no design bodies to mirror.")
    made = part.new_part(app, template, name)
    doc = app.ActiveDocument
    if made["document"] not in (doc.Name, doc.FullName):
        raise RuntimeError(f"The new part {made['document']} is not the active document; nothing was copied.")
    try:
        mplane = part._plane_at_world(doc, axis, at_mm)
        if ordered:
            doc.ModelingMode = _ORDERED
        with quiet_alerts(app):
            doc.Constructions.CopyConstructions.AddEx(src.FullName, 1.0, 1.0, 1.0, mplane)
            copies = design._construction_bodies(doc)
            if not copies:
                raise RuntimeError("Part Copy ran but no body arrived in the new part.")
            doc.Models.ToggleToDesigns.Add(len(copies), [c.Body for c in copies])
        got = design._all_boxes(doc)
    except Exception:
        if made["saved"] is False:      # never saved, ours, unusable: drop it
            safe(lambda: doc.Close(False))
        raise
    m = match(want, got)
    left_over = len(design._construction_bodies(doc))
    out = {**{k: made[k] for k in ("document", "environment", "saved", "template")},
           "source": src.FullName, "units": units,
           "mirror_plane": f"{key} plane at {design.AXES[axis]} = {design._r(at_mm, f)}",
           "modeling_mode": "ordered" if safe(lambda: doc.ModelingMode) == _ORDERED else "synchronous",
           "bodies": list(got), "matched": f"{m['matched']} of {len(want)}", "renamed": m["renamed"],
           "check": "ok" if not (m["missing"] or m["unexpected"] or left_over) else "MISMATCH"}
    if m["missing"] or m["unexpected"] or left_over:
        out.update(missing=m["missing"], unexpected=m["unexpected"], construction_bodies_left=left_over)
        if safe(lambda: src.Dirty):
            out["hint"] = "The source has unsaved changes; the copy may show its saved file."
    out["next"] = ("The user saves the new part; a drawing can show it only after that "
                   "(add_drawing_view model=<its file name>).")
    return out
