"""Live test of delete_body (0.17.0: PartDocument.DeleteEntities, gotchas G60) on a NEW part, online or offline.
A, C = boxes, one cut through A AND C (shared feature); B = cylinder; D = plain box; OVAL = rectangle + 2 circles
merged + inner cut (the reported case: feature deletes left the body and grew it); MOVED = same, top face moved.
Expect: dry run lists, deletes nothing; B, OVAL, MOVED, D removed with every other body unchanged; A removed
while the shared cut stays for C (kept_for_other_bodies); the only body is refused; the part stays usable.
Usage: .venv\\Scripts\\python.exe tests\\live\\live_delete_body.py"""
from __future__ import annotations

import asyncio
import json

from solid_edge_mcp import server  # noqa: E402
from solid_edge_mcp.se.session import resolve_document  # noqa: E402
from _templates import local_part_template, tc_part_template  # noqa: E402

results: list[tuple[str, bool, str]] = []


async def call(_tool: str, **args):
    r = await server.mcp.call_tool(_tool, args)
    return json.loads([c.text for c in r.content if getattr(c, "type", "") == "text"][-1])


async def refused(_tool: str, **args) -> str:
    try:
        await call(_tool, **args)
        return ""
    except Exception as e:  # noqa: BLE001
        return str(e)


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


async def vols(doc: str) -> dict:
    return {b["name"]: b["volume_mm3"] for b in (await call("list_bodies", document=doc))["design_bodies"]}


async def oval(doc: str, name: str, z: float) -> None:
    await call("add_body", document=doc, name=name)
    p = await call("sketch_rectangle", document=doc, plane="top", x=100, y=300, width=400, height=300, offset=z)
    await call("extrude", document=doc, profile_id=p["profile_id"], distance=20, mode="add")
    for cx in (100, 500):
        p = await call("sketch_circle", document=doc, plane="top", cx=cx, cy=450, diameter=300, offset=z)
        await call("extrude", document=doc, profile_id=p["profile_id"], distance=20, mode="add", body=name)
    p = await call("sketch_rectangle", document=doc, plane="top", x=150, y=350, width=300, height=200, offset=z)
    await call("extrude", document=doc, profile_id=p["profile_id"], distance=20, mode="cut", cut_bodies=[name])


async def deleted_cleanly(doc: str, body: str, before: dict) -> tuple[bool, dict]:
    d = await call("delete_body", document=doc, body=body, dry_run=False)
    now = await vols(doc)
    others_same = all(now.get(k) == v for k, v in before.items() if k != body)
    return d["check"] == "ok" and d["body_removed"] and body not in now and others_same, d


async def main() -> None:
    env = (await call("get_session_info"))["environment"]
    tmpl = tc_part_template() if env == "online" else local_part_template()
    doc = (await call("new_part", template=tmpl, name="delete_body_test"))["document"]
    print("part:", doc, env)
    await call("add_panels", document=doc, units="mm", panels=[
        {"name": "A", "x": 0, "y": 0, "z": 0, "width": 100, "depth": 100, "height": 100},
        {"name": "C", "x": 150, "y": 0, "z": 0, "width": 100, "depth": 100, "height": 100},
        {"name": "D", "x": 400, "y": 0, "z": 0, "width": 50, "depth": 50, "height": 50}])
    await call("add_body", document=doc, name="B")
    p = await call("sketch_circle", document=doc, plane="top", cx=325, cy=50, diameter=60)
    await call("extrude", document=doc, profile_id=p["profile_id"], distance=80, mode="add")
    p = await call("sketch_rectangle", document=doc, plane="top", x=50, y=40, width=150, height=20)
    await call("extrude", document=doc, profile_id=p["profile_id"], distance=50, mode="cut", cut_bodies=["A", "C"])
    await oval(doc, "OVAL", 200)
    await oval(doc, "MOVED", 300)
    await call("move_faces", document=doc, body="MOVED", side="top", direction=[0, 0, 1], distance=5)
    start = await vols(doc)
    print("start:", start)

    d = await call("delete_body", document=doc, body="OVAL")
    check("1 dry run lists OVAL's 4 features, deletes nothing",
          d["dry_run"] and len(d["would_delete_features"]) == 4 and await vols(doc) == start, str(d))
    ok, d = await deleted_cleanly(doc, "OVAL", start)
    check("2 merged OVAL (rect + 2 circles + cut) removed, others unchanged", ok, json.dumps(d)[:300])
    now = await vols(doc)
    ok, d = await deleted_cleanly(doc, "MOVED", now)
    check("3 hand-edited MOVED removed, others unchanged", ok, json.dumps(d)[:300])
    now = await vols(doc)
    ok, d = await deleted_cleanly(doc, "B", now)
    check("4 cylinder B removed", ok, json.dumps(d)[:300])
    d = await call("delete_body", document=doc, body="A")
    check("5 dry run A: shared cut reported as kept for C",
          d.get("kept_for_other_bodies") and d["kept_for_other_bodies"][0]["bodies"] == ["A", "C"], str(d))
    now = await vols(doc)
    ok, d = await deleted_cleanly(doc, "A", now)
    check("6 A removed, C (shares the cut) unchanged", ok and (await vols(doc))["C"] == start["C"], json.dumps(d)[:300])
    now = await vols(doc)
    ok, d = await deleted_cleanly(doc, "D", now)
    check("7 plain box D removed, only C left", ok and d["remaining_bodies"] == ["C"], json.dumps(d)[:300])
    msg = await refused("delete_body", document=doc, body="C", dry_run=False)
    check("8 the only body is refused", "only body" in msg, msg[:120])
    await call("add_body", document=doc, name="AFTER")
    p = await call("sketch_rectangle", document=doc, plane="top", x=0, y=0, width=100, height=100, offset=600)
    e = await call("extrude", document=doc, profile_id=p["profile_id"], distance=10, mode="add")
    check("9 the part is still usable (new extrude)", "AFTER" in e["changes"]["created"], str(e["changes"]))

    if env == "offline":
        await call("close_scratch", document=doc)
    else:   # my own unsaved test part: close without saving (user rule 2026-12-08)
        await server.worker.run(lambda app: resolve_document(app, doc).Close(False))
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
