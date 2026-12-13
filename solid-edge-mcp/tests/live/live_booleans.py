"""Live test (1.0.0): subtract / intersect / split_body, OFFLINE scratch part (closed at the end).
Usage: .venv\\Scripts\\python.exe tests\\live\\live_booleans.py"""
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
    doc = (await call("new_part", template=local_part_template(), name="booleans_test"))["document"]
    P = lambda n, x, y, z, w, d, h: {"name": n, "x": x, "y": y, "z": z, "width": w, "depth": d, "height": h}  # noqa
    await call("add_panels", document=doc, panels=[
        P("A", 0, 0, 0, 100, 50, 20), P("B", 0, 100, 0, 100, 50, 20), P("CUT", 80, -10, 0, 40, 200, 20),
        P("C", 0, 300, 0, 100, 50, 20), P("D", 50, 300, 10, 100, 50, 20),
        P("E", 0, 500, 0, 200, 50, 20), P("F", 0, 700, 0, 90, 30, 30), P("KEEP", 0, 900, 0, 10, 10, 10)])

    o = await call("subtract", document=doc, targets=["A", "B"], tools=["CUT"])
    check("1 subtract one cutter from two plates, cutter kept", o["check"] == "ok"
          and o["removed_mm3"] == {"A": 20000.0, "B": 20000.0} and "CUT" in [b for b in o["bodies_now"]],
          json.dumps(o)[:400])

    o = await call("subtract", document=doc, targets=["F"], tools=["CUT"], keep_tools=False)
    check("2 tool that misses: no change reported", o["removed_mm3"] == {"F": 0.0} and "NO CHANGE" in o["check"]
          and o["tools_deleted"] == ["CUT"], json.dumps(o)[:400])

    o = await call("intersect", document=doc, target="C", tool="D")
    check("3 intersect (tool used up)", o["check"] == "ok" and o["volume_after_mm3"] == 25000.0
          and o["tool_consumed"] and o["result_box"]["min"] == [50, 300, 10], json.dumps(o)[:400])

    o = await call("split_body", document=doc, body="E", plane="x", at=120, names=["E LEFT", "E RIGHT"])
    vols = [pc["volume_mm3"] for pc in o["pieces"]]
    check("4 split at x=120 into named pieces", o["check"] == "ok" and vols == [120000.0, 80000.0]
          and [pc["name"] for pc in o["pieces"]] == ["E LEFT", "E RIGHT"], json.dumps(o)[:400])

    o = await call("split_body", document=doc, body="F", plane="z", at=10)
    check("5 split default names", o["check"] == "ok" and [pc["name"] for pc in o["pieces"]] == ["F", "F 2"],
          json.dumps(o)[:400])

    e = await call("edit_body", document=doc, body="E RIGHT", move=[0, 0, 5])
    check("6 a write after split works", e["check"] == "ok", json.dumps(e)[:200])

    for label, tool, kw, want in [
            ("7a split misses", "split_body", {"body": "KEEP", "plane": "x", "at": 50}, "does not cross"),
            ("7b intersect no overlap", "intersect", {"target": "KEEP", "tool": "A"}, "do not overlap"),
            ("7c same body both", "subtract", {"targets": ["A"], "tools": ["A"]}, "both a target and a tool"),
            ("7d unknown", "subtract", {"targets": ["A"], "tools": ["NOPE"]}, "No design body named")]:
        msg = await refused(tool, document=doc, **kw)
        check(label + " refused", want in msg, msg[:150])

    await call("close_scratch", document=doc)
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed.")


asyncio.run(main())
