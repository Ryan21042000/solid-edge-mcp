"""DeleteEntities([Body]) follow-ups: feature tree after; a body whose cut also cut another body (shared feature);
a plain add_panel body; moved-face oval. Other bodies must not change."""
from __future__ import annotations

import asyncio
import sys

sys.path.insert(0, r"c:\RYAN\SE MCP\dev\explore")
from delete_body_spike2 import bodies, call, oval, server, tc_part_template, resolve_document, part  # noqa: E402
from delete_body_spike8 import delete_entities  # noqa: E402


def de_body(app, doc, name):
    d = resolve_document(app, doc)
    tree0 = [f.EdgebarName for f in d.DesignEdgebarFeatures]
    m = part._model_named(d, name)
    n0 = d.UndoTransactionCount()
    r = delete_entities(d, [m.Body])
    tree1 = [f.EdgebarName for f in d.DesignEdgebarFeatures]
    return {"returned": repr(r)[:80], "undo_steps": d.UndoTransactionCount() - n0,
            "left": name in [x.BodyName for x in part._design_models(d)],
            "tree_removed": [t for t in tree0 if t not in tree1], "tree_count": [len(tree0), len(tree1)]}


async def main() -> None:
    r = await call("new_part", template=tc_part_template(), name="delete_spike9")
    doc = r["document"]
    await oval(doc, "OVAL", 0)
    await oval(doc, "MOVED", 200)
    await call("move_faces", document=doc, body="MOVED", side="top", direction=[0, 0, 1], distance=5)
    await call("add_panels", document=doc, panels=[
        {"name": "PANEL", "x": 0, "y": 0, "z": 400, "width": 300, "depth": 200, "height": 20},
        {"name": "S1", "x": 0, "y": 0, "z": 600, "width": 300, "depth": 200, "height": 20},
        {"name": "S2", "x": 0, "y": 0, "z": 640, "width": 300, "depth": 200, "height": 20}])
    p = await call("sketch_circle", document=doc, plane="top", cx=150, cy=100, diameter=50, offset=590)
    c = await call("extrude", document=doc, profile_id=p["profile_id"], distance=100, mode="cut", cut_bodies=["S1", "S2"])
    print("shared cut:", c.get("check", c.get("ERROR", c.get("changes"))))
    print("dry S1:", await call("delete_body", document=doc, body="S1"))
    w = server.worker.run
    start = await w(lambda app: bodies(app, doc))
    print("start", start)
    for n in ("OVAL", "MOVED", "PANEL", "S1"):
        res = await w(lambda app, n=n: de_body(app, doc, n))
        now = await w(lambda app: bodies(app, doc))
        others = {k: v for k, v in start.items() if k != n and k in now}
        same = all(now[k] == v for k, v in others.items())
        print(n, res, "| others unchanged:", same, now)
        start = now
    e = await call("add_body", document=doc, name="AFTER")
    p = await call("sketch_rectangle", document=doc, plane="top", x=0, y=0, width=100, height=100, offset=900)
    print("extrude after:", (await call("extrude", document=doc, profile_id=p["profile_id"], distance=10, mode="add")).get("changes"))
    await w(lambda app: resolve_document(app, doc).Close(False))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
