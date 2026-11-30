"""Edit-in-place spike 3 (Model.SyncLinearMove) on a NEW scratch part.
A = 600 x 18 x 700 at x 0..600; B = 500 x 18 x 700 at x 600..1100 (touching A, coplanar top/bottom/front/back).
 1) resize: move A's top face +50 along Z            -> expect A 750 tall, B unchanged
 2) move:   move ALL of A's faces -100 along X        -> expect A at x -100..500, B unchanged
 3) resize: move B's right face +25 along X           -> expect B 525 wide, A unchanged
Tries MovePrecedence select-set (1) first. Writes ONLY a new .par under C:\\SE_MCP_Scratch."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, unique_scratch_path  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
igQueryAll = 1
EXTEND_TRIM, SELECT_SET_PRECEDENCE = 0, 1


def bodies(doc):
    out = {}
    for m in items(doc.Models):
        b = safe(lambda: m.Body)
        if b is None:
            continue
        mn, mx = b.GetRange([0.0] * 3, [0.0] * 3)
        out[m.BodyName] = {"vol": round(b.Volume * 1e9, 1), "min": [round(v * 1000, 3) for v in mn],
                           "max": [round(v * 1000, 3) for v in mx]}
    return out


def model(doc, name):
    return next(m for m in items(doc.Models) if safe(lambda: m.BodyName) == name)


def faces(m):
    fs = m.Body.Faces(igQueryAll)
    return [fs.Item(i) for i in range(1, fs.Count + 1)]


def face_at(m, axis, value_m):
    """Planar face of the body whose range is flat on `axis` at `value_m`."""
    for f in faces(m):
        mn, mx = f.GetRange([0.0] * 3, [0.0] * 3)
        if abs(mn[axis] - mx[axis]) < 1e-9 and abs(mn[axis] - value_m) < 1e-7:
            return f
    raise RuntimeError(f"no face at axis {axis} = {value_m}")


def move(m, fs, direction, dist):
    m.SyncLinearMove(len(fs), fs, EXTEND_TRIM, SELECT_SET_PRECEDENCE, None, 0.0, 0.0, 0.0,
                     direction[0], direction[1], direction[2], None, dist, False, False)


def step(doc, label, fn, log):
    try:
        fn()
        log[label] = {"ok": True, "after": bodies(doc)}
    except Exception as e:  # noqa: BLE001
        log[label] = {"ok": False, "error": repr(e)[:300], "after": bodies(doc)}


def run(app):
    require_no_teamcenter_mode(app)
    doc = app.Documents.Add("SolidEdge.PartDocument", Company)
    with quiet_alerts(app):
        doc.SaveAs(str(unique_scratch_path("", "edit_spike3", ".par")))
    top = doc.RefPlanes.Item(1)
    log = {"doc": doc.FullName}
    doc.Models.AddBody(1, "A")
    doc.Models.AddBoxByTwoPoints(0, 0, 0, 0.6, 0.018, 0, 0, 0.7, top, 2, False, None, 0)
    doc.Models.AddBody(1, "B")
    doc.Models.AddBoxByTwoPoints(0.6, 0, 0, 1.1, 0.018, 0, 0, 0.7, top, 2, False, None, 0)
    log["start"] = bodies(doc)
    A, B = model(doc, "A"), model(doc, "B")
    log["A_faces"] = len(faces(A))

    step(doc, "1_resize_A_top_+50z", lambda: move(A, [face_at(A, 2, 0.7)], (0, 0, 1), 0.05), log)
    step(doc, "2_move_A_-100x", lambda: move(A, faces(A), (-1, 0, 0), 0.1), log)
    step(doc, "3_resize_B_right_+25x", lambda: move(B, [face_at(B, 0, 1.1)], (1, 0, 0), 0.025), log)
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
