"""Which features of a merged oval body refuse Delete()? One at a time, newest first, volume + feature count after
each. Also: does a single-protrusion body delete? And Status / face count of each feature first."""
from __future__ import annotations

import asyncio
import sys

sys.path.insert(0, r"c:\RYAN\SE MCP\dev\explore")
from delete_body_spike2 import bodies, call, oval, server, tc_part_template, resolve_document, part  # noqa: E402
from delete_body_spike3 import body_feats  # noqa: E402


def step(app, doc, name):
    d = resolve_document(app, doc)
    feats = body_feats(d, name)
    info = []
    for f in feats:
        nf = f.Faces(1).Count
        info.append(f"{f.EdgebarName}({nf} faces)")
    if not feats:
        return info, None
    f = feats[-1]
    label = f.EdgebarName
    try:
        r = f.Delete()
        res = f"Delete({label}) -> {r!r}"
    except Exception as e:  # noqa: BLE001
        res = f"Delete({label}) raised {e}"
    still = [x.EdgebarName for x in d.DesignEdgebarFeatures]
    return info, res + f"; still in tree: {label in still}; tree count {len(still)}"


async def main() -> None:
    r = await call("new_part", template=tc_part_template(), name="delete_spike4")
    doc = r["document"]
    await oval(doc, "OVAL", 0)
    await oval(doc, "KEEP", 200)
    w = server.worker.run
    for i in range(5):
        info, res = await w(lambda app: step(app, doc, "OVAL"))
        print("features:", info)
        if res is None:
            break
        print("  ", res, "| bodies", await w(lambda app: bodies(app, doc)))
    await w(lambda app: resolve_document(app, doc).Close(False))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
