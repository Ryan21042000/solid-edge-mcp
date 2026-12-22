"""Sheets, tables, drawing properties and a picture of a sheet (round 3, 2026-12-09). API:
docs/draft_commands.md section 6, gotchas G59. Background sheets and a table's structure (beyond added rows)
are never changed (spec R5); properties are set IN MEMORY only, never saved (user decision D1).
Runs on the COM worker thread; returns plain data."""
from __future__ import annotations

import datetime as dt
import time
from pathlib import Path
from typing import Any

from ..core.safety import DEFAULT_SCRATCH, quiet_alerts
from ..core.util import enum_name, items, safe

SHEET_ACTIONS = ("add", "rename", "delete", "activate", "move")
_WORKING = 0


def check_sheet_args(action: str, name: str | None, new_name: str | None, number: int | None) -> None:
    if action not in SHEET_ACTIONS:
        raise ValueError(f"action {action!r} not known; use {' / '.join(SHEET_ACTIONS)}.")
    if not (name or "").strip():
        raise ValueError("name = the sheet (for add: the new sheet's name).")
    if action == "rename" and not (new_name or "").strip():
        raise ValueError("rename needs new_name.")
    if action == "move" and (number is None or int(number) < 1):
        raise ValueError("move needs number = its new position among the working sheets (1 = first).")


def delete_guard(name: str, view_count: int, confirm: bool) -> None:
    if view_count and not confirm:
        raise ValueError(f"Sheet '{name}' has {view_count} drawing view(s): pass confirm=true to delete it with them.")


def check_cells(cells: list[dict], rows: int, cols: int, add_rows: int) -> None:
    for c in cells:
        if not all(k in c for k in ("row", "col", "value")):
            raise ValueError(f"each cell = {{\"row\": r, \"col\": c, \"value\": text}} (1-based); got {c!r}.")
        r, k = int(c["row"]), int(c["col"])
        if not (1 <= r <= rows + add_rows and 1 <= k <= cols):
            raise ValueError(f"cell ({r}, {k}) is outside the table: {rows} rows x {cols} columns"
                             f"{f' (+{add_rows} added)' if add_rows else ''}.")


def check_delete_rows(delete_rows: list[int] | None, rows: int) -> list[int]:
    """Rows to delete (1-based, the table's numbering before the delete), highest first. Every number is checked
    first; a table keeps at least one row (user 2026-12-17: delete unused rows of a table)."""
    if not delete_rows:
        return []
    want = [int(r) for r in delete_rows]
    bad = [r for r in want if not 1 <= r <= rows]
    if bad:
        raise ValueError(f"delete_rows {bad} outside the table: rows 1 ... {rows}.")
    if len(set(want)) != len(want):
        raise ValueError(f"delete_rows lists a row twice: {want}.")
    if len(want) >= rows:
        raise ValueError(f"A table keeps at least one row: it has {rows}, delete_rows names {len(want)}.")
    return sorted(want, reverse=True)


def match_properties(wanted: dict[str, Any], have: dict[str, str]) -> dict[str, Any]:
    """Map the caller's names (any case) to the drawing's property names; unknown names refused with the list."""
    lower = {n.lower(): n for n in have}
    unknown = [n for n in wanted if n.lower() not in lower]
    if unknown:
        raise ValueError(f"Unknown properties {unknown}. The drawing has: {sorted(have)}")
    return {lower[n.lower()]: v for n, v in wanted.items()}


# ---- COM -----------------------------------------------------------------------------------------------------
def _section(sh: Any) -> str:
    return enum_name("SheetSectionTypeConstants", safe(lambda: sh.SectionType)) or ""


def _working(doc: Any) -> list[Any]:
    return [sh for sh in items(doc.Sheets) if safe(lambda: int(sh.SectionType)) == _WORKING]


def _find_working(doc: Any, name: str) -> Any:
    want = name.strip().lower()
    for sh in items(doc.Sheets):
        if (safe(lambda: sh.Name) or "").lower() == want:
            if safe(lambda: int(sh.SectionType)) != _WORKING:
                raise ValueError(f"'{name}' is a background / internal sheet: those are never changed.")
            return sh
    raise ValueError(f"No working sheet '{name}'. Working sheets: {[str(s.Name) for s in _working(doc)]}")


def _order(doc: Any) -> list[str]:
    return [str(s.Name) for s in sorted(_working(doc), key=lambda s: safe(lambda: int(s.Number), 0))]


def refresh_tabs(doc: Any) -> None:
    """Redraw the sheet tab strip: setting Sheet.Number changes the order but leaves the tabs on screen as they were
    (G80). Toggling the background sheet tabs rebuilds the strip; the user's setting is put back."""
    for win in items(doc.Windows):
        shown = safe(lambda: bool(win.DisplayBackgroundSheetTabs))
        if shown is None:
            continue
        try:
            win.DisplayBackgroundSheetTabs = not shown
        finally:
            win.DisplayBackgroundSheetTabs = shown


def edit_sheets(app: Any, doc: Any, action: str, name: str, new_name: str | None = None,
                background: str | None = None, confirm: bool = False, number: int | None = None) -> dict:
    """add (size + background copied from the active sheet, or background=<name>), rename, delete (views only with
    confirm), activate, move (new position among the working sheets)."""
    check_sheet_args(action, name, new_name, number)
    out: dict = {"action": action}
    with quiet_alerts(app):
        if action == "add":
            if any((safe(lambda: s.Name) or "").lower() == name.strip().lower() for s in items(doc.Sheets)):
                raise ValueError(f"A sheet named '{name}' already exists.")
            src = doc.ActiveSheet
            bg = safe(lambda: src.Background)
            if background:
                bg = next((s for s in items(doc.Sheets) if (safe(lambda: s.Name) or "").lower() == background.lower()
                           and _section(s).endswith("BackgroundSection")), None)
                if bg is None:
                    raise ValueError(f"No background sheet named '{background}'.")
            last = max(_working(doc), key=lambda s: safe(lambda: int(s.Number), 0))   # last in sheet order
            new = doc.Sheets.AddSheet(name.strip(), _WORKING, None, last)
            try:
                su, nu = src.SheetSetup, new.SheetSetup      # new sheets start at a default paper size (G58)
                nu.SheetSizeOption = su.SheetSizeOption
                nu.SheetWidth, nu.SheetHeight = su.SheetWidth, su.SheetHeight
                if bg is not None:
                    new.Background = bg
            except Exception:
                safe(lambda: new.Delete())
                raise
            n = len(_working(doc))
            if safe(lambda: int(new.Number)) != n:
                safe(lambda: setattr(new, "Number", n))
                safe(lambda: refresh_tabs(doc))
            out.update(sheet=str(new.Name), background=safe(lambda: str(new.Background.Name)),
                       size_mm=[round(new.SheetSetup.SheetWidth * 1000, 1), round(new.SheetSetup.SheetHeight * 1000, 1)])
        else:
            sh = _find_working(doc, name)
            if action == "rename":
                if any((safe(lambda: s.Name) or "").lower() == new_name.strip().lower() for s in items(doc.Sheets)):
                    raise ValueError(f"A sheet named '{new_name}' already exists.")
                sh.Name = new_name.strip()
                out.update(sheet=str(sh.Name), old_name=name)
            elif action == "delete":
                views = int(safe(lambda: sh.DrawingViews.Count, 0) or 0)
                delete_guard(str(sh.Name), views, confirm)
                if len(_working(doc)) == 1:
                    raise ValueError("A drawing keeps at least one working sheet.")
                sh.Delete()
                out.update(sheet=name, deleted=True, views_deleted=views)
            elif action == "activate":
                sh.Activate()
                out.update(sheet=str(sh.Name))
            else:
                n = min(int(number), len(_working(doc)))
                sh.Number = n
                safe(lambda: refresh_tabs(doc))
                out.update(sheet=str(sh.Name), number=safe(lambda: int(sh.Number)))
    out.update(sheets=_order(doc), active=safe(lambda: str(doc.ActiveSheet.Name)))
    return out


def _table(doc: Any, table: int | str) -> tuple[int, Any]:
    tables = list(items(doc.Tables))
    if isinstance(table, int) or str(table).strip().isdigit():
        i = int(table)
        if 1 <= i <= len(tables):
            return i, tables[i - 1]
    else:
        for i, t in enumerate(tables, 1):
            if (safe(lambda: t.Name) or "").lower() == str(table).strip().lower():
                return i, t
    names = [f"{i}: {safe(lambda: t.Name)}" for i, t in enumerate(tables, 1)]
    raise ValueError(f"No table {table!r}. Tables: {names}")


def _restore_row(t: Any, r: int, texts: list[Any]) -> None:
    """Insert an empty row at position r and write `texts` into it. Rows.Add(i, True) inserts AFTER row i,
    Rows.Add(i, False) BEFORE it (live 2026-12-17, explore/table_rows_spike.py)."""
    n = int(t.Rows.Count)
    ok = safe(lambda: t.Rows.Add(r, False) or True) if r <= n else safe(lambda: t.Rows.Add(n, True) or True)
    if ok:
        for k, v in enumerate(texts, 1):
            safe(lambda: setattr(t.Cell(r, k), "value", v if v is not None else ""))


def set_table_cells(app: Any, doc: Any, table: int | str, cells: list[dict], add_rows: int = 0,
                    delete_rows: list[int] | None = None) -> dict:
    """Write cells of a draft table (1-based row / col); add_rows first adds rows at the end; delete_rows last
    deletes rows (numbers as before the delete). All or nothing: old values are put back, added rows removed and
    deleted rows put back with their text if a step fails."""
    if add_rows < 0:
        raise ValueError("add_rows must be 0 or more.")
    idx, t = _table(doc, table)
    rows, cols = int(t.Rows.Count), int(t.Columns.Count)
    check_cells(cells or [], rows, cols, add_rows)
    drop = check_delete_rows(delete_rows, rows + add_rows)
    if not cells and not add_rows and not drop:
        raise ValueError("nothing to do: give cells, add_rows or delete_rows.")
    cells = cells or []
    old: list[tuple[int, int, Any]] = []
    added = 0
    removed: list[tuple[int, list[Any]]] = []   # (row, its cell texts), in delete order (highest first)
    with quiet_alerts(app):
        try:
            for _ in range(add_rows):
                t.Rows.Add(int(t.Rows.Count), True)
                added += 1
            for c in cells:
                r, k = int(c["row"]), int(c["col"])
                old.append((r, k, safe(lambda: t.Cell(r, k).value)))
                # a bare "\n" is dropped by Solid Edge; "\r\n" = a line break inside the cell (G64)
                t.Cell(r, k).value = str(c["value"]).replace("\r\n", "\n").replace("\n", "\r\n")
            for r in drop:
                texts = [safe(lambda: t.Cell(r, k).value) for k in range(1, cols + 1)]
                t.Rows.Item(r).Delete()
                removed.append((r, texts))
        except Exception:
            for r, texts in reversed(removed):   # put deleted rows back where they were, with their text
                _restore_row(t, r, texts)
            for r, k, v in reversed(old):
                safe(lambda: setattr(t.Cell(r, k), "value", v if v is not None else ""))
            for _ in range(added):
                safe(lambda: t.Rows.Item(int(t.Rows.Count)).Delete())
            raise
        # Without Update the cells hold the new text but the sheet still draws the old table (live 2026-12-11)
        t.Update()
    return {"table": idx, "name": safe(lambda: t.Name), "rows": int(t.Rows.Count), "columns": cols,
            "rows_added": added, "rows_deleted": [{"row": r, "text": [v for v in texts if v]}
                                                  for r, texts in sorted(removed)],
            "written": [{"row": int(c["row"]), "col": int(c["col"]),
                                             "value": safe(lambda: t.Cell(int(c["row"]), int(c["col"])).value)}
                                            for c in cells]}


def _properties(doc: Any) -> dict[str, tuple[str, Any]]:
    out: dict[str, tuple[str, Any]] = {}
    for ps in items(doc.Properties):
        set_name = str(safe(lambda: ps.Name))
        for p in items(ps):
            n = safe(lambda: str(p.Name))
            if n and n not in out:
                out[n] = (set_name, p)
    return out


def set_properties(app: Any, doc: Any, properties: dict[str, Any]) -> dict:
    """Set existing properties of the drawing by name, IN MEMORY (never .Save: the user saves the drawing),
    then refresh the property text so a title block showing them updates."""
    if not properties:
        raise ValueError("properties = {name: value, ...} (names from the drawing's property sets).")
    have = _properties(doc)
    named = match_properties(properties, {n: s for n, (s, _) in have.items()})
    done, failed = {}, {}
    with quiet_alerts(app):
        for n, v in named.items():
            p = have[n][1]
            try:
                p.Value = v
                done[n] = {"set": have[n][0], "value": safe(lambda: p.Value)}
            except Exception as e:   # noqa: BLE001 - e.g. a read-only property: reported, the others still set
                failed[n] = str(e)
        # Title block property text showed the old values until Update Views (panel report 2026-12-17, G76):
        # refresh the property text cache + display of this drawing.
        refreshed = bool(done) and _refresh_property_text(doc)
    out = {"set": done, "failed": failed, "saved": False, "title_block_refreshed": refreshed,
           "note": "Set in memory only; the drawing is not saved."}
    if done and not refreshed:
        out["hint"] = "The title block may show the old values until Update Views in Solid Edge."
    return out


def _refresh_property_text(doc: Any) -> bool:
    for name in ("UpdatePropertyTextCacheAndDisplay", "UpdatePropertyTextDisplay"):
        try:
            getattr(doc, name)()
            return True
        except Exception:   # noqa: BLE001 - not offered on this document: try the next, else report
            continue
    return False


IG_FIT_SHEET = 4   # SheetFitConstants.igFitSheet


def fit_sheet(win: Any) -> None:
    """Zoom the window to the PAPER. Plain Fit() zooms to every item, incl. template boxes beside the paper, and
    cropped the sheet in captures (G65); FitEx(igFitSheet) always shows the whole paper."""
    try:
        win.FitEx(IG_FIT_SHEET)
    except Exception:   # noqa: BLE001 - older window object: fall back to the plain fit
        win.Fit()


def is_blank(path: Path) -> bool:
    """True if the picture has one colour only: a real sheet always shows at least its border or a view."""
    from PIL import Image
    with Image.open(path) as im:
        return all(lo == hi for lo, hi in im.convert("RGB").getextrema())


def save_picture(win: Any, path: Path, width: int, height: int, tries: int = 3, wait_s: float = 0.4) -> bool:
    """Fit the paper and save the picture. A sheet window that has not painted yet gives an all-white file (seen
    2026-12-22): refresh the window and try again. Returns False if the picture is still blank."""
    for i in range(tries):
        if i:
            safe(lambda: win.Update())
            time.sleep(wait_s)
        fit_sheet(win)
        win.SaveAsImage(str(path), int(width), int(height))
        if not path.exists() or not is_blank(path):
            return True
    return False


def capture(doc: Any, sheet: str | None = None, width: int = 1800, height: int = 1100,
            may_switch: bool = True) -> dict:
    """PNG of a whole sheet (fit + SaveAsImage) in <scratch>\\captures; the user's active sheet and zoom are put
    back afterwards."""
    sh = _find_working(doc, sheet) if sheet else doc.ActiveSheet
    if not may_switch and str(sh.Name) != str(safe(lambda: doc.ActiveSheet.Name)):
        raise ValueError(f"Switching sheets could mark this saved drawing as changed: only its active sheet "
                         f"('{safe(lambda: doc.ActiveSheet.Name)}') is captured. Ask the user to open sheet "
                         f"'{sh.Name}', or capture without sheet=.")
    if safe(lambda: doc.Windows.Count, 0) == 0:
        raise RuntimeError(f"'{doc.Name}' has no open window; open it in Solid Edge to capture it.")
    win = doc.Windows.Item(1)
    old_sheet = doc.ActiveSheet
    zoom, origin = safe(lambda: win.Zoom), safe(lambda: win.GetOrigin())
    out_dir = DEFAULT_SCRATCH / "captures"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
    path = out_dir / f"{stamp}_{Path(str(doc.Name)).stem}_{str(sh.Name).replace(' ', '_')}.png"
    restored = {"sheet": None, "zoom": None}
    try:
        if str(sh.Name) != str(old_sheet.Name):
            sh.Activate()
        painted = save_picture(win, path, width, height)
    finally:
        try:
            if str(doc.ActiveSheet.Name) != str(old_sheet.Name):
                old_sheet.Activate()
            restored["sheet"] = True
        except Exception:   # noqa: BLE001 - reported
            restored["sheet"] = False
        try:
            if zoom is not None:
                win.Zoom = zoom
            if origin:
                win.SetOrigin(*origin[:2])
            restored["zoom"] = zoom is not None and bool(origin)
        except Exception:   # noqa: BLE001
            restored["zoom"] = False
    if not path.exists():
        raise RuntimeError(f"SaveAsImage returned but no file was written at {path}")
    out = {"path": str(path), "sheet": str(sh.Name), "width": int(width), "height": int(height), "restored": restored}
    if not painted:
        out["warning"] = "The picture is blank: the sheet is empty or Solid Edge had not drawn it. Nothing was checked."
    return out
