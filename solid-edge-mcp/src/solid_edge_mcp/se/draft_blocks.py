"""place_block (round 3, 2026-12-09): place a block of the draft, or one imported from a block library .dft
(user decision D2: the library is only READ - Teamcenter's local cached copy included; its modified time is
checked before / after). API: docs/draft_commands.md section 4. Runs on the COM worker thread."""
from __future__ import annotations

import math
import os
from pathlib import Path
from typing import Any

from ..core.safety import quiet_alerts
from ..core.util import items, safe
from . import draft_items as I
from .draft_views import find_view, unit_factor, visible_outline_view


def check_library(path: str) -> Path:
    p = Path(str(path).strip().strip('"'))
    if p.suffix.lower() != ".dft":
        raise ValueError(f"A block library is a drawing file (.dft): {p}")
    if not p.is_file():
        raise ValueError(f"Block library not found: {p}")
    return p


def check_placement(place_mm: list[float] | None, view: str | None, at: list[float] | None) -> None:
    on_sheet, in_view = place_mm is not None, view is not None
    if on_sheet == in_view:
        raise ValueError("Give exactly one placement: place_mm = [x, y] on the sheet, or view + at = [x, y] (model "
                         "units inside that view; the block moves and scales with the view).")
    if on_sheet and len(place_mm) != 2:
        raise ValueError("place_mm = [x, y] in sheet mm.")
    if in_view and (not at or len(at) != 2):
        raise ValueError("A block inside a view needs at = [x, y] (model units from the left / bottom of the bodies "
                         "shown).")


def split_import(before: set[str], after: set[str], stem: str) -> tuple[str | None, list[str]]:
    """(the wrapper block named after the library file, if it came in; the other new blocks, sorted)."""
    new = after - before
    wrapper = next((n for n in new if n.lower() == stem.lower()), None)
    return wrapper, sorted(n for n in new if n != wrapper)


# ---- COM -----------------------------------------------------------------------------------------------------
def _names(doc: Any) -> set[str]:
    return {str(safe(lambda: b.Name)) for b in items(doc.Blocks)}


def _import(doc: Any, lib: Path) -> list[str]:
    """Import the library's blocks; the wrapper block is deleted (its blocks stay). The file must not change."""
    before = _names(doc)
    mtime = os.path.getmtime(lib)
    doc.Blocks.AddBlockByFile(str(lib))
    wrapper, imported = split_import(before, _names(doc), lib.stem)
    if wrapper:
        safe(lambda: doc.Blocks.Item(wrapper).Delete())
    if os.path.getmtime(lib) != mtime:
        _remove_blocks(doc, imported)
        raise RuntimeError(f"The block library's modified time changed while importing: {lib}. Stopped.")
    return imported


def _remove_blocks(doc: Any, names: list[str]) -> None:
    """Take imported block definitions out again (a failed placement leaves nothing, R4)."""
    for n in names:
        safe(lambda: doc.Blocks.Item(n).Delete())


def place_block(app: Any, doc: Any, block: str, library: str | None = None, sheet: str | None = None,
                place_mm: list[float] | None = None, view: str | None = None, at: list[float] | None = None,
                scale: float = 1.0, rotation_deg: float = 0.0, units: str = "mm") -> dict:
    """One block occurrence on a sheet (sheet mm) or inside a view (model position; moves with the view). Blocks
    imported from `library` are taken out again if the placement fails (R4)."""
    from .draft import _sheet
    check_placement(place_mm, view, at)
    f = unit_factor(units)
    if not scale or float(scale) <= 0:
        raise ValueError(f"scale must be positive, got {scale!r}.")
    lib = check_library(library) if library else None
    if view is None:                         # where it goes: checked before anything is imported
        sh = _sheet(doc, sheet)
        target, x, y, where = sh, place_mm[0] / 1000, place_mm[1] / 1000, {"place_mm": list(place_mm)}
    else:
        sh, v = find_view(doc, view, sheet)
        x0, y0, _, _ = visible_outline_view(v)
        target = v.Sheet
        x, y = x0 + float(at[0]) * f / 1000, y0 + float(at[1]) * f / 1000
        where = {"view": str(v.Name), "at": list(at), "units": units}
    imported: list[str] = []
    with quiet_alerts(app):
        try:
            if block not in _names(doc):
                if lib is None:
                    have = sorted(_names(doc))
                    raise ValueError(f"No block '{block}' in this draft (give library=<.dft> to import it). "
                                     f"Blocks: {have[:60]}{' ...' if len(have) > 60 else ''}")
                imported.extend(_import(doc, lib))
                if block not in _names(doc):
                    raise ValueError(f"The library has no block '{block}'. Its blocks: {imported}")
            blk = doc.Blocks.Item(block)
            bview = safe(lambda: str(blk.DefaultView.Name)) or "View1"
            with I.created() as made:
                occ = target.BlockOccurrences.Add(block, x, y, bview, float(scale), math.radians(float(rotation_deg)))
                made.append(occ)
                ident = {"id": I.make_id("block", I.item_key(occ, int(target.BlockOccurrences.Count))),
                         "fingerprint": I.fingerprint("block", I._box(occ))}
        except Exception:
            _remove_blocks(doc, imported)
            raise
    out = {"block": block, **ident, "sheet": str(sh.Name), **where, "scale": float(scale),
           "rotation_deg": float(rotation_deg), "box_mm": I._box(occ)}
    if lib is not None:
        out.update(library=str(lib), imported=imported, library_unchanged=True)
        if not imported:
            out["library_note"] = "The block was already in the draft: the library was not read."
    if view is not None:
        out["note"] = ("Placed inside the view: it moves / scales with the view; get_draft_info lists it under "
                       "view_items (pass view= to move / delete it).")
    return out
