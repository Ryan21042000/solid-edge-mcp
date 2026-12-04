"""Spike 2026-12-04 (G51 follow-up): Part Copy from a part that is OPEN in Solid Edge (the user's workflow: open the
standard part from Teamcenter, then the server copies it into the model). Source = an open document (read only),
target = a new unsaved part. Questions: does AddCopiedPart take an open doc's FullName; how many bodies does a
MULTI-body source give; does the copy land at the source's own coordinates (compare boxes); unsaved edits in the
source (dirty) - copied or not? Also: SyncRotate of the copied body about an axis through the origin.
Usage: solid-edge-mcp\.venv\Scripts\python.exe dev\explore\part_copy_open_probe.py <open source name>"""
from __future__ import annotations

import asyncio
import json
import math
import sys
import time

from solid_edge_mcp import server
from solid_edge_mcp.app import _scratch_doc, worker
from solid_edge_mcp.core.safety import quiet_alerts
from solid_edge_mcp.core.util import items, safe
from solid_edge_mcp.se import design, part
from solid_edge_mcp.se.session import resolve_document


async def call(tool: str, **args):
    try:
        r = await server.mcp.call_tool(tool, args)
    except Exception as e:  # noqa: BLE001
        return {"ERROR": f"{e!r:.400}"}
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


def r2(box):
    mn, mx, vol = box
    return [round(v, 2) for v in mn], [round(v, 2) for v in mx], round(vol)


def envelope(boxes: dict):
    mns = [b[0] for b in boxes.values()]
    mxs = [b[1] for b in boxes.values()]
    return ([round(min(v[i] for v in mns), 2) for i in range(3)], [round(max(v[i] for v in mxs), 2) for i in range(3)],
            round(sum(b[2] for b in boxes.values())))


def probe(app, source: str, target: str) -> dict:
    src = resolve_document(app, source)
    res = {"source": src.FullName, "source_dirty": safe(lambda: src.Dirty), "source_readonly": safe(lambda: src.ReadOnly)}
    sb = design._all_boxes(src)
    res["source_bodies"] = len(sb)
    res["source_envelope"] = envelope(sb)
    doc = _scratch_doc(app, target)
    t0 = time.perf_counter()
    try:
        with quiet_alerts(app):
            m = doc.Models.AddCopiedPart(src.FullName)
        res["call"] = f"ok {time.perf_counter() - t0:.2f}s"
    except Exception as e:  # noqa: BLE001
        res["call"] = f"ERROR {e!r:.400}"
        return res
    tb = design._all_boxes(doc)
    res["target_bodies"] = {n: r2(b) for n, b in tb.items()}
    res["target_envelope"] = envelope(tb)
    res["returned"] = safe(lambda: m.BodyName)
    res["shells_in_copy"] = safe(lambda: m.Body.Shells.Count)
    # rotate the copy 90 deg about z through the ORIGIN (source origin)
    faces = design._faces(m)
    doc.SuspendLiveRules(True)
    try:
        with quiet_alerts(app):
            m.SyncRotate(len(faces), faces, 0, 1, None, 0, 0, 0, None, 0, 0, 0.1, math.radians(90), False, False)
        res["rotate_about_origin"] = {n: r2(b) for n, b in design._all_boxes(doc).items()}
    except Exception as e:  # noqa: BLE001
        res["rotate_about_origin"] = f"ERROR {e!r:.300}"
    return res


async def main(source: str) -> None:
    r = await call("new_part", template=r"Company\CompanyPart.par", name="part_copy_open_probe")
    target = r["document"]
    out = {"target": target}
    out.update(await worker.run(lambda app: probe(app, source, target)))
    print(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main(sys.argv[1]))
    finally:
        server.worker.stop()
