"""Live test (0.10.0): stretch = make the whole part longer / shorter in one call (the user's box-select + Steering
Wheel drag, gotchas G50). Online (unsaved new part; close it without saving) or offline (scratch; closed at the end).
Fixture in inches: FRONT 76 x 3/4 x 31 with slanted (45 deg) ends, END = two slanted end pieces in ONE body, CLEAT
74.5 long, WALL 72.5 long. Usage: .venv\\Scripts\\python.exe tests\\live\\live_stretch.py"""
from __future__ import annotations

import asyncio
import json
import time

from solid_edge_mcp import server
from _templates import tc_part_template  # noqa: E402

results: list[tuple[str, bool, str]] = []
IN3 = 16387.064   # mm3 per in3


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


def row(o: dict, name: str) -> dict:
    return next(b for b in o["bodies"] if b["name"] == name)


async def boxes(doc: str) -> dict:
    lb = await call("list_bodies", document=doc)
    return {b["name"]: (b["bbox_min_mm"], b["bbox_max_mm"], b["volume_mm3"]) for b in lb["design_bodies"]}


async def main() -> None:
    r = await call("new_part", template=tc_part_template(), name="stretch_test")
    doc, env = r["document"], r.get("environment")
    print("part:", doc, env)

    async def poly(name: str | None, pts: list, body: str | None = None, z0: float = 0, h: float = 31):
        if name:
            await call("add_body", document=doc, name=name)
        s = await call("sketch_from_points", document=doc, plane="top", units="in", points=pts, offset=z0)
        await call("extrude", document=doc, profile_id=s["profile_id"], distance=h, units="in", body=body)

    await poly("FRONT", [[-38, -2], [38, -2], [37.25, -1.25], [-37.25, -1.25]])
    await poly("END", [[38, -2], [38, 0], [37.25, 0], [37.25, -1.25]])
    await poly(None, [[-38, -2], [-37.25, -1.25], [-37.25, 0], [-38, 0]], body="END")
    await call("add_panels", document=doc, units="in", panels=[
        {"name": "CLEAT", "x": -37.25, "y": -0.75, "z": 27.5, "width": 74.5, "depth": 0.75, "height": 2.75},
        {"name": "WALL", "x": -36.25, "y": -0.75, "z": 20, "width": 72.5, "depth": 0.75, "height": 2.5}])
    b0 = await boxes(doc)

    t0 = time.perf_counter()
    o = await call("stretch", document=doc, axis="x", new_size=64, units="in")
    dt = time.perf_counter() - t0
    dv = b0["FRONT"][2] - (await boxes(doc))["FRONT"][2]
    check("1 76 -> 64 centred: one move per end, cut at 0, all bodies 12 shorter / END moved whole",
          o["check"] == "ok" and o["size_after"] == 64 and [e["cut_at"] for e in o["ends"]] == [0, 0]
          and all(e["how"] == "one move" for e in o["ends"])
          and row(o, "END")["result"] == "pieces moved" and row(o, "CLEAT")["size_after"] == 62.5
          and row(o, "WALL")["size_after"] == 60.5 and abs(dv - 12 * 0.75 * 31 * IN3) < 100,   # G47: approximate
          f"{dt:.1f} s, ends {[(e['end'], e['cut_at'], e['move'], e['faces'], e['how']) for e in o['ends']]}, "
          f"FRONT dV {dv:.0f} mm3, check {o['check']}, {[(b['name'], b['result'], b['size_after']) for b in o['bodies']]}")
    check("1b END pieces keep their volume", abs((await boxes(doc))["END"][2] - b0["END"][2]) < 1)

    o = await call("stretch", document=doc, axis="width", change=4, keep="left", units="in")
    check("2 +4 keeping the left end: only the +x end moves, -32..36",
          o["check"] == "ok" and o["range_after"] == [-32, 36] and len(o["ends"]) == 1 and o["ends"][0]["end"] == "+x",
          f"{o['range_after']} ends {[(e['end'], e['cut_at']) for e in o['ends']]}")

    o = await call("stretch", document=doc, axis="z", change=-1, keep="bottom", units="in")
    check("3 1 in lower keeping the bottom: CLEAT and WALL (past the cut) move down whole, FRONT 30 tall",
          o["check"] == "ok" and o["size_after"] == 30 and row(o, "CLEAT")["result"] == "moved"
          and row(o, "FRONT")["size_after"] == 30, f"cut {o['ends'][0]['cut_at']}, {o['bodies']}")

    await call("add_panels", document=doc, units="in", panels=[
        {"name": "DIVIDER", "x": 1.625, "y": -1.25, "z": 0, "width": 0.75, "depth": 0.5, "height": 30}])
    o = await call("stretch", document=doc, axis="x", change=-8, units="in")
    cuts = [e["cut_at"] for e in o["ends"]]
    check("4 a middle DIVIDER stays whole: each end cut in its own half, DIVIDER unchanged",
          o["check"] == "ok" and row(o, "DIVIDER")["result"] == "unchanged" and cuts[0] > 2.375 and cuts[1] < 1.625
          and o["size_after"] == 60, f"cuts {cuts}, size {o['size_after']}")

    before = await boxes(doc)
    msg = await refused("stretch", document=doc, axis="x", change=-2, keep="min", cut=1.625, units="in")
    check("5 a cut on a face end is refused, nothing changes",
          "face end" in msg and await boxes(doc) == before, msg[:110])
    msg = await refused("stretch", document=doc, axis="x", change=-40, keep="min", units="in")
    check("6 a shrink longer than every open span is refused", "No open span is longer" in msg, msg[:110])

    o = await call("stretch", document=doc, axis="x", change=-2, bodies=["CLEAT"], units="in")
    after = await boxes(doc)
    check("7 bodies=[CLEAT]: only CLEAT gets 2 shorter", o["check"] == "ok" and o["other_bodies_changed"] == []
          and all(after[n] == before[n] for n in before if n != "CLEAT"), str(o["bodies"]))

    await call("show_bodies", document=doc, bodies=["WALL"], visible=False)
    before = await boxes(doc)
    o = await call("stretch", document=doc, axis="x", change=2, units="in")
    after = await boxes(doc)
    await call("show_bodies", document=doc, bodies=["WALL"], visible=True)
    check("8 a hidden body stays and is listed", o["check"] == "ok" and o["hidden_not_moved"] == ["WALL"]
          and after["WALL"] == before["WALL"], str(o["hidden_not_moved"]))

    d = await call("check_design", document=doc, units="in")
    check("9 no overlaps after all that", d["overlaps"] == [], str(d["overlaps"])[:200])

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
