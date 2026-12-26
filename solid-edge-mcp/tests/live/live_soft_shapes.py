"""Live test: soft and curved shapes (soft_block, dome_face, pad_face, add_bar, section_body, skin_surface).
OFFLINE (scratch part). Checks sizes, volumes against formulas where there is one, sharp edges left and the tools' own `check`.
Usage: .venv\\Scripts\\python.exe tests\\live\\live_soft_shapes.py"""
from __future__ import annotations

import asyncio
import json
import math

from solid_edge_mcp import server
from _templates import tc_part_template  # noqa: E402

results: list[tuple[str, bool, str]] = []


async def call(_tool: str, **args):
    r = await server.mcp.call_tool(_tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


async def refused(label: str, says: str, tool: str, **args) -> None:
    try:
        await call(tool, **args)
        check(label, False, "it was not refused")
    except Exception as e:  # noqa: BLE001
        check(label, says in str(e), str(e)[:160])


def size(b: dict) -> list[float]:
    return b["box"]["size"]


def near(a, b, tol: float = 0.02) -> bool:
    return all(abs(x - y) <= tol for x, y in zip(a, b))


async def main() -> None:
    doc = (await call("new_part", template=tc_part_template(), name="soft_shapes"))["document"]
    print("part:", doc)

    r = await call("soft_block", document=doc, name="BLOCK", corner=[0, 0, 0], size=[600, 550, 140], dome_top=20, dome_sides=[8, 5, 0, 5],
                   edge=80, round_corners=30, round_top=20, round_bottom=6)
    check("padded block: exact size, nothing sharp", near(size(r), [600, 550, 140]) and r["check"] == "ok" and not r["sharp_edges_left"], str(r))
    r = await call("soft_block", document=doc, name="LEAN", corner=[1000, 0, 0], size=[500, 400, 90], u_dir="x", v_dir=[0, -0.2, 1], dome_top=15,
                   dome_bottom=5, round_corners=30, round_top=15, round_bottom=15)
    check("leaning block", r["check"] == "ok" and abs(size(r)[0] - 500) < 0.02, str(size(r)))
    r = await call("soft_block", document=doc, name="ROUND", corner=[2000, 0, 0], size=100, outline=[[-200, 0, 1], [200, 0, 1]], dome_top=18,
                   round_top=20)
    check("round block from two arcs", near(size(r), [400, 400, 100]) and r["check"] == "ok", str(size(r)))
    await refused("domes that leave nothing of the sides", "nothing is left of the sides", "soft_block", document=doc, name="NO", corner=[0, 0, 500],
                  size=[300, 300, 20], dome_top=15, dome_bottom=10)

    r = await call("soft_block", document=doc, name="BOARD", corner=[0, 1000, 0], size=[500, 450, 25], round_corners=[60, 60, 0, 0])
    r = await call("pad_face", document=doc, body="BOARD", at=[250, 1200, 25], name="PAD", thickness=50, crown=12, edge=75, round_top=12, round_bottom=3,
                   round_corners=25)
    check("pad on a flat face", near(size(r), [500, 450, 50]) and r["check"] == "ok" and not r["sharp_edges_left"], str(size(r)))
    r = await call("section_body", document=doc, name="CURVED", sections=[
        [[x, y, 0.0005 * (x - 250) ** 2 + 0.0002 * y * y + z] for x, z in ((0, 0), (125, 0), (250, 0), (375, 0), (500, 0), (500, 18), (375, 18),
                                                                          (250, 18), (125, 18), (0, 18))]
        for y in (2000, 2150, 2300, 2450)], corners=[0, 4, 5, 9])
    check("curved board through 4 sections", r["check"] == "ok", str(r)[:200])
    z = 0.0002 * 2225 ** 2 + 18
    r = await call("pad_face", document=doc, body="CURVED", at=[250, 2225, z], name="CURVED PAD", thickness=30, crown=8, edge=60, round_top=10)
    check("pad on a free-form face", r["check"] == "ok" and r["face"] == "other", str(r)[:200])

    r = await call("add_rod", document=doc, name="POST", start=[3000, 0, 0], end=[3000, 0, 400], diameter=120)
    r = await call("dome_face", document=doc, body="POST", at=[3000, 0, 400], height=10)
    check("crown on a round end", r["check"] == "ok" and near([r["after"]["size"][2]], [400]), str(r["after"]))

    r = await call("add_bar", document=doc, name="TAPER", path=[[0, 3000, 0], [0, 3000, 400]], sizes=[25, 38])
    v = math.pi / 3 * 400 * (12.5 ** 2 + 12.5 * 19 + 19 ** 2)
    check("tapered round bar: volume of a cone frustum", abs(r["box"]["volume_mm3"] / v - 1) < 1e-4, f"{r['box']['volume_mm3']:.1f} / {v:.1f}")
    r = await call("add_bar", document=doc, name="BENT", path=[[300, 3000, 0], [300, 3000, 300], [700, 3000, 300], [700, 3000, 0]], size=20,
                   bend_radius=60, wall=2)
    check("bent tube", r["check"] == "ok", str(r)[:200])
    r = await call("add_bar", document=doc, name="ARCHED", smooth=True, section="rect", size=[20, 60], round_edges=5,
                   path=[[1000, 3000, 0], [1100, 3000, 60], [1250, 3000, 85], [1400, 3000, 60], [1500, 3000, 0]])
    check("curved rail with rounded edges", r["check"] == "ok", str(r)[:200])

    s = await call("skin_surface", document=doc, sections=[[[0, 4000 + 100 * k, 20 * k * k], [150, 4000 + 100 * k, 40 + 10 * k],
                                                           [300, 4000 + 100 * k, 20 * k]] for k in range(4)])
    check("skin through 4 curves", s["surface_id"].startswith("S"), str(s)[:160])

    b = await call("check_design", document=doc)
    print(json.dumps(b)[:300])
    bad = [x for x in results if not x[1]]
    print(f"\n{len(results) - len(bad)} of {len(results)} passed")
    if (await call("get_session_info"))["environment"] == "offline":      # online the part stays open, unsaved
        await call("close_scratch", document=doc, save=False)


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
