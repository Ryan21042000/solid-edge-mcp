"""Mirror spike 2: the user's workflow (2026-11-24) on a NEW scratch part, model centered on X = 0.
BOTTOM   = 600 x 400 x 18 at x -300..300, z 0..18
LEFT END = 18 x 400 x 700 at x -300..-282, z 18..718, notch 50 x 50 at its front-top
Mirror LEFT END about the Right plane (x = 0) with Detach Faces ON, Persist Mirror Associativity OFF
(MirrorCopies.AddSyncEx option 2), then Toggle Design/Construction (Models.ToggleToDesigns.Add), rename RIGHT END.
Expect RIGHT END at x 282..300, z 18..718, same volume, BOTTOM + LEFT END unchanged.
argv[1] = "body" (pass the Body as the mirror input) or "features" (pass LEFT END's features).
Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import sys
from pathlib import Path


import pythoncom  # noqa: E402

from solid_edge_mcp.se import design, part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
VT = pythoncom
MIRROR_DETACH = 2


def bodies(doc):
    out = {}
    for m in part._design_models(doc):
        mn, mx, vol = design._box_mm(m)
        out[m.BodyName] = {"vol": round(vol, 1), "min": [round(v, 3) for v in mn], "max": [round(v, 3) for v in mx]}
    return out


def constructions(doc):
    out = []
    for c in items(doc.Constructions):
        b = safe(lambda: c.Body)
        if b is not None:
            mn, mx = b.GetRange([0.0] * 3, [0.0] * 3)
            out.append({"name": safe(lambda: c.BodyName), "vol": round(b.Volume * 1e9, 1),
                        "min": [round(v * 1000, 3) for v in mn], "max": [round(v * 1000, 3) for v in mx]})
    return out


def add_sync_ex(model, objs, plane, option):
    ole = model.MirrorCopies._oleobj_
    dispid = ole.GetIDsOfNames("AddSyncEx")
    argtypes = ((VT.VT_I4, 1), (VT.VT_ARRAY | VT.VT_DISPATCH | VT.VT_BYREF, 1), (VT.VT_DISPATCH, 1),
                (VT.VT_I4, 1), (VT.VT_I4 | VT.VT_BYREF, 2), (VT.VT_ARRAY | VT.VT_DISPATCH | VT.VT_BYREF, 3))
    return ole.InvokeTypes(dispid, 0, pythoncom.DISPATCH_METHOD, (VT.VT_EMPTY, 0), argtypes,
                           len(objs), [o._oleobj_ for o in objs], plane._oleobj_, option, 0, [None] * 16)


def run(app):
    require_no_teamcenter_mode(app)
    how = sys.argv[1] if len(sys.argv) > 1 else "body"
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", f"mirror_spike2_{how}", ".par")))
    log = {"doc": doc.FullName, "input": how}
    design.add_panels(doc, [
        {"name": "BOTTOM", "x": -300, "y": 0, "z": 0, "width": 600, "depth": 400, "height": 18},
        {"name": "LEFT END", "x": -300, "y": 0, "z": 18, "width": 18, "depth": 400, "height": 700},
    ])
    p = part.sketch_rectangle(doc, "right", 0.0, 668.0, 50.0, 50.0, offset_mm=-300.0)
    part.extrude(doc, p["profile_id"], 18.0, "normal", "cut", cut_bodies=["LEFT END"])
    log["start"] = bodies(doc)
    src = part._model_named(doc, "LEFT END")
    plane, _ = part.resolve_plane(doc, "right", 0)
    if how == "body":
        objs = [src.Body]
    else:
        prints = {design._fingerprint(x.Body): x.BodyName for x in part._design_models(doc)}
        objs = [f for f in doc.DesignEdgebarFeatures if design._feature_owners(f, prints) == {"LEFT END"}]
        log["features"] = [safe(lambda: f.Name) for f in objs]
    n_con = doc.Constructions.Count
    try:
        r = add_sync_ex(src, objs, plane, MIRROR_DETACH)
        log["mirror"] = {"ok": True, "n": r[0] if isinstance(r, tuple) else repr(r)[:100]}
    except Exception as e:  # noqa: BLE001
        log["mirror"] = {"ok": False, "error": repr(e)[:400]}
        return log
    log["after_mirror"] = {"bodies": bodies(doc), "constructions": constructions(doc)}
    if doc.Constructions.Count <= n_con:
        log["toggle"] = "no new construction body"
        return log
    con = doc.Constructions.Item(doc.Constructions.Count)
    before = set(bodies(doc))
    for label, arg in (("Body", lambda: con.Body), ("ConstructionModel", lambda: con)):
        try:
            doc.Models.ToggleToDesigns.Add(1, [arg()])
            log["toggle"] = {"ok": True, "via": label}
            break
        except Exception as e:  # noqa: BLE001
            log[f"toggle_error_{label}"] = repr(e)[:300]
    after = bodies(doc)
    new = [n for n in after if n not in before]
    log["new_design_bodies"] = new
    if len(new) == 1:
        part._model_named(doc, new[0]).BodyName = "RIGHT END"
    log["final"] = {"bodies": bodies(doc), "constructions": constructions(doc)}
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
