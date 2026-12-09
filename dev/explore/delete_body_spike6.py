"""(c) heal the merged pieces away with Delete Faces, then delete the features. Variants for the face argument:
the Face itself, the feature's Faces collection. Then run design.delete_body."""
from __future__ import annotations

import asyncio
import json
import sys

sys.path.insert(0, r"c:\RYAN\SE MCP\dev\explore")
from delete_body_spike2 import bodies, call, oval, server, tc_part_template, resolve_document, part  # noqa: E402
from delete_body_spike3 import body_feats  # noqa: E402


def heal_small(app, doc, name, how):
    d = resolve_document(app, doc)
    m = part._model_named(d, name)
    log = []
    for f in body_feats(d, name):
        fs = f.Faces(1)
        if fs.Count > 2:
            continue
        try:
            if how == "face":
                for i in range(1, fs.Count + 1):
                    m.DeleteFaces.Add(fs.Item(i))
            else:
                m.DeleteFaces.Add(fs)
            log.append(f"{f.EdgebarName}: DeleteFaces ok")
        except Exception as e:  # noqa: BLE001
            log.append(f"{f.EdgebarName}: {e}")
    return log, [f"{f.EdgebarName}({f.Faces(1).Count})" for f in body_feats(d, name)]


async def main() -> None:
    r = await call("new_part", template=tc_part_template(), name="delete_spike6")
    doc = r["document"]
    await oval(doc, "A", 0)
    await oval(doc, "B", 200)
    await oval(doc, "KEEP", 400)
    w = server.worker.run
    start = await w(lambda app: bodies(app, doc))
    for n, how in (("A", "face"), ("B", "faces")):
        print(n, how, await w(lambda app, n=n, how=how: heal_small(app, doc, n, how)))
        print("   bodies", await w(lambda app: bodies(app, doc)))
        res = await call("delete_body", document=doc, body=n, dry_run=False)
        print("   delete_body:", json.dumps({k: res.get(k) for k in ("deleted_features", "body_removed", "check", "ERROR")}))
        now = await w(lambda app: bodies(app, doc))
        print("   bodies", now, "KEEP same:", now.get("KEEP") == start["KEEP"])
    await w(lambda app: resolve_document(app, doc).Close(False))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
