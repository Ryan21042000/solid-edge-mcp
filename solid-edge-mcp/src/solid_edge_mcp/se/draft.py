"""Drafts (drawings): reads, plus new_drawing / add_drawing_views (user 2026-12-08). Runs on the COM worker thread,
returns plain data.

Drawing creation was dropped once (2026-11-23, "drawings are made manually") and brought back by the user on
2026-12-08 in a narrower form: create the draft for a part that has none, and place the standard views; the user
does the rest by hand. API findings: docs/gotchas.md G18 (views), G52 (dimensions, not used), G55 (these tools).
Reads never update views.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from ..core import environment
from ..core.safety import (is_under, quiet_alerts, register_tc_new_doc, require_allowed, seec_cache_path,
                           unique_scratch_path)
from ..core.util import enum_name, items, safe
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
    }


def draft_info(doc: Any, include_background: bool = False) -> dict:
    """Sheets, views, model links of a draft. Read-only: never calls Update.

    By default only WORKING sheets are listed. Solid Edge also keeps background (title block) sheets,
    a 2D-model sheet and one internal 'DrawingViewSection' sheet per view; those are counted, not listed.
    """
    sheets, stale = [], []
    hidden: dict[str, int] = {}
    for sh in items(doc.Sheets):
        setup = safe(lambda: sh.SheetSetup)
        section = _strip(enum_name("SheetSectionTypeConstants", safe(lambda: sh.SectionType)), "ig")
        if section != "WorkingSection" and not (include_background and section == "BackgroundSection"):
            hidden[section or "unknown"] = hidden.get(section or "unknown", 0) + 1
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
    return {
        "document": safe(lambda: doc.FullName),
        "sheet_count": len(sheets),
        "sheets_note": "sheet_box_mm is the view's box on the sheet, including a ~6.35 mm border around the geometry.",
        "sheets": sheets,
        "other_sections_not_listed": hidden,
        "model_links": links,
        "out_of_date_views": stale,
        "note": "Read-only: out-of-date views are reported, never updated.",
    }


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
