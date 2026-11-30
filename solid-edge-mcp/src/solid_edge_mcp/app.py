"""Shared server objects: the MCPServer, the COM worker, server instructions and the run/write helpers.

Never print to stdout: stdout is the MCP stdio channel. Logs go to <data>/logs/server.log (core/paths.py).
"""
from __future__ import annotations

import json
import logging
from typing import Any, Callable

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from .core import environment
from .core.com_worker import ComWorker, SolidEdgeError
from .core.paths import LOG_DIR
from .core.safety import WriteRefused, log_action, require_scratch
from .se import document as se_doc  # not `document`: tools use that name for their argument
from .se.session import DOC_TYPES, DocumentNotFound, resolve_document

LOG_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    filename=LOG_DIR / "server.log",
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("se-mcp")

log = logging.getLogger("se-mcp")

INSTRUCTIONS = """\
Tools for reading a live Siemens Solid Edge 2026 session (the user's own, possibly Teamcenter-managed files).
- All lengths are millimeters, angles degrees, mass kg, volume mm3, area mm2, density kg/m3.
- `document` args accept a full path or a file name of an OPEN document; omit for the active document.
- The user works in the same Solid Edge session, so the active document may change between calls.
- Read tools never change anything. Mass properties are the values stored in the file; not recomputed.
- TWO WORKING ENVIRONMENTS. get_session_info reports `environment` ("online" / "offline") and its rules;
  every write result carries `environment` too. Read tools work the same in both, on every open document.
  * ONLINE = Teamcenter on (caption "Solid Edge 2026 - Teamcenter"): new_part uses a TEAMCENTER-STORED
    template (list_templates shows them) and keeps the part UNSAVED in memory; it returns the part's name
    (e.g. "Part4"). The write tools change only such unsaved parts created in this server session.
    Saving and closing are the USER's job (they save into Teamcenter): never offer to save or close.
    save_scratch, close_scratch, set_file_property and export are refused online. Once the user saves the
    part it is a Teamcenter file and every write tool refuses it.
  * OFFLINE = Teamcenter off: new_part uses a local template and saves the part at once in the scratch folder
    (C:\\SE_MCP_Scratch); it returns the full path. The write tools change only scratch files. save_scratch,
    close_scratch, set_file_property and export (a copy into C:\\SE_MCP_Scratch\\exports) are available.
  * Both: Teamcenter files and the user's own documents are NEVER changed. Always pass `document` explicitly
    to write tools (the name or path new_part returned). A refusal says which environment allows the action.
- Parts are SYNCHRONOUS and MULTI-BODY, like the user's own. Workflow mirrors theirs (Add Body, type the
  name, create geometry):
    new_part(template) -> add_body("SIDE PANEL L") -> add_panel(x, y, z, width, depth, height)
                       -> add_body("TOP") -> add_panel(...)  or  sketch_* + extrude(mode="add")
  Shaped bodies: add_body -> sketch_rectangle / sketch_from_points / sketch_circle -> extrude(mode="add").
  Add to an existing body: extrude(mode="add", body="NAME"). Cuts: extrude(mode="cut", cut_bodies=[...])
  removes material ONLY from the named bodies. Body names come from the user or their sketch: ask, don't invent.
- ONE part per drawing: call new_part once; every body of the piece goes into that part, however many
  bodies there are. Never split into several parts and never create a new part to apply a correction.
- For a panel list, use add_panels (one call for all panels; units "in" accepted) instead of add_body +
  add_panel per panel. To correct a body, use edit_body (move / set sides in place); never rebuild the part.
  Run check_design after building and after edits (overlaps, envelope, gaps between fronts).
- Build models CENTERED on X = 0 (bottom at Z = 0) so symmetric parts are made once and mirrored:
  mirror_body(body="LEFT SIDE", new_name="RIGHT SIDE", plane="right"). front = flip Y, top = flip Z, `at` moves the plane.
- Wrong body? delete_body (dry run first). Never delete a part's only body: build the replacement first,
  then delete the old one and rename_body the new one.
- Angled / tilted panels: add_plane(base, offset, tilt_deg, tilt_axis, hinge) -> plane_id, then sketch_* with
  plane=plane_id and extrude. Convert model corner points to sketch 2D with the returned frame:
  a = (P - origin) . sketch_x, b = (P - origin) . sketch_y. Check `normal` for which way it leans.
- Repeats: pattern_body(body, axis, count, spacing) for slats / shelves / legs (each copy a named body);
  pattern_features(body, features=<add_holes 'features_created'>, ...) for rows / grids / circles of holes or cuts.
- SHAPE BUILDERS (traced from a drawing, corners = [[a, b, radius], ...] in the plane's sketch axes - no point
  lists): sketch_profile (smooth profile), profile_body (body from a side profile + side-face rounds + mirror:
  tailored panels, end frames, track arms), cushion_loft (tight upholstered seat / back cushion as one smooth
  loft with crown and soft sides), add_rod (round leg / tube / bar between two points, leaning ok).
- Turned / tapered / bent shapes: revolve (half cross-section + axis), loft (sketch each section, then
  loft(profile_ids)), sweep (section profile + polyline path with bend_radius). New body via add_body first.
- Hollow a body (Thin Wall): thin_wall(body, thickness, open_faces=["top"]). Round tube = solid cylinder (sketch_circle
  + extrude) then thin_wall with both end faces open. Boxes: any faces open; [] = closed shell.
- Holes: add_holes(body, face, diameter, positions, depth | through) - many holes in one call, only that body.
  Counterbore / countersink / drill-point: add_hole_feature (real SE Hole features; angles in degrees).
  Named presets (the user's Hole 'Saved Settings', e.g. "MINI-FIX-CAM"): list_hole_settings, then
  add_hole_feature(setting="...") with just body / face / positions.
- Longer / shorter: set_length(body, length, grow="end" | "start" | "symmetric") (panels, rods, tubes alike).
- Hollow tubes / hollow wood frames: add_hollow_profile. Standard walls: metal 1/16, 1/8, 3/16, 1/4, 1/2 in;
  wood 3/4 in (1/2 or 1 per project). Propose a standard wall when the drawing doesn't give one.
- Model only what the drawing shows. Fronts cover case edges; 1/8" reveals only where a moving front could
  hit something (sides, other fronts, a top above), none where it covers a panel edge with nothing beyond.
- Every write returns `changes` (bodies created / volume changes / unchanged). Compare against the volume you
  expect from the dimensions after EVERY step, and use capture_view to look at the result.
- "Rotate the model" = rotate_view: orbits the camera so all bodies turn together (middle-mouse drag);
  it never moves geometry and leaves the view rotated.
- add_round defaults to dry_run=true: check the matched edges first, then repeat with dry_run=false.
  add_chamfer works the same way (on_face="top" = all edges around the top; setback2 / angle_deg for unequal).
- "/measure <part> [mm] [all]" or "measure <part>" in chat = call measure_bodies ONCE (document=<part> if
  given, units="mm" if "mm", visible_only=false if "all") and answer with its `reply` field only. No other text.
- If Solid Edge reports busy, a dialog or command is probably open; ask the user to finish it.
"""

mcp = MCPServer("solid-edge", instructions=INSTRUCTIONS)
worker = ComWorker()

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False,
                            idempotent_hint=True, open_world_hint=False)
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False,
                        idempotent_hint=False, open_world_hint=False)


def _tool_error(e: BaseException, tool: str) -> ToolError:
    """Readable ToolError; COM errors keep their raw HRESULT."""
    if isinstance(e, SolidEdgeError):
        log.warning("%s failed: %s", tool, e.to_dict())
        return ToolError(json.dumps({"error": e.to_dict()}))
    if isinstance(e, WriteRefused):
        return ToolError(f"Refused by safety rule: {e}")
    if isinstance(e, (DocumentNotFound, ValueError, RuntimeError)):
        return ToolError(str(e))
    log.error("%s crashed: %r", tool, e)
    return ToolError(f"{type(e).__name__}: {e}")


async def _run(fn: Callable[[Any], Any], tool: str) -> Any:
    """Run a READ job fn(app) on the COM thread (retried while SE is busy)."""
    try:
        return await worker.run(fn)
    except Exception as e:  # noqa: BLE001
        raise _tool_error(e, tool) from None


_NO_AUTO_FIT = {"rotate_view", "close_scratch"}  # rotate_view has its own `fit`; close_scratch leaves no window
# Auto zoom-all after every write: OFF (user 2026-11-27, watching a build: "don't need to zoom to fit anymore,
# I'm starting dizzy, let it be as normal"). Replaces the 2026-11-24 request to keep the overview visible.
AUTO_FIT = False


def _fit_after(app: Any, result: Any, tool: str) -> None:
    """Zoom-all on the document a write just changed (only when AUTO_FIT is on; it is OFF since 2026-11-27).
    Camera only; failures are ignored (the write itself already succeeded)."""
    if not AUTO_FIT or tool in _NO_AUTO_FIT or not isinstance(result, dict) or not result.get("document"):
        return
    try:
        se_doc.fit_view(resolve_document(app, result["document"]))
    except Exception:  # noqa: BLE001
        pass


async def _write(fn: Callable[[Any], dict], tool: str, args: dict) -> dict:
    """Run a WRITE job: never retried on busy, always logged to <data>/logs/actions.log (rule 4).
    The camera is left alone (AUTO_FIT off, user 2026-11-27)."""
    def job(app: Any) -> dict:
        out = fn(app)
        _fit_after(app, out, tool)
        if isinstance(out, dict):
            out.setdefault("environment", environment.current(app))
        return out

    try:
        result = await worker.run(job, retry_busy=False)
    except Exception as e:  # noqa: BLE001
        log_action(tool, args, args.get("document"), "error" if not isinstance(e, WriteRefused) else "refused",
                   e.to_dict() if isinstance(e, SolidEdgeError) else str(e))
        raise _tool_error(e, tool) from None
    summary = {k: result.get(k) for k in ("feature", "status", "volume_change_mm3", "path", "created",
                                          "before", "after", "edge_count", "changes", "pending_body",
                                          "placement_check", "new_body", "added_to_body", "cut_bodies",
                                          "renamed", "check", "steps", "built", "problems",
                                          "dimensions_visible", "would_delete_features", "deleted_features",
                                          "other_bodies_changed", "body_removed", "environment") if k in result}
    log_action(tool, args, result.get("document"), "ok", summary)
    return result


def _scratch_doc(app: Any, document: str, action: str = "modify", tool: str | None = None) -> Any:
    """Resolve the document and enforce the current environment's rules for `action` (runs on the COM thread):
    "modify" (default), "save", "close" or "file_properties" (the last three are offline only)."""
    doc = resolve_document(app, document)
    require_scratch(app, doc, action, tool)
    return doc


def _require_type(doc: Any, allowed: set[int], what: str) -> None:
    t = doc.Type
    if t not in allowed:
        raise ValueError(f"'{doc.Name}' is a {DOC_TYPES.get(t, t)} document; {what}.")
