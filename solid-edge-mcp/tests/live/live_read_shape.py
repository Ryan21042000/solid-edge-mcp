"""Live test: read_shape -> build_steps -> compare_shapes round trips on own unsaved / scratch parts.
Makes 2 new parts (originals and copies) and closes them again; after a failure ONLINE they stay open to look at.
Usage: .venv\\Scripts\\python.exe tests\\live\\live_read_shape.py"""
from __future__ import annotations

import asyncio
import json
import time

from solid_edge_mcp import server
from solid_edge_mcp.se.session import resolve_document
from _templates import local_part_template, tc_part_template  # noqa: E402

results: list[tuple[str, bool, str]] = []


async def call(_tool: str, **args):
    r = await server.mcp.call_tool(_tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


async def activate(name: str) -> None:
    """Solid Edge refuses to model (0x80004005) in a part that is not the active document (gotchas G85)."""
    await server.worker.run(lambda app: resolve_document(app, name).Activate())


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


Q = 0.414213562373


def sk(n: int) -> str:
    return f"${n}.profile_id"


ORIGINALS: dict[str, list[dict]] = {
    "PANEL": [
        {"tool": "add_body", "name": "PANEL"},
        {"tool": "sketch_from_points", "plane": "front", "points": [[0, 0], [300, 0], [300, 180, Q], [280, 200], [0, 200]]},
        {"tool": "extrude", "profile_id": sk(2), "distance": 20},
        {"tool": "add_holes", "body": "PANEL", "face": "front", "diameter": 8, "positions": [[40, 40], [80, 40]], "depth": 12},
        {"tool": "add_holes", "body": "PANEL", "face": "right", "diameter": 5, "positions": [[-10, 60]], "depth": 30}],
    "KNOB": [
        {"tool": "add_body", "name": "KNOB"},
        {"tool": "revolve", "plane": "front", "axis": [[500, 0], [500, 10]],
         "points": [[500, 0], [520, 0, 1.0], [520, 10], [508, 10], [506, 40], [515, 60], [500, 60]]}],
    "TAPER": [
        {"tool": "add_body", "name": "TAPER"},
        {"tool": "sketch_rectangle", "plane": "top", "x": 600, "y": 0, "width": 30, "height": 30},
        {"tool": "sketch_rectangle", "plane": "top", "offset": 200, "x": 600, "y": 0, "width": 60, "height": 50},
        {"tool": "loft", "profile_ids": [sk(2), sk(3)]}],
    "ROUNDED": [
        {"tool": "add_panels", "panels": [{"name": "ROUNDED", "x": 0, "y": 300, "z": 0, "width": 200, "depth": 100, "height": 25}]},
        {"tool": "add_round", "body": "ROUNDED", "radius": 6, "dry_run": False, "within_bbox_min": [-1, 299, 24],
         "within_bbox_max": [201, 401, 26]}],
    "TUBE": [
        {"tool": "add_body", "name": "TUBE"},
        {"tool": "sketch_circle", "plane": "right", "cx": 350, "cy": 100, "diameter": 30, "offset": 300},
        {"tool": "extrude", "profile_id": sk(2), "distance": 150},
        {"tool": "add_holes", "body": "TUBE", "face": "right", "diameter": 24, "positions": [[350, 100]], "through": True}],
}


async def main() -> None:
    server.worker.start()
    online = (await call("get_session_info"))["environment"] == "online"
    tpl = tc_part_template() if online else local_part_template()
    src = (await call("new_part", template=tpl, name="shape_originals"))["document"]
    dst = (await call("new_part", template=tpl, name="shape_copies"))["document"]
    for name, steps in ORIGINALS.items():
        t = time.perf_counter()
        await activate(src)
        r = await call("build_steps", document=src, steps=steps, units="mm", check=False)
        if r.get("problems") or r["failed"]:
            check(f"{name} original", False, json.dumps(r)[:700])
            continue
        s = await call("read_shape", document=src, body=name)
        rb = s["rebuild"]
        check(f"{name} read completely", rb["complete"], json.dumps({"pct": s.get("explained_volume_pct"), **rb,
              "not": s["shapes"][0].get("not_understood")})[:600])
        if "steps_file" not in rb:
            continue
        await activate(dst)
        b = await call("build_steps", document=dst, steps_file=rb["steps_file"], units="mm", check=False)
        if b.get("problems") or b["failed"]:
            check(f"{name} rebuilt", False, json.dumps(b)[:900])
            continue
        c = await call("compare_shapes", document_a=src, body_a=name, document_b=dst, body_b=name)
        check(f"{name} copy identical", c["same"], json.dumps(c)[:900] if not c["same"] else
              f"{c['surfaces']} {time.perf_counter() - t:.1f} s")
    bad = [r for r in results if not r[1]]
    print(f"{len(results) - len(bad)}/{len(results)} passed. Parts: {src}, {dst}")
    for d in (src, dst):
        if not online:
            await call("close_scratch", document=d)
        elif not bad:   # my own unsaved test parts: close without saving (user rule 2026-12-08)
            await server.worker.run(lambda app: resolve_document(app, d).Close(False))


asyncio.run(main())
