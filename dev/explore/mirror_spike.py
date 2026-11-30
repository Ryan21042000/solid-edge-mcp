"""Mirror spike on a NEW scratch part (synchronous, multi-body).
LEFT SIDE = 18 x 400 x 700 box at x 0..18, with a 50 x 50 notch cut at its front-top corner (x 0..18, y 0..50, z 650..700).
Mirror plane = x 300 (parallel to Right plane).
 A) MirrorParts.AddByBodies(plane, 1, [LEFT body], RemoveOriginal=False) on LEFT's Model
 B) AddBody("RIGHT SIDE B") then MirrorCopies.AddSyncEx(features of LEFT, plane, Normal)
Expect mirrored copy at x 582..600, notch at the front-top. Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import sys
from pathlib import Path


import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"


def bodies(doc):
    out = {}
    for i, m in enumerate(items(doc.Models), 1):
        b = safe(lambda: m.Body)
        if b is None:
            out[f"#{i} (no body)"] = None
            continue
        mn, mx = b.GetRange([0.0] * 3, [0.0] * 3)
        out[f"#{i} {m.BodyName}"] = {"vol": round(b.Volume * 1e9, 1), "min": [round(v * 1000, 3) for v in mn],
                                     "max": [round(v * 1000, 3) for v in mx]}
    return out


def features_of(doc):
    out = []
    for f in items(doc.DesignEdgebarFeatures):
        out.append(f"{safe(lambda: f.Name)} type={safe(lambda: f.Type)}")
    return out


def step(doc, label, fn, log):
    try:
        r = fn()
        log[label] = {"ok": True, "ret": repr(r)[:200], "after": bodies(doc)}
    except Exception as e:  # noqa: BLE001
        log[label] = {"ok": False, "error": repr(e)[:400], "after": bodies(doc)}


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    if doc.ModelingMode != 1:
        doc.ModelingMode = 1
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "mirror_spike", ".par")))
    log = {"doc": doc.FullName}
    top, _ = part.resolve_plane(doc, "top", 0)
    x0 = -0.3 if (len(sys.argv) > 1 and sys.argv[1] in ("tag", "seed", "detach", "import", "import2", "import3", "ex2")) else 0.0  # centered layout for the tag test
    doc.Models.AddBody(1, "LEFT SIDE")
    doc.Models.AddBoxByTwoPoints(x0, 0, 0, x0 + 0.018, 0.4, 0, 0, 0.7, top, 2, False, None, 0)
    safe(lambda: setattr(doc.PMI, "ShowDimensions", False))
    # notch: rectangle on the Right plane (yz) at x=x0, cut through LEFT only, via the server's own helpers
    try:
        p = part.sketch_rectangle(doc, "right", 0.0, 650.0, 50.0, 50.0, offset_mm=x0 * 1000)
        log["sketch"] = {k: p[k] for k in p if k != "document"}
        log["notch"] = part.extrude(doc, p["profile_id"], 18.0, "normal", "cut", cut_bodies=["LEFT SIDE"])
    except Exception as e:  # noqa: BLE001
        log["notch_error"] = repr(e)[:400]
    log["start"] = bodies(doc)
    log["features"] = features_of(doc)
    plane = part._plane_at_world(doc, 0, 300.0)
    left = part._model_named(doc, "LEFT SIDE")

    feats = [f for f in items(doc.DesignEdgebarFeatures)][:2]  # Box_1, ExtrudedCutout_1

    def counts():
        return {"models": doc.Models.Count, "constructions": safe(lambda: doc.Constructions.Count),
                "mirrorparts": safe(lambda: left.MirrorParts.Count),
                "mirrorcopies": safe(lambda: left.MirrorCopies.Count)}

    log["counts0"] = counts()
    mode = sys.argv[1] if len(sys.argv) > 1 else "sync"
    if mode == "parts":
        step(doc, "A_MirrorParts.AddByBodies", lambda: left.MirrorParts.AddByBodies(plane, 1, [left.Body], False), log)
    elif mode == "sync":
        step(doc, "B1_AddSync", lambda: left.MirrorCopies.AddSync(len(feats), feats, plane, False), log)
    elif mode == "syncnew":
        doc.Models.AddBody(1, "RIGHT SIDE")
        step(doc, "B2_AddBody+AddSync", lambda: doc.Models.Item(1).MirrorCopies.AddSync(len(feats), feats, plane, False), log)
    elif mode == "synctrue":
        step(doc, "B4_AddSync_True", lambda: left.MirrorCopies.AddSync(len(feats), feats, plane, True), log)
    elif mode == "promote":
        step(doc, "C1_AddSync_True", lambda: left.MirrorCopies.AddSync(len(feats), feats, plane, True), log)
        con = doc.Constructions.Item(doc.Constructions.Count)
        cb = con.Body
        mn, mx = cb.GetRange([0.0] * 3, [0.0] * 3)
        log["construction"] = {"name": safe(lambda: con.BodyName), "vol": round(cb.Volume * 1e9, 1),
                               "min": [round(v * 1000, 3) for v in mn], "max": [round(v * 1000, 3) for v in mx],
                               "visible": safe(lambda: cb.Visible)}

        def promote():
            try:
                newm = doc.Models.AddByConstruction(cb)
                how = "Body"
            except Exception as e:  # noqa: BLE001
                log["promote_with_body_error"] = repr(e)[:300]
                newm = doc.Models.AddByConstruction(con)
                how = "ConstructionModel"
            log["promoted_via"] = how
            log["new_model_name_before"] = safe(lambda: newm.BodyName)
            newm.BodyName = "RIGHT SIDE"
            return newm

        step(doc, "C2_AddByConstruction", promote, log)
        log["constructions_after_promote"] = doc.Constructions.Count
        log["construction_visible_after"] = safe(lambda: doc.Constructions.Item(1).Body.Visible)

        def drop_construction():
            c = doc.Constructions.Item(1)
            c.Delete()

        step(doc, "C3_delete_construction", drop_construction, log)
        log["constructions_final"] = doc.Constructions.Count
    elif mode == "tag":
        # centered layout: move LEFT to x -300..-282 first, mirror about the default Right plane (x = 0)
        rp, _ = part.resolve_plane(doc, "right", 0)
        step(doc, "D1_AddSync_True", lambda: left.MirrorCopies.AddSync(len(feats), feats, rp, True), log)
        con = doc.Constructions.Item(doc.Constructions.Count)
        tag = con.Body.Tag
        log["tag"] = tag

        def promote():
            newm = doc.Models.AddBodyByTag(tag)
            log["new_model_name_before"] = safe(lambda: newm.BodyName)
            newm.BodyName = "RIGHT SIDE"
            return newm

        step(doc, "D2_AddBodyByTag", promote, log)
        log["constructions_after"] = doc.Constructions.Count
        log["construction_body_after"] = safe(lambda: doc.Constructions.Item(1).Body.Volume * 1e9, "gone")
    elif mode == "seed":
        rp, _ = part.resolve_plane(doc, "right", 0)
        doc.Models.AddBody(1, "RIGHT SIDE")
        # 2 mm seed cube fully inside the future mirror image (x 282..300, y 0..400, z 0..650 solid)
        doc.Models.AddBoxByTwoPoints(0.290, 0.2, 0, 0.292, 0.202, 0, 0, 0.002, part.resolve_plane(doc, "top", 300)[0],
                                     2, False, None, 0)
        log["after_seed"] = bodies(doc)
        right = part._model_named(doc, "RIGHT SIDE")
        right.ActivateBody()
        feats_left = [f for f in items(doc.DesignEdgebarFeatures)][:2]  # Box_1, ExtrudedCutout_1 (LEFT)
        log["mirrored_features"] = [safe(lambda: f.Name) for f in feats_left]
        step(doc, "E1_seed+AddSync_active", lambda: right.MirrorCopies.AddSync(len(feats_left), feats_left, rp, False), log)
        log["constructions_after"] = doc.Constructions.Count
    elif mode == "detach":
        rp, _ = part.resolve_plane(doc, "right", 0)
        step(doc, "F1_AddSync_normal", lambda: left.MirrorCopies.AddSync(len(feats), feats, rp, False), log)
        fs = left.Body.Faces(1)
        right_faces = []
        for i in range(1, fs.Count + 1):
            f = fs.Item(i)
            mn, _mx = f.GetRange([0.0] * 3, [0.0] * 3)
            if mn[0] > -1e-9:
                right_faces.append(f)
        log["right_face_count"] = len(right_faces)
        step(doc, "F2_Model.Detach", lambda: left.Detach(len(right_faces), right_faces), log)
        log["models_after"] = doc.Models.Count
        log["constructions_after"] = doc.Constructions.Count
    elif mode == "import":
        rp, _ = part.resolve_plane(doc, "right", 0)
        mc = None

        def g1():
            nonlocal mc
            mc = left.MirrorCopies.AddSync(len(feats), feats, rp, True)
            return mc

        step(doc, "G1_AddSync_detach", g1, log)
        con = doc.Constructions.Item(doc.Constructions.Count)
        xt = str(unique_scratch_path("", "mirror_body", ".x_t"))
        step(doc, "G2_SaveBody", lambda: con.SaveBody(xt), log)
        log["xt_exists"] = Path(xt).is_file()
        newm = None

        def g3():
            nonlocal newm
            newm = doc.Models.AddBodyFeature(xt)
            log["imported_name_before"] = safe(lambda: newm.BodyName)
            return newm

        step(doc, "G3_AddBodyFeature", g3, log)
        if newm is not None and safe(lambda: newm.BodyName) != "LEFT SIDE":
            step(doc, "G4_rename", lambda: setattr(newm, "BodyName", "RIGHT SIDE"), log)
        step(doc, "G5_delete_MirrorCopy", lambda: mc.Delete(), log)
        log["models_after"] = doc.Models.Count
        log["constructions_after"] = doc.Constructions.Count
    elif mode in ("import2", "import3"):
        rp, _ = part.resolve_plane(doc, "right", 0)
        mc = left.MirrorCopies.AddSync(len(feats), feats, rp, True)
        con = doc.Constructions.Item(doc.Constructions.Count)
        xt = str(unique_scratch_path("", "mirror_body", ".x_t"))
        con.SaveBody(xt)
        mc.Delete()
        log["after_cleanup"] = {"constructions": doc.Constructions.Count, "bodies": bodies(doc)}
        doc.Models.AddBody(1, "RIGHT SIDE")
        if mode == "import3":  # seed inside the future image, then make it active
            doc.Models.AddBoxByTwoPoints(0.290, 0.2, 0, 0.292, 0.202, 0, 0, 0.002,
                                         part.resolve_plane(doc, "top", 300)[0], 2, False, None, 0)
            part._model_named(doc, "RIGHT SIDE").ActivateBody()
        step(doc, f"H_{mode}_AddBodyFeature", lambda: doc.Models.AddBodyFeature(xt), log)
        log["models_after"] = doc.Models.Count
        log["constructions_after"] = doc.Constructions.Count
    elif mode == "ex2":
        # User's UI settings: Detach Faces ON, Persist Mirror Associativity OFF -> MirrorOptionDetach (2) only
        import win32com.client.dynamic as dyn
        rp, _ = part.resolve_plane(doc, "right", 0)
        opt = int(sys.argv[2]) if len(sys.argv) > 2 else 2
        mcs = dyn.Dispatch(left.MirrorCopies._oleobj_)
        n_out = VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)
        arr_out = VARIANT(pythoncom.VT_BYREF | pythoncom.VT_ARRAY | pythoncom.VT_VARIANT, [None])
        raw = [f._oleobj_ for f in feats]
        rp_raw = rp._oleobj_
        ole = left.MirrorCopies._oleobj_
        dispid = ole.GetIDsOfNames("AddSyncEx")
        VT = pythoncom
        argtypes = ((VT.VT_I4, 1), (VT.VT_ARRAY | VT.VT_DISPATCH | VT.VT_BYREF, 1), (VT.VT_DISPATCH, 1),
                    (VT.VT_I4, 1), (VT.VT_I4 | VT.VT_BYREF, 2), (VT.VT_ARRAY | VT.VT_DISPATCH | VT.VT_BYREF, 3))

        def it():
            r = ole.InvokeTypes(dispid, 0, pythoncom.DISPATCH_METHOD, (VT.VT_EMPTY, 0), argtypes,
                                len(raw), raw, rp_raw, opt, 0, [None] * 16)
            log["invoke_ret"] = repr(r)[:300]
            return r

        combos = {
            "invoketypes_seed16": it,
            "plainlists": lambda: mcs.AddSyncEx(len(feats), raw, rp_raw, opt, n_out, arr_out),
            "dispatch_byref_out": lambda: mcs.AddSyncEx(
                len(feats), VARIANT(pythoncom.VT_BYREF | pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, raw), rp_raw, opt,
                n_out, VARIANT(pythoncom.VT_BYREF | pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, [])),
            "variant_arrays": lambda: mcs.AddSyncEx(
                len(feats), VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, raw), rp_raw, opt, n_out,
                VARIANT(pythoncom.VT_BYREF | pythoncom.VT_ARRAY | pythoncom.VT_VARIANT, [])),
        }
        for k, fn in combos.items():
            step(doc, f"I_{k}_opt{opt}", fn, log)
            if log[f"I_{k}_opt{opt}"]["ok"]:
                break
        log["n_out"] = repr(n_out.value)[:200]
        log["models_after"] = doc.Models.Count
        log["constructions_after"] = doc.Constructions.Count
    elif mode == "syncex":
        opt = int(sys.argv[2]) if len(sys.argv) > 2 else 2
        step(doc, f"B3_AddSyncEx_opt{opt}",
             lambda: left.MirrorCopies.AddSyncEx(len(feats), feats, plane, opt, 0, [None]), log)
    log["counts1"] = counts()
    log["features_after"] = features_of(doc)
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
