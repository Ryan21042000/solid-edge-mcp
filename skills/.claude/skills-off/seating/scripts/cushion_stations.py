"""TIGHT CUSHION recipe -> stations for the generic `profile_loft` server tool (pure math, standard library only).

The seating skill's accepted tight-cushion method (seat / back): ONE side-to-side loft of the cushion's traced SIDE
profile (right plane, corners [Y, Z, r]); the profile stays exact at the centre, a small CROWN across the width,
and a SMOOTH end roll ("closure") toward the cushion's hidden straight face (seat: underside; back: rear face), so
the sides touch the end frames with soft edges and no flat strip.
  crown   = thickness lost at the edge of the core (0.05 = 5 %), parabolic across the width
  closure = length of the soft end roll at each side (1" -> sides touch the end frames)
  k_min   = thickness kept at the very side; keep the side's flat part BELOW the end frame's top, else it shows as a
            trench (0.55 typical); smooth k = k_min + (1 - k_min) sqrt(1 - f^2), never a plateau
  corner  = plan / front-view corner size (the end sections also shrink along the profile)
Station spacing grows 0.5 / 0.8 / 1.3 ... <= 3" from each end, so a dense end roll never sits next to a big gap
(that made a wave).

Use (any Python):
  from cushion_stations import cushion_stations
  st = cushion_stations(corners, ref_face, width=24, units="in")
  -> call profile_loft(document, name, plane="right", corners=corners, anchor=st["anchor"],
                       stations=st["stations"], units="in")
CLI: python cushion_stations.py '{"corners": [[0,4,1.5],[0,9,2],[18,9.5,2],[18,4,1]], "ref_face": [[18,4],[0,4]],
                                  "width": 20, "units": "in"}'
     add "name": "SEAT CUSHION" -> prints a ready `profile_loft` STEP to paste into a build_steps list."""
from __future__ import annotations

import json
import math
import sys

END_FRACTIONS = (0.3, 0.55, 0.75, 0.88, 0.95, 0.985)   # end-roll stations as fractions of the closure length


def graded_stations(x_core: float) -> list[float]:
    """Core stations (inches) from -x_core to +x_core, spacing growing from each end to <= 3."""
    side, x, step = [], x_core, 0.5
    while x > 1e-9:
        side.append(x)
        x -= step
        step = min(step * 1.6, 3.0)
    side = [s for s in side if s > 0.35 * min(3.0, x_core)] or [x_core]
    return sorted([-s for s in side] + [0.0] + side)


def _length_along(corners, ref_face) -> float:
    (a0, b0), (a1, b1) = ref_face
    ln = math.hypot(a1 - a0, b1 - b0)
    us = [((c[0] - a0) * (a1 - a0) + (c[1] - b0) * (b1 - b0)) / ln for c in corners]
    return max(us) - min(us)


def cushion_stations(corners, ref_face, width: float, center: float = 0.0, closure: float | None = None,
                     crown: float = 0.05, k_min: float = 0.55, corner: float | None = None,
                     units: str = "in") -> dict:
    """Stations [{"offset", "scale", "stretch"}] (in `units`) + anchor for profile_loft. closure / corner default
    to 1 inch."""
    unit = {"in": 1.0, "mm": 25.4}[units]
    closure = unit if closure is None else closure
    corner = unit if corner is None else corner
    x_core = width / 2.0 - closure
    if x_core <= 0:
        raise ValueError("closure must be smaller than half the width.")
    length = _length_along(corners, ref_face)
    k_core = 1.0 - crown
    core = [{"offset": round(center + s * unit, 4), "scale": round(1.0 - crown * (s * unit / x_core) ** 2, 4),
             "stretch": 1.0} for s in graded_stations(x_core / unit)]
    ends = []
    for sgn in (-1, 1):
        run = []
        for f in END_FRACTIONS:
            e = math.sqrt(max(0.0, 1 - f * f))
            run.append({"offset": round(center + sgn * (x_core + f * closure), 4),
                        "scale": round(k_core * (k_min + (1 - k_min) * e), 4),
                        "stretch": round(max(0.05, 1 - 2 * corner * (1 - e) / length), 4)})
        ends.append(run)
    return {"anchor": [list(p) for p in ref_face], "stations": list(reversed(ends[0])) + core + ends[1]}


if __name__ == "__main__":
    a = json.loads(sys.argv[1])
    st = cushion_stations(a["corners"], a["ref_face"], a["width"], a.get("center", 0.0), a.get("closure"),
                          a.get("crown", 0.05), a.get("k_min", 0.55), a.get("corner"), a.get("units", "in"))
    if a.get("name"):  # a build_steps step
        st = {"tool": "profile_loft", "label": a["name"], "name": a["name"], "plane": "right",
              "corners": a["corners"], "anchor": st["anchor"], "stations": st["stations"],
              "units": a.get("units", "in")}
    print(json.dumps(st))
