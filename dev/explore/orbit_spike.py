"""Orbit (view rotation) spike on the newest scratch part: View.RotateCamera units and direction.
Camera only; geometry untouched. Camera restored at the end."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402


def angle_about_z(cam_a, cam_b) -> float:
    """Angle (deg) the eye moved around the target, seen from +Z."""
    a = math.atan2(cam_a[1] - cam_a[4], cam_a[0] - cam_a[3])
    b = math.atan2(cam_b[1] - cam_b[4], cam_b[0] - cam_b[3])
    return round(math.degrees(b - a), 3)


def run(app):
    doc = [d for d in items(app.Documents) if "se_mcp_scratch" in d.FullName.lower()
           and d.FullName.lower().endswith(".par")][-1]
    v = doc.Windows.Item(1).View
    cam0 = v.GetCamera()
    out = {"doc": doc.FullName, "cam0": [round(x, 4) for x in cam0[:9]]}
    try:
        v.ApplyNamedView("Iso")
        iso = v.GetCamera()
        tx, ty, tz = iso[3:6]
        v.RotateCamera(30, tx, ty, tz, 0, 0, 1)
        c1 = v.GetCamera()
        out["rotate_30_about_z_eye_angle_deg"] = angle_about_z(iso, c1)
        v.SetCamera(*iso)
        v.RotateCamera(math.radians(30), tx, ty, tz, 0, 0, 1)
        c2 = v.GetCamera()
        out["rotate_0.5236_about_z_eye_angle_deg"] = angle_about_z(iso, c2)
        out["target_unchanged"] = [round(a - b, 6) for a, b in zip(iso[3:6], c2[3:6])]
        out["dirty_after"] = safe(lambda: doc.Dirty)
    finally:
        v.SetCamera(*cam0)
        out["restored"] = True
    return out


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1))
    finally:
        w.stop()
