"""import_mesh: a polygon model (.obj file) -> native, smooth, named bodies in one call."""
from __future__ import annotations

import asyncio
import time
from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

from .shape3d import TIME_LIMIT, _from_mesh
from ..app import WRITE, _run, _scratch_doc, mcp
from ..se import design, mesh_import as mi, obj_file, shape_copy


@mcp.tool(annotations=WRITE)
async def import_mesh(path: str, document: str | None = None, pieces: list[str] | None = None, names: list[str] | None = None,
                      file_units: str | None = None, up: str = "y", mirror: list[str] | None = None, smooth: bool | None = None,
                      origin: str = "keep", units: str = "mm") -> dict:
    """A polygon model (.obj file) as NATIVE bodies in the active part `document`, one named body per piece: soft pieces become a
    few smooth surfaces through every corner of the mesh, sewn to a solid; sawn, turned and drilled ones exact planes and cylinders. The file is only read.
    First call it WITHOUT document: it only lists the pieces (size, state, questions) and changes nothing.
    file_units: what the numbers in the file mean, mm | cm | m | in | ft (Blender's default is m); left out it is guessed when only one makes sense.
    up: the file's upright axis, "y" (usual for .obj) or "z". Check `size`.
    mirror: halves and quarters whose open side is certain are mirrored by themselves; one that could be meant open comes back as a `question`.
    mirror=["x"] (axes, after turning z up) completes a half model: pieces that end at x = 0 become whole, pieces beside it get a mirrored copy.
    mirror=[]: nothing is mirrored, flat openings are closed. Use `pieces` to answer for one piece only.
    smooth: a coarse cage (a subdivision model exported before smoothing) is smoothed by itself when that is certain; true / false decides.
    origin: "keep" or "bottom_center" (the whole model stands on z = 0, centred on x and y). names: other names for the bodies, one per piece.
    Per body: result, as (what it is made of), max_distance from the mesh, volume_pct, done (mirrored, smoothed). not_done_yet = call again with
    pieces=not_done_yet and the same other arguments."""
    f = design._factor(units)
    args = {"document": document, "path": path, "pieces": pieces}
    try:
        r = await asyncio.to_thread(mi.read_plans, path, file_units, up, mirror, smooth, origin)
        plans = mi.chosen(r["plans"], pieces, names)
    except ValueError as e:
        raise ToolError(f"{e}") from None
    head = {"file_units": r["unit"] + (" (guessed: check the size)" if r["guessed"] else ""), "units": units}
    if document is None:
        return {**head, "pieces": [mi.row(p, f) for p, _ in plans],
                "next": "new_part or an open part, then the same call with document. Answer questions first (mirror, smooth)."}
    await _run(lambda app: _scratch_doc(app, document).FullName, "import_mesh")

    def both(app: Any) -> tuple[Any, Any]:
        return None, _scratch_doc(app, document)
    out: list[dict] = []
    begin = time.perf_counter()
    for plan, name in plans:
        t0 = time.perf_counter()
        if out and t0 - begin > TIME_LIMIT:
            break
        out.append({"piece": plan.piece.name, **await _one(plan, document, name, f, args, both)})
        out[-1]["elapsed_s"] = round(time.perf_counter() - t0, 1)
    rest = [p.piece.name for p, _ in plans[len(out):]]
    return {"document": document, **head, "made": sum(b["result"] == "rebuilt" for b in out), "of": len(plans), **({"not_done_yet": rest} if rest else {}),
            "bodies": out}


async def _one(plan: mi.Plan, document: str, name: str, f: float, args: dict, both: Any) -> dict:
    if plan.question:
        return {"result": "question", "question": plan.question}
    done = {"done": plan.did} if plan.did else {}
    nm = await _run(lambda app: shape_copy.free_name(both(app)[1], name), "import_mesh")
    grids = await asyncio.to_thread(mi.levels, plan.piece)
    if grids[0] is not plan.piece:
        done = {"done": plan.did + [f"built from the {grids[0].faces:,} main cells of its {plan.piece.faces:,}, checked against all of them"]}
    first = [x for x in grids if x is not plan.piece] or [plan.piece]
    whole = await asyncio.to_thread(obj_file.triangles, plan.piece)
    tris = [whole if x is plan.piece else await asyncio.to_thread(obj_file.triangles, x) for x in first]
    return {**done, **await _from_mesh(document, tris[0], nm, f, args, both, finer=tris[1:], whole=whole, cells=[obj_file.cells(x) for x in first])}
