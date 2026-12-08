"""Live test (0.9.0): replace_face = extend / trim a face up to another face or a plane (gotchas G49).
Online (unsaved new part) or offline (scratch; closed at the end).
Usage: .venv\\Scripts\\python.exe tests\\live\\live_replace_face.py"""
from __future__ import annotations

import asyncio
import json
import math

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
    except Exception as e:  # noqa: BLE001
        return str(e)


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


def near(a, b, tol=0.02):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


async def main() -> None:
    r = await call("new_part", template=tc_part_template(), name="replace_face_test")
    doc, env = r["document"], r.get("environment")
    print("part:", doc, env)
    await call("add_panels", document=doc, panels=[
        {"name": "A", "x": 0, "y": 0, "z": 0, "width": 500, "depth": 300, "height": 18},
        {"name": "B", "x": 600, "y": -50, "z": -100, "width": 18, "depth": 400, "height": 400},
        {"name": "C", "x": 0, "y": 500, "z": 0, "width": 500, "depth": 300, "height": 18},
        {"name": "W", "x": 650, "y": 450, "z": -100, "width": 100, "depth": 400, "height": 400},
        {"name": "D", "x": 0, "y": 1000, "z": 0, "width": 500, "depth": 300, "height": 18},
        {"name": "POST", "x": 600, "y": 1100, "z": 0, "width": 50, "depth": 50, "height": 18},
        {"name": "E", "x": 0, "y": 1500, "z": 0, "width": 500, "depth": 300, "height": 18},
        {"name": "T", "x": 0, "y": -50, "z": 300, "width": 500, "depth": 400, "height": 18}])
    await call("move_faces", document=doc, body="W", side="-x", angle=-15,
               axis_start=[650, 450, -100], axis_end=[650, 850, -100])   # -x face leans to -x going up

    o = await call("replace_face", document=doc, body="A", side="+x", to_body="B", to_side="-x")
    check("1 A +x up to B's -x face: 500 -> 600 long, volume exact",
          o["check"] == "ok" and near(o["after"]["max"], [600, 300, 18]) and abs(o["volume_change_mm3"] - 540000) < 1,
          f"{o['after']['size']} dV {o['volume_change_mm3']}")

    o = await call("replace_face", document=doc, body="C", side="+x", to_body="W", to_at=[630, 650, 100])
    t = math.tan(math.radians(15))
    exp = 300 * 18 * ((650 - 100 * t) + (650 - 118 * t)) / 2
    check("2 C +x up to W's TILTED face (picked by at): slanted end, volume exact",
          o["check"] == "ok" and abs(o["after"]["volume_mm3"] - exp) < 1,
          f"max x {o['after']['max'][0]}, vol {o['after']['volume_mm3']} exp {exp:.2f}")

    o = await call("replace_face", document=doc, body="D", side="+x", to_body="POST", to_side="-x")
    check("3 D (300 deep) up to a 50 mm POST face: full depth extends to 600",
          o["check"] == "ok" and near(o["after"]["max"], [600, 1300, 18]), str(o["after"]["max"]))

    o = await call("replace_face", document=doc, body="E", side="+x", to_plane="right", to_offset=700)
    check("4 E +x up to the Right plane offset 700", o["check"] == "ok" and abs(o["after"]["max"][0] - 700) < 0.02,
          str(o["after"]["max"]))

    o = await call("replace_face", document=doc, body="E", side="+x", to_plane="right", to_offset=400)
    check("5 trim: E +x back to x 400 (plane behind the face)",
          o["check"] == "ok" and abs(o["after"]["max"][0] - 400) < 0.02, str(o["after"]["max"]))

    o = await call("replace_face", document=doc, body="E", at=[0, 1650, 9], to_plane="right", to_offset=-100,
                   units="mm")
    check("6 at=: E's -x face (point on it) out to x -100", o["check"] == "ok" and abs(o["after"]["min"][0] + 100) < 0.02,
          str(o["after"]["min"]))

    o = await call("replace_face", document=doc, body="A", side="top", to_body="T", to_side="bottom")
    check("7 A top up to T's underside: 18 -> 300 tall", o["check"] == "ok" and abs(o["after"]["max"][2] - 300) < 0.02,
          str(o["after"]["size"]))

    o = await call("move_faces", document=doc, body="B", whole_body=True, direction=[1, 0, 0], distance=50)
    check("8 no link: moving B +50 afterwards leaves A alone", o["check"] == "ok" and o["other_bodies_changed"] == [],
          str(o["other_bodies_changed"]))

    e1 = await refused("replace_face", document=doc, body="A", side="+x")
    e2 = await refused("replace_face", document=doc, body="A", side="+x", to_body="B", to_side="-x", to_plane="top")
    e3 = await refused("replace_face", document=doc, body="A", side="+x", at=[1, 1, 1], to_body="B", to_side="-x")
    e4 = await refused("replace_face", document=doc, body="A", side="+x", to_plane="top", to_side="-x")
    check("9 refusals: no target, two targets, side + at, to_side with to_plane", all([e1, e2, e3, e4]),
          " / ".join(x[:50] for x in (e1, e2, e3, e4)))

    try:
        o = await call("replace_face", document=doc, body="D", side="+x", to_plane="top", to_offset=500)
        info = f"check {o['check']}, others {o['other_bodies_changed']}"
        ok = o["other_bodies_changed"] == []
    except Exception as e:  # noqa: BLE001
        info, ok = f"refused: {str(e)[:120]}", True
    lb = await call("list_bodies", document=doc)
    d_box = next(b for b in lb["design_bodies"] if b["name"] == "D")
    check("10 impossible target (end face -> a horizontal plane): reported, nothing else changed",
          ok, f"{info}; D {d_box['size_xyz_mm']}")

    act0 = [b["name"] for b in (await call("list_bodies", document=doc))["design_bodies"] if b["active"]]
    o = await call("replace_face", document=doc, body="C", side="-x", to_plane="right", to_offset=-50)
    act1 = [b["name"] for b in (await call("list_bodies", document=doc))["design_bodies"] if b["active"]]
    check("12 the face's body is activated for the replace, the user's active body given back",
          o["check"] == "ok" and abs(o["after"]["min"][0] + 50) < 0.02 and act0 == act1, f"active {act0} -> {act1}")

    d = await call("check_design", document=doc)
    check("11 check_design runs after", "envelope" in d, f"overlaps {len(d.get('overlaps', []))}")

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
