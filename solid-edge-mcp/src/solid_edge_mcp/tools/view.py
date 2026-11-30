"""View tools: capture, orbit the camera, show/hide dimensions."""
from __future__ import annotations

import json
from typing import Any

from mcp.server.mcpserver import Image

from ..se import design
from ..se import document as se_doc
from ..se.session import resolve_document
from ..app import READ_ONLY, WRITE, _run, _scratch_doc, _write, mcp


@mcp.tool(annotations=READ_ONLY, structured_output=False)
async def capture_view(document: str | None = None, view: str = "current", fit: bool = True,
                       width: int = 1600, height: int = 1000) -> list:
    """Screenshot of a document's window as PNG (saved in the scratch folder) so you can SEE the model.
    view: current, iso, front, top, right, left, back, bottom, dimetric, trimetric.
    The user's on-screen camera is saved first and restored afterwards. Draft docs are captured as shown."""
    info = await _run(lambda app: se_doc.capture_view(resolve_document(app, document),
                                                      width, height, view, fit), "capture_view")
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
    show_bodies(doc, ["A"], only=true) isolates body A; show_bodies(doc) shows everything again.
    Returns the visible / hidden body names. Show everything again when done: hidden bodies are skipped
    by measure_bodies (visible_only) and invisible to the user."""
    args = {"document": document, "bodies": bodies, "visible": visible, "only": only}
    return await _write(lambda app: design.set_bodies_visible(_scratch_doc(app, document), bodies, visible, only),
                        "show_bodies", args)
