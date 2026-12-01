"""Time Body.Volume vs the shell sum on every body of every open scratch part (read-only).
Usage (server venv): python dev/explore/volume_speed_probe.py"""
from __future__ import annotations

import asyncio
import time

from solid_edge_mcp.app import worker


def fn(app):
    rows = []
    for d in app.Documents:
        if "SE_MCP_Scratch" not in (d.FullName or ""):
            continue
        try:
            models = d.Models
        except Exception:  # noqa: BLE001 - not a part
            continue
        for i in range(1, models.Count + 1):
            m = models.Item(i)
            try:
                b = m.Body
            except Exception:  # noqa: BLE001
                continue
            t = time.perf_counter(); bv = b.Volume; t1 = time.perf_counter() - t
            t = time.perf_counter()
            sh = b.Shells
            sv = sum(sh.Item(k).Volume for k in range(1, sh.Count + 1))
            t2 = time.perf_counter() - t
            t = time.perf_counter(); sv2 = sum(sh.Item(k).Volume for k in range(1, sh.Count + 1)); t3 = time.perf_counter() - t
            rows.append((d.Name[-40:], m.BodyName, b.Faces(1).Count, round(t1, 3), round(t2, 3), round(t3, 3),
                         round((bv / sv - 1) * 100, 4) if sv else None))
    return rows


async def main():
    for r in sorted(await worker.run(fn), key=lambda r: -r[4])[:15]:
        print(r)


if __name__ == "__main__":
    worker.start()
    try:
        asyncio.run(main())
    finally:
        worker.stop()
