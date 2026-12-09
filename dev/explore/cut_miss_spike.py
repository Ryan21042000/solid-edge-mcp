"""extrude cut errors (G60 report item 3): cut region that touches NO material of cut_bodies; one that only
touches a face; one inside a body; and the report's case: profile on a plane offset -0.1875 in, depth 0.1875 in
going normal (up) = ends exactly at the body's bottom face."""
from __future__ import annotations

import asyncio
import json
import sys

sys.path.insert(0, r"c:\RYAN\SE MCP\dev\explore")
from delete_body_spike2 import call, server, tc_part_template, resolve_document  # noqa: E402


async def cut(doc, label, **kw):
    p = await call("sketch_rectangle", document=doc, plane="top", **{k: kw.pop(k) for k in ("x", "y", "width", "height", "offset")}, units=kw.get("units", "mm"))
    e = await call("extrude", document=doc, profile_id=p["profile_id"], mode="cut", cut_bodies=["A"], **kw)
    print(f"{label}: {json.dumps(e.get('changes', e))[:300]}")


async def main() -> None:
    r = await call("new_part", template=tc_part_template(), name="cut_miss")
    doc = r["document"]
    await call("add_panels", document=doc, panels=[{"name": "A", "x": 0, "y": 0, "z": 0, "width": 200, "depth": 200, "height": 20},
                                                   {"name": "B", "x": 300, "y": 0, "z": 0, "width": 200, "depth": 200, "height": 20}])
    await cut(doc, "1 far away (no material)", x=1000, y=0, width=50, height=50, offset=0, distance=20)
    await cut(doc, "2 over B only (cut_bodies=[A])", x=350, y=50, width=50, height=50, offset=0, distance=20)
    await cut(doc, "3 ends at A's bottom face (offset -5, up 5)", x=50, y=50, width=50, height=50, offset=-5, distance=5)
    await cut(doc, "4 report case inches (offset -0.1875, up 0.1875)", x=2, y=2, width=1, height=1, offset=-0.1875, distance=0.1875, units="in")
    await cut(doc, "5 normal cut inside A", x=50, y=50, width=50, height=50, offset=0, distance=10)
    await server.worker.run(lambda app: resolve_document(app, doc).Close(False))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
