"""Probe: the Steering Wheel's API equivalents on synchronous bodies (user 2026-12-01 "let's test how you can work
with the Steering wheel tool"). Arrow = Model.SyncLinearMove, plane = SyncPlanarMove, ring = SyncRotate; each has
bCopy (Ctrl-drag copy) and bDetach. Builds two boxes in a NEW part (CompanyPart) and reports box / volume / body count
after each move. Usage (server venv): python dev/explore/steering_wheel_probe.py"""
from __future__ import annotations

import asyncio
import json
import math

from solid_edge_mcp import server
from solid_edge_mcp.app import worker
from solid_edge_mcp.core.safety import quiet_alerts
from solid_edge_mcp.se import part
from solid_edge_mcp.se.design import _box_mm

EXTEND_TRIM, SELECT_SET = 0, 1


async def call(tool: str, **args):
    r = await server.mcp.call_tool(tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


def faces(m):
    fs = m.Body.Faces(1)
    return [fs.Item(i) for i in range(1, fs.Count + 1)]


def face_at(m, axis, side):
    """The flat face of body m on its min (side=-1) or max (+1) side along axis."""
    mn, mx, _ = _box_mm(m)
    target = mx[axis] if side > 0 else mn[axis]
    for f in faces(m):
        a, b = f.GetRange([0.0] * 3, [0.0] * 3)
        if abs(a[axis] - b[axis]) < 1e-9 and abs(a[axis] * 1000 - target) < 1e-4:
            return f
    raise RuntimeError("no face")


def state(doc):
    out = {}
    for i in range(1, doc.Models.Count + 1):
        m = doc.Models.Item(i)
        mn, mx, vol = _box_mm(m)
        out[m.BodyName] = {"min": [round(v, 2) for v in mn], "max": [round(v, 2) for v in mx], "vol": round(vol)}
    return out


def run_tests(doc_name: str):
    def fn(app):
        doc = next(d for d in app.Documents if d.Name == doc_name or d.FullName == doc_name)
        doc.SuspendLiveRules(True)
        model = lambda n: part._model_named(doc, n)  # noqa: E731
        res = {"start": state(doc)}

        def step(label, f):
            try:
                with quiet_alerts(app):
                    f()
                res[label] = state(doc)
            except Exception as e:  # noqa: BLE001
                res[label] = f"ERROR {e!r:.200}"

        # 1. arrow on a FACE: top face of A up 12 mm (18 -> 30 thick)
        step("1_linear_face_up12", lambda: model("A").SyncLinearMove(
            1, [face_at(model("A"), 2, +1)], EXTEND_TRIM, SELECT_SET, None, 0.0, 0.0, 0.0,
            0.0, 0.0, 1.0, None, 0.012, False, False))
        # 2. arrow on the whole BODY along a free direction (1,1,0): 100 mm
        k = 1 / math.sqrt(2)
        step("2_linear_body_diag100", lambda: model("B").SyncLinearMove(
            len(faces(model("B"))), faces(model("B")), EXTEND_TRIM, SELECT_SET, None, 0.0, 0.0, 0.0,
            k, k, 0.0, None, 0.100, False, False))
        # 3. plane tool: B in the XY plane, along X, 50 mm
        step("3_planar_body_x50", lambda: model("B").SyncPlanarMove(
            len(faces(model("B"))), faces(model("B")), EXTEND_TRIM, SELECT_SET, 0.0, 0.0, 1.0,
            None, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, None, 0.050, False, False))
        # 4. ring on the whole BODY: B 30 deg about a vertical axis through its centre
        def rot_b():
            mn, mx, _ = _box_mm(model("B"))
            cx, cy = (mn[0] + mx[0]) / 2000, (mn[1] + mx[1]) / 2000
            model("B").SyncRotate(len(faces(model("B"))), faces(model("B")), EXTEND_TRIM, SELECT_SET,
                                  None, cx, cy, 0.0, None, cx, cy, 1.0, math.radians(30), False, False)
        step("4_rotate_body_30", rot_b)
        # 5. ring on a FACE: tilt A's +X end face 10 deg about its bottom edge (axis along Y at x=max, z=min)
        def tilt_a():
            mn, mx, _ = _box_mm(model("A"))
            x, z = mx[0] / 1000, mn[2] / 1000
            model("A").SyncRotate(1, [face_at(model("A"), 0, +1)], EXTEND_TRIM, SELECT_SET,
                                  None, x, mn[1] / 1000, z, None, x, mx[1] / 1000, z, math.radians(10), False, False)
        step("5_rotate_face_10", tilt_a)
        # 6. Ctrl-drag copy: arrow with bCopy on body A, 300 mm along +Y
        step("6_linear_copy_y300", lambda: model("A").SyncLinearMove(
            len(faces(model("A"))), faces(model("A")), EXTEND_TRIM, SELECT_SET, None, 0.0, 0.0, 0.0,
            0.0, 1.0, 0.0, None, 0.300, True, False))
        return res
    return worker.run(fn)


async def main():
    doc = (await call("new_part", template=r"Company\CompanyPart.par", name="steering_probe"))["document"]
    print("part:", doc)
    await call("add_panels", document=doc, panels=[
        {"name": "A", "x": -300, "y": -200, "z": 0, "width": 600, "depth": 400, "height": 18},
        {"name": "B", "x": 400, "y": -100, "z": 0, "width": 200, "depth": 100, "height": 50}])
    print(json.dumps(await run_tests(doc), indent=1))


if __name__ == "__main__":
    worker.start()
    try:
        asyncio.run(main())
    finally:
        worker.stop()
