"""Draft (drawing) reads. Runs on the COM worker thread, returns plain data. Never updates views.

Drawing creation was built and then dropped at the user's request (2026-11-23): drawings are made
manually to ensure accuracy. The API findings from that work are kept in docs/gotchas.md G18 and in
explore/draft_spike*.py.
"""
from __future__ import annotations

from typing import Any

from ..core.safety import is_under, seec_cache_path
from ..core.util import enum_name, items, safe


def _scale_text(s: float | None) -> str | None:
    """0.1 -> '1:10', 2.0 -> '2:1'."""
    if not s:
        return None
    if s >= 1:
        n = round(s, 3)
        return f"{int(n) if n == int(n) else n}:1"
    n = round(1 / s, 3)
    return f"1:{int(n) if n == int(n) else n}"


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
