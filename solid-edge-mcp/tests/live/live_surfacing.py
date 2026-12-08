"""Live test: surfacing tools (curve_3d, cross_curve, surface_patch, extrude_surface, skin_surface,
surfaces_to_solid, cut_with_surface, list_surfaces). Online (new unsaved part, left open) or offline (scratch).
Mirrors the proven spikes (gotchas G35-G37):
  A stitch: crowned top (guide wire) + 4 walls + bottom, all from shared curves -> closed solid
  B intersect: extruded wall tube + oversized crowned top + bottom -> 16,712,504 mm3 (spike S5)
  C cross curve: plan (top) x side (right) outlines -> one 3D curve
  D cut_with_surface: a box cut by a crowned surface (remove above)
  E skin_surface: 2 front sections + a centre guide
Usage: .venv\\Scripts\\python.exe tests\\live\\live_surfacing.py"""
from __future__ import annotations

import asyncio
import json
import math

from solid_edge_mcp import server
from mcp.server.mcpserver.exceptions import ToolError
from _templates import tc_part_template  # noqa: E402

results: list[tuple[str, bool, str]] = []


async def call(tool: str, **args):
    r = await server.mcp.call_tool(tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


def bow(a, b, rise, n=7):
    """a -> b bowing up by `rise` (sine), exact corners."""
    return [[a[0] + (b[0] - a[0]) * i / (n - 1), a[1] + (b[1] - a[1]) * i / (n - 1),
             a[2] + (b[2] - a[2]) * i / (n - 1) + rise * math.sin(math.pi * i / (n - 1))] for i in range(n)]


async def attempt(label, coro):
    try:
        return await coro
    except ToolError as e:
        check(label, False, str(e)[:300])
        return None


async def main() -> None:
    s = await call("get_session_info")
    doc = (await call("new_part", template=tc_part_template(), name="surf_test"))["document"]
    print("part:", doc, "environment:", s["environment"])
    W, D = 200.0, 150.0

    async def c3(pts):
        return (await call("curve_3d", document=doc, points=pts))["curve_id"]

    # A. stitch a closed set
    a, b, c, d = [-W, -D, 0.0], [W, -D, 0.0], [W, D, 0.0], [-W, D, 0.0]
    z0 = -100.0
    ab, bc, cd, da = await c3(bow(a, b, 30)), await c3(bow(b, c, 20)), await c3(bow(c, d, 30)), await c3(bow(d, a, 20))
    g = await c3([[0, -D, 30], [0, -D / 2, 68], [0, 0, 80], [0, D / 2, 68], [0, D, 30]])
    lo = {k: [p[0], p[1], z0] for k, p in zip("abcd", (a, b, c, d))}
    vert = {k: await c3([p, [p[0], p[1], (p[2] + z0) / 2], lo[k]]) for k, p in zip("abcd", (a, b, c, d))}
    bot = {k: await c3([lo[k[0]], lo[k[1]]]) for k in ("ab", "bc", "cd", "da")}
    top = await attempt("A top patch", call("surface_patch", document=doc, boundary=[ab, bc, cd, da], guides=[g]))
    if top:
        check("A crowned top patch reaches the guide (z max ~80)", abs(top["range_mm"][1][2] - 80) < 2,
              f"range {top['range_mm']} area {top['area_mm2']}")
    walls = []
    for curve_top, p, q, bk in ((ab, "a", "b", "ab"), (bc, "b", "c", "bc"), (cd, "c", "d", "cd"), (da, "d", "a", "da")):
        w = await attempt(f"A wall {bk}", call("surface_patch", document=doc,
                                               boundary=[curve_top, vert[q], bot[bk], vert[p]]))
        walls.append(w)
    bottom = await attempt("A bottom", call("surface_patch", document=doc, boundary=[bot[k] for k in ("ab", "bc", "cd", "da")]))
    try:
        await call("surface_patch", document=doc, boundary=[ab, bc, vert["a"]])
        check("A refuses an open loop", False, "patch was made")
    except ToolError as e:
        check("A refuses an open loop", "do not meet" in str(e), str(e)[-90:])
    if top and bottom and all(walls):
        sol = await attempt("A stitch", call("surfaces_to_solid", document=doc, method="stitch", name="STITCHED",
                                             surfaces=[top["surface_id"], *[w["surface_id"] for w in walls],
                                                       bottom["surface_id"]]))
        if sol:
            v = sol["design_body"]["volume_mm3"]
            check("A stitch -> solid STITCHED > box 400x300x100", v > 12e6 and sol["design_body"]["faces"] == 6,
                  json.dumps(sol["design_body"]))

    # B. intersect (spike S5 at x 1400)
    X = 1400.0
    pr = await call("sketch_rectangle", document=doc, plane="top", x=X - W, y=-D, width=2 * W,
                    height=2 * D, offset=-150)
    tube = await attempt("B tube", call("extrude_surface", document=doc, profile_id=pr["profile_id"], distance=350))
    Wo, Do = W + 60, D + 60
    ta, tb, tc, td = [X - Wo, -Do, 0.0], [X + Wo, -Do, 0.0], [X + Wo, Do, 0.0], [X - Wo, Do, 0.0]
    tcs = [await c3(bow(ta, tb, 30)), await c3(bow(tb, tc, 20)), await c3(bow(tc, td, 30)), await c3(bow(td, ta, 20))]
    top2 = await call("surface_patch", document=doc, boundary=tcs)
    bc_ = [[X - Wo, -Do, z0], [X + Wo, -Do, z0], [X + Wo, Do, z0], [X - Wo, Do, z0]]
    bcs = [await c3([bc_[i], bc_[(i + 1) % 4]]) for i in range(4)]
    bot2 = await call("surface_patch", document=doc, boundary=bcs)
    if tube:
        sol = await attempt("B intersect", call("surfaces_to_solid", document=doc, name="INTERSECTED",
                                                surfaces=[tube["surface_id"], top2["surface_id"],
                                                          bot2["surface_id"]]))
        if sol:
            v = sol["design_body"]["volume_mm3"]
            check("B intersect = spike S5 volume 16,712,504", abs(v - 16712504) < 50, f"{v}")

    # C. cross curve
    cc = await attempt("C cross_curve", call("cross_curve", document=doc, view1="top",
                                             points1=[[-200, -100], [-100, -125], [0, -132], [100, -125], [200, -100]],
                                             view2="right", points2=[[-160, 10], [-132, 40], [-110, 55], [-80, 60]]))
    if cc:
        check("C cross curve: plan x from -200 to 200", abs(cc["range_mm"][0][0] + 200) < 1
              and abs(cc["range_mm"][1][0] - 200) < 1, json.dumps(cc))

    # D. cut with a surface
    X = 2800.0
    await call("add_body", document=doc, name="BLOCK")
    await call("add_panel", document=doc, x_mm=X - 200, y_mm=-150, z_mm=0, width_mm=400, depth_mm=300,
               height_mm=200)
    pa, pb, pc, pd = [X - 260, -210, 120.0], [X + 260, -210, 120.0], [X + 260, 210, 120.0], [X - 260, 210, 120.0]
    cs = [await c3(bow(pa, pb, 30)), await c3(bow(pb, pc, 30)), await c3(bow(pc, pd, 30)), await c3(bow(pd, pa, 30))]
    cut_s = await call("surface_patch", document=doc, boundary=cs)
    cut = await attempt("D cut", call("cut_with_surface", document=doc, body="BLOCK", surface=cut_s["surface_id"],
                                      remove_toward=[0, 0, 1]))
    if cut:
        bx = {b["name"]: b for b in (await call("list_bodies", document=doc))["design_bodies"]}["BLOCK"]
        v = cut["volume_after_mm3"]
        check("D cut: lower part kept (removed > 0, top now below 200, kept > box below z 120)",
              cut["removed_mm3"] > 0 and bx["bbox_max_mm"][2] < 199.5 and v > 400 * 300 * 120,
              f"removed {cut['removed_mm3']}, kept {v}, top z {bx['bbox_max_mm'][2]}")

    # E. skin through 2 sections + centre guide
    X = 4200.0
    xs = [-250, -150, -50, 0, 50, 150, 250]
    s1 = [[X + x, -150, 40 * math.cos(x / 250 * math.pi / 2)] for x in xs]
    s2 = [[X + x, 150, 60 * math.cos(x / 250 * math.pi / 2)] for x in xs]
    sk = await attempt("E skin", call("skin_surface", document=doc,
                                      sections=[{"plane": "front", "points": s1}, {"plane": "front", "points": s2}],
                                      guides=[[[X, -150, 40], [X, 0, 90], [X, 150, 60]]]))
    if sk:
        # GetRange is loose on spline faces (G37): check the middle point, which lies on the guide crest
        check("E skin passes the guide crest (middle point z ~90)", abs(sk["point_mm"][2] - 90) < 1.5
              and abs(sk["point_mm"][0] - X) < 1, f"middle {sk['point_mm']} area {sk['area_mm2']}")

    ls = await call("list_surfaces", document=doc)
    check("list_surfaces lists curves + surfaces", len(ls["curves"]) > 20 and len(ls["surfaces"]) >= 8,
          f"{len(ls['curves'])} curves, {len(ls['surfaces'])} surfaces")
    cap = await call("capture_view", document=doc, view="iso", width=1400, height=800)
    print("capture:", cap.get("path"))
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed. Part '{doc}'.")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
