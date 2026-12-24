"""View tools: capture, orbit the camera, show/hide dimensions."""
from __future__ import annotations

import json
from typing import Any

from mcp.server.mcpserver import Image

from ..se import design
from ..se import document as se_doc
from ..core.safety import WriteRefused, require_scratch
from ..se.session import PART_TYPES, resolve_document
from ..app import READ_ONLY, WRITE, _run, _scratch_doc, _write, mcp


@mcp.tool(annotations=READ_ONLY, structured_output=False)
async def capture_view(document: str | None = None, view: str = "current", fit: bool = True,
                       width: int = 1600, height: int = 1000, display: str = "current",
                       hide_bodies: list[str] | None = None, show_only: list[str] | None = None) -> list:
    """Screenshot of a document's window as PNG (saved in the scratch folder) so you can SEE the model.
    view: current, iso, front, top, right, left, back, bottom, dimetric, trimetric.
    display: current, shaded, wireframe (every edge, inside ones too), hidden_lines (visible edges, hidden
    ones drawn faint). Use wireframe / hidden_lines to check what is hidden inside the model; sketch outlines
    are hidden for those shots too, on a part the write tools may change (else left as they are, reported).
    show_only: to look at certain bodies, name just those (= Show Only in PathFinder, for this shot).
    hide_bodies: only to take a cover or two away for this shot (a top, a door, to look inside); never a list of
    everything else. Use one of the two, not both. Both follow the write tools' rules for the part (a part they
    may change); the display mode alone works on any part.
    The user's camera, display mode, body and sketch visibility are restored afterwards. Drafts: captured as
    shown."""
    edge_shot = display.lower() in se_doc.EDGE_MODES
    hiding_bodies = bool(hide_bodies or show_only)
    may_change = False
    if hiding_bodies or edge_shot:
        def can_modify(app: Any) -> bool:
            doc = resolve_document(app, document)
            if doc.Type not in PART_TYPES:
                return False
            try:
                require_scratch(app, doc, "modify", "capture_view")
                return True
            except WriteRefused:
                return False
        may_change = document is not None and await _run(can_modify, "capture_view")
    hide_sketches = edge_shot and may_change

    def job(app: Any) -> dict:
        doc = (_scratch_doc(app, document, tool="capture_view") if (hiding_bodies or hide_sketches)
               else resolve_document(app, document))
        return se_doc.capture_view(doc, width, height, view, fit, display, hide_bodies, show_only, hide_sketches)

    if hiding_bodies or hide_sketches:
        if document is None:
            raise ValueError("Pass `document` when hiding bodies for a capture.")
        args = {"document": document, "view": view, "display": display,
                "hide_bodies": hide_bodies, "show_only": show_only, "hide_sketches": hide_sketches}
        info = await _write(job, "capture_view", args)
    else:
        info = await _run(job, "capture_view")
        if edge_shot:
            info["sketches"] = ("left as they are: pass `document` to hide them" if document is None else
                                "left as they are: this part may not be changed")
    return [Image(path=info["path"]), json.dumps(info)]


@mcp.tool(annotations=WRITE)
async def rotate_view(angle_deg: float, axis: str = "screen_up", document: str | None = None,
                      start_view: str | None = None, fit: bool = True, capture: bool = True) -> list:
    """Rotate the VIEW so all bodies turn together, like dragging with the middle mouse button.
    Camera only: no geometry or property changes; works on any open part/assembly (Teamcenter included).
    The view is LEFT rotated (unlike capture_view, which restores it).
    axis: screen_up (= dragging left/right), screen_right (= dragging up/down), or model x / y / z.
    Positive angle_deg turns the model right-handed about that axis, around the center of all bodies.
    start_view (optional): iso, front, top, right, left, back, bottom, dimetric, trimetric, applied first.
    capture=true returns a screenshot of the result."""
    args = {"document": document, "angle_deg": angle_deg, "axis": axis, "start_view": start_view, "fit": fit}

    def job(app: Any) -> dict:
        doc = resolve_document(app, document)
        info = se_doc.rotate_view(doc, angle_deg, axis, start_view, fit)
        if capture:
            shot = se_doc.capture_view(doc, view="current", fit=False)
            info["image_path"] = shot["path"]
        return info
    info = await _write(job, "rotate_view", args)
    if capture:
        return [Image(path=info["image_path"]), json.dumps(info)]
    return [json.dumps(info)]


@mcp.tool(annotations=WRITE)
async def show_dimensions(document: str, visible: bool) -> dict:
    """Show or hide the synchronous live 3D dimensions (the blue dimension clutter on boxes) of a scratch
    part. They are hidden automatically after add_panel / add_panels."""
    args = {"document": document, "visible": visible}
    return await _write(lambda app: design.set_dimensions_visible(_scratch_doc(app, document), visible),
                        "show_dimensions", args)


@mcp.tool(annotations=WRITE)
async def show_sketches(document: str, visible: bool = False) -> dict:
    """Show or hide ALL sketch profiles of a scratch part (display only, no geometry change). Hide them at the
    end of a build: leftover outlines (e.g. from a cut that failed) stay on screen otherwise."""
    args = {"document": document, "visible": visible}
    return await _write(lambda app: design.set_sketches_visible(_scratch_doc(app, document), visible),
                        "show_sketches", args)


@mcp.tool(annotations=WRITE)
async def show_bodies(document: str, bodies: list[str] | None = None, visible: bool = True,
                      only: bool = False) -> dict:
    """Show or hide design bodies of a scratch part (display only, like the eye icon in PathFinder).
    bodies=None -> all bodies. only=true -> the named bodies get `visible` and EVERY OTHER body the opposite:
    show_bodies(doc, ["A"], only=true) isolates body A (= Show Only); show_bodies(doc) shows everything again.
    Just for a picture: capture_view(show_only=["A"]), which puts everything back by itself.
    Returns the visible / hidden body names. Show everything again when done: hidden bodies are skipped
    by measure_bodies (visible_only) and invisible to the user."""
    args = {"document": document, "bodies": bodies, "visible": visible, "only": only}
    return await _write(lambda app: design.set_bodies_visible(_scratch_doc(app, document), bodies, visible, only),
                        "show_bodies", args)
