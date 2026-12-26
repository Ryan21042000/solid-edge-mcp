"""Live test: import_mesh on a small .obj written here: a soft cage exported as half, a leg on one side, a block, an open sheet.
Works ONLINE (new unsaved part, left open for the user) or OFFLINE (scratch part).
Usage: .venv\\Scripts\\python.exe tests\\live\\live_import_mesh.py"""
from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from solid_edge_mcp import server
from live_subdivision import call, check, results
from _templates import tc_part_template


def grid_box(n: tuple[int, int, int], lo: tuple[float, float, float], hi: tuple[float, float, float], skip: str = "") -> tuple[list, list]:
    """A block of n cells, faces out. skip: sides left open, e.g. "x-"."""
    no: dict[tuple, int] = {}
    pts: list[list[float]] = []
    faces = []
    for k in range(3):
        a, b = (k + 1) % 3, (k + 2) % 3
        for end, sign in ((0, "-"), (n[k], "+")):
            if "xyz"[k] + sign in skip:
                continue
            for i in range(n[a]):
                for j in range(n[b]):
                    cell = []
                    for x, y in ((0, 0), (1, 0), (1, 1), (0, 1)):
                        p = [0, 0, 0]
                        p[k], p[a], p[b] = end, i + x, j + y
                        if tuple(p) not in no:
                            no[tuple(p)] = len(pts)
                            pts.append([lo[m] + (hi[m] - lo[m]) * p[m] / n[m] for m in range(3)])
                        cell.append(no[tuple(p)])
                    faces.append(cell if end else cell[::-1])
    return pts, faces


def write(path: Path) -> None:
    text, first = "", 1
    for name, (pts, faces) in {"SEAT": grid_box((2, 4, 2), (0, -250, 400), (250, 250, 500), "x-"), "LEG": grid_box((1, 1, 1), (180, 180, 0), (220, 220, 400)),
                               "RAIL": grid_box((1, 1, 1), (-180, -200, 340), (180, -180, 400)),
                               "SHEET": grid_box((3, 3, 1), (-200, -200, 600), (200, 200, 640), "x-x+y-y+z-")}.items():
        if name == "SHEET":
            pts = [[x, y, z + x * x / 900 + y * y / 1500] for x, y, z in pts]
        text += f"o {name}\n" + "".join(f"v {x} {y} {z}\n" for x, y, z in pts)
        text += "".join("f " + " ".join(str(i + first) for i in f) + "\n" for f in faces)
        first += len(pts)
    path.write_text(text, encoding="utf-8")


async def main() -> None:
    path = Path(tempfile.mkdtemp()) / "chair.obj"
    write(path)
    how = {"path": str(path), "file_units": "mm", "up": "z"}
    r = await call("import_mesh", **how)
    rows = {x["piece"]: x for x in r["pieces"]}
    check("4 pieces listed, sheet and half seat told apart", list(rows) == ["SEAT", "LEG", "RAIL", "SHEET"] and "question" in rows["SHEET"], str(
        {k: v.get("question", v.get("done")) for k, v in rows.items()})[:300])
    doc = (await call("new_part", template=tc_part_template(), name="import_mesh"))["document"]
    print("part:", doc)
    r = await call("import_mesh", **how, document=doc, mirror=["x"], smooth=True, pieces=["SEAT"])
    b = r["bodies"][0]
    check("half cage -> one smooth cushion", b["result"] == "rebuilt" and "smooth" in b["as"] and b["max_distance"] < .1, str(b)[:300])
    r = await call("import_mesh", **how, document=doc, mirror=["x"], pieces=["LEG", "LEG MIRRORED X", "RAIL"], names=["LEG L", "LEG R", "RAIL"])
    check("leg, its copy and the rail native", [x["as"] for x in r["bodies"]] == ["native features"] * 3 and max(x["max_distance"] for x in r["bodies"]) < .01,
          str(r["bodies"])[:300])
    r = await call("import_mesh", **how, document=doc, pieces=["SHEET"])
    check("the open sheet is not built", r["made"] == 0 and r["bodies"][0]["result"] == "question", str(r["bodies"])[:200])
    found = {x["name"] for x in (await call("list_bodies", document=doc))["design_bodies"]}
    check("four bodies, nothing left over", sorted(found) == ["LEG L", "LEG R", "RAIL", "SEAT"], str(sorted(found)))
    if (await call("get_session_info"))["environment"] == "offline":
        await call("close_scratch", document=doc)
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
