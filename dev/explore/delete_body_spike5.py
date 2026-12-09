"""Delete a merged body by selecting ALL its faces + SelectSet.Delete (= box-select + Delete key in synchronous).
Also: after it, are the body's features gone from the tree? Does KEEP stay the same? Oval with a cut, and a
second oval with a face move (the report's hand-edit case)."""
from __future__ import annotations

import asyncio
import sys

sys.path.insert(0, r"c:\RYAN\SE MCP\dev\explore")
from delete_body_spike2 import bodies, call, oval, server, tc_part_template, resolve_document, part  # noqa: E402


def faces_delete(app, doc, name):
    d = resolve_document(app, doc)
    m = part._model_named(d, name)
    tree_before = [f.EdgebarName for f in d.DesignEdgebarFeatures]
    fs = m.Body.Faces(1)
    ss = d.SelectSet
    ss.RemoveAll()
    for i in range(1, fs.Count + 1):
        ss.Add(fs.Item(i))
    n = ss.Count
    try:
        ss.Delete()
        res = "deleted"
    except Exception as e:  # noqa: BLE001
        res = f"raised {e}"
    ss.RemoveAll()
    tree_after = [f.EdgebarName for f in d.DesignEdgebarFeatures]
    left = [x.BodyName for x in part._design_models(d)]
    return {"selected_faces": n, "result": res, "body_left": name in left,
            "tree_removed": sorted(set(tree_before) - set(tree_after)), "tree_added": sorted(set(tree_after) - set(tree_before))}


async def main() -> None:
    r = await call("new_part", template=tc_part_template(), name="delete_spike5")
    doc = r["document"]
    await oval(doc, "OVAL", 0)
    await oval(doc, "MOVED", 200)
    await oval(doc, "KEEP", 400)
    await call("move_faces", document=doc, body="MOVED", side="top", direction=[0, 0, 1], distance=5)
    w = server.worker.run
    start = await w(lambda app: bodies(app, doc))
    print("start", start)
    for n in ("OVAL", "MOVED"):
        print(n, await w(lambda app, n=n: faces_delete(app, doc, n)))
        now = await w(lambda app: bodies(app, doc))
        print("   bodies", now, "KEEP same:", now.get("KEEP") == start["KEEP"])
    # can the part still be modelled afterwards?
    await call("add_body", document=doc, name="AFTER")
    p = await call("sketch_rectangle", document=doc, plane="top", x=0, y=0, width=100, height=100, offset=600)
    e = await call("extrude", document=doc, profile_id=p["profile_id"], distance=10, mode="add")
    print("extrude after:", e.get("check", e))
    if "--wait" in sys.argv:
        input("Enter to close... ")
    await w(lambda app: resolve_document(app, doc).Close(False))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
