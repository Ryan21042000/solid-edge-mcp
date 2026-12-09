"""(e) cut a merged body away completely: extrude cut through a rectangle bigger than its box, cut_bodies=[it]."""
from __future__ import annotations

import asyncio
import json
import sys

sys.path.insert(0, r"c:\RYAN\SE MCP\dev\explore")
from delete_body_spike2 import bodies, call, oval, server, tc_part_template, resolve_document, part  # noqa: E402


async def main() -> None:
    r = await call("new_part", template=tc_part_template(), name="delete_spike7")
    doc = r["document"]
    await oval(doc, "A", 0)
    await oval(doc, "KEEP", 200)
    w = server.worker.run
    print("start", await w(lambda app: bodies(app, doc)))
    p = await call("sketch_rectangle", document=doc, plane="top", x=-100, y=-50, width=800, height=400, offset=-10)
    e = await call("extrude", document=doc, profile_id=p["profile_id"], distance=40, mode="cut", cut_bodies=["A"])
    print("cut:", json.dumps(e)[:500])
    print("bodies", await w(lambda app: bodies(app, doc)))
    print("design models:", await w(lambda app: [m.BodyName for m in part._design_models(resolve_document(app, doc))]))
    print("all models:", await w(lambda app: [(m.BodyName if hasattr(m, 'BodyName') else '?') for m in resolve_document(app, doc).Models]))
    await w(lambda app: resolve_document(app, doc).Close(False))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
