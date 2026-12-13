"""Live test (1.0.0): align_faces / toggle_construction / list_materials / set_material / set_color, OFFLINE scratch part (closed at the end).
Usage: .venv\\Scripts\\python.exe tests\\live\\live_relate.py"""
from __future__ import annotations

import asyncio
import json

from solid_edge_mcp import server
from _templates import local_part_template  # noqa: E402

results: list[tuple[str, bool, str]] = []


async def call(_tool: str, **args):
    r = await server.mcp.call_tool(_tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


async def refused(_tool: str, **args) -> str:
    try:
        await call(_tool, **args)
        return ""
    except Exception as e:  # noqa: BLE001
        return str(e)


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


async def main() -> None:
    server.worker.start()
    doc = (await call("new_part", template=local_part_template(), name="relate_test"))["document"]
    P = lambda n, x, y, z, w, d, h: {"name": n, "x": x, "y": y, "z": z, "width": w, "depth": d, "height": h}  # noqa
    await call("add_panels", document=doc, panels=[P("A", 0, 0, 0, 100, 50, 20), P("WALL", 200, 0, 0, 20, 50, 60),
                                                    P("B", 0, 100, 0, 100, 50, 20), P("C", 0, 300, 30, 100, 50, 20),
                                                    P("D", 0, 300, 0, 100, 50, 20), P("REF", 0, 400, 0, 10, 10, 10)])
    await call("add_holes", document=doc, body="D", face="top", diameter=10, positions=[[30, 325]], through=True)
    await call("add_holes", document=doc, body="C", face="top", diameter=10, positions=[[60, 325]], through=True)

    o = await call("align_faces", document=doc, body="A", side="+x", relation="coplanar", to_body="WALL", to_side="-x")
    check("1 coplanar: A's +x face onto the wall's -x face", o["check"] == "ok" and o["after"]["max"][0] == 200,
          json.dumps(o)[:300])
    o = await call("align_faces", document=doc, body="B", side="top", relation="offset", to_body="WALL", to_side="top",
                   offset=-10)
    check("2 offset: B's top 10 below the wall's top", o["check"] == "ok" and o["after"]["max"][2] == 50,
          json.dumps(o)[:300])
    await call("move_faces", document=doc, body="REF", side="+x", angle=10, axis="z")
    o = await call("align_faces", document=doc, body="REF", at=[10.5, 405, 5], relation="parallel", to_plane="right")
    check("3 parallel: tilted face turned back square", o["check"] == "ok" and abs(o["turned_deg"] - 10) < 0.01,
          json.dumps(o)[:300])
    o = await call("align_faces", document=doc, body="D", at=[30, 325, 10], relation="concentric", to_body="C",
                   to_at=[60, 325, 40])
    check("4 concentric: D's hole lines up in x with C's", o["check"] == "ok" and o["moved"][0] == 30
          and o["moved"][1] == 0, json.dumps(o)[:300])

    o = await call("toggle_construction", document=doc, body="REF")
    check("5 to construction", o["check"] == "ok" and "REF" not in o["design_bodies"], json.dumps(o)[:200])
    o = await call("toggle_construction", document=doc, body="REF", to="design")
    check("6 back to design", o["check"] == "ok" and "REF" in o["design_bodies"], json.dumps(o)[:200])

    lm = await call("list_materials", document=doc)
    lib = next(lb for lb, ms in lm["materials"].items() if ms)
    mat = lm["materials"][lib][0]
    check("7 list_materials", bool(lm["libraries"]) and bool(mat), json.dumps(lm)[:200])
    o = await call("set_material", document=doc, material=mat, library=lib)
    check("8 set_material", o["check"] == "ok" and o["material"].lower() == mat.lower(), json.dumps(o)[:200])
    o = await call("set_color", document=doc, body="A", style="Red")
    check("9 color body by style", o["check"] == "ok" and o["applied_to"] == "body", json.dumps(o)[:200])
    o = await call("set_color", document=doc, body="B", rgb=[10, 120, 200], side="top")
    check("10 color one face by rgb", o["check"] == "ok" and o["style"] == "RGB 10 120 200", json.dumps(o)[:200])
    msg = await refused("set_color", document=doc, body="A", style="NoSuchStyle")
    check("11 unknown style refused with the list", "Styles:" in msg, msg[:150])
    msg = await refused("align_faces", document=doc, body="A", side="top", relation="coplanar", to_body="WALL",
                        to_side="-x")
    check("12 coplanar of non-parallel refused", "not parallel" in msg, msg[:150])

    await call("close_scratch", document=doc)
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed.")


asyncio.run(main())
