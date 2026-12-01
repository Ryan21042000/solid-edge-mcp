"""Probe 2 (user 2026-12-01, offline): the Steering Wheel options not covered by steering_wheel_probe.py -
connected-face modes (extend/trim 0, tip 1, lift 2), bDetach, move up to a keypoint (ExtentKeyPtObj), moving a
hole by its cylinder face. New scratch part (CompanyPart), closed at the end.
Usage (server venv): python dev/explore/steering_wheel_probe2.py"""
from __future__ import annotations

import asyncio
import json

from solid_edge_mcp import server
from solid_edge_mcp.app import worker
from solid_edge_mcp.core.safety import quiet_alerts
from solid_edge_mcp.se import part
from solid_edge_mcp.se.design import _box_mm

SELECT_SET = 1


async def call(tool: str, **args):
    r = await server.mcp.call_tool(tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    out = json.loads(texts[-1]) if texts else None
    if r.is_error if hasattr(r, "is_error") else False:
        print("TOOL ERROR", tool, texts)
    return out


def faces(m):
    fs = m.Body.Faces(1)
    return [fs.Item(i) for i in range(1, fs.Count + 1)]


def rng(f):
    a, b = f.GetRange([0.0] * 3, [0.0] * 3)
    return [round(v * 1000, 2) for v in a], [round(v * 1000, 2) for v in b]


def flat_face(m, axis, value_mm, zmin=None):
    for f in faces(m):
        a, b = rng(f)
        if abs(a[axis] - b[axis]) < 1e-3 and abs(a[axis] - value_mm) < 1e-2 and (zmin is None or a[2] >= zmin - 1e-2):
            return f
    raise RuntimeError(f"no flat face at axis {axis} = {value_mm}")


def summary(m):
    mn, mx, vol = _box_mm(m)
    return {"min": [round(v, 2) for v in mn], "max": [round(v, 2) for v in mx], "vol": round(vol),
            "faces": m.Body.Faces(1).Count}


def vertex_xyz(v):
    for call_ in (lambda: v.GetPointData([0.0] * 3), lambda: v.GetPointData()):
        try:
            p = call_()
            p = p[-1] if isinstance(p, tuple) and len(p) and isinstance(p[-1], (list, tuple)) else p
            return [round(c * 1000, 2) for c in p]
        except Exception:  # noqa: BLE001
            pass
    return None


def run_tests(doc_name: str):
    def fn(app):
        doc = next(d for d in app.Documents if d.Name == doc_name or d.FullName == doc_name)
        doc.SuspendLiveRules(True)
        model = lambda n: part._model_named(doc, n)  # noqa: E731
        res = {}

        def step(label, f, show):
            try:
                with quiet_alerts(app):
                    extra = f()
                res[label] = {n: summary(model(n)) for n in show}
                if extra:
                    res[label]["extra"] = extra
            except Exception as e:  # noqa: BLE001
                res[label] = f"ERROR {e!r:.220}"

        res["start"] = {n: summary(model(n)) for n in ("A", "B", "L0", "L1", "L2", "L3")}

        # 1. connected-face modes: riser's +X face (x=50, above z=20) of each L body, +30 mm along X
        for name, mode, detach in (("L0", 0, False), ("L1", 1, False), ("L2", 2, False)):
            step(f"1_{name}_mode{mode}_detach{detach}", lambda name=name, mode=mode, detach=detach:
                 model(name).SyncLinearMove(1, [flat_face(model(name), 0, 50.0, zmin=20.0)], mode, SELECT_SET, None,
                                            0.0, 0.0, 0.0, 1.0, 0.0, 0.0, None, 0.030, False, detach), [name])

        # 2. keypoint extent: B's -X face (x=400) moved along -X up to a vertex of A (x=300)
        def to_keypoint():
            a = model("A").Body
            vs = a.Vertices
            pick, info = None, []
            for i in range(1, vs.Count + 1):
                xyz = vertex_xyz(vs.Item(i))
                info.append(xyz)
                if xyz and abs(xyz[0] - 300) < 1e-2 and pick is None:
                    pick = vs.Item(i)
            if pick is None:
                return {"vertices": info, "note": "no vertex at x=300 found"}
            start = None
            bv = model("B").Body.Vertices
            for i in range(1, bv.Count + 1):
                xyz = vertex_xyz(bv.Item(i))
                if xyz and abs(xyz[0] - 400) < 1e-2:
                    start = bv.Item(i); break
            model("B").SyncLinearMove(1, [flat_face(model("B"), 0, 400.0)], 0, SELECT_SET, start, 0.4, -0.1, 0.0,
                                      -1.0, 0.0, 0.0, pick, 0.0, False, False)
            return {"A_vertices": info, "start_found": start is not None}
        step("2_B_left_face_to_A_vertex", to_keypoint, ["B"])

        # 3. hole: move A's hole (cylinder face, d35 at 0,0) 100 mm along +X
        def move_hole():
            cyl = [f for f in faces(model("A")) if (lambda r: abs(r[0][2]) < 1e-2 and abs(r[1][2] - 18) < 1e-2
                                                       and 0 < r[1][0] - r[0][0] < 40 and 0 < r[1][1] - r[0][1] < 40)(rng(f))]
            before = [rng(f) for f in cyl]
            model("A").SyncLinearMove(len(cyl), cyl, 0, SELECT_SET, None, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, None,
                                      0.100, False, False)
            after = [rng(f) for f in faces(model("A")) if (lambda r: abs(r[0][2]) < 1e-2 and abs(r[1][2] - 18) < 1e-2
                                                           and 0 < r[1][0] - r[0][0] < 40 and 0 < r[1][1] - r[0][1] < 40)(rng(f))]
            return {"hole_faces": len(cyl), "before": before, "after": after}
        step("3_A_hole_plus_x100", move_hole, ["A"])
        return res
    return worker.run(fn)


async def main():
    r = await call("new_part", template=r"Company\CompanyPart.par", name="steering_probe2")
    doc = r["document"]
    print("part:", doc, "environment:", r.get("environment"))
    panels = [{"name": "A", "x": -300, "y": -200, "z": 0, "width": 600, "depth": 400, "height": 18},
              {"name": "B", "x": 400, "y": -100, "z": 0, "width": 200, "depth": 100, "height": 50}]
    for i in range(4):  # L bodies: base 200 x 100 x 20 + riser 50 wide, 80 high (added below)
        panels.append({"name": f"L{i}", "x": 0, "y": 300 + 150 * i, "z": 0, "width": 200, "depth": 100, "height": 20})
    await call("add_panels", document=doc, panels=panels)
    for i in range(4):
        p = await call("sketch_rectangle", document=doc, plane="top", x=0, y=300 + 150 * i, width=50, height=100,
                       offset=20)
        await call("extrude", document=doc, profile_id=p["profile_id"], distance=80, mode="add", body=f"L{i}")
    h = await call("sketch_circle", document=doc, plane="top", cx=0, cy=0, diameter=35, offset=18)
    await call("extrude", document=doc, profile_id=h["profile_id"], mode="cut", through_all=True,
               direction="reverse", cut_bodies=["A"])
    print(json.dumps(await run_tests(doc), indent=None).replace('}, "', '},\n "'))
    print("close:", await call("close_scratch", document=doc))


if __name__ == "__main__":
    worker.start()
    try:
        asyncio.run(main())
    finally:
        worker.stop()
