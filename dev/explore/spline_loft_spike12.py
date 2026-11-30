"""Spike 12 (part in argv[1]): MODEL shell as MAIN loft + NOSE (spike 11: the full 29-section loft fails; the
nose sections are the trouble in multi-section lofts).
 1 MAIN  y -12.0 .. 13.9 (21 sections), 2-spline sections (S2), new body SHELL; fallback S4x.
 2 NOSE  y -13.97 .. -12.0 (9 sections) added INTO SHELL: one loft (S2, then S4x), else a chain of PAIR lofts.
No camera changes."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pythoncom  # noqa: E402
from win32com.client import VARIANT  # noqa: E402

from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402
from spline_loft_spike11 import profile  # noqa: E402

DATA = Path(__file__).resolve().parent / "step_sections" / "smooth_sections.json"
VT = pythoncom


def vol(doc, name):
    m = {safe(lambda: x.BodyName): x for x in part._design_models(doc)}.get(name)
    return round(m.Body.Volume * 1e9, 1) if m else None


def loft_into(app, doc, secs, mode, new_name=None, into=None):
    if into:
        part._model_named(doc, into).ActivateBody()
    else:
        doc.Models.AddBody(1, new_name)
    pl = [profile(doc, s, mode) for s in secs]
    if any(st != 0 for _, _, st in pl):
        return False, "bad profile"
    n = len(pl)
    before = vol(doc, into) if into else None
    err = None
    try:
        with quiet_alerts(app):
            doc.Models.AddLoftedProtrusion(
                n, VARIANT(VT.VT_ARRAY | VT.VT_DISPATCH, [p._oleobj_ for p, _, _ in pl]),
                VARIANT(VT.VT_ARRAY | VT.VT_I4, [48] * n),
                VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, [VARIANT(VT.VT_ARRAY | VT.VT_R8, list(o)) for _, o, _ in pl]),
                VARIANT(VT.VT_ARRAY | VT.VT_VARIANT, []), part.igRight, 44, 0.0, None, 44, 0.0, None, 44, 0.0, 44, 0.0)
    except Exception as e:  # noqa: BLE001
        err = repr(e)[:120]
    for p, _, _ in pl:
        safe(lambda: setattr(p, "Visible", False))
    after = vol(doc, into or new_name)
    ok = after is not None and (before is None or after > before + 1.0)
    return ok, err or (f"volume {before} -> {after}")


def run(app, path):
    doc = next(d for d in (app.Documents.Item(i) for i in range(1, app.Documents.Count + 1))
               if safe(lambda: d.FullName, "").lower() == path.lower())
    shell = json.loads(DATA.read_text())["shell"]
    main = [s for s in shell if s["c"] >= -12.0 - 1e-9]
    nose = [s for s in shell if s["c"] <= -12.0 + 1e-9]
    log = {}
    for mode in ("S2", "S4x"):
        ok, info = loft_into(app, doc, main, mode, new_name="SHELL")
        log[f"main_{mode}"] = {"ok": ok, "info": info}
        if ok:
            break
    if not log.get("main_S2", {}).get("ok") and not log.get("main_S4x", {}).get("ok"):
        return log
    log["main_volume"] = vol(doc, "SHELL")
    for mode in ("S2", "S4x"):
        ok, info = loft_into(app, doc, nose, mode, into="SHELL")
        log[f"nose_{mode}"] = {"ok": ok, "info": info}
        if ok:
            break
    else:
        pairs = {}
        for i in range(len(nose) - 1):
            ok, info = loft_into(app, doc, nose[i:i + 2], "S2", into="SHELL")
            pairs[f"{nose[i]['c']}->{nose[i + 1]['c']}"] = ok
        log["nose_pairs"] = pairs
    log["final_volume"] = vol(doc, "SHELL")
    m = part._model_named(doc, "SHELL")
    log["faces"] = safe(lambda: m.Body.Faces(1).Count, -1)
    log["box"] = part._body_info(m)
    with quiet_alerts(app):
        doc.Save()
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(lambda app: run(app, sys.argv[1]), retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()
