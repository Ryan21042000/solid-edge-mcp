"""Thin Wall spike (the user's most common way to make round hollow profiles) on a NEW scratch part.
POST  = solid D4" x 20" cylinder along Z -> thin wall 1/4" INSIDE, both end faces open -> tube D4 / D3.5
BOX   = 400 x 300 x 150 box             -> thin wall 12 mm INSIDE, top face open       -> open box
OTHER = 100 x 100 x 100 box next to BOX, must stay unchanged.
Model.Thinwalls.Add(ThicknessSide, thickness_m, OpenFaces). Side constants tried: igInside 4 / igOutside 5,
then igLeft 1 / igRight 2. Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path


from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
IN = 25.4


def vols(doc):
    return {n: round(v[2], 3) for n, v in design._all_boxes(doc).items()}


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "thinwall_spike", ".par")))
    log = {"doc": doc.FullName}
    part.add_body(doc, "POST")
    p = part.sketch_circle(doc, "top", 0, 0, 4 * IN)
    part.extrude(doc, p["profile_id"], 20 * IN, "normal", "add")
    design.add_panels(doc, [
        {"name": "BOX", "x": 200, "y": -150, "z": 0, "width": 400, "depth": 300, "height": 150},
        {"name": "OTHER", "x": 600, "y": -150, "z": 0, "width": 100, "depth": 100, "height": 100},
    ])
    log["start"] = vols(doc)

    def attempt(label, body, open_axis_vals, thick_mm, expected):
        m = part._model_named(doc, body)
        mn, mx, _ = design._box_mm(m)
        faces = []
        for axis, which in open_axis_vals:
            faces += design._faces_at(m, axis, mx[axis] if which == "max" else mn[axis])
        rec = {"open_faces": len(faces), "expected_mm3": round(expected, 3)}
        for side in (4, 5, 1, 2):
            before = vols(doc)
            try:
                with quiet_alerts(app):
                    tw = m.Thinwalls.Add(side, thick_mm / 1000, faces)
                after = vols(doc)
                rec[f"side{side}"] = {"ok": True, "vol_after": after[body],
                                      "others_changed": [n for n in after if n != body and abs(after[n] - before[n]) > .01],
                                      "box_after": [round(v, 3) for v in design._box_mm(m)[0] + design._box_mm(m)[1]]}
                if abs(after[body] - expected) < 1.0:
                    rec["match"] = side
                    break
                tw.Delete()  # wrong side: undo and try the next constant
                rec[f"side{side}"]["undone_vol"] = vols(doc)[body]
            except Exception as e:  # noqa: BLE001
                rec[f"side{side}"] = {"ok": False, "error": repr(e)[:250]}
        log[label] = rec

    import pythoncom
    from win32com.client import VARIANT

    def marshal_probe():
        """Which way of passing OpenFaces works? BOX, 12 mm, top open."""
        m = part._model_named(doc, "BOX")
        mn, mx, _ = design._box_mm(m)
        faces = design._faces_at(m, 2, mx[2])
        res = {}
        variants = {
            "no_open_faces": lambda: m.Thinwalls.Add(4, 0.012),
            "VT_ARRAY|VT_DISPATCH": lambda: m.Thinwalls.Add(4, 0.012, VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH,
                                                                               [f._oleobj_ for f in faces])),
            "VT_ARRAY|VT_DISPATCH + 0 unique": lambda: m.Thinwalls.Add(
                4, 0.012, VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, [f._oleobj_ for f in faces]), 0),
            "single face object": lambda: m.Thinwalls.Add(4, 0.012, faces[0]),
        }
        for k, fn in variants.items():
            before = vols(doc)["BOX"]
            try:
                with quiet_alerts(app):
                    tw = fn()
                after = vols(doc)["BOX"]
                res[k] = {"ok": True, "vol": after, "changed": round(after - before, 3)}
                if k != "no_open_faces" and abs(after - (400 * 300 * 150 - 376 * 276 * 138)) < 1:
                    res["winner"] = k
                    break
                safe_del = getattr(tw, "Delete", None)
                if safe_del:
                    safe_del()
            except Exception as e:  # noqa: BLE001
                res[k] = {"ok": False, "error": repr(e)[:200]}
        return res

    if len(sys.argv) > 1 and sys.argv[1] == "marshal":
        log["marshal"] = marshal_probe()
        with quiet_alerts(app):
            doc.Save()
        return log
    tube = math.pi / 4 * ((4 * IN) ** 2 - (3.5 * IN) ** 2) * 20 * IN
    attempt("POST_quarter_inch_ends_open", "POST", [(2, "min"), (2, "max")], 0.25 * IN, tube)
    box = 400 * 300 * 150 - 376 * 276 * 138
    attempt("BOX_12mm_top_open", "BOX", [(2, "max")], 12, box)
    log["final"] = vols(doc)
    with quiet_alerts(app):
        doc.Save()
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()
