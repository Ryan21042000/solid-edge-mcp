"""Live test: add_seam (grooves and cords on a soft body) and what every body tool does with a subdivision body that still follows its cage.
OFFLINE (scratch part), about half a minute.
Usage: .venv\\Scripts\\python.exe tests\\live\\live_seams.py"""
from __future__ import annotations

import asyncio
import json
import math

from solid_edge_mcp import server
from _templates import tc_part_template  # noqa: E402

results: list[tuple[str, bool, str]] = []


async def call(_tool: str, **args):
    r = await server.mcp.call_tool(_tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


async def main() -> None:
    doc = (await call("new_part", template=tc_part_template(), name="live_seams"))["document"]

    async def soft(name: str, x: float) -> None:
        await call("subd_start", document=doc, center=[x, 0, 100], size=[200, 200, 100])
        await call("subd_finish", document=doc, name=name)
    try:
        await soft("A", 0)
        r = await call("add_seam", document=doc, body="A", plane="top", at=110, rows=2, apart=8)
        a, b = (x["length"] for x in r["lines"])
        check("double seam all around", r["check"] == "ok" and all(x["all_around"] for x in r["lines"]) and 5 < abs(a - b) < 60, f"{a} / {b} mm")
        check("the cage stays, and it is said", "'A CAGE'" in r.get("cage", [""])[0], str(r.get("cage"))[:90])
        z = math.sqrt(84 ** 2 - 40 ** 2) * .5
        r = await call("add_seam", document=doc, body="A", path=[[-40, -40, 100 + z], [0, 0, 143], [40, 40, 100 + z]], width=1.5)
        check("an open line from three points", r["check"] == "ok" and not r["lines"][0]["all_around"], str(r["lines"]))
        r = await call("add_seam", document=doc, body="A", plane="right", at=0, cord=6)
        names = [x["name"] for x in (await call("list_bodies", document=doc))["design_bodies"]]
        check("a cord as its own body", r["check"] == "ok" and r["cords"] == ["A CORD"] and "A CORD" in names, str(r["cords"]))
        try:
            await call("add_seam", document=doc, body="A", plane="top", at=400)
            check("no cut there is refused", False)
        except Exception as e:  # noqa: BLE001
            check("no cut there is refused", "the body runs from" in str(e), str(e)[:120])
        await call("subd_move", document=doc, feature="Subdivision Feature_1", select=[{"z": [120, 200]}], direction="z", distance=40)
        await call("subd_finish", document=doc, feature="Subdivision Feature_1", name="A NEW")
        now = {x["name"]: x["bbox_max_mm"][2] for x in (await call("list_bodies", document=doc))["design_bodies"]}
        check("the cage still shapes a new body, the sewn one stays", now["A NEW"] > now["A"] + 10, f"{now['A']} -> {now['A NEW']}")

        for k, (tool, body, args) in enumerate((
                ("cut_boxes", "targets", {"boxes": [{"x": -10, "y": -150, "z": 0, "width": 20, "depth": 300, "height": 80}]}),
                ("add_holes", "body", {"face": "top", "diameter": 16, "positions": [[0, 0]], "depth": 20}),
                ("mirror_body", "body", {"plane": "right", "at": 150, "new_name": "MIRRORED"}),
                ("pattern_body", "body", {"axis": "y", "count": 2, "spacing": 300}),
                ("split_body", "body", {"plane": "top", "at": 100})), 1):
            x = 500.0 * k
            await soft(f"S{k}", x)
            if tool == "cut_boxes":
                args["boxes"][0]["x"] += x
            elif tool == "add_holes":
                args["positions"][0][0] += x
            elif tool == "mirror_body":
                args["at"] += x
            try:
                r = await call(tool, document=doc, **{body: [f"S{k}"] if body == "targets" else f"S{k}"}, **args)
                check(f"{tool} on a subdivision body", r["check"] == "ok" and "cage" in r, f"{r['check']}, {r['elapsed_s']} s")
            except Exception as e:  # noqa: BLE001
                check(f"{tool} on a subdivision body", False, str(e)[:250])
    finally:
        await call("close_scratch", document=doc)
    bad = [x for x in results if not x[1]]
    print(f"\n{len(results) - len(bad)}/{len(results)} passed")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
