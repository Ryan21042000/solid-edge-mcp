"""Live test: writes into a part while the user has ANOTHER document in front (gotchas G85), and callout break lines (G86).
OFFLINE: makes its own part and drawing in scratch and leaves them open; argument = the draft template's full path.
ONLINE: an unsaved part can't have a drawing, so an own unsaved draft of an open SAVED part is in front; argument = that part's name.
Usage: .venv\\Scripts\\python.exe tests\\live\\live_window.py <draft template | open saved part>"""
from __future__ import annotations

import asyncio
import sys

from live_subdivision import call, check, results
from _templates import tc_part_template

from solid_edge_mcp import server


async def front_is(name: str) -> bool:
    return (await server.worker.run(lambda app: app.ActiveDocument.Name)) == name


async def main(template: str) -> None:
    part, draft = await behind_the_drawing(template)
    if (await call("get_session_info"))["environment"] == "offline":      # online: live_drawing_edit
        await callouts(part, draft)
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed. '{part}', '{draft}'")


async def behind_the_drawing(template: str) -> tuple[str, str]:
    part = (await call("new_part", template=tc_part_template(), name="window_test"))["document"]
    await call("add_panels", document=part, panels=[
        {"name": "A", "x": 0, "y": 0, "z": 0, "width": 600, "depth": 300, "height": 20}, {"name": "B", "x": 0, "y": 0, "z": 100, "width": 600, "depth": 300, "height": 20}])
    if (await call("get_session_info"))["environment"] == "online":
        from live_drawing_edit import make_draft
        draft = await server.worker.run(lambda app: make_draft(app, template), retry_busy=False)
    else:
        draft = (await call("new_drawing", document=part, template=template))["document"]
    await call("add_drawing_views", draft=draft)
    name = await server.worker.run(lambda app: app.ActiveDocument.Name)
    check("the drawing is in front", name.lower().endswith(".dft") or "draft" in name.lower(), name)

    # 1. every kind of change to the part, the drawing stays the user's window
    steps = [("edit_body", {"body": "A", "move": [0, 0, 5]}), ("move_faces", {"body": "B", "whole_body": True, "direction": [0, 0, 1], "distance": 10}),
             ("move_faces", {"body": "B", "side": "+x", "direction": [1, 0, 0], "distance": 25}), ("stretch", {"axis": "x", "change": 50}),
             ("add_panels", {"panels": [{"name": "C", "x": 0, "y": 0, "z": 300, "width": 100, "depth": 100, "height": 20}]}),
             ("add_round", {"body": "C", "radius": 5, "parallel_to": "z", "dry_run": False}), ("subd_start", {"center": [0, 0, 500], "size": [100, 100, 100]}),
             ("subd_finish", {"name": "SOFT"}), ("delete_body", {"body": "C", "dry_run": False})]
    for tool, args in steps:
        try:
            r = await call(tool, document=part, **args)
            check(f"{tool}, then the drawing again", await front_is(name) and "went back" in r.get("window", ""), f"{r['elapsed_s']} s, {r.get('window')}")
        except Exception as e:  # noqa: BLE001
            check(f"{tool} behind the drawing", False, str(e)[:260])
    r = await call("build_steps", document=part, steps=[
        {"tool": "add_panels", "panels": [{"name": "D", "x": 0, "y": 0, "z": 700, "width": 100, "depth": 100, "height": 20}]},
        {"tool": "edit_body", "body": "D", "move": [0, 0, 7]}])
    check("build_steps, then the drawing again", r.get("failed") == [] and await front_is(name) and "went back" in r.get("window", ""),
          f"{r['elapsed_s']} s, {r.get('window')}")

    return part, draft


async def callouts(part: str, draft: str) -> None:
    # 2. the other way round: drawing work while the part is in front
    await server.worker.run(lambda app: [d for d in (app.Documents.Item(i) for i in range(1, app.Documents.Count + 1)) if d.FullName == part][0].Activate())
    v = await call("get_draft_info", document=draft)
    views = [x["name"] for s in v["sheets"] for x in s["views"]]
    print("views:", views)
    calls = []
    first = next(x for s in v["sheets"] for x in s["views"])
    probe = await call("add_annotation", draft=draft, kind="callout", text="P", view=first["name"], edge={"body": "A", "side": "right"})
    x, y = probe["box_mm"][0] - 15, probe["box_mm"][1] - 15                 # about the edge's own place on the sheet
    await call("delete_drawing_items", draft=draft, items=[probe["id"]])
    for side, dx in (("right", 25), ("left", -60)):
        for br in (True, False):
            try:
                r = await call("add_annotation", draft=draft, kind="callout", text=f"CALLOUT {side.upper()}\nSECOND LINE", view=first["name"],
                               edge={"body": "A", "side": "right"}, place_mm=[x + dx, y + (20 if br else 60)], break_line=br, text_scale=1.5)
                b = r["box_mm"]
                calls.append((side, br, r["id"]))
                print(side, br, r["id"], b)
            except Exception as e:  # noqa: BLE001
                check(f"callout {side} {br}", False, str(e)[:260])
    print("drawing tools with the part in front:", [c[2] for c in calls])
    for c in calls:
        if not c[1]:
            r = await call("edit_callout_text", draft=draft, item=c[2], break_line=True)
            check(f"break line put on {c[0]} callout", r.get("break_line") is True and r["text"], str(r)[:200])
    r = await server.mcp.call_tool("capture_drawing", {"draft": draft})
    print("capture:", [c.text for c in r.content if getattr(c, "type", "") == "text"])


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main(sys.argv[1]))
    finally:
        server.worker.stop()
