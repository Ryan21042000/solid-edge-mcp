"""Live test: subdivision by numbers (subd_points / subd_place / subd_edit / subd_fit, sheets with a thickness).
Works ONLINE (new unsaved part, left open for the user) or OFFLINE (scratch part).
Usage: .venv\\Scripts\\python.exe tests\\live\\live_subd_numbers.py"""
from __future__ import annotations

import asyncio

from solid_edge_mcp import server
from live_subdivision import call, check, results
from _templates import tc_part_template


async def refused(tool: str, said: str, **args) -> None:
    try:
        r = await call(tool, **args)
        check(f"{tool} refuses: {said}", False, str(r)[:120])
    except Exception as e:  # noqa: BLE001
        check(f"{tool} refuses: {said}", said in str(e), str(e)[:160])


async def main() -> None:
    doc = (await call("new_part", template=tc_part_template(), name="subd_numbers"))["document"]
    print("part:", doc)

    # 1. a pad by numbers: every top point on a crown, half the points given
    await call("subd_start", document=doc, center=[0, 0, 60], size=[500, 400, 120], segments=[4, 4, 2])
    r = await call("subd_points", document=doc, faces=True)
    check("66 points, 64 faces", (r["count"], len(r["faces"])) == (66, 64), f"{r['count']}, {len(r['faces'])}")
    top = [p for p in r["points"] if p[3] == 120 and p[1] >= 0]
    give = [[p[0], p[1] * .98, p[2] * .98, 130 - 25 * (p[1] / 250) ** 2 - 20 * (p[2] / 200) ** 2] for p in top]
    r = await call("subd_place", document=doc, points=give, mirror={"x": 0})
    check("15 places + 10 mirrored, exact", (r["placed"], r["off"] < .01) == (25, True), f"{r['placed']} off {r['off']} in {r['elapsed_s']} s")
    r = await call("subd_edit", document=doc, action="turn", select=[{"x": [200, None]}], axis="y", angle=-10)
    check("one end turned", r["moved"] == 15, f"{r['moved']} in {r['elapsed_s']} s")
    r = await call("subd_finish", document=doc, name="PAD")
    check("PAD", 12e6 < r["design_body"]["volume_mm3"] < 24e6, str(r["design_body"]))

    # 2. a hole through one cage, a cage half as wide at one end
    await call("subd_start", document=doc, center=[800, 0, 0], size=[300, 300, 100], segments=[3, 3, 1])
    mid = {"x": [745, 855], "y": [-55, 55]}
    r = await call("subd_edit", document=doc, action="bridge", select=[{**mid, "z": [49, None]}], to=[{**mid, "z": [None, -49]}])
    check("bridge: a ring of 32 faces", r["cage_faces"] == 32, str(r["cage_faces"]))
    r = await call("subd_edit", document=doc, action="scale", select=[{"y": [149, None]}], factors=[.5, 1, .5])
    check("one end tapered", r["moved"] == 8, str(r["moved"]))
    await call("subd_finish", document=doc, name="RING")

    # 3. a shell: sheet, lifted rim, thickness; closed again
    s = await call("subd_start", document=doc, center=[1500, 0, 0], size=[400, 300, 1], shape="sheet", segments=[4, 3])
    await refused("subd_finish", "thickness", document=doc, name="TRAY")
    r = await call("subd_move", document=doc, kind="edges", mode="lift", direction="z", distance=80, select=[
        {"x": [1300, 1300]}, {"x": [1700, 1700]}, {"y": [-150, -150]}, {"y": [150, 150]}])
    check("rim lifted: 14 new faces", r["cage_faces"] == 26, str(r["cage_faces"]))
    await refused("subd_move", "open rim", document=doc, kind="edges", mode="lift", direction="z", distance=10, select=[{"z": [0, 0]}])
    r = await call("subd_finish", document=doc, name="TRAY", thickness=8)
    v = r["design_body"]["volume_mm3"]
    check("TRAY is 8 thick", .9e6 < v < 2.2e6, str(r["design_body"]))

    # 4. cylinder: end off, closed again; torus
    await call("subd_start", document=doc, center=[2200, 0, 0], size=[200, 200, 300], shape="cylinder")
    r = await call("subd_edit", document=doc, action="delete", select=[{"z": [150, 150]}])
    p = await call("subd_points", document=doc)
    check("end off: one rim of 8", [len(x) for x in p.get("rims", [])] == [8], str(p.get("rims")))
    r = await call("subd_edit", document=doc, action="fill", select=[{"z": [150, 150]}])
    check("filled", r["filled"] == 1, str(r["filled"]))
    await call("subd_finish", document=doc, name="POST")

    # 5. a cage wrapped onto PAD
    await call("subd_start", document=doc, center=[0, 0, 60], size=[520, 420, 140], segments=[4, 4, 2])
    r = await call("subd_fit", document=doc, body="PAD")
    check("fit: within 3 mm of PAD", r["largest"] < 3, f"largest {r['largest']}, typical {r['typical']} in {r['elapsed_s']} s")
    r = await call("subd_finish", document=doc, name="PAD COPY")
    print(r["design_body"])
    lb = await call("list_bodies", document=doc)
    names = {x["name"] for x in lb["design_bodies"]}
    check("bodies", names == {"PAD", "RING", "TRAY", "POST", "PAD COPY"}, str(names))
    cap = await call("capture_view", document=doc, view="iso", width=1600, height=700)
    print("capture:", cap.get("path") if isinstance(cap, dict) else cap)
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed. Part '{doc}'")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
