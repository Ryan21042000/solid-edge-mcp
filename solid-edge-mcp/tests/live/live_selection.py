"""Live test (0.6.3): get_selection + change detection (check_changes, changed_outside_server on the next write,
build_steps once per batch). The 'user edit' is simulated by adding a body straight through COM, bypassing the
server. Online (unsaved new part) or offline (scratch). Usage: .venv\\Scripts\\python.exe tests\\live\\live_selection.py"""
from __future__ import annotations

import asyncio
import json
import time

from solid_edge_mcp import server
from solid_edge_mcp.se import part
from _templates import tc_part_template  # noqa: E402

results: list[tuple[str, bool, str]] = []


async def call(tool: str, **args):
    r = await server.mcp.call_tool(tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


def com(doc_name: str, fn):
    def job(app):
        doc = next(d for d in app.Documents if d.FullName == doc_name or d.Name == doc_name)
        return fn(doc)
    return server.worker.run(job)


async def main() -> None:
    doc = (await call("new_part", template=tc_part_template(), name="selection_test"))["document"]
    t = time.perf_counter()
    b = await call("build_steps", document=doc, units="in", check=False, steps=[
        {"tool": "add_panels", "panels": [{"name": "A", "x": 0, "y": 0, "z": 0, "width": 10, "depth": 5, "height": 1},
                                          {"name": "B", "x": 20, "y": 0, "z": 0, "width": 2, "depth": 2, "height": 2}]},
        {"tool": "sketch_rectangle", "plane": "top", "x": 1, "y": 1, "width": 2, "height": 2, "offset": 1},
        {"tool": "extrude", "profile_id": "$2.profile_id", "distance": 0.25, "direction": "reverse", "mode": "cut",
         "cut_bodies": ["A"]}])
    check("build ran, no outside-change warning on a fresh part", not b["failed"] and "changed_outside_server" not in b,
          f"{time.perf_counter() - t:.1f} s")
    c0 = await call("check_changes", document=doc)
    check("check_changes after the server's own build: known, no changes", c0["known"] and c0["changes"] == {},
          json.dumps(c0))

    # the 'user' adds a body and resizes nothing else (straight COM, not through the server)
    await com(doc, lambda d: (part.add_body(d, "USER BOX"), part.add_panel(d, 0, 200, 0, 50, 50, 50)))
    c1 = await call("check_changes", document=doc)
    check("check_changes sees the user's new body", c1["changes"].get("added") == ["USER BOX"], json.dumps(c1["changes"]))
    w = await call("edit_body", document=doc, body="B", move=[1, 0, 0], units="in")
    check("next write reports changed_outside_server", (w.get("changed_outside_server") or {}).get("added") == ["USER BOX"],
          json.dumps(w.get("changed_outside_server")))
    c2 = await call("check_changes", document=doc)
    check("after that write the baseline is current again", c2["changes"] == {}, json.dumps(c2["changes"]))

    # user resizes A behind the server's back -> build_steps reports it once
    def grow_a(d):   # a boss on A's top, straight through the operation functions (bypasses the server's tracking)
        pid = part.sketch_rectangle(d, "top", 50, 50, 20, 20, 25.4)["profile_id"]
        part.extrude(d, pid, 10, body="A")
    await com(doc, grow_a)
    b2 = await call("build_steps", document=doc, units="in", check=False, steps=[
        {"tool": "edit_body", "body": "B", "move": [-1, 0, 0]}])
    ch = (b2.get("changed_outside_server") or {}).get("changed") or []
    check("build_steps reports the user's change to A once", [c["body"] for c in ch] == ["A"], json.dumps(ch)[:200])

    # selection
    await com(doc, lambda d: (d.SelectSet.RemoveAll(), d.SelectSet.Add(part._model_named(d, "A").Body.Faces(1).Item(1)),
                              d.SelectSet.Add(part._model_named(d, "B"))))
    s = await call("get_selection", document=doc, units="in")
    kinds = [i["kind"] for i in s["items"]]
    check("get_selection: a face of A and body B", s["bodies"] == ["A", "B"] and "Face" in kinds,
          json.dumps({"bodies": s["bodies"], "kinds": kinds}))
    face = next(i for i in s["items"] if i["kind"] == "Face")
    check("face has area, middle point and normal", all(k in face for k in ("area", "point_at_middle", "normal")),
          json.dumps({k: face.get(k) for k in ("area", "normal")}))
    await com(doc, lambda d: d.SelectSet.RemoveAll())
    s0 = await call("get_selection", document=doc)
    check("empty selection says so", s0["count"] == 0 and bool(s0["note"]), s0["note"] or "")
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed. Part '{doc}'.")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
