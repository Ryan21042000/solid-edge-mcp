"""Tailored-panel shell build (MODEL V15 learning test). NEVER Recompute.
  --stage surfaces <surfaces.json> [--name N]   NEW scratch part: BlueSurf panels FIRST (fresh part, G35), then the
                                                CAVITY = box minus the side below / behind every panel surface
  --stage combine --doc <part>                  SHELL = BLANK - CAVITY (Subtracts, body option 1), hide the
                                                cavity + construction geometry, rename BLANK -> SHELL
surfaces.json = {"P": {...}, "WR": {...}, "WL": {...}, "B": {...}} (surf_lib.blue_skin format, mm).
Subtract direction (bool_spike): 1 removes the side the face normal points to, 2 the other side."""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import surf_lib  # noqa: E402
from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.se import document as se_doc  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, require_scratch, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
ARGS = sys.argv[1:]
arg = lambda k, d=None: ARGS[ARGS.index(k) + 1] if k in ARGS else d  # noqa: E731
IN = 25.4
# cavity box (in): x +-11.4, y -12.8..12.8, z 14.0..33.5
BOX = {"x": -11.4 * IN, "y": -12.8 * IN, "z": 14.0 * IN, "width": 22.8 * IN, "depth": 25.6 * IN, "height": 19.5 * IN}
# which side of each panel surface is REMOVED from the box: (axis, sign) of the removed side's direction
REMOVE = {"P": (2, -1), "WR": (2, -1), "WL": (2, -1), "B": (1, +1)}


def mid_normal(cm) -> tuple[list, list]:
    f = cm.Body.Faces(1).Item(1)
    rng = f.GetParamRange([0.0] * 2, [0.0] * 2)
    mid = [(rng[0][0] + rng[1][0]) / 2, (rng[0][1] + rng[1][1]) / 2]
    pt = f.GetPointAtParam(1, mid, [0.0] * 3)
    nm = f.GetNormal(1, mid, [0.0] * 3)
    pt = pt[-1] if isinstance(pt[0], (tuple, list)) else pt
    nm = nm[-1] if isinstance(nm[0], (tuple, list)) else nm
    return [round(v * 1000, 1) for v in pt], [round(v, 3) for v in nm]


def stage_surfaces(app):
    require_no_teamcenter_mode(app)
    surfs = json.loads(Path(arg("--stage-file")).read_text())
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    safe(lambda: doc.SuspendLiveRules(True))
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", arg("--name", "MODEL V15"), ".par")))
    log: dict = {"doc": doc.FullName, "surfaces": {}}
    cms = {}
    for key in ("P", "WR", "WL", "B"):
        try:
            f, cm, area = surf_lib.blue_skin(app, doc, surfs[key])
            cms[key] = cm
            pt, nm = mid_normal(cm)
            log["surfaces"][key] = {"area_mm2": round(area), "mid_point_mm": pt, "mid_normal": nm}
        except Exception as e:  # noqa: BLE001
            log["surfaces"][key] = {"error": repr(e)[:200],
                                    "where": [ln for ln in traceback.format_exc().splitlines() if "surf_" in ln][-3:]}
            log["stopped"] = key
    log["diag"] = surf_lib.DIAG
    if "stopped" not in log:
        design.add_panels(doc, [{"name": "CAVITY", **BOX}])
        m = part._model_named(doc, "CAVITY")
        log["box_mm3"] = round(m.Body.Volume * 1e9)
        log["subtracts"] = {}
        for key in ("P", "WR", "WL", "B"):
            axis, sign = REMOVE[key]
            n = log["surfaces"][key]["mid_normal"]
            d = 1 if n[axis] * sign > 0 else 2
            try:
                with quiet_alerts(app):
                    m.Subtracts.Add(1, [m.Body], 1, [cms[key].Body], [d], 0, 0)
                log["subtracts"][key] = {"dir": d, "cavity_mm3": round(m.Body.Volume * 1e9)}
            except Exception as e:  # noqa: BLE001
                log["subtracts"][key] = {"dir": d, "error": repr(e)[:160]}
                break
        for cm in cms.values():
            safe(lambda: setattr(cm.Body, "Visible", False))
    se_doc.fit_view(doc)
    with quiet_alerts(app):
        doc.Save()
    return log


def stage_cavity(app):
    """Subtract panel surfaces from CAVITY, each construction re-fetched FRESH by its index (--map "WR=12,B=26"):
    construction handles held across other operations went stale (E_NOINTERFACE on the subtract)."""
    require_no_teamcenter_mode(app)
    doc = next(d for d in app.Documents if d.FullName.lower() == arg("--doc").lower())
    require_scratch(app, doc, action="modify", tool="v15_build")
    log = {}
    for pair in arg("--map").split(","):
        key, idx = pair.split("=")
        cm = doc.Constructions.Item(int(idx))
        pt, nm = mid_normal(cm)
        axis, sign = REMOVE[key]
        d = 1 if nm[axis] * sign > 0 else 2
        m = part._model_named(doc, "CAVITY")
        try:
            with quiet_alerts(app):
                m.Subtracts.Add(1, [m.Body], 1, [cm.Body], [d], 0, 0)
            log[key] = {"dir": d, "normal": nm, "cavity_mm3": round(part._model_named(doc, "CAVITY").Body.Volume * 1e9)}
        except Exception as e:  # noqa: BLE001
            log[key] = {"dir": d, "normal": nm, "error": repr(e)[:120]}
            break
        safe(lambda: setattr(cm.Body, "Visible", False))
    with quiet_alerts(app):
        doc.Save()
    return log


def stage_combine(app):
    require_no_teamcenter_mode(app)
    doc = next(d for d in app.Documents if d.FullName.lower() == arg("--doc").lower())
    require_scratch(app, doc, action="modify", tool="v15_build")
    blank, cav = part._model_named(doc, "BLANK"), part._model_named(doc, "CAVITY")
    log = {"before": surf_lib.bodies(doc)}
    with quiet_alerts(app):
        blank.Subtracts.Add(1, [blank.Body], 1, [cav.Body], [0], 1, 0)
    log["after"] = surf_lib.bodies(doc)
    safe(lambda: setattr(cav.Body, "Visible", False))
    cons = doc.Constructions
    for i in range(1, cons.Count + 1):
        c = cons.Item(i)
        safe(lambda: setattr(c, "Visible", False))
        safe(lambda: setattr(c.Body, "Visible", False))
    for coll in ("KeyPointCurves", "BlueSurfs"):
        col = safe(lambda: getattr(cons, coll))
        if col is not None:
            for i in range(1, col.Count + 1):
                safe(lambda: setattr(col.Item(i), "Visible", False))
    safe(lambda: setattr(blank, "BodyName", "SHELL"))
    log["renamed"] = safe(lambda: blank.BodyName)
    with quiet_alerts(app):
        doc.Save()
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        fn = {"surfaces": stage_surfaces, "cavity": stage_cavity, "combine": stage_combine}[arg("--stage")]
        print(json.dumps(w.submit(fn, retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()
