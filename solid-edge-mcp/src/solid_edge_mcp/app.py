"""Shared server objects: the MCPServer, the COM worker, server instructions and the run/write helpers.

Never print to stdout: stdout is the MCP stdio channel. Logs go to <data>/logs/server.log (core/paths.py).
"""
from __future__ import annotations

import contextvars
import datetime as dt
import json
import logging
import time
from typing import Any, Callable

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from .core import environment
from .core.com_worker import ComWorker, SolidEdgeError
from .core.paths import LOG_DIR
from .core.reports import log_problem
from .core.safety import WriteRefused, log_action, require_scratch
from .se import document as se_doc  # not `document`: tools use that name for their argument
from .se import watch
from .se.session import DOC_TYPES, DocumentNotFound, resolve_document

LOG_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    filename=LOG_DIR / "server.log",
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("se-mcp")

# One JSON line per tool call (read AND write): ts, tool, kind, ms, ok. With actions.log this gives the full
# timeline of a session, incl. captures / measures, so runtime can be measured (dev/scripts/runtime_stats.py).
CALLS_LOG = LOG_DIR / "calls.log"


def _log_call(tool: str, kind: str, ms: int, ok: bool) -> None:
    try:
        rec = {"ts": dt.datetime.now().isoformat(timespec="milliseconds"), "tool": tool, "kind": kind,
               "ms": ms, "ok": ok}
        with CALLS_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
    except OSError:
        pass  # timing is best effort; never fail a tool because of it


def _elapsed(t0: float) -> tuple[int, float]:
    """(milliseconds, seconds rounded to 0.01) since t0."""
    dt_s = time.perf_counter() - t0
    return int(dt_s * 1000), round(dt_s, 2)

INSTRUCTIONS = """\
Tools for reading and modeling in a live Siemens Solid Edge session (2025 or later) (the user's own, possibly
Teamcenter-managed files). The server is generic: domain rules (what to model, standard sizes, conventions)
come from the user or the client's skills, not from the server.
- Lengths are millimeters unless a tool takes `units` ("mm" / "in"); angles degrees, mass kg, volume mm3,
  area mm2, density kg/m3.
- `document` args accept a full path or a file name of an OPEN document; omit for the active document.
- The user works in the same Solid Edge session, so the active document may change between calls.
- Read tools never change anything. Mass properties are the values stored in the file; not recomputed.
- TWO WORKING ENVIRONMENTS. get_session_info reports `environment` ("online" / "offline") and its rules;
  every write result carries `environment` too. Read tools work the same in both, on every open document.
  * ONLINE = Teamcenter on (caption e.g. "Solid Edge 2026 - Teamcenter"): new_part uses a TEAMCENTER-STORED
    template (list_templates shows them) and keeps the part UNSAVED in memory; it returns the part's name
    (e.g. "Part4"). The write tools change only parts that have NEVER been saved: new_part's, or a new part the
    user opened themselves (e.g. the one open while they chat with you) - use that one instead of a new_part.
    Saving and closing are the USER's job (they save into Teamcenter): never offer to save or close.
    save_scratch, close_scratch, set_file_property and export are refused online. Once the user saves the
    part it is a Teamcenter file and the write tools refuse it - UNLESS editing saved parts is allowed. The
    user's own request to change a saved part IS their permission: don't ask first, call
    allow_editing(confirm="EDIT SAVED PARTS", document=<part>) and go on. Never call it on your own initiative
    (only for a change the user asked for). It lasts until Solid Edge closes, in later chats too
    (get_session_info: saved_part_editing). A part must be checked out (not read-only). Never save, check in
    or check out.
  * open_from_teamcenter(item_id, revision, file) opens a Teamcenter document read-only (latest revision unless
    one is given); only when the user asks to open one.
  * OFFLINE = Teamcenter off: new_part uses a local template and saves the part at once in the scratch folder
    (C:\\SE_MCP_Scratch by default); it returns the full path. The write tools change scratch files and parts
    that have never been saved (a new part the user opened).
    save_scratch, close_scratch, set_file_property and export (a copy into <scratch>\\exports) are available.
  * Both: Teamcenter files and the user's SAVED documents are never changed without the user's permission
    (allow_editing, online only), and never saved by the server. Always pass `document` explicitly
    to write tools (the name or path new_part returned). A refusal says which environment allows the action.
- Drawings: new_drawing(document=<saved part>, template) creates a draft for a part that has none (it reports
  an existing one instead), then add_drawing_views(draft) places top / front / right + a shaded dimetric scaled
  to fit the page (hidden edges off unless hidden_edges=true); add_drawing_dimensions(draft, style, text_scale,
  round_off) adds the overall width / height / depth. add_section_view / add_detail_view add sections and
  details of a view at MODEL positions (from the left / bottom of the bodies shown in it), on the same or another
  sheet, finding room by sliding and only then shrinking the other views (moves reported);
  add_component_views makes a sheet showing chosen bodies only; set_view_bodies shows / hides bodies in one view.
  get_draft_info lists the views (names, boxes, cutting planes); include=["dimensions", "annotations", "blocks",
  "tables", "sheets", "edges"] adds the items with ids ("dimension:20640") for edit_dimension /
  move_drawing_items / delete_drawing_items, and the edge sides a pick can use. Editing: add_drawing_view /
  edit_drawing_view, add_dimension (edges = {"body", "side"} or {"at": [x, y]} model position), add_annotation,
  add_center_lines, place_block, draw_2d, edit_sheets, set_table_cells, set_drawing_properties (in memory);
  capture_drawing shows a whole sheet - look at it after edits. Same environment rules as parts (online: the
  draft stays unsaved; a saved checked-out drawing only after allow_editing).
- Parts are SYNCHRONOUS and MULTI-BODY. Workflow (like Add Body, type the name, create geometry):
    new_part(template) -> add_body("A") -> add_panel(x, y, z, width, depth, height)
                       -> add_body("B") -> sketch_* + extrude(mode="add")  (or revolve / loft / sweep / builders)
  Add to an existing body: extrude(mode="add", body="NAME"). Cuts: extrude(mode="cut", cut_bodies=[...])
  removes material ONLY from the named bodies. Body names come from the user (drawing / BOM): ask, don't invent.
- Several box bodies at once: add_panels (one call, units "mm" or "in"). Correct bodies IN PLACE with edit_body
  (move / set sides) and set_length instead of rebuilding. check_design reports the envelope, overlaps between
  bodies and gaps between named pairs: run it after building and after edits.
- move_faces = the Steering Wheel: move a face / hole / body any direction, tilt or turn it about an axis,
  copy it (copy_name); on the user's selection (use_selection=true) or body + side / at. Never rebuild for that.
  Extend a face UP TO another body's face or a plane (angled too, no distance) = replace_face.
  Make the WHOLE part longer / shorter ("make it 64 wide") = stretch: one call moves everything past a cut at
  each end (all bodies together, like box-select + drag). Never resize a part body by body or face by face.
- The user works in the same part between your steps. get_selection = what they selected ("this face", "that
  body") with body names; check_changes = what changed since your last write (bodies added / removed / resized /
  moved). Every write result carries `bodies_now` = each body's box after the write ([min xyz, max xyz]; loose on
  curved bodies): use it for the next edit instead of list_bodies. Call list_bodies at the start of a chat, for
  exact sizes of curved bodies, or when a result has `changed_outside_server` (the user edited the part: re-read
  sizes before continuing, never undo their change without asking).
- Symmetric models: build one side and mirror_body(body, new_name, plane="right" | "front" | "top", at=...);
  models centred on the default planes mirror with at=0.
- Wrong body? delete_body (dry run first). Never delete a part's only body: build the replacement first,
  then delete the old one and rename_body the new one.
- Angled / tilted bodies: add_plane(base, offset, tilt_deg, tilt_axis, hinge) -> plane_id, then sketch_* with
  plane=plane_id and extrude. Convert model corner points to sketch 2D with the returned frame:
  a = (P - origin) . sketch_x, b = (P - origin) . sketch_y. Check `normal` for which way it leans.
- Repeats: pattern_body(body, axis, count, spacing) (each copy its own named body);
  pattern_features(body, features=<add_holes 'features_created'>, ...) for rows / grids / circles of holes or cuts.
- SHAPE BUILDERS (traced outlines, corners = [[a, b, radius], ...] in the plane's sketch axes - no point lists):
  sketch_profile (smooth closed profile), profile_body (body from one view's outline + edge rounds + mirror),
  profile_loft (loft through scaled copies of one profile: tapers, crowns, soft ends), add_rod (round bar
  between two points, leaning ok).
- Turned / tapered / bent shapes: revolve (half cross-section + axis), loft (sketch each section, then
  loft(profile_ids)), sweep (section profile + polyline path with bend_radius). New body via add_body first.
- Hollow a body (Thin Wall): thin_wall(body, thickness, open_faces=["top"]). Round tube = solid cylinder (sketch_circle
  + extrude) then thin_wall with both end faces open. Boxes: any faces open; [] = closed shell.
  Rectangular hollow sections: add_hollow_profile (kind "tube" = one body, "boards" = four plates).
- Holes: add_holes(body, face, diameter, positions, depth | through) - many holes in one call, only that body.
  Counterbore / countersink / drill-point: add_hole_feature (real SE Hole features; angles in degrees).
  Named presets (seeded from the user's Hole 'Saved Settings'): list_hole_settings, then
  add_hole_feature(setting="...") with just body / face / positions.
- Longer / shorter: set_length(body, length, grow="end" | "start" | "symmetric") (plates, rods, tubes alike).
- MANY STEPS AT ONCE: build_steps(document, steps=[{"tool": ..., args}, ...]) runs a whole planned build in one
  call (validated first, stops at the first error, check_design at the end). Use it once the plan is agreed
  instead of one call per step; `only=[names]` rebuilds just those bodies. Single calls stay best for exploring.
- SUBDIVISION (smooth organic bodies from a cage): soft_block = a soft rounded block in one call; or step by step
  subd_start -> subd_loop_cut (all loops first) -> subd_move (mode lift = extrude, tip = shape; select cage faces /
  edges by regions, dry_run first) -> subd_crease (optional) -> subd_finish(name) = a named design body.
- SURFACING (curve / surface network -> solid): curve_3d / cross_curve (curve_id) -> surface_patch (closed loop
  of curves + guide wires) / extrude_surface (profile_id) / skin_surface (2 sections + guides) (surface_id) ->
  surfaces_to_solid (intersect oversized surfaces, or stitch a closed set -> named design body) or
  cut_with_surface (remove one side of a body). Ids live until the server restarts (list_surfaces).
- RE-CREATE AN EXISTING BODY (reverse engineering; "copy this", "trace it", "make one like it"): read_shape(body) =
  its exact layers, profiles, holes and rounds + a steps_file for build_steps, then compare_shapes(original, copy)
  proves it. Never guess sizes from a screenshot.
- PDFs: read_pdf(source, pages) = typed comments, text and page pictures in one call.
- FREE-FORM OUTLINES in a drawing (PDF / image): trace_outline(source, page) previews the page with a grid ->
  trace_outline(source, page, region, width / height = the drawn overall dimensions) -> check the overlay ->
  sketch_from_points(points, smooth=true, units). Never guess such shapes from corners + radii.
- Results carry `elapsed_s` (seconds the call spent in Solid Edge): use it to estimate how long the remaining
  steps of a build will take.
- Every write returns `changes` (bodies created / volume changes / unchanged). Compare against the volume you
  expect from the dimensions after EVERY step, and use capture_view to look at the result.
- "Rotate the model" = rotate_view: orbits the camera so all bodies turn together (middle-mouse drag);
  it never moves geometry and leaves the view rotated.
- add_round defaults to dry_run=true: check the matched edges first, then repeat with dry_run=false.
  add_chamfer works the same way (on_face="top" = all edges around the top; setback2 / angle_deg for unequal).
- measure_bodies gives the overall size of what is shown; its `reply` field is a ready-to-show table.
- Solid Edge busy (a dialog or command open): every call waits up to 30 s for it (`busy_waited_s` in the result
  says it waited). If it still reports busy, ask the user to finish or cancel the open dialog / command.
- Problems are logged for the server's maintainer: every failed or refused call is logged AUTOMATICALLY (don't
  report those). A wrong result, a model left in a bad state or a missing tool has no error: call
  report_issue(summary, details, tool, args) once per problem, no need to ask. Never write reports anywhere else.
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


def _log_problem(e: BaseException, tool: str, args: dict | None) -> None:
    """Every failed / refused tool call goes to <data>/logs/problems.log by itself (core/reports.py)."""
    kind = "REFUSED" if isinstance(e, WriteRefused) else "FAILED"
    err = e.to_dict() if isinstance(e, SolidEdgeError) else f"{type(e).__name__}: {e}"
    log_problem(kind, tool, err, args, (args or {}).get("document"))


async def _run(fn: Callable[[Any], Any], tool: str) -> Any:
    """Run a READ job fn(app) on the COM thread (retried while SE is busy). Dict results get `elapsed_s`."""
    t0 = time.perf_counter()
    try:
        result = await worker.run(fn)
    except Exception as e:  # noqa: BLE001
        _log_call(tool, "read", _elapsed(t0)[0], False)
        _log_problem(e, tool, None)
        raise _tool_error(e, tool) from None
    ms, secs = _elapsed(t0)
    _log_call(tool, "read", ms, True)
    if isinstance(result, dict):
        result.setdefault("elapsed_s", secs)
    return result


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


IN_BATCH: contextvars.ContextVar[bool] = contextvars.ContextVar("in_batch", default=False)


async def _write(fn: Callable[[Any], dict], tool: str, args: dict) -> dict:
    """Run a WRITE job: never retried on busy, always logged to <data>/logs/actions.log (rule 4).
    The camera is left alone (AUTO_FIT off, user 2026-11-27).
    Change detection (se/watch.py): before the write the part is compared with what the server last left
    (result `changed_outside_server` when the user edited it); after the write its state is remembered.
    Inside build_steps (IN_BATCH) build_steps does that once for the whole batch instead of per step."""
    batch = IN_BATCH.get()            # read here: context vars don't reach the COM thread
    doc_arg = args.get("document")

    def job(app: Any) -> dict:
        outside = None if batch else watch.compare(app, doc_arg)
        out = None
        snap = None
        try:
            out = fn(app)
        finally:
            if not batch:
                target = out.get("document") if isinstance(out, dict) and out.get("document") else doc_arg
                snap = watch.remember(app, target)
        _fit_after(app, out, tool)
        if isinstance(out, dict):
            out.setdefault("environment", environment.current(app))
            if outside:
                out["changed_outside_server"] = outside
            if snap:   # every body's box after the write: no list_bodies needed before the next edit
                out["bodies_now"] = watch.shape_bodies_now(snap, args.get("units"))
        return out

    t0 = time.perf_counter()
    try:
        result = await worker.run(job, retry_busy=False)
    except Exception as e:  # noqa: BLE001
        ms = _elapsed(t0)[0]
        _log_call(tool, "write", ms, False)
        log_action(tool, args, args.get("document"), "error" if not isinstance(e, WriteRefused) else "refused",
                   e.to_dict() if isinstance(e, SolidEdgeError) else str(e), duration_ms=ms)
        _log_problem(e, tool, args)
        raise _tool_error(e, tool) from None
    ms, secs = _elapsed(t0)
    _log_call(tool, "write", ms, True)
    if isinstance(result, dict):
        result["elapsed_s"] = secs
    summary = {k: result.get(k) for k in ("feature", "status", "volume_change_mm3", "path", "created",
                                          "before", "after", "edge_count", "changes", "pending_body",
                                          "placement_check", "new_body", "added_to_body", "cut_bodies",
                                          "renamed", "check", "steps", "built", "problems",
                                          "dimensions_visible", "would_delete_features", "deleted_features",
                                          "other_bodies_changed", "body_removed", "environment") if k in result}
    log_action(tool, args, result.get("document"), "ok", summary, duration_ms=ms)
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
