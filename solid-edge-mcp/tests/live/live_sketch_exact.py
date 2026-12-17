"""Live: sketch_profile exact=true (lines + true arcs, G77) on a NEW unsaved test part: a box, then a rounded-corner
cut (2 lines + 1 arc, the panel's failing case) and an exact rounded plate added as a body; volumes checked against
expected_area_mm2. The part is closed UNSAVED at the end (online) / left in scratch (offline).
Usage: .venv\\Scripts\\python.exe tests\\live\\live_sketch_exact.py"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from live_drawing_edit import attempt, call, check, results  # noqa: F401
from solid_edge_mcp.app import worker
from solid_edge_mcp.core import environment
from solid_edge_mcp.core.util import items

TEMPLATES = json.loads((Path(__file__).parent / "local_templates.json").read_text(encoding="utf-8"))


def vol(info: dict, name: str) -> float:
    lists = [v for v in info.values() if isinstance(v, list)]
    for b in (x for l in lists for x in l if isinstance(x, dict)):
        if b.get("name") == name:
            return float(b.get("volume_mm3") or 0)
    return -1.0


async def main() -> None:
    worker.start()
    online = await worker.run(lambda app: environment.current(app) == environment.ONLINE)
    p = await call("new_part", template=TEMPLATES["tc_part" if online else "local_part"], name="exact_test")
    doc = p["document"]
    print("test part:", doc)
    try:
        await call("add_body", document=doc, name="BLOCK")
        await call("add_panel", document=doc, x_mm=0, y_mm=0, z_mm=0, width_mm=100, depth_mm=40, height_mm=60)
        v0 = vol(await call("list_bodies", document=doc), "BLOCK")
        # corner round cut on the front plane (sketch a = X, b = Z), R20 at the block's (100, 60) corner
        tangent = [[80, 60, 0], [100, 60, 20], [100, 40, 0], [110, 40, 0], [110, 70, 0], [80, 70, 0]]
        past = [[79.5, 60.5, 0], [100.5, 60.5, 20.5], [100.5, 39.5, 0], [110, 39.5, 0], [110, 70, 0], [79.5, 70, 0]]
        s = await attempt("exact corner profile", "sketch_profile", document=doc, plane="front", corners=past,
                          exact=True)
        check("profile has true arcs", s and s.get("arcs") == 1 and s.get("exact") is True, s)
        if s:
            c = await attempt("corner cut (outline past the faces)", "extrude", document=doc,
                              profile_id=s["profile_id"], mode="cut", through_all=True, direction="reverse",
                              cut_bodies=["BLOCK"])
            v1 = vol(await call("list_bodies", document=doc), "BLOCK")
            check("corner cut removed only the corner", c and not c.get("warning") and 2000 < v0 - v1 < 4000,
                  {"removed": v0 - v1, "warning": c and c.get("warning")})
        await call("add_body", document=doc, name="BLOCK2")
        await call("add_panel", document=doc, x_mm=0, y_mm=0, z_mm=100, width_mm=100, depth_mm=40, height_mm=60)
        t = await call("sketch_profile", document=doc, plane="front", exact=True,
                       corners=[[a, b + 100, r] for a, b, r in tangent])
        try:
            c2 = await call("extrude", document=doc, profile_id=t["profile_id"], mode="cut", through_all=True,
                            direction="reverse", cut_bodies=["BLOCK2"])
            check("tangent outline: wrong side reported", "WRONG SIDE" in str(c2.get("warning")), c2.get("warning"))
        except Exception as e:  # noqa: BLE001 - Solid Edge may refuse it outright: fine, nothing hidden
            check("tangent outline: refused", "0x8000" in str(e) or "no material" in str(e), e)
        await call("add_body", document=doc, name="PLATE")
        s2 = await attempt("exact plate profile", "sketch_profile", document=doc, plane="top", offset=100,
                           corners=[[0, 0, 5], [50, 0, 0], [50, 30, 10], [0, 30, 0]], exact=True)
        if s2:
            e = await attempt("extrude plate", "extrude", document=doc, profile_id=s2["profile_id"], distance=10)
            vp = vol(await call("list_bodies", document=doc), "PLATE")
            check("plate volume = area x 10", e and abs(vp - s2["expected_area_mm2"] * 10) < 1.0,
                  {"vol": vp, "area": s2["expected_area_mm2"]})
    finally:
        def close(app):
            d = next(d for d in items(app.Documents) if str(d.Name) == Path(doc).name)
            if online and not d.Path:
                d.Close(False)
                return "closed unsaved"
            return "left in scratch"
        print("cleanup:", await worker.run(close, retry_busy=False))
        print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed")
        for n, ok, d in results:
            if not ok:
                print("  FAIL", n, d)
        worker.stop()


import math  # noqa: E402

if __name__ == "__main__":
    asyncio.run(main())
