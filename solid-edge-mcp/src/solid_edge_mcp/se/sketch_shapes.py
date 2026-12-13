"""More closed sketch shapes (2026-12-13): regular polygon, ellipse. Profiles register like sketch_rectangle's, so
extrude / revolve / cut take their profile_id. Ellipses2d.AddByCenter(xc, yc, xMajor, yMajor, ratio, orientation):
the major axis as a VECTOR from the centre (m), ratio = minor / major (G71)."""
from __future__ import annotations

import math
from typing import Any

from . import part
from ..core.units import mm_to_m

KINDS = ("polygon", "ellipse")
igCounterClockwise = 1


def sketch_shape(doc: Any, plane: str, kind: str, center: list[float], sides: int | None = None,
                 radius: float | None = None, across_flats: float | None = None, width: float | None = None,
                 height: float | None = None, rotation_deg: float = 0.0, offset: float = 0.0, f: float = 1.0) -> dict:
    k = (kind or "").strip().lower()
    if k not in KINDS:
        raise ValueError(f"kind must be one of {KINDS} (rectangles / slots: sketch_rectangle with corner_radius; "
                         "circles: sketch_circle; free outlines: sketch_from_points / sketch_profile).")
    if len(center or []) != 2:
        raise ValueError("center must be [a, b] in the plane's sketch axes.")
    cx, cy = (float(v) * f for v in center)
    rot = math.radians(float(rotation_deg or 0.0))
    off = float(offset or 0.0) * f
    if k == "polygon":
        n = int(sides or 0)
        if n < 3:
            raise ValueError("polygon needs sides >= 3.")
        if (radius is None) == (across_flats is None):
            raise ValueError("polygon: give radius (centre to corner) OR across_flats (flat to flat).")
        r = float(radius) * f if radius is not None else float(across_flats) * f / 2 / math.cos(math.pi / n)
        pts = [[cx + r * math.cos(rot + 2 * math.pi * i / n), cy + r * math.sin(rot + 2 * math.pi * i / n)]
               for i in range(n)]
        info = part._polygon_profile(doc, plane, off, pts)
        info.update({"kind": "polygon", "sides": n, "corner_radius_mm": round(r, 4),
                     "across_flats_mm": round(2 * r * math.cos(math.pi / n), 4),
                     "expected_area_mm2": round(0.5 * n * r * r * math.sin(2 * math.pi / n), 3)})
        return info
    if width is None or height is None or float(width) <= 0 or float(height) <= 0:
        raise ValueError("ellipse needs width and height (> 0): the full sizes along the rotated sketch axes.")
    w, h = float(width) * f, float(height) * f
    major, minor, ang = (w, h, rot) if w >= h else (h, w, rot + math.pi / 2)
    rp, plane_desc = part.resolve_plane(doc, plane, off)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    vx, vy = major / 2 * math.cos(ang), major / 2 * math.sin(ang)
    prof.Ellipses2d.AddByCenter(mm_to_m(cx), mm_to_m(cy), mm_to_m(vx), mm_to_m(vy), minor / major, igCounterClockwise)
    info = part._register(doc, prof, plane_desc, 1)
    info.update({"kind": "ellipse", "expected_area_mm2": round(math.pi * w * h / 4, 3)})
    return info
