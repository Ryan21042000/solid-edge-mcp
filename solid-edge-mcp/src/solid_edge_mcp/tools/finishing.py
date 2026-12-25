"""Finishing tools: thin wall, rounds, chamfers."""
from __future__ import annotations

from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

from ..se import design
from ..se import part
from ..app import WRITE, _run, _scratch_doc, _write, mcp


@mcp.tool(annotations=WRITE)
async def thin_wall(document: str, body: str, thickness: float, open_faces: list[str] | None = None,
                    units: str = "mm") -> dict:
    """Thin Wall (shell) ONE body of a scratch part: hollow it to wall `thickness` inside its outer faces and
    leave `open_faces` open, like the Thin Wall command (activate body, click the faces to open).
    open_faces: top, bottom, left, right, front, back (= +z, -z, -x, +x, -y, +y). Examples:
      open box: open_faces=["top"];  round post / tube: a solid cylinder with both ends open,
      e.g. open_faces=["top", "bottom"] for a vertical post; [] = closed hollow shell.
    Boxes: any faces (two open faces next to each other leave that corner open too). Round posts: end faces.
    Other shapes: closed shell only. Returns expected vs actual volume, check=ok/MISMATCH, outer size unchanged.
    How: no open faces -> the real Thin Wall (body activated first). With open faces -> one pocket cut of the
    inside region from an open face (same shape; Thin Wall's open-face option crashes Solid Edge via the API)."""
    args = {"document": document, "body": body, "thickness": thickness, "open_faces": open_faces, "units": units}
    return await _write(lambda app: design.thin_wall(_scratch_doc(app, document), body, thickness, open_faces, units),
                        "thin_wall", args)


@mcp.tool(annotations=WRITE)
async def add_round(document: str, body: str, radius: float, parallel_to: str | None = None,
                    within_bbox_min: list[float] | None = None, within_bbox_max: list[float] | None = None,
                    dry_run: bool = True, units: str = "mm", near: list[list[float]] | None = None,
                    sharp: bool = False) -> dict:
    """Round (fillet) edges of one named body of a scratch part, chosen by geometry. Selectors combine
    with AND: parallel_to (x/y/z: straight edges along that axis), within_bbox_min + within_bbox_max
    (edges lying fully inside that box, model coordinates), sharp=true (every edge still sharp: eases all edges of a
    finished body). Or near = [[x, y, z], ...]: a point ON each edge to round (straight or curved, e.g. its middle),
    used alone. units: "mm" or "in" for radius, box and points.
    dry_run=true (default) only lists the matched edges with their end points (mm); confirm the count, then
    call again with dry_run=false."""
    f = design._factor(units)
    box = None
    if within_bbox_min or within_bbox_max:
        if not (within_bbox_min and within_bbox_max):
            raise ToolError("Give both within_bbox_min and within_bbox_max.")
        box = {"min": [float(v) * f for v in within_bbox_min], "max": [float(v) * f for v in within_bbox_max]}
    args = {"document": document, "body": body, "radius": radius, "parallel_to": parallel_to,
            "within_bbox_min": within_bbox_min, "within_bbox_max": within_bbox_max, "dry_run": dry_run,
            "units": units, "near": near, "sharp": sharp}
    pts = [[float(v) * f for v in p] for p in near] if near else None

    def job(app: Any) -> dict:
        return part.add_round(_scratch_doc(app, document), body, radius * f, parallel_to, box, dry_run, pts, sharp)
    if dry_run:
        return await _run(job, "add_round")
    return await _write(job, "add_round", args)


@mcp.tool(annotations=WRITE)
async def add_chamfer(document: str, body: str, setback: float, setback2: float | None = None,
                      angle_deg: float | None = None, reference_face: str | None = None, on_face: str | None = None,
                      parallel_to: str | None = None, within_bbox_min: list[float] | None = None,
                      within_bbox_max: list[float] | None = None, units: str = "mm", dry_run: bool = True) -> dict:
    """CHAMFER edges of one named body of a scratch part (like Solid Edge's Chamfer: equal setback, unequal
    setbacks, or setback + angle). Edges are picked by geometry, selectors combine with AND:
      on_face: edges lying in that face of the body (top, bottom, left, right, front, back, +x..., inside, outside),
               e.g. on_face="top" = all edges around the top face;
      parallel_to: x / y / z (straight edges along that axis); within_bbox_min + within_bbox_max (in `units`).
    setback: equal 45-deg chamfer. setback2: unequal (setback is on reference_face, setback2 on the other face).
    angle_deg: setback on reference_face + angle from that face (1..89). reference_face defaults to on_face.
    dry_run=true (default) lists the matched edges and the expected removed volume; then call with dry_run=false.
    Returns removed vs expected volume (exact for box-shaped bodies) and check=ok/MISMATCH."""
    box = None
    if within_bbox_min or within_bbox_max:
        if not (within_bbox_min and within_bbox_max):
            raise ToolError("Give both within_bbox_min and within_bbox_max.")
        box = {"min": within_bbox_min, "max": within_bbox_max}
    args = {"document": document, "body": body, "setback": setback, "setback2": setback2, "angle_deg": angle_deg,
            "reference_face": reference_face, "on_face": on_face, "parallel_to": parallel_to, "within_bbox": box,
            "units": units, "dry_run": dry_run}

    def job(app: Any) -> dict:
        return design.add_chamfer(_scratch_doc(app, document), body, setback, setback2, angle_deg, reference_face,
                                  on_face, parallel_to, box, units, dry_run)
    if dry_run:
        return await _run(job, "add_chamfer")
    return await _write(job, "add_chamfer", args)
