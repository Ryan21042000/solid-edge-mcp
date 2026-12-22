"""Drafts (drawings): reads, plus new_drawing / add_drawing_views (user 2026-12-08). Runs on the COM worker thread,
returns plain data.

Drawing creation was dropped once (2026-11-23, "drawings are made manually") and brought back by the user on
2026-12-08 in a narrower form: create the draft for a part that has none, and place the standard views; the user
does the rest by hand. API findings: docs/gotchas.md G18 (views), G52 (dimensions, not used), G55 (these tools).
Reads never update views.
"""
from __future__ import annotations

import math
import os
from pathlib import Path
from typing import Any

from ..core import environment
from ..core.safety import (is_under, quiet_alerts, register_tc_new_doc, require_allowed, seec_cache_path,
                           unique_scratch_path)
from ..core.util import enum_name, items, safe
from . import draft_layout as L
from . import templates
from .draft_layout import scale_text as _scale_text
from .session import DRAFT_TYPES, PART_TYPES


def _strip(name: str | None, prefix: str) -> str | None:
    return name[len(prefix):] if name and name.startswith(prefix) else name


def _view_info(v: Any) -> dict:
    # DrawingView.GetOrigin is a view reference point that can lie outside the view (verified on a
    # real drawing), so it's not reported. Range() is the real box on the sheet.
    rng = safe(lambda: v.Range())
    orient = safe(lambda: v.ViewOrientation())
    scale = safe(lambda: float(v.ScaleFactor))
    link = safe(lambda: v.ModelLink)
    return {
        "name": safe(lambda: v.Name),
        "caption": safe(lambda: v.CaptionDisplayedTextPrimary) or None,
        "type": _strip(enum_name("DrawingViewTypeConstants", safe(lambda: v.DrawingViewType)), "ig"),
        "orientation": _strip(enum_name("ViewOrientationConstants", orient[-1]), "ig") if orient else None,
        "scale": _scale_text(scale),
        "scale_factor": scale,
        "sheet_box_mm": ({"min": [round(rng[0] * 1000, 2), round(rng[1] * 1000, 2)],
                          "max": [round(rng[2] * 1000, 2), round(rng[3] * 1000, 2)]} if rng else None),
        "up_to_date": safe(lambda: bool(v.IsUpToDate)),
        "model": safe(lambda: link.FileName) if link is not None else None,
        "cutting_planes": [{"caption": safe(lambda: cp.CaptionDisplayedText),
                            "section_view": safe(lambda: cp.SectionView.Name)}
                           for cp in (items(v.CuttingPlanes) if safe(lambda: v.CuttingPlanes) is not None else [])],
    }


def draft_info(doc: Any, include_background: bool = False, include: list[str] | None = None,
               units: str = "mm", sheet: str | None = None, find: str | list[str] | None = None) -> dict:
    """Sheets, views, model links of a draft; `include` adds dimensions / annotations / blocks / tables / sheets /
    edges (draft_items); `sheet` = one working sheet only (views, items and tables);
    `find` = only the items / table rows with these words. Read-only: never calls Update.

    By default only WORKING sheets are listed. Solid Edge also keeps background (title block) sheets,
    a 2D-model sheet and one internal 'DrawingViewSection' sheet per view; those are counted, not listed.
    """
    from . import draft_items
    from .design import _factor
    look_for = draft_items.find_words(find)
    if find is not None and not look_for:
        raise ValueError("find: give the word(s) to look for, e.g. \"METAL\".")
    words = draft_items.check_include(include or (draft_items.FIND_INCLUDE if look_for else None))
    f = _factor(units)
    only = draft_items.match_sheet(doc, sheet)
    sheets, stale = [], []
    hidden: dict[str, int] = {}
    skipped: list[str] = []
    for sh in items(doc.Sheets):
        setup = safe(lambda: sh.SheetSetup)
        section = _strip(enum_name("SheetSectionTypeConstants", safe(lambda: sh.SectionType)), "ig")
        if section != "WorkingSection" and not (include_background and section == "BackgroundSection"):
            hidden[section or "unknown"] = hidden.get(section or "unknown", 0) + 1
            continue
        if only and str(safe(lambda: sh.Name)) != only:
            skipped.append(str(safe(lambda: sh.Name)))
            continue
        entry = {
            "name": safe(lambda: sh.Name),
            "section": section,
            "size_mm": ([round(safe(lambda: setup.SheetWidth, 0) * 1000, 1),
                         round(safe(lambda: setup.SheetHeight, 0) * 1000, 1)] if setup is not None else None),
            "paper": enum_name("PaperSizeConstants", safe(lambda: setup.SheetSizeOption)) if setup else None,
            "views": [],
        }
        dvs = safe(lambda: sh.DrawingViews)
        if dvs is not None:
            for v in items(dvs):
                info = _view_info(v)
                entry["views"].append(info)
                if info["up_to_date"] is False:
                    stale.append(f"{entry['name']} / {info['name']}")
        sheets.append(entry)
    cache = seec_cache_path()
    links = []
    for ml in items(doc.ModelLinks):
        fn = safe(lambda: ml.FileName) or ""
        links.append({"file": fn, "teamcenter": bool(cache and fn and is_under(fn, cache))})
    out = {
        "document": safe(lambda: doc.FullName),
        "sheet_count": len(sheets),
        "sheets_note": "sheet_box_mm is the view's box on the sheet, including a ~6.35 mm border around the geometry.",
        "sheets": sheets,
        "other_sections_not_listed": hidden,
        "model_links": links,
        "out_of_date_views": stale,
        "note": "Read-only: out-of-date views are reported, never updated.",
    }
    if only:
        out["other_sheets_not_listed"] = skipped
    if words:
        out["units"] = units
        out.update(draft_items.draft_extras(doc, words, f, only))
    return draft_items.filter_found(out, look_for) if look_for else out


# ---- new_drawing (write) ----------------------------------------------------------------------------------------
def _norm(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


def existing_drawing(app: Any, part: Any) -> dict | None:
    """A drawing the part already has: an OPEN draft linking it, else a .dft with the part's name next to its file
    (Teamcenter's local cache names drawings by item number). None if neither."""
    full = _norm(part.FullName)
    for d in items(app.Documents):
        if safe(lambda: int(d.Type)) not in DRAFT_TYPES:
            continue
        links = safe(lambda: d.ModelLinks)
        if links is None:
            continue
        for ml in items(links):
            fn = safe(lambda: ml.FileName) or ""
            if fn and _norm(fn) == full:
                return {"source": "open", "document": str(d.Name)}
    beside = Path(part.FullName).with_suffix(".dft")
    if beside.is_file():
        return {"source": "file", "path": str(beside)}
    return None


def working_sheets(doc: Any) -> list[str]:
    return [str(safe(lambda: sh.Name)) for sh in items(doc.Sheets)
            if _strip(enum_name("SheetSectionTypeConstants", safe(lambda: sh.SectionType)), "ig") == "WorkingSection"]


def new_drawing(app: Any, part: Any, template: str) -> dict:
    """Create a draft for `part` (a SAVED part) unless it already has one, and link the part (read only).

    ONLINE: from a Teamcenter-stored template, kept UNSAVED in memory (the user saves it into Teamcenter);
    Documents.Add runs with alerts ON so Teamcenter dialogs reach the user. OFFLINE: saved at once as a NEW file
    in the scratch folder."""
    if safe(lambda: int(part.Type)) not in PART_TYPES:
        raise ValueError(f"'{part.Name}' is not a part; new_drawing makes a drawing of a part.")
    if not part.Path or "\\" not in (part.FullName or ""):
        raise ValueError(f"'{part.Name}' has never been saved: a drawing links to a file. Save the part first.")
    found = existing_drawing(app, part)
    if found:
        return {"created": False, "existing_drawing": found, "part": part.FullName,
                "note": "This part already has a drawing; nothing was created."}
    env = require_allowed(app, "new_drawing", "new_drawing")
    tc = env == environment.ONLINE
    tpath = templates.resolve_template(template, teamcenter=tc)
    if tpath.suffix.lower() != ".dft":
        raise ValueError(f"Template must be a drawing template (.dft): {tpath}")
    doc = app.Documents.Add("SolidEdge.DraftDocument", str(tpath))
    if tc:
        register_tc_new_doc(doc)
    else:
        with quiet_alerts(app):
            doc.SaveAs(str(unique_scratch_path("", Path(part.FullName).stem, ".dft")))
    link = doc.ModelLinks.Add(part.FullName)
    name = str(doc.Name) if tc else doc.FullName
    return {"created": True, "document": name, "environment": env, "saved": not tc, "template": str(tpath),
            "part": safe(lambda: link.FileName) or part.FullName,
            "active_sheet": safe(lambda: doc.ActiveSheet.Name), "working_sheets": working_sheets(doc),
            "note": ("Kept unsaved (ONLINE): the user saves it into Teamcenter." if tc
                     else "Saved in the scratch folder."),
            "next": f"add_drawing_views(draft='{name}')"}


# ---- add_drawing_views (write) ----------------------------------------------------------------------------------
_FRONT, _DIMETRIC = 4, 17           # ViewOrientationConstants igFrontView, igDimetricTopFrontRightView
_FOLD_UP, _FOLD_RIGHT = 1, 3        # igFoldUp (top view, third angle), igFoldRight (right view)
_DESIGNED_VIEW = 0                  # sePartDesignedView


def relink(app: Any, doc: Any, model: str) -> Any:
    """Link `model` (an OPEN, saved part) to a draft: one that lost its link (deleting every view drops it, panel
    report 2026-12-17) or one that shows a second part (an opposite-handed unit, 2026-12-22). Only the draft gets the link; the part is only read."""
    want = model.strip().strip('"')
    part = next((d for d in items(app.Documents)
                 if safe(lambda: int(d.Type)) in PART_TYPES
                 and (str(d.Name).lower() == os.path.basename(want).lower()
                      or _norm(safe(lambda: d.FullName) or "") == _norm(want))), None)
    if part is None:
        linked = [os.path.basename(safe(lambda: ml.FileName) or "") for ml in items(doc.ModelLinks)]
        raise ValueError(f"'{model}' is not linked in '{doc.Name}' (linked: {linked or 'nothing'}) and is not an "
                         "open part: open the part, then pass model=<its file name>.")
    if not safe(lambda: part.Path):
        raise ValueError(f"'{part.Name}' has never been saved: a drawing links to a file. Save the part first.")
    return doc.ModelLinks.Add(part.FullName)


def pick_link(doc: Any, model: str | None, app: Any = None) -> Any:
    """The draft's model link: its only one, or the one whose file name / path matches `model`. An open part
    that is not linked yet gets linked (relink), when the caller passes app."""
    links = list(items(doc.ModelLinks))
    if not links:
        if model and app is not None:
            return relink(app, doc, model)
        raise ValueError(f"'{doc.Name}' has no linked model (deleting all its views drops the link): pass "
                         "model=<the open part's file name> to link it again, or use new_drawing.")
    names = [os.path.basename(safe(lambda: ml.FileName) or "") for ml in links]
    if model:
        want = model.strip().strip('"')
        for ml, n in zip(links, names):
            fn = safe(lambda: ml.FileName) or ""
            if n.lower() == os.path.basename(want).lower() or (fn and _norm(fn) == _norm(want)):
                return ml
        if app is not None:
            return relink(app, doc, model)
        raise ValueError(f"No model link matches '{model}'. Linked: {names}")
    if len(links) > 1:
        raise ValueError(f"'{doc.Name}' links several models; pass model=<file name>. Linked: {names}")
    return links[0]


def _sheet(doc: Any, name: str | None) -> Any:
    """A WORKING sheet by name (default the active one). Background / internal sheets are refused: the server
    never changes them (spec R5)."""
    if not name:
        sh = doc.ActiveSheet
        if safe(lambda: int(sh.SectionType), 0) != 0:
            raise ValueError(f"The active sheet '{safe(lambda: sh.Name)}' is not a working sheet (a background "
                             f"sheet is shown): pass sheet=<name>. Working sheets: {working_sheets(doc)}")
        return sh
    for sh in items(doc.Sheets):
        if (safe(lambda: sh.Name) or "").lower() == name.strip().lower():
            if safe(lambda: int(sh.SectionType), 0) != 0:
                raise ValueError(f"'{name}' is a background / internal sheet: the server never changes those.")
            return sh
    raise ValueError(f"No sheet named '{name}'. Working sheets: {working_sheets(doc)}")


def _model_size_mm(app: Any, link: Any, bodies: list[str] | None = None) -> tuple[float, float, float]:
    """Size (X, Y, Z) of the linked part's design bodies (only `bodies` when given); the part must be open (it's
    read, never changed). An unknown body name is refused with the list of names."""
    from .part import _design_models
    fn = safe(lambda: link.FileName) or ""
    part = next((d for d in items(app.Documents) if fn and _norm(safe(lambda: d.FullName) or "") == _norm(fn)), None)
    if part is None:
        raise ValueError(f"Open the linked part so its size can be read: {fn}")
    models = _design_models(part)
    if bodies:
        names = sorted(str(safe(lambda: m.BodyName)) for m in models)
        unknown = [b for b in bodies if b not in names]
        if unknown:
            raise ValueError(f"Not a design body of {os.path.basename(fn)}: {unknown}. Bodies: {names}")
        models = [m for m in models if safe(lambda: m.BodyName) in bodies]
    lo, hi = [math.inf] * 3, [-math.inf] * 3
    for m in models:
        rng = safe(lambda: m.Body.GetExactRange([0.0] * 3, [0.0] * 3))
        if not rng:
            continue
        lo = [min(a, b * 1000) for a, b in zip(lo, rng[0])]
        hi = [max(a, b * 1000) for a, b in zip(hi, rng[1])]
    if lo[0] == math.inf:
        raise ValueError(f"The linked part has no design bodies to draw: {fn}")
    return tuple(h - l for l, h in zip(lo, hi))


def _box_mm(obj: Any) -> L.Box | None:
    r = safe(lambda: obj.Range())
    return tuple(v * 1000 for v in r[:4]) if r else None


def _on_sheet(b: L.Box | None, w: float, h: float) -> bool:
    return b is not None and b[2] > 0 and b[3] > 0 and b[0] < w and b[1] < h


def _table_boxes(sheet: Any) -> list[L.Box]:
    """Table pages on the sheet (a material list, a parts list...): origin + size + the table's anchor corner."""
    import win32com.client
    out = []
    objs = safe(lambda: sheet.DrawingObjects)
    for o in items(objs) if objs is not None else []:
        tp = safe(lambda: win32com.client.CastTo(o, "TablePage"))
        if tp is None:
            continue
        origin = safe(lambda: tp.GetOrigin())
        w, h = safe(lambda: tp.Width), safe(lambda: tp.Height)
        if not origin or w is None or h is None:
            continue
        anchor = safe(lambda: int(tp.Parent.AnchorPoint), -1)
        out.append(L.table_page_box((origin[0] * 1000, origin[1] * 1000), w * 1000, h * 1000, anchor))
    return out


def sheet_area(sh: Any) -> L.Box:
    """Free drawing area of a working sheet (mm): beside the title block (its background's text boxes), clear of
    the tables and notes on the sheet. Existing views are NOT taken out."""
    setup = sh.SheetSetup
    sw, shh = setup.SheetWidth * 1000, setup.SheetHeight * 1000
    bg = safe(lambda: sh.Background)
    title = [b for b in (_box_mm(t) for t in (items(bg.TextBoxes) if bg is not None else [])) if _on_sheet(b, sw, shh)]
    area = L.free_area(sw, shh, title)
    notes = [b for b in (_box_mm(t) for t in items(sh.TextBoxes)) if _on_sheet(b, sw, shh)]
    return L.avoid(area, [b for b in _table_boxes(sh) + notes if _on_sheet(b, sw, shh)])


def _move_center(v: Any, cx_mm: float, cy_mm: float) -> None:
    """Move a view so its box centre lands on (cx, cy) mm (GetOrigin is only a reference point, G18)."""
    ox, oy = v.GetOrigin()
    r = v.Range()
    v.SetOrigin(ox + cx_mm / 1000 - (r[0] + r[2]) / 2, oy + cy_mm / 1000 - (r[1] + r[3]) / 2)



def set_hidden_edges(view: Any, show: bool) -> None:
    """Hidden (dashed) edges of a drawing view on / off: its own hidden edges AND edges hidden by other bodies /
    parts (a multi-body part draws those dashed too), on every model member, then Update. A new view's members
    read False while the template still draws them: each flag is toggled, and the whole round runs TWICE - one
    round leaves a new view unchanged (G56)."""
    safe(lambda: view.DVLines2d.Count)   # reading the edges computes a new view
    for _ in range(2):
        for m in items(view.ModelMembers):
            for flag in ("ShowHiddenEdges", "ShowEdgesHiddenByOtherParts"):
                setattr(m, flag, not show)
                setattr(m, flag, bool(show))
        view.Update()


def add_views(app: Any, doc: Any, views: list[str], scale: str | float | None = None, model: str | None = None,
              area_mm: list[float] | None = None, sheet: str | None = None, hidden_edges: bool = False,
              bodies: list[str] | None = None, size: tuple[float, float, float] | None = None,
              dimension_room_mm: float = 20.0) -> dict:
    """Place top / front / right (third angle, folded from the front) and a shaded dimetric on a sheet, scaled to
    fit the free area (beside the title block, clear of tables and existing views). Writes only to `doc`, which
    the caller already cleared with the safety rules."""
    want = [v.lower().strip() for v in views]
    link = pick_link(doc, model, app)
    sh = _sheet(doc, sheet)
    setup = sh.SheetSetup
    sw, shh = setup.SheetWidth * 1000, setup.SheetHeight * 1000
    if area_mm:
        if len(area_mm) != 4:
            raise ValueError("area_mm = [x0, y0, x1, y1] in sheet mm.")
        area = tuple(float(v) for v in area_mm)
    else:   # the default area keeps room for dimensions on every side (panel report 2026-12-17: on the border)
        area = L.inset(sheet_area(sh), dimension_room_mm)
    size = size or _model_size_mm(app, link, bodies)
    plan = L.plan_views(size, area, want, L.parse_scale(scale) if scale is not None else None)
    planned = L.view_boxes(size, plan)
    existing = {safe(lambda: v.Name): _box_mm(v) for v in items(sh.DrawingViews)}
    clash = {n: [round(c, 1) for c in b] for n, b in existing.items()
             if b and any(L.boxes_overlap(b, p) for p in planned.values())}
    if clash:
        raise ValueError(f"Sheet '{sh.Name}' already has views where these would go: {clash}. Pass area_mm for a "
                         "free part of the sheet, another sheet, or remove those views.")
    dvs = sh.DrawingViews
    c = plan["centers"]
    placed: dict[str, Any] = {}
    with quiet_alerts(app):
        if "front" in c:
            placed["front"] = dvs.AddPartView(link, _FRONT, plan["scale"], c["front"][0] / 1000,
                                              c["front"][1] / 1000, _DESIGNED_VIEW)
        if "top" in c:
            placed["top"] = dvs.AddByFold(placed["front"], _FOLD_UP, c["top"][0] / 1000, c["top"][1] / 1000)
        if "right" in c:
            placed["right"] = dvs.AddByFold(placed["front"], _FOLD_RIGHT, c["right"][0] / 1000, c["right"][1] / 1000)
        if "dimetric" in c:
            placed["dimetric"] = dvs.AddPartView(link, _DIMETRIC, plan["dimetric_scale"], c["dimetric"][0] / 1000,
                                                 c["dimetric"][1] / 1000, _DESIGNED_VIEW)
    if bodies:   # component views: only these bodies (per view; the part is not touched)
        from .draft_views import set_bodies
        for v in placed.values():
            set_bodies(v, only=bodies)
    for n, v in placed.items():
        _move_center(v, *c[n])
    shading = None
    if "dimetric" in placed:
        dim = placed["dimetric"]
        shading = safe(lambda: setattr(dim, "Shading", True) or bool(dim.Shading))
        # the dimetric's size was estimated: if it came out bigger than its corner, scale it down to fit
        b, (pw, ph) = _box_mm(dim), L.view_sizes(size, plan)["dimetric"]
        if b and (b[2] - b[0] > pw + 0.5 or b[3] - b[1] > ph + 0.5):
            f = min((pw - L.BORDER) / (b[2] - b[0] - L.BORDER), (ph - L.BORDER) / (b[3] - b[1] - L.BORDER))
            new = L.fit_scale(plan["dimetric_scale"] * f)
            if safe(lambda: setattr(dim, "ScaleFactor", new) or True):
                plan["dimetric_scale"] = new
                _move_center(dim, *c["dimetric"])
    with quiet_alerts(app):
        for v in placed.values():   # Update also makes the dimetric's shading show
            set_hidden_edges(v, hidden_edges)
    boxes = {n: [round(x, 1) for x in _box_mm(v)] for n, v in placed.items()}
    outside = [n for n, b in boxes.items()
               if b[0] < area[0] - 1 or b[1] < area[1] - 1 or b[2] > area[2] + 1 or b[3] > area[3] + 1]
    return {"draft": str(doc.Name) if not doc.Path else doc.FullName, "sheet": str(sh.Name),
            "model": safe(lambda: link.FileName), "model_size_mm": [round(v, 1) for v in size],
            "scale": L.scale_text(plan["scale"]), "scale_factor": plan["scale"],
            "dimetric_scale": L.scale_text(plan["dimetric_scale"]), "dimetric_shaded": shading,
            "area_mm": [round(v, 1) for v in area], "views": boxes, "outside_area": outside,
            "hidden_edges": bool(hidden_edges),
            "note": "Views placed; dimensions, sections and notes are the user's."}
