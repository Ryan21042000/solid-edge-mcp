"""Modify tools (2026-12-13): body booleans (subtract / intersect / split) and synchronous face edits."""
from __future__ import annotations

from ..se import booleans
from ..app import WRITE, _scratch_doc, _write, mcp


@mcp.tool(annotations=WRITE)
async def subtract(document: str, targets: list[str], tools: list[str], keep_tools: bool = True,
                   units: str = "mm") -> dict:
    """SUBTRACT bodies (Solid Edge Subtract): remove the volume of every TOOL body from every TARGET body, e.g. a
    block used as a cutter through several plates. targets / tools: body names. The tools stay as bodies unless
    keep_tools=false (then they are deleted afterwards). A tool that doesn't reach a target leaves it unchanged
    (reported per pair). units: "mm" or "in" (for the returned boxes). Returns removed_mm3 per target, per_pair_mm3,
    the result boxes, check (ok / MISMATCH / NO CHANGE ...) and other_bodies_changed (must be empty)."""
    args = {"document": document, "targets": targets, "tools": tools, "keep_tools": keep_tools, "units": units}
    return await _write(lambda app: booleans.subtract(_scratch_doc(app, document), targets, tools, keep_tools,
                                                      units), "subtract", args)


@mcp.tool(annotations=WRITE)
async def intersect(document: str, target: str, tool: str, units: str = "mm") -> dict:
    """INTERSECT two bodies (Solid Edge Intersect): the TARGET keeps only the volume it shares with the TOOL (e.g. a
    plan-view outline body intersected with a side-view outline body = a shape cut in two views). The tool body is
    USED UP (it disappears); the target keeps its name. Refused when the two don't overlap. units: "mm" / "in".
    Returns the volume before / after, the result box, check (ok / MISMATCH) and other_bodies_changed."""
    args = {"document": document, "target": target, "tool": tool, "units": units}
    return await _write(lambda app: booleans.intersect(_scratch_doc(app, document), target, tool, units),
                        "intersect", args)


@mcp.tool(annotations=WRITE)
async def split_body(document: str, body: str, plane: str | None = None, at: float | None = None,
                     surface_id: str | None = None, names: list[str] | None = None, units: str = "mm") -> dict:
    """SPLIT one body into separate bodies (Solid Edge Split). THE CUT: plane = "x" / "y" / "z" (a plane square to
    that axis) at model coordinate `at`; or plane = a plane_id from add_plane (at = optional offset); or
    surface_id = a surface from the surfacing tools that crosses the body. names: one name per piece, in order from
    the low side to the high side of the cut (default: the first piece keeps the body's name, the others
    "<body> 2", ...). units: "mm" / "in". Returns each piece's box, the volume check (pieces add up to the body),
    check (ok / MISMATCH) and other_bodies_changed (must be empty)."""
    args = {"document": document, "body": body, "plane": plane, "at": at, "surface_id": surface_id, "names": names,
            "units": units}
    return await _write(lambda app: booleans.split_body(_scratch_doc(app, document), body, plane, at, surface_id,
                                                        names, units), "split_body", args)
