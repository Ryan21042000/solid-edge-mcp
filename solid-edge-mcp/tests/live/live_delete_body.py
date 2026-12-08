"""Live test of delete_body through the MCP tool path on a NEW scratch part.
A, C = boxes; B = cylinder; one cut goes through A AND C (shared feature).
Expect: dry run lists B's feature; delete B -> A, C unchanged; delete A -> refused (shared cut);
delete a plain box D -> ok. Usage: .venv\\Scripts\\python.exe tests\\live\\live_delete_body.py"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path


from solid_edge_mcp import server  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402
from _templates import local_part_template  # noqa: E402

PART_TEMPLATE = local_part_template()
results: list[tuple[str, bool, str]] = []


async def call(_tool: str, **args):
    r = await server.mcp.call_tool(_tool, args)
    return json.loads([c.text for c in r.content if getattr(c, "type", "") == "text"][0])


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


async def main() -> None:
    doc = (await call("new_part", template=PART_TEMPLATE, name="delete_body_test"))["document"]
    await call("add_panels", document=doc, units="mm", panels=[
        {"name": "A", "x": 0, "y": 0, "z": 0, "width": 100, "depth": 100, "height": 100},
        {"name": "C", "x": 150, "y": 0, "z": 0, "width": 100, "depth": 100, "height": 100},
        {"name": "D", "x": 400, "y": 0, "z": 0, "width": 50, "depth": 50, "height": 50}])
    await call("add_body", document=doc, name="B")
    p = await call("sketch_circle", document=doc, plane="top", cx=325, cy=50, diameter=60)
    await call("extrude", document=doc, profile_id=p["profile_id"], distance=80, mode="add")
    p = await call("sketch_rectangle", document=doc, plane="top", x=50, y=40, width=150, height=20)
    await call("extrude", document=doc, profile_id=p["profile_id"], distance=50, mode="cut",
               cut_bodies=["A", "C"])
    start = {b["name"]: b["volume_mm3"] for b in (await call("list_bodies", document=doc))["design_bodies"]}
    print("start:", start)

    d = await call("delete_body", document=doc, body="B")
    check("dry run lists B's feature, deletes nothing", d["dry_run"] and len(d["would_delete_features"]) == 1,
          str(d["would_delete_features"]))
    after = {b["name"] for b in (await call("list_bodies", document=doc))["design_bodies"]}
    check("dry run left B in place", "B" in after, "")
    d = await call("delete_body", document=doc, body="B", dry_run=False)
    check("delete B: removed, others unchanged", d["check"] == "ok" and d["body_removed"]
          and not d["other_bodies_changed"], json.dumps(d))
    try:
        await call("delete_body", document=doc, body="A", dry_run=False)
        check("delete A refused (cut shared with C)", False, "not refused")
    except ToolError as e:
        check("delete A refused (cut shared with C)", "also shape other bodies" in str(e), str(e)[:160])
    d = await call("delete_body", document=doc, body="D", dry_run=False)
    check("delete plain box D", d["check"] == "ok" and d["remaining_bodies"] == ["A", "C"], json.dumps(d))
    end = {b["name"]: b["volume_mm3"] for b in (await call("list_bodies", document=doc))["design_bodies"]}
    check("A and C volumes identical to start", end == {"A": start["A"], "C": start["C"]}, str(end))
    await call("save_scratch", document=doc)
    await call("close_scratch", document=doc)


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    except Exception as e:  # noqa: BLE001
        results.append(("test run completed", False, f"{type(e).__name__}: {e}"))
    finally:
        server.worker.stop()
        print("\n=== RESULTS")
        for label, ok, detail in results:
            if not ok:
                print(f"FAIL  {label}  | {detail}")
        print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed")
