"""Live test: subdivision tools (subd_start / subd_loop_cut / subd_move / subd_crease / subd_finish / soft_block).
Works ONLINE (new unsaved part, left open for the user) or OFFLINE (scratch part).
  - soft_block: domed + bulged block -> design body, box ~ the target box
  - soft_block tilted + tapered, through build_steps
  - the tub-shell recipe from the generic tools (was subd_kit.py tub, 276 L, 58 quads)
  - subd_crease: a creased cube is fuller than a smooth one
Usage: .venv\\Scripts\\python.exe tests\\live\\live_subdivision.py"""
from __future__ import annotations

import asyncio
import json
import math

from solid_edge_mcp import server
from _templates import tc_part_template  # noqa: E402

results: list[tuple[str, bool, str]] = []


async def call(tool: str, **args):
    r = await server.mcp.call_tool(tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


async def main() -> None:
    s = await call("get_session_info")
    online = s["environment"] == "online"
    tpl = tc_part_template()
    np = await call("new_part", template=tpl, name="subd_test")
    doc = np["document"]
    print("part:", doc, "environment:", s["environment"])

    # 1. soft block
    sb = await call("soft_block", document=doc, name="BLOCK A", corner=[-300, -250, 0], size=[600, 500, 170],
                    dome=30, bulge_u=6, bulge_v0=6, bulge_v1=6)
    b = sb["design_body"]
    lo, hi = b["box_mm"]
    check("soft_block: design body BLOCK A", b["name"] == "BLOCK A" and b["volume_mm3"] > 0.8 * 600 * 500 * 170,
          f"vol {b['volume_mm3']:.0f} box {lo}..{hi} cage {sb['cage']['cage_faces']} faces")
    check("soft_block: box ~ target (x +-306, y +-256, z 0..170 +-3)",
          abs(lo[0] + 306) < 3 and abs(hi[0] - 306) < 3 and abs(lo[1] + 256) < 3 and abs(hi[1] - 256) < 3
          and abs(lo[2]) < 3 and abs(hi[2] - 170) < 3, f"{lo}..{hi}")
    check("soft_block: all-quad cage (54 faces)", sb["cage"]["cage_faces"] == 54, str(sb["cage"]["cage_faces"]))

    # 2. tilted + tapered via build_steps
    t = math.radians(20)
    bs = await call("build_steps", document=doc, steps=[
        {"tool": "soft_block", "name": "BLOCK B", "corner": [-300, 400, 0], "size": [600, 400, 150],
         "u_dir": "x", "v_dir": [0, math.sin(t), math.cos(t)], "dome": 40, "dome_extra_v0": 10, "taper": 50,
         "taper_side": "max"}])
    check("build_steps: soft_block tilted + tapered", bs.get("failed") == [] and bs.get("ran") == 1,
          json.dumps(bs.get("steps", [{}])[0].get("result", bs))[:220])

    # 3. tub shell from the generic tools (at x = 1500)
    X0, w, d, seat, rim, arm, back = 1500, 720, 700, 420, 750, 150, 150
    xb = (X0 - w / 2 + arm, X0 + w / 2 - arm)
    yb = (-d / 2 + back, d / 2 - back)
    st = await call("subd_start", document=doc, center=[X0, 0, seat / 2], size=[w, d, seat])
    feat = st["feature"]
    await call("subd_loop_cut", document=doc, feature=feat, axis="x", at=list(xb))
    await call("subd_loop_cut", document=doc, feature=feat, axis="y", at=list(yb))
    r = await call("subd_loop_cut", document=doc, feature=feat, axis="z", at=[40])
    check("tub: loops -> 4 x... cage", r["cage_faces"] == 42, f"{r['cage_faces']} cage faces")
    top = {"z": [seat, seat]}
    u = [{**top, "y": [yb[1], None]}, {**top, "x": [None, xb[0]]}, {**top, "x": [xb[1], None]}]
    dr = await call("subd_move", document=doc, feature=feat, select=u, direction="z", distance=rim - seat,
                    mode="lift", dry_run=True)
    check("tub: U selection = 7 top cells (dry run)", dr["selected"] == 7, str(dr.get("centres_mm")))
    r = await call("subd_move", document=doc, feature=feat, select=u, direction="z", distance=rim - seat, mode="lift")
    check("tub: lift U -> 58 faces", r["cage_faces"] == 58, f"{r['cage_faces']}")
    r = await call("subd_move", document=doc, feature=feat, select=[{"z": [rim, rim], "y": [yb[1], None]}],
                   direction="y", distance=60)
    check("tub: back rim tilt (3 cells)", r["selected"] == 3, str(r["selected"]))
    r = await call("subd_move", document=doc, feature=feat, select=[
        {"z": [rim, rim], "y": [None, yb[0]], "x": [None, xb[0]]},
        {"z": [rim, rim], "y": [None, yb[0]], "x": [xb[1], None]}], direction="-z", distance=80)
    check("tub: arm fronts down (2 cells)", r["selected"] == 2, str(r["selected"]))
    s2 = math.sqrt(0.5)
    for sx in (-1, 1):
        xe = X0 + sx * w / 2
        r = await call("subd_move", document=doc, feature=feat, kind="edges",
                       select=[{"x": [xe, xe], "y": [d / 2, None]}], direction=[-sx * s2, -s2, 0], distance=90)
        check(f"tub: back corner edges x={xe:.0f} rounded", r["selected"] >= 2, str(r["selected"]))
    fin = await call("subd_finish", document=doc, feature=feat, name="TUB SHELL")
    v = fin["design_body"]["volume_mm3"]
    check("tub: TUB SHELL ~ 276 L (subd_kit result)", abs(v / 1e6 - 276) < 3, f"{v / 1e6:.1f} L")

    # 4. crease: smooth cube vs creased top
    vols = {}
    for nm, creased in (("CUBE SMOOTH", False), ("CUBE CREASED", True)):
        x = 3000 if creased else 2500
        st = await call("subd_start", document=doc, center=[x, 0, 100], size=[200, 200, 200])
        if creased:
            r = await call("subd_crease", document=doc, feature=st["feature"], select=[{"z": [200, 200]}], value=0)
            check("subd_crease: 4 top edges", r["edges"] == 4, str(r["edges"]))
        vols[nm] = (await call("subd_finish", document=doc, feature=st["feature"], name=nm))["design_body"][
            "volume_mm3"]
    check("subd_crease: creased cube fuller than smooth", vols["CUBE CREASED"] > vols["CUBE SMOOTH"] * 1.02,
          json.dumps(vols))

    lb = await call("list_bodies", document=doc)
    names = [x["name"] for x in lb["design_bodies"]]
    check("design bodies listed", {"BLOCK A", "BLOCK B", "TUB SHELL", "CUBE SMOOTH", "CUBE CREASED"} <= set(names),
          str(names))
    cap = await call("capture_view", document=doc, view="iso", width=1400, height=800)
    print("capture:", cap.get("path") if isinstance(cap, dict) else cap)
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed. Part '{doc}'"
          + (" left open and UNSAVED for the user." if online else "."))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
