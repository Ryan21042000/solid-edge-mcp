"""delete_body variants (after spike2 reproduced the bug). Each variant on a fresh oval body; KEEP must not change.
A: no face move, current delete_body. B: move, activate body, delete features. C: move, delete features in
forward order. D: move, all features in the SelectSet, SelectSet.Delete. E: move, DeleteFaces.AddNoHeal on all
faces. F: move, DeleteFaces.Add on all faces."""
from __future__ import annotations

import asyncio
import json
import sys

sys.path.insert(0, r"c:\RYAN\SE MCP\dev\explore")
from delete_body_spike2 import bodies, call, oval, server, tc_part_template, resolve_document, part  # noqa: E402
from solid_edge_mcp.se import design  # noqa: E402


def body_feats(d, name):
    prints = {design._fingerprint(x.Body): x.BodyName for x in part._design_models(d)}
    out = []
    for f in list(d.DesignEdgebarFeatures):
        o = design._feature_owners(f, prints)
        if o == {name}:
            out.append(f)
    return out


def variant(app, doc, name, how):
    d = resolve_document(app, doc)
    m = part._model_named(d, name)
    try:
        if how in ("B", "C", "D"):
            feats = body_feats(d, name)
            if how == "B":
                m.ActivateBody()
                for f in reversed(feats):
                    f.Delete()
            elif how == "C":
                for f in feats:
                    f.Delete()
            else:
                ss = d.SelectSet
                ss.RemoveAll()
                for f in feats:
                    ss.Add(f)
                ss.Delete()
                ss.RemoveAll()
        else:
            faces = m.Body.Faces(1)  # igQueryAll
            if how == "E":
                m.DeleteFaces.AddNoHeal(faces)
            else:
                m.DeleteFaces.Add(faces)
        return "called"
    except Exception as e:  # noqa: BLE001
        return f"{type(e).__name__}: {e}"


async def main() -> None:
    r = await call("new_part", template=tc_part_template(), name="delete_spike3")
    doc = r["document"]
    print("part", doc, r.get("environment"))
    names = {"A": 0, "B": 200, "C": 400, "D": 600, "E": 800, "F": 1000}
    for n, z in names.items():
        await oval(doc, n, z)
    await oval(doc, "KEEP", 1200)
    w = server.worker.run
    for n in "BCDEF":
        await call("move_faces", document=doc, body=n, side="top", direction=[0, 0, 1], distance=5)
    start = await w(lambda app: bodies(app, doc))
    print("start", start)
    res = await call("delete_body", document=doc, body="A", dry_run=False)
    print("A (no move, delete_body):", res.get("check"), res.get("body_removed"), res.get("ERROR", ""))
    for n in "BCDEF":
        out = await w(lambda app, n=n: variant(app, doc, n, n))
        now = await w(lambda app: bodies(app, doc))
        print(f"{n}: {out}; removed={n not in now}; vol {start[n]} -> {now.get(n)}; KEEP same={now['KEEP'] == start['KEEP']}")
    print("end", await w(lambda app: bodies(app, doc)))
    if "--wait" in sys.argv:
        input("Enter to close... ")
    await w(lambda app: resolve_document(app, doc).Close(False))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
