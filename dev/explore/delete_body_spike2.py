"""delete_body bug (gotchas G60 report): body made of rectangle + 2 circles extruded add + inner cut, then a face
moved (stand-in for the user's hand edits). Compares delete_body (feature deletes) with deleting the whole body
through the selection set (= PathFinder delete). New unsaved part online / scratch offline; closed at the end.

Run: solid-edge-mcp\\.venv\\Scripts\\python.exe dev\\explore\\delete_body_spike2.py"""
from __future__ import annotations

import asyncio
import json
import sys

sys.path.insert(0, r"c:\RYAN\SE MCP\solid-edge-mcp\tests\live")
from _templates import tc_part_template  # noqa: E402

from solid_edge_mcp import server  # noqa: E402
from solid_edge_mcp.se import part  # noqa: E402
from solid_edge_mcp.se.session import resolve_document  # noqa: E402


async def call(tool: str, **args):
    try:
        r = await server.mcp.call_tool(tool, args)
    except Exception as e:  # noqa: BLE001
        return {"ERROR": str(e)}
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


async def oval(doc: str, name: str, z: float, cut: bool = True) -> None:
    await call("add_body", document=doc, name=name)
    for args in ({"x": 100, "y": 0, "width": 400, "height": 300},):
        p = await call("sketch_rectangle", document=doc, plane="top", offset=z, **args)
        await call("extrude", document=doc, profile_id=p["profile_id"], distance=20, mode="add")
    for cx in (100, 500):
        p = await call("sketch_circle", document=doc, plane="top", offset=z, cx=cx, cy=150, diameter=300)
        await call("extrude", document=doc, profile_id=p["profile_id"], distance=20, mode="add", body=name)
    if cut:
        p = await call("sketch_rectangle", document=doc, plane="top", offset=z, x=150, y=50, width=300, height=200)
        await call("extrude", document=doc, profile_id=p["profile_id"], distance=20, mode="cut", cut_bodies=[name])


def bodies(app, doc):
    d = resolve_document(app, doc)
    return {m.BodyName: round(part.body_volume(m.Body) * 1e9) for m in part._design_models(d)}


def selectset_delete(app, doc, name):
    d = resolve_document(app, doc)
    m = part._model_named(d, name)
    ss = d.SelectSet
    ss.RemoveAll()
    out = {}
    for what, obj in (("model", m), ("body", m.Body)):
        try:
            ss.RemoveAll()
            ss.Add(obj)
            out[what + "_selected"] = ss.Count
            ss.Delete()
            out[what] = "deleted"
            break
        except Exception as e:  # noqa: BLE001
            out[what] = f"{type(e).__name__}: {e}"
    ss.RemoveAll()
    return out


async def main() -> None:
    r = await call("new_part", template=tc_part_template(), name="delete_spike")
    doc = r["document"]
    print("part", doc, r.get("environment"))
    await oval(doc, "FRAME", 0)
    await oval(doc, "KEEP", 200)
    await oval(doc, "SELDEL", 400)
    w = server.worker.run
    print("bodies", await w(lambda app: bodies(app, doc)))
    # hand-edit stand-in: move FRAME's top face up 5 mm
    print("move_faces", json.dumps(await call("move_faces", document=doc, body="FRAME", side="top",
                                              direction=[0, 0, 1], distance=5))[:200])
    print("features", json.dumps(await call("list_features", document=doc))[:1500])
    print("dry", await call("delete_body", document=doc, body="FRAME"))
    for i in range(3):
        res = await call("delete_body", document=doc, body="FRAME", dry_run=False)
        print(f"delete #{i + 1}", json.dumps(res)[:400])
        if res.get("body_removed") or "ERROR" in res:
            break
    print("bodies", await w(lambda app: bodies(app, doc)))
    print("selectset", await w(lambda app: selectset_delete(app, doc, "SELDEL")))
    print("bodies", await w(lambda app: bodies(app, doc)))
    if "FRAME" in await w(lambda app: bodies(app, doc)):
        print("selectset FRAME", await w(lambda app: selectset_delete(app, doc, "FRAME")))
        print("bodies", await w(lambda app: bodies(app, doc)))
    print("features after", json.dumps(await call("list_features", document=doc))[:800])
    input("look in Solid Edge, then Enter to close the part... ") if "--wait" in sys.argv else None
    await w(lambda app: resolve_document(app, doc).Close(False))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
