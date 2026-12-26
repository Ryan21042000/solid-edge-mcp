"""Shared server objects: the MCPServer, the COM worker, server instructions and the run/write helpers.

Never print to stdout: stdout is the MCP stdio channel. Logs go to <data>/logs/server.log (core/paths.py).
"""
from __future__ import annotations

import contextlib
import contextvars
import datetime as dt
import json
import logging
import time
from typing import Any, Callable

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError
from mcp.types import ToolAnnotations

from .core import environment, front
from .core.com_worker import ComWorker, SolidEdgeError
from .core.paths import LOG_DIR
from .core.reports import log_problem
from .core.safety import WriteRefused, compute_delayed, log_action, require_scratch
from .se import cage_bodies
from .se import document as se_doc  # not `document`: tools use that name for their argument
from .se import watch
from .core.util import safe
from .se.session import DOC_TYPES, PART_TYPES, DocumentNotFound, resolve_document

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

# Claude Code passes on only the first 4,096 characters (gotchas G84): keep it below that, modeling first. Details belong
# in the tools' own descriptions, which arrive whole.
INSTRUCTIONS = """\
Read and model in the user's live Siemens Solid Edge session. Generic: what to model, standard sizes and conventions
come from the user or their skills. The tool descriptions hold the details.

RULES
- The user works in the same session. Pass `document` to every write tool. A part the user
  doesn't have in front is activated for the write, then their window comes back.
- mm unless a tool takes `units` ("mm" / "in"); degrees, kg.
- ONLINE (Teamcenter on; get_session_info: `environment`): new parts and drawings stay unsaved in memory. Saving,
  closing and check-in are the USER's job: never offer them. A new, never saved part the user has open: build in it,
  no new_part. The user's request to change a SAVED part or drawing IS the permission: call
  allow_editing(confirm="EDIT SAVED PARTS") without asking; never on your own initiative.
- OFFLINE: new parts are saved in the scratch folder; save_scratch, close_scratch and export work there.
- After every write compare `changes` / `check` with what you expect; `bodies_now` = every body's box, use it instead
  of list_bodies. `changed_outside_server` = the user edited the part: read it again, never undo their change unasked.
- "This", "that face" = get_selection. A wrong result or a missing tool: report_issue once, without asking (failed
  calls are logged by themselves).

BUILD (synchronous, one named body per piece; names come from the user or the drawing)
- Agreed plan: build_steps runs the whole list in one call and checks it. Boxes: add_panels.
- Other shapes: add_body(name), then sketch_* + extrude, revolve, loft or sweep. Add to a body: extrude(mode="add",
  body=...). Cut: extrude(mode="cut", cut_bodies=[...]), only the named bodies.
- From an outline: sketch_profile, profile_body, profile_loft; add_hollow_profile; thin_wall (hollow).
- Rods, tapered or bent tubes, curved bars: add_bar. Smooth through cross-sections: section_body.
- Holes: add_holes; add_hole_feature (counterbore, countersink, list_hole_settings).
- Tilted: add_plane, then sketch on its plane_id. Edges: add_round / add_chamfer (dry_run first).
- Repeats: mirror_body, pattern_body, pattern_features. Combine or cut with bodies: union, subtract, split_body.
  Notches, grooves, openings: cut_boxes.
- Soft or organic: soft_block, dome_face, pad_face; sculpted: subd_start, subd_points, subd_place, subd_fit, subd_finish. Sewn lines, piping:
  add_seam. Curves and surfaces: curve_3d, surface_patch, skin_surface, surfaces_to_solid, cut_with_surface.

CHANGE IN PLACE, never rebuild for it
- Whole part longer / shorter: stretch (one call; never body by body). One body: edit_body, set_length.
- A face, hole or body moved, turned or copied: move_faces. A face up to another face or plane: replace_face.
- Wrong body: build the replacement, delete_body the old one, rename_body.

COPY AN EXISTING SHAPE: open_3d_file (STEP, SolidWorks), new_part, then recreate_shape: rebuilds the bodies of another open
part and proves the match. A polygon model (.obj from Blender): import_mesh. Inside one part: read_shape (sizes + steps for build_steps), compare_shapes. Never guess sizes
from a picture. A mesh or sculpted body as the measure: section_outlines. Free-form outline in a drawing: trace_outline, then sketch_from_points. PDFs: read_pdf;
sizes, arcs and crowns nobody dimensioned: measure_drawing.

CHECK: check_design (envelope, overlaps, gaps) after building and after edits; measure, measure_bodies; capture_view to
look (show_only=[...] for certain bodies). rotate_view turns the user's view, not the model.

DRAWINGS: new_drawing, add_drawing_views, add_drawing_dimensions; add_section_view, add_detail_view,
add_component_views, set_view_bodies. get_draft_info(include=[...]) gives the ids for edit_drawing_view,
edit_dimension, edit_callout_text, move_drawing_items, delete_drawing_items. add_dimension, add_annotation, place_block,
set_table_cells, set_drawing_properties. Look with capture_drawing after edits.
"""


class Server(MCPServer):
    async def call_tool(self, name: str, arguments: dict[str, Any], context: Any = None) -> Any:
        """Refuse arguments the tool doesn't have. The library drops them without a word (seen live 2026-12-25: a dome under
        its old name was ignored and the block came out flat)."""
        tool = next((t for t in self._tool_manager.list_tools() if t.name == name), None)
        if tool is not None:
            takes, given = tool.parameters.get("properties") or {}, arguments or {}
            unknown = sorted(set(given) - set(takes))
            missing = sorted(set(tool.parameters.get("required") or []) - set(given))
            if unknown or missing:
                said = [f"unknown argument(s) {unknown}"] * bool(unknown) + [f"missing argument(s) {missing}"] * bool(missing)
                e = ToolError(f"{name}: {', '.join(said)}. It takes {list(takes)}. Nothing was done.")
                _log_problem(e, name, given)
                raise e
        try:
            return await super().call_tool(name, arguments, context)
        except UnexpectedToolError as e:                     # the library keeps the reason to itself when a tool's own lines raise
            if e.__cause__ is None:
                raise
            _log_problem(e.__cause__, name, arguments)
            raise ToolError(f"Error executing tool {name}: {_tool_error(e.__cause__, name)}") from e.__cause__


mcp = Server("solid-edge", instructions=INSTRUCTIONS)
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


_E_FAIL = "-2147467259"   # 0x80004005, also inside the messages of wrapped errors


def _not_active_note(app: Any, document: str | None, exc: BaseException) -> str | None:
    """Solid Edge models only in the active document and says a bare E_FAIL otherwise (gotchas G85). None = not that."""
    if _E_FAIL not in str(exc):
        return None
    doc = safe(lambda: resolve_document(app, document))
    active = safe(lambda: app.ActiveDocument.Name)
    if doc is None or safe(lambda: doc.Type) not in PART_TYPES or active in (None, safe(lambda: doc.Name)):
        return None
    return (f"{doc.Name} could not be made the active document ({active} is), and Solid Edge models only in the active one. "
            f"Ask the user to go back to {doc.Name}, then repeat this step.")


# Tools that work with Solid Edge's computing held back until they are done: compared with plain builds, body for body (gotchas G98).
DELAYED = {"add_bar", "add_rod", "soft_block", "section_body", "add_panel", "add_panels", "extrude", "subtract", "cut_boxes", "union", "intersect",
           "mirror_body", "add_round", "add_holes"}             # not add_chamfer, sweep, loft: those fail with it (G98)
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
        loosened = []
        try:
            if cage_bodies.named(tool, args):
                loosened = cage_bodies.loosen(_scratch_doc(app, doc_arg), tool, args)
            with compute_delayed(app) if tool in DELAYED else contextlib.nullcontext():
                out = fn(app)
        except Exception as exc:
            why = _not_active_note(app, doc_arg, exc)
            if why:
                raise RuntimeError(f"{why} (Solid Edge: {exc})") from exc
            if loosened:
                raise RuntimeError(f"{exc} Before that: {' '.join(loosened)}") from exc
            raise
        finally:
            if not batch:
                back = front.give_back(app)
                target = out.get("document") if isinstance(out, dict) and out.get("document") else doc_arg
                snap = watch.remember(app, target)
        _fit_after(app, out, tool)
        if isinstance(out, dict):
            if not batch and back:
                out["window"] = f"worked in the part, then went back to {back}"
            out.setdefault("environment", environment.current(app))
            if outside:
                out["changed_outside_server"] = outside
            if loosened:
                out["cage"] = loosened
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
    if action == "modify" and safe(lambda: doc.Type) in PART_TYPES:
        front.bring(app, doc)              # Solid Edge models only in the active document (gotchas G85); _write goes back
    return doc


def _require_type(doc: Any, allowed: set[int], what: str) -> None:
    t = doc.Type
    if t not in allowed:
        raise ValueError(f"'{doc.Name}' is a {DOC_TYPES.get(t, t)} document; {what}.")
