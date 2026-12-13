"""Live test (1.0.0): offset_faces / resize_hole / resize_rounds / delete_faces / add_draft / thicken, OFFLINE scratch part (closed at the end).
Usage: .venv\\Scripts\\python.exe tests\\live\\live_faces.py"""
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
    doc = (await call("new_part", template=local_part_template(), name="faces_test"))["document"]
    names = ["OFF", "BAR", "HOLE", "RND", "DEL", "DRF", "DRO", "THK"]
    P = lambda n, i: {"name": n, "x": 0, "y": 100 * i, "z": 0, "width": 100, "depth": 50, "height": 40 if n.startswith("DR") else 20}  # noqa
    await call("add_panels", document=doc, panels=[P(n, i) for i, n in enumerate(names) if n != "BAR"])
    await call("add_body", document=doc, name="BAR")
    sk = await call("sketch_circle", document=doc, plane="top", cx=50, cy=125, diameter=20)
    await call("extrude", document=doc, profile_id=sk["profile_id"], distance=30, mode="add")
    await call("add_holes", document=doc, body="HOLE", face="top", diameter=10, positions=[[50, 225]], through=True)
    await call("add_holes", document=doc, body="DEL", face="top", diameter=10, positions=[[50, 425]], through=True)
    await call("add_round", document=doc, body="RND", radius=5, parallel_to="y", dry_run=False)

    o = await call("offset_faces", document=doc, body="OFF", side="+x", distance=10)
    check("1 offset flat face +10", o["check"] == "ok" and o["after"]["max"][0] == 110 and o["volume_change_mm3"] == 10000,
          json.dumps(o)[:300])
    o = await call("offset_faces", document=doc, body="OFF", side="top", distance=-5)
    check("2 offset flat face -5", o["check"] == "ok" and o["after"]["max"][2] == 15, json.dumps(o)[:300])
    o = await call("offset_faces", document=doc, body="BAR", at=[60, 125, 15], distance=2)
    check("3 offset round bar +2 (thicker)", o["check"] == "ok" and o["after"]["size"][0] == 24, json.dumps(o)[:300])
    o = await call("resize_hole", document=doc, body="HOLE", at=[50, 225, 10], diameter=16)
    check("4 resize hole 10 -> 16", o["check"] == "ok" and o["diameter_after"] == 16 and o["kind"] == "hole"
          and o["volume_change_mm3"] < 0, json.dumps(o)[:300])
    o = await call("resize_hole", document=doc, body="BAR", at=[50, 125, 15], diameter=30)
    check("5 resize bar -> 30", o["check"] == "ok" and o["after"]["size"][0] == 30, json.dumps(o)[:300])
    o = await call("resize_rounds", document=doc, body="RND", radius=8)
    check("6 resize all rounds 5 -> 8", o["check"] == "ok" and o["round_faces"] == 4
          and abs(o["volume_change_mm3"] + 1673.9) < 1, json.dumps(o)[:300])
    o = await call("delete_faces", document=doc, body="RND", rounds=True)
    check("7 delete all rounds", o["check"] == "ok" and o["after"]["volume_mm3"] == 100000, json.dumps(o)[:300])
    o = await call("delete_faces", document=doc, body="DEL", at=[50, 425, 10])
    check("8 delete a hole", o["check"] == "ok" and o["after"]["volume_mm3"] == 100000, json.dumps(o)[:300])
    o = await call("add_draft", document=doc, body="DRF", side="+x", angle=5, hinge="z", hinge_at=0)
    check("9 draft 5 deg inward", o["check"] == "ok" and abs(o["volume_change_mm3"] + 3499.5) < 1, json.dumps(o)[:300])
    o = await call("add_draft", document=doc, body="DRO", at=[[100, 625, 20], [0, 625, 20]], angle=5, hinge="z", hinge_at=0, outward=True)
    check("10 draft 5 deg outward, 2 faces", o["check"] == "ok" and abs(o["volume_change_mm3"] - 6999.1) < 1, json.dumps(o)[:300])
    o = await call("thicken", document=doc, body="THK", side="top", thickness=5, new_body="SKIN")
    check("11 thicken top 5 -> new body", o["check"] == "ok" and o["new_box"]["volume_mm3"] == 25000
          and o["new_box"]["min"][2] == 20, json.dumps(o)[:300])
    e = await call("edit_body", document=doc, body="SKIN", move=[0, 0, 5])
    check("12 a write after thicken works", e["check"] == "ok", json.dumps(e)[:200])
    msg = await refused("offset_faces", document=doc, body="OFF", side="+x", distance=0)
    check("13 distance 0 refused", "changes nothing" in msg, msg[:150])

    await call("close_scratch", document=doc)
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed.")


asyncio.run(main())
