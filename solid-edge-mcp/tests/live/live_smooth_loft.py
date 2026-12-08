"""Live test of SMOOTH (spline) sections + loft through the MCP tool path, NEW scratch part (mm). 2026-11-27.
Usage: .venv\\Scripts\\python.exe tests\\live\\live_smooth_loft.py
Uses the MODEL smooth sections (dev/explore/step_sections/smooth_sections.json, build_smooth_sections.py)."""
from __future__ import annotations

import asyncio
import json
import math
import sys
from pathlib import Path


from solid_edge_mcp import server  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402
from _templates import local_part_template  # noqa: E402

PART_TEMPLATE = local_part_template()
DATA = Path(__file__).resolve().parents[3] / "dev" / "explore" / "step_sections" / "smooth_sections.json"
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


def vol_of(r: dict, name: str) -> float:
    return next(b for b in r["bodies"] if b["name"] == name)["volume_mm3"]


async def sections(doc, secs, split=None):
    ids = []
    for s in secs:
        r = await call("sketch_from_points", document=doc, plane=s["plane"], points=s["points_mm"],
                       offset=s["offset_mm"], smooth=True, split_at=split(s) if split else None)
        ids.append(r["profile_id"])
    return ids


async def main() -> None:
    data = json.loads(DATA.read_text())
    doc = (await call("new_part", template=PART_TEMPLATE, name="smooth_loft_test"))["document"]

    # 1 smooth circle sections: D100 -> D60 over 200 = frustum (spline through 40 points of a circle)
    def circle(d, n=40):
        return [[d / 2 * math.cos(2 * math.pi * k / n) + 600, d / 2 * math.sin(2 * math.pi * k / n)] for k in range(n)]
    await call("add_body", document=doc, name="SMOOTH FRUSTUM")
    a = await call("sketch_from_points", document=doc, plane="top", points=circle(100), smooth=True)
    b = await call("sketch_from_points", document=doc, plane="top", points=circle(60), offset=200, smooth=True)
    check("smooth sketch: one closed spline", a.get("segments") == 1 and "closed" in a.get("curve", ""), str(a.get("curve")))
    r = await call("loft", document=doc, profile_ids=[a["profile_id"], b["profile_id"]])
    exp = math.pi * 200 / 3 * (50 ** 2 + 50 * 30 + 30 ** 2)
    v = vol_of(r, "SMOOTH FRUSTUM")
    check("smooth loft: circle sections = frustum within 0.2 %", abs(v / exp - 1) < 0.002, f"{v} / {round(exp, 1)}")

    # 2 polygon default unchanged; split_at without smooth refused
    p = await call("sketch_from_points", document=doc, plane="top", points=[[0, 0], [10, 0], [10, 10]])
    check("default sketch_from_points is still a polygon", p.get("segments") == 3 and "curve" not in p, str(p))
    try:
        await call("sketch_from_points", document=doc, plane="top", points=[[0, 0], [10, 0], [10, 10], [0, 10]],
                   split_at=[2])
        check("split_at without smooth refused", False, "not refused")
    except ToolError as e:
        check("split_at without smooth refused", True, str(e)[:100])

    # 3 MODEL seat: 17 closed smooth sections, rounded front
    await call("add_body", document=doc, name="SEAT CUSHION")
    r = await call("loft", document=doc, profile_ids=await sections(doc, data["seat"]))
    v = vol_of(r, "SEAT CUSHION")
    check("MODEL seat: smooth loft, volume as spike 7 (24,396,895)", abs(v - 24396895.4) < 50, str(v))

    # 4 MODEL shell main y -12..13.9: split at the deck centre (2 pieces); closed splines would fold here
    main = [s for s in data["shell"] if s["c"] >= -12.0 - 1e-9]
    nose = [s for s in data["shell"] if s["c"] <= -12.0 + 1e-9]
    half = lambda s: [len(s["points_mm"]) // 2]  # noqa: E731
    await call("add_body", document=doc, name="SHELL")
    r = await call("sketch_from_points", document=doc, plane=main[0]["plane"], points=main[0]["points_mm"],
                   offset=main[0]["offset_mm"], smooth=True, split_at=half(main[0]))
    check("split_at -> 2 pieces with SMOOTH joints (closed spline split)",
          r.get("segments") == 2 and "smooth joints" in r.get("curve", ""), str(r.get("curve")))
    ids = [r["profile_id"]] + await sections(doc, main[1:], half)
    r = await call("loft", document=doc, profile_ids=ids)
    v_main = vol_of(r, "SHELL")
    # spike 12 (open pieces, corner joints) gave 46,618,166; one split closed spline is a slightly different curve
    check("MODEL shell main (21 sections, split): volume within 1.5 % of spike 12", abs(v_main / 46618166.5 - 1) < 0.015,
          str(v_main))

    # 5 nose: 2-section lofts into SHELL
    for s0, s1 in zip(nose, nose[1:]):
        ids = await sections(doc, [s0, s1], half)
        r = await call("loft", document=doc, profile_ids=ids, body="SHELL")
    v = vol_of(r, "SHELL")
    check("MODEL shell nose pairs added (more material than the main)", v > v_main + 1000, f"{v_main} -> {v}")

    # 5b three split points: [n/4, n/2] -> 3 pieces, smooth joints (or the reported corner-joint fallback)
    s = main[5]
    n = len(s["points_mm"])
    r = await call("sketch_from_points", document=doc, plane=s["plane"], points=s["points_mm"],
                   offset=s["offset_mm"] + 2000, smooth=True, split_at=[n // 4, n // 2])
    check("split_at with 2 indices -> 3 pieces, smooth joints",
          r.get("segments") == 3 and "smooth joints" in r.get("curve", ""), str(r.get("curve")))

    # 6 a loft that cannot be built now RAISES (closed splines on deep U sections fold)
    await call("add_body", document=doc, name="FOLDS")
    u = [s for s in data["shell"] if s["c"] in (-8.0, -6.0)]
    ids = await sections(doc, u)
    try:
        await call("loft", document=doc, profile_ids=ids)
        check("failed loft raises (no silent empty body)", False, "no error")
    except ToolError as e:
        check("failed loft raises (no silent empty body)", "no solid" in str(e), str(e)[:120])

    await call("close_scratch", document=doc)
    passed = sum(ok for _, ok, _ in results)
    print(f"\n{passed}/{len(results)} passed")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
