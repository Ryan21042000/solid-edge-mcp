"""Live test: every write tool ends with the whole model in view (user request 2026-11-24: the screen stayed zoomed
in too close while tools worked). After each write, an extra View.Fit() must not change the camera (= already
fitted), and the camera must follow the model as it grows. NEW scratch part only; closed at the end.
Usage: .venv\\Scripts\\python.exe tests\\live\\live_fit_view.py"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path


from solid_edge_mcp import server  # noqa: E402
from solid_edge_mcp.se.session import resolve_document  # noqa: E402
from _templates import local_part_template  # noqa: E402

PART_TEMPLATE = local_part_template()
results: list[tuple[str, bool, str]] = []


async def call(_tool: str, **args):
    r = await server.mcp.call_tool(_tool, args)
    for c in r.content:
        if getattr(c, "type", "") == "text":
            try:
                return json.loads(c.text)
            except json.JSONDecodeError:
                return c.text
    return None


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


async def camera(doc: str, refit: bool = False) -> list[float]:
    """Camera of the doc's window (11 values); with refit, Fit() once more first (camera only)."""
    def job(app):
        v = resolve_document(app, doc).Windows.Item(1).View
        if refit:
            v.Fit()
        return list(v.GetCamera())
    return await server.worker.run(job)


def same(a: list[float], b: list[float], tol: float = 1e-6) -> bool:
    return all(abs(x - y) < tol for x, y in zip(a, b))


async def main() -> None:
    doc = (await call("new_part", template=PART_TEMPLATE, name="fit_view_test"))["document"]
    c0 = await camera(doc)
    await call("add_panels", document=doc, units="mm", panels=[
        {"name": "TOP", "x": -1200, "y": 0, "z": 700, "width": 2400, "depth": 600, "height": 25}])
    c1 = await camera(doc)
    check("after add_panels the view is already fitted", same(c1, await camera(doc, refit=True)), f"scale {c1[10]:.5f}")
    check("camera followed the 2400 mm panel (zoom changed)", not same(c0, c1), f"scale {c0[10]:.5f} -> {c1[10]:.5f}")
    # a small body far away: the view must zoom OUT to keep both in view
    await call("add_body", document=doc, name="FAR BLOCK")
    p = await call("sketch_rectangle", document=doc, plane="top", x=3000, y=0, width=50, height=50)
    await call("extrude", document=doc, profile_id=p["profile_id"], distance=50, direction="normal", mode="add")
    c2 = await camera(doc)
    check("after extrude the view is already fitted", same(c2, await camera(doc, refit=True)), f"scale {c2[10]:.5f}")
    check("view zoomed out for the far block", not same(c1, c2), f"scale {c1[10]:.5f} -> {c2[10]:.5f}")
    check("rotate_view keeps its own fit flag (excluded from auto-fit)", "rotate_view" in server._NO_AUTO_FIT)
    await call("close_scratch", document=doc)
    passed = sum(ok for _, ok, _ in results)
    print(f"\n{passed}/{len(results)} passed")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
