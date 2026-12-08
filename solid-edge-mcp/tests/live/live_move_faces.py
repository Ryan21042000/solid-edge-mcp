"""Live test (0.7.0): move_faces = the Steering Wheel (gotchas G48). Face move, body move, body turn, face tilt,
copy, a hole moved through the user's selection, a selected body turned, connected='tip', and refusals.
Online (unsaved new part) or offline (scratch; closed at the end).
Usage: .venv\\Scripts\\python.exe tests\\live\\live_move_faces.py"""
from __future__ import annotations

import asyncio
import json
import time

from solid_edge_mcp import server
from _templates import tc_part_template  # noqa: E402

results: list[tuple[str, bool, str]] = []


async def call(tool: str, **args):
    r = await server.mcp.call_tool(tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


async def refused(tool: str, **args) -> str:
    try:
        await call(tool, **args)
        return ""
    except Exception as e:  # noqa: BLE001  (in-process: ToolError)
        return str(e)


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


def com(doc_name: str, fn):
    def job(app):
        doc = next(d for d in app.Documents if d.FullName == doc_name or d.Name == doc_name)
        return fn(doc)
    return server.worker.run(job)


def near(a, b, tol=0.02):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def select_hole(doc):
    """Select A's hole wall (a cylinder face: x AND y extent < 40 mm, spans the 30 mm thickness)."""
    m = next(doc.Models.Item(i) for i in range(1, doc.Models.Count + 1) if doc.Models.Item(i).BodyName == "A")
    fs = m.Body.Faces(1)
    ss = doc.SelectSet
    ss.RemoveAll()
    for i in range(1, fs.Count + 1):
        a, b = fs.Item(i).GetRange([0.0] * 3, [0.0] * 3)
        w, d = (b[0] - a[0]) * 1000, (b[1] - a[1]) * 1000
        if 0 < w < 40 and 0 < d < 40:
            ss.Add(fs.Item(i))
    return ss.Count


def select_body(name):
    def fn(doc):
        ss = doc.SelectSet
        ss.RemoveAll()
        ss.Add(next(doc.Models.Item(i) for i in range(1, doc.Models.Count + 1) if doc.Models.Item(i).BodyName == name))
        return ss.Count
    return fn


async def main() -> None:
    r = await call("new_part", template=tc_part_template(), name="move_faces_test")
    doc, env = r["document"], r.get("environment")
    print("part:", doc, env)
    await call("build_steps", document=doc, check=False, steps=[
        {"tool": "add_panels", "panels": [
            {"name": "A", "x": -300, "y": -200, "z": 0, "width": 600, "depth": 400, "height": 18},
            {"name": "B", "x": 400, "y": -100, "z": 0, "width": 200, "depth": 100, "height": 50},
            {"name": "L", "x": 0, "y": 300, "z": 0, "width": 200, "depth": 100, "height": 20}]},
        {"tool": "sketch_rectangle", "plane": "top", "x": 0, "y": 300, "width": 50, "height": 100, "offset": 20},
        {"tool": "extrude", "profile_id": "$2.profile_id", "distance": 80, "mode": "add", "body": "L"},
        {"tool": "sketch_circle", "plane": "top", "cx": 0, "cy": 0, "diameter": 35, "offset": 18},
        {"tool": "extrude", "profile_id": "$4.profile_id", "mode": "cut", "through_all": True,
         "direction": "reverse", "cut_bodies": ["A"]}])

    t = time.perf_counter()
    o = await call("move_faces", document=doc, body="A", side="top", direction=[0, 0, 1], distance=12)
    check("1 face: A top +12 -> 30 thick", o["check"] == "ok" and abs(o["after"]["size"][2] - 30) < 0.01,
          f"{o['after']['size']} {time.perf_counter() - t:.2f} s")

    o = await call("move_faces", document=doc, body="B", whole_body=True, direction=[1, 1, 0], distance=100)
    check("2 whole body: B 100 mm diagonal, check ok", o["check"] == "ok" and near(o["after"]["min"], [470.71, -29.29, 0]),
          str(o["after"]["min"]))

    o = await call("move_faces", document=doc, body="B", whole_body=True, angle=30, axis="z")
    sz = o["after"]["size"]
    check("3 turn: B 30 deg about its vertical centre axis -> 223.21 x 186.60",
          o["check"] == "ok" and near(sz[:2], [223.21, 186.60]), str(sz))

    o = await call("move_faces", document=doc, body="A", side="+x", angle=10,
                   axis_start=[300, -200, 0], axis_end=[300, 200, 0])
    check("4 tilt: A +x end 10 deg about its bottom edge (top leans out 5.29)",
          o["check"] == "ok" and abs(o["after"]["max"][0] - 305.29) < 0.02 and abs(o["volume_change_mm3"] - 31740) < 50,
          f"max x {o['after']['max'][0]}, dV {o['volume_change_mm3']}")

    o = await call("move_faces", document=doc, body="B", whole_body=True, direction=[0, 1, 0], distance=300,
                   copy_name="B COPY")
    check("5 copy: B -> 'B COPY' 300 along +Y, source unchanged", o["check"] == "ok" and o["copy"]["name"] == "B COPY"
          and abs(o["copy"]["min"][1] - o["before"]["min"][1] - 300) < 0.02, json.dumps(o["copy"]["min"]))

    n = await com(doc, select_hole)
    o = await call("move_faces", document=doc, use_selection=True, direction=[1, 0, 0], distance=100)
    hole_ok = o["check"] == "ok" and o["faces"].startswith("selection (1") and abs(o.get("volume_change_mm3") or 0) < 1
    check("6 selection: the hole moved +100 X, panel volume same", hole_ok and n == 1,
          f"selected {n}, {o['faces']}, dV {o.get('volume_change_mm3')}, check {o['check']}")

    await com(doc, lambda d: d.SelectSet.RemoveAll())
    o = await call("move_faces", document=doc, body="A", at=[100, 0, 15], direction=[1, 0, 0], distance=100)
    f2 = await com(doc, lambda d: next(
        sorted(tuple(round(v * 1000, 1) for v in sum(map(list, f.GetRange([0.0] * 3, [0.0] * 3)), []))
               for f in [m.Body.Faces(1).Item(i) for i in range(1, m.Body.Faces(1).Count + 1)]
               if 0 < (f.GetRange([0.0] * 3, [0.0] * 3)[1][0] - f.GetRange([0.0] * 3, [0.0] * 3)[0][0]) * 1000 < 40)
        for m in [d.Models.Item(i) for i in range(1, d.Models.Count + 1)] if m.BodyName == "A"))
    check("6b at=[100,0,15] (on the hole's axis): hole moved +100 X without a selection, panel volume same",
          o["check"] == "ok" and o["face_count"] >= 1 and abs(o.get("volume_change_mm3") or 0) < 1
          and abs((f2[0][0] + f2[0][3]) / 2 - 200) < 0.1, f"{o['faces']}, hole x {f2[0][0]}..{f2[0][3]}, dV {o.get('volume_change_mm3')}")
    e0 = await refused("move_faces", document=doc, body="A", side="top", at=[0, 0, 0], direction=[0, 0, 1], distance=5)
    check("6c refused: side + at together", bool(e0), e0[:80])

    await com(doc, select_body("L"))
    o = await call("move_faces", document=doc, use_selection=True, angle=90, axis="z")
    check("7 selection: whole body L turned 90 (200 x 100 -> 100 x 200)",
          o["check"] == "ok" and o["faces"] == "selection (whole body)" and near(o["after"]["size"][:2], [100, 200]),
          str(o["after"]["size"]))
    await com(doc, lambda d: d.SelectSet.RemoveAll())

    o = await call("move_faces", document=doc, body="A", side="-x", direction=[-1, 0, 0], distance=20, connected="tip")
    check("8 connected='tip' on a square side works", o["check"] == "ok" and o["connected"] == "tip",
          str(o["after"]["min"]))

    e1 = await refused("move_faces", document=doc, body="A", side="top", direction=[0, 0, 1], distance=5, angle=5,
                       axis="z")
    e2 = await refused("move_faces", document=doc, body="A", side="top", direction=[0, 0, 1], distance=5,
                       copy_name="X")
    e3 = await refused("move_faces", document=doc, use_selection=True, direction=[0, 0, 1], distance=5)
    e4 = await refused("move_faces", document=doc, body="A", side="top", direction=[0, 0, 1], distance=5,
                       connected="detach")
    check("9 refusals: move+rotate, copy of a face, empty selection, connected='detach'",
          all([e1, e2, e3, e4]), " / ".join(x[:60] for x in (e1, e2, e3, e4)))

    d = await call("check_design", document=doc)
    check("10 check_design runs after the moves", "envelope" in d, f"overlaps {len(d.get('overlaps', []))}")

    if env == "offline":
        await call("close_scratch", document=doc)
    passed = sum(ok for _, ok, _ in results)
    print(f"\n{passed}/{len(results)} passed" + ("" if env == "offline" else "  (online: close the part without saving)"))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
