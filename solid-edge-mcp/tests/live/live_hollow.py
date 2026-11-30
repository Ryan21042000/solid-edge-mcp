"""Live test of add_hollow_profile (metal tube = 1 body, wood frame = 4 boards) through the MCP tool path.
ONE scratch part holds every profile (user rule: one part per drawing). Inches.
Usage: .venv\\Scripts\\python.exe tests\\live\\live_hollow.py"""
from __future__ import annotations

import asyncio
import json
import math
import sys
from pathlib import Path


from solid_edge_mcp import server  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402

Company = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"
IN3 = 25.4 ** 3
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


def tube_vol(a, b, t, r, L):
    ri = max(r - t, 0)
    k = 4 - math.pi
    return ((a * b - k * r * r) - ((a - 2 * t) * (b - 2 * t) - k * ri * ri)) * L * IN3


async def metal(doc, label, name, axis, origin, size, wall, r=0.0):
    res = await call("add_hollow_profile", document=doc, name=name, kind="metal", axis=axis, origin=origin,
                     size=size, wall=wall, units="in", corner_radius=r)
    ax = "xyz".index(axis)
    sec = [size[i] for i in range(3) if i != ax]
    exp = tube_vol(sec[0], sec[1], wall, r, size[ax])
    got = res["bodies"][name]["volume_mm3"]
    exp_box = origin + [o + s for o, s in zip(origin, size)]
    box = res["bodies"][name]["min"] + res["bodies"][name]["max"]
    check(label, res["check"] == "ok" and abs(got - exp) < 1 and res["standard_wall"]
          and all(abs(p - q) < 1e-3 for p, q in zip(box, exp_box)) and not res["other_bodies_changed"],
          f"vol {got:,.1f} (exp {exp:,.1f}) box {box}")
    return res


async def main() -> None:
    doc = (await call("new_part", template=Company, name="hollow_profiles_test"))["document"]
    print("document:", doc)
    # metal, every run axis; y-run starts at y=3 to exercise the front plane's -Y normal
    await metal(doc, "metal 1.5 x 1.5 x 1/8, vertical (z), square corners", "TUBE Z", "z",
                [0, 0, 0], [1.5, 1.5, 10], 1 / 8)
    await metal(doc, "metal 2 x 1 x 1/16, along x, R1/8 corners", "TUBE X", "x",
                [3, 0, 0], [20, 2, 1], 1 / 16, 1 / 8)
    await metal(doc, "metal 1.5 x 1.5 x 3/16, along y from y=3, R3/16 (inner square)", "TUBE Y", "y",
                [0, 3, 0], [1.5, 15, 1.5], 3 / 16, 3 / 16)
    await metal(doc, "metal 2 x 2 x 1/4, vertical, R1/2", "TUBE Z2", "z", [5, 5, 0], [2, 2, 6], 0.25, 0.5)

    # wood: 4 boards each
    for label, name, axis, origin, size, wall, names in (
        ("wood 3 x 3 leg, 3/4 wall, vertical", "LEG", "z", [30, 0, 0], [3, 3, 28], 0.75,
         {"LEG FRONT", "LEG BACK", "LEG LEFT", "LEG RIGHT"}),
        ("wood 4 x 3 rail along x, 3/4 wall", "RAIL", "x", [30, 5, 0], [20, 4, 3], 0.75,
         {"RAIL TOP", "RAIL BOTTOM", "RAIL FRONT", "RAIL BACK"}),
        ("wood 3 x 2 rail along y, 1/2 wall", "SIDE RAIL", "y", [60, 0, 0], [3, 18, 2], 0.5,
         {"SIDE RAIL TOP", "SIDE RAIL BOTTOM", "SIDE RAIL LEFT", "SIDE RAIL RIGHT"}),
    ):
        r = await call("add_hollow_profile", document=doc, name=name, kind="wood", axis=axis, origin=origin,
                       size=size, wall=wall, units="in")
        total = sum(b["volume_mm3"] for b in r["bodies"].values())
        ax = "xyz".index(axis)
        sec = [size[i] for i in range(3) if i != ax]
        exp = (sec[0] * sec[1] - (sec[0] - 2 * wall) * (sec[1] - 2 * wall)) * size[ax] * IN3
        check(label, r["check"] == "ok" and set(r["created"]) == names and abs(total - exp) < 1
              and r["standard_wall"], f"{sorted(r['created'])} vol {total:,.1f} (exp {exp:,.1f})")

    # non-standard wall: flagged, still built
    r = await call("add_hollow_profile", document=doc, name="ODD TUBE", kind="metal", axis="z",
                   origin=[10, 10, 0], size=[1, 1, 5], wall=0.1, units="in")
    check("non-standard metal wall 0.1 is flagged, still built", r["check"] == "ok" and r["standard_wall"] is False,
          r["wall_note"])
    # errors
    for label, kw, needle in (
        ("wall too thick refused", dict(name="BAD", kind="metal", axis="z", origin=[0, 20, 0], size=[1, 1, 5],
                                        wall=0.5), "too thick"),
        ("unknown kind refused", dict(name="BAD", kind="plastic", axis="z", origin=[0, 20, 0], size=[1, 1, 5],
                                      wall=0.125), "metal' or 'wood"),
    ):
        try:
            await call("add_hollow_profile", document=doc, units="in", **kw)
            check(label, False, "not refused")
        except ToolError as e:
            check(label, needle in str(e), str(e)[:90])

    c = await call("check_design", document=doc, units="in")
    check("no overlaps between any profiles", not c["overlaps"], str(c["overlaps"])[:200])
    # in-place edit of a tube: stretch TUBE Z to 12 long (moves the open end face)
    e = await call("edit_body", document=doc, body="TUBE Z", units="in", new_max=[None, None, 12])
    check("edit_body stretches a hollow tube in place", e["check"] == "ok" and not e["other_bodies_changed"]
          and abs(e["after"]["volume_mm3"] - tube_vol(1.5, 1.5, 1 / 8, 0, 12)) < 1, json.dumps(e["after"]))
    b = await call("list_bodies", document=doc)
    check("everything in ONE part", len(b["design_bodies"]) == 4 + 12 + 1,
          f"{len(b['design_bodies'])} bodies in {Path(doc).name}")
    await call("save_scratch", document=doc)
    s = await call("rotate_view", document=doc, angle_deg=0, start_view="iso")
    print("image:", s and s.get("image_path"))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    except Exception as e:  # noqa: BLE001
        results.append(("test run completed", False, f"{type(e).__name__}: {e}"))
    finally:
        server.worker.stop()
        print("\n=== RESULTS")
        for label, ok, detail in results:
            if not ok:
                print(f"FAIL  {label}  | {detail}")
        print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed")
