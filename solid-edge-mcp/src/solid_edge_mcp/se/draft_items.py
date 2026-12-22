"""Items on a drawing sheet (dimensions, annotations, blocks, 2D geometry): ids, inventory, cleanup.

Ids are "<kind>:<key>" (spec R5). The key is the object's own Key (its Name is "<Kind> <key>", e.g. "Dimension
20640", round 3 spike): it stays the same when other items are deleted. A key can be reused after a delete, so a
caller may pass the fingerprint get_draft_info reported (kind + box) to make sure it still addresses the same
item. Runs on the COM worker thread; returns plain data.
"""
from __future__ import annotations

import hashlib
import math
import re
from contextlib import contextmanager
from typing import Any, Iterator

from ..core.util import enum_name, items, safe

# kind -> the sheet collection that holds it (balloons and callouts share Balloons, split by .Callout)
COLLECTIONS = {
    "dimension": "Dimensions", "text": "TextBoxes", "callout": "Balloons", "balloon": "Balloons",
    "leader": "Leaders", "block": "BlockOccurrences", "line": "Lines2d", "circle": "Circles2d", "arc": "Arcs2d",
    "fill": "Boundaries2d", "centerline": "CenterLines", "centermark": "CenterMarks",
}
KINDS = tuple(COLLECTIONS)
INCLUDE = ("dimensions", "annotations", "blocks", "tables", "sheets", "edges")
_ANNOTATIONS = ("text", "callout", "balloon", "leader")
_GEOMETRY = ("line", "circle", "arc", "fill", "centerline", "centermark")


def parse_id(item_id: str) -> tuple[str, int]:
    """"dimension:3" -> ("dimension", 3). Refuses anything else, naming the kinds."""
    m = re.fullmatch(r"\s*([A-Za-z]+)\s*:\s*(\d+)\s*", item_id or "")
    if not m or m.group(1).lower() not in KINDS or int(m.group(2)) < 1:
        raise ValueError(f"Item id '{item_id}' not understood: ids look like 'dimension:3' (kinds: "
                         f"{', '.join(KINDS)}); re-read get_draft_info for the current ids.")
    return m.group(1).lower(), int(m.group(2))


def make_id(kind: str, key: int) -> str:
    return f"{kind}:{key}"


def fingerprint(kind: str, box_mm: tuple | list | None) -> str:
    """Short tag of kind + sheet box (0.1 mm): the same item reads the same, a moved one differs."""
    box = ",".join(f"{v:.1f}" for v in box_mm) if box_mm else "-"
    return hashlib.sha1(f"{kind}|{box}".encode()).hexdigest()[:8]


def check_include(include: list[str] | None) -> list[str]:
    """Normalise get_draft_info's include words; an unknown word is refused with the allowed list."""
    words = [w.strip().lower() for w in include or []]
    bad = [w for w in words if w not in INCLUDE]
    if bad:
        raise ValueError(f"include: unknown {bad}; allowed: {', '.join(INCLUDE)}.")
    return words


def item_key(obj: Any, index: int) -> int:
    """The item's Key, else the number at the end of its Name, else its 1-based index in the collection."""
    for raw in (getattr(obj, "Key", None), getattr(obj, "Name", None)):
        m = re.search(r"(\d+)\s*$", str(raw)) if raw is not None else None
        if m:
            return int(m.group(1))
    return index


@contextmanager
def created() -> Iterator[list]:
    """Collect the objects a tool makes; if a later step fails, delete them all (newest first) and re-raise (R4).
    A failing Delete is skipped so the others still go."""
    made: list = []
    try:
        yield made
    except BaseException:
        for obj in reversed(made):
            try:
                obj.Delete()
            except Exception:
                pass
        raise


# ---- COM -----------------------------------------------------------------------------------------------------
def _box(obj: Any) -> tuple[float, ...] | None:
    r = safe(lambda: obj.Range())
    return tuple(round(v * 1000, 2) for v in r[:4]) if r else None


def _objects(sheet: Any, kind: str) -> list[Any]:
    coll = safe(lambda: getattr(sheet, COLLECTIONS[kind]))
    objs = list(items(coll)) if coll is not None else []
    if kind in ("callout", "balloon"):
        objs = [o for o in objs if bool(safe(lambda: o.Callout, False)) == (kind == "callout")]
    return objs


def _keyed(sheet: Any, kind: str) -> list[tuple[int, Any]]:
    return [(item_key(o, i), o) for i, o in enumerate(_objects(sheet, kind), 1)]


def find_item(sheet: Any, item_id: str, fingerprint_: str | None = None) -> Any:
    """The object behind an id on this sheet; refused when gone, or when the fingerprint no longer matches."""
    kind, key = parse_id(item_id)
    keyed = _keyed(sheet, kind)
    for k, obj in keyed:
        if k == key:
            if fingerprint_ and fingerprint(kind, _box(obj)) != fingerprint_:
                raise ValueError(f"'{item_id}' has changed or moved since it was listed; re-read get_draft_info.")
            return obj
    have = [make_id(kind, k) for k, _ in keyed][:20]
    raise ValueError(f"No {kind} '{item_id}' on sheet '{safe(lambda: sheet.Name)}' ({kind} ids there: {have}); "
                     "re-read get_draft_info.")


def _text_of(obj: Any) -> str | None:
    for attr in ("Text", "BalloonDisplayedText", "BalloonText"):
        t = safe(lambda: getattr(obj, attr))
        if t:
            return str(t)
    return None


def _annotation(obj: Any) -> dict:
    """Text shown; plus source_text when the text links properties (%{...} codes, e.g. "%{Document Number}-B"),
    so an edit can keep the link."""
    out: dict = {"text": _text_of(obj)}
    raw = safe(lambda: obj.BalloonText)
    if raw and "%{" in str(raw):
        out["source_text"] = str(raw)
    return out


def _dim_text(d: Any) -> str | None:
    dd = safe(lambda: d.GetDisplayData())
    if dd is None:
        return None
    n = safe(lambda: dd.GetTextCount(), 0) or 0
    parts = [safe(lambda: dd.GetTextAtIndex(i)) for i in range(n)]
    parts = [p[0] if isinstance(p, tuple) else p for p in parts]
    return " ".join(str(p) for p in parts if p) or None


def _dimension(d: Any, f: float) -> dict:
    kind = enum_name("DimTypeConstants", safe(lambda: d.DimensionType)) or None
    value = safe(lambda: float(d.Value))
    angular = bool(kind and "angle" in kind.lower())
    out = {"type": kind, "text": _dim_text(d),
           "prefix": safe(lambda: d.PrefixString) or None, "suffix": safe(lambda: d.SuffixString) or None,
           "override": safe(lambda: d.OverrideString) or None,
           "style": safe(lambda: d.Style.Name), "text_scale": safe(lambda: d.TextScale)}
    if value is not None:
        if angular:
            out["value_deg"] = round(math.degrees(value), 3)
        else:
            out["value"] = round(value * 1000 / f, 4)
    return {k: v for k, v in out.items() if v is not None}     # no empty prefix / suffix / override lines


def _block(b: Any) -> dict:
    origin = safe(lambda: b.GetOrigin())
    return {"name": safe(lambda: b.Block.Name), "scale": safe(lambda: b.ScaleFactor),   # NOT b.Scale: a method that RESIZES the block
            "position_mm": [round(v * 1000, 2) for v in origin[:2]] if origin else None}


def inventory(sheet: Any, kinds: tuple[str, ...] = KINDS, units_factor: float = 1.0) -> list[dict]:
    """Every item of `kinds` on the sheet: id, kind, fingerprint, box_mm (sheet mm) and kind details."""
    out = []
    for kind in kinds:
        for key, obj in _keyed(sheet, kind):
            box = _box(obj)
            e = {"id": make_id(kind, key), "kind": kind, "fingerprint": fingerprint(kind, box),
                 "box_mm": list(box) if box else None}
            if kind == "dimension":
                e.update(_dimension(obj, units_factor))
            elif kind in _ANNOTATIONS:
                e.update(_annotation(obj))
            elif kind == "block":
                e.update(_block(obj))
            out.append(e)
    return out


def _sheet_sizes(doc: Any) -> dict[str, tuple[float, float]]:
    """Sheet name -> (width, height) in mm."""
    sizes: dict[str, tuple[float, float]] = {}
    for sh in items(safe(lambda: doc.Sheets)) if safe(lambda: doc.Sheets) is not None else []:
        st = safe(lambda: sh.SheetSetup)
        w, h = safe(lambda: st.SheetWidth, None), safe(lambda: st.SheetHeight, None)
        if w and h:
            sizes[str(safe(lambda: sh.Name))] = (w * 1000, h * 1000)
    return sizes


def _placement(t: Any, sizes: dict[str, tuple[float, float]]) -> dict:
    """Sheet, origin (mm) and on_sheet of a table's first page. A table whose origin lies outside the paper is a
    side table beside the drawing area (live 2026-12-11, G64): on_sheet false."""
    page = safe(lambda: t.Pages.Item(1))
    if page is None:
        return {}
    sheet = safe(lambda: str(page.Sheet))
    o = safe(lambda: page.GetOrigin())
    if not o or len(o) < 2:
        return {"sheet": sheet}
    x, y = o[0] * 1000, o[1] * 1000
    size = sizes.get(sheet or "")
    on = None if size is None else (0 <= x <= size[0] and 0 <= y <= size[1])
    return {"sheet": sheet, "origin_mm": [round(x, 1), round(y, 1)], "on_sheet": on}


def tables_info(doc: Any, max_rows: int = 60) -> list[dict]:
    """The draft's tables: index (1-based), name, sheet, origin_mm, on_sheet (false = beside the paper, outside
    the drawing area), header row, rows x columns, cell values (up to max_rows)."""
    out = []
    sizes = _sheet_sizes(doc)
    for i, t in enumerate(items(safe(lambda: doc.Tables)) if safe(lambda: doc.Tables) is not None else [], 1):
        rows, cols = safe(lambda: int(t.Rows.Count), 0), safe(lambda: int(t.Columns.Count), 0)
        header = [safe(lambda: t.Columns.Item(c).HeaderRowValue) for c in range(1, cols + 1)]
        cells = [[safe(lambda: t.Cell(r, c).value) for c in range(1, cols + 1)]
                 for r in range(1, min(rows, max_rows) + 1)]
        out.append({"index": i, "name": safe(lambda: t.Name), **_placement(t, sizes), "header": header, "rows": rows, "columns": cols,
                    "cells": cells, "cells_truncated": rows > max_rows})
    return out


def sheets_info(doc: Any) -> list[dict]:
    """Working sheets in order: name, number, size mm, background sheet name, active flag."""
    active = safe(lambda: doc.ActiveSheet.Name)
    out = []
    for sh in items(doc.Sheets):
        section = enum_name("SheetSectionTypeConstants", safe(lambda: sh.SectionType)) or ""
        if not section.endswith("WorkingSection"):
            continue
        setup = safe(lambda: sh.SheetSetup)
        out.append({"name": safe(lambda: sh.Name), "number": safe(lambda: int(sh.Number)),
                    "size_mm": ([round(safe(lambda: setup.SheetWidth, 0) * 1000, 1),
                                 round(safe(lambda: setup.SheetHeight, 0) * 1000, 1)] if setup is not None else None),
                    "background": safe(lambda: sh.Background.Name), "active": safe(lambda: sh.Name) == active})
    return sorted(out, key=lambda s: s["number"] or 0)


def edges_info(view: Any) -> dict:
    """One view's edges per body: count and the sides add_dimension & co. can pick (R3)."""
    from .draft_edges import list_edges, side_edges
    edges = [e for e, _ in list_edges(view)]
    counts: dict[str, int] = {}
    for e in edges:
        counts[e.get("body") or "?"] = counts.get(e.get("body") or "?", 0) + 1
    sides = side_edges(edges)
    return {b: {"edges": n, "sides": sides.get(b, [])} for b, n in sorted(counts.items())}


def _is_working(sh: Any) -> bool:
    return (enum_name("SheetSectionTypeConstants", safe(lambda: sh.SectionType)) or "").endswith("WorkingSection")


def match_sheet(doc: Any, sheet: str | None) -> str | None:
    """get_draft_info's sheet filter: the working sheet's own name (case ignored), None = every sheet. An unknown
    or background name is refused with the working sheet list."""
    if not sheet:
        return None
    names = [str(safe(lambda: sh.Name)) for sh in items(doc.Sheets) if _is_working(sh)]
    for n in names:
        if n.lower() == sheet.strip().lower():
            return n
    raise ValueError(f"sheet: no working sheet named '{sheet}'. Working sheets: {names}")


FIND_INCLUDE = ["dimensions", "annotations", "blocks", "tables"]      # what find looks through by default
_FIND_KEYS = ("text", "source_text", "override", "prefix", "suffix", "name")


def find_words(find: str | list[str] | None) -> list[str]:
    """The search words: lower case, spaces and line breaks as one space."""
    words = [find] if isinstance(find, str) else list(find or [])
    return [w for w in (" ".join(str(x).split()).lower() for x in words) if w]


def filter_found(info: dict, words: list[str]) -> dict:
    """Keep only the items and table rows of a draft_info result that contain one of `words`; the views shrink to
    their names. Table rows keep their number (as set_table_cells counts them)."""
    def hit(value: Any) -> bool:
        text = " ".join(str(value).split()).lower() if value is not None else ""
        return any(w in text for w in words)

    def keep(found: list[dict]) -> list[dict]:
        return [i for i in found if any(hit(i.get(k)) for k in _FIND_KEYS)]
    out = {k: v for k, v in info.items() if k not in ("sheets", "sheets_note", "sheet_items", "tables", "model_links")}
    out["sheets"] = [{"name": s["name"], "views": [{"name": v.get("name"), "orientation": v.get("orientation")}
                                                   for v in s["views"]]} for s in info["sheets"]]
    count = 0
    if "sheet_items" in info:
        out["sheet_items"] = []
        for s in info["sheet_items"]:
            e = {"sheet": s["sheet"], "items": keep(s.get("items", [])),
                 "view_items": {v: k for v, k in ((v, keep(i)) for v, i in s.get("view_items", {}).items()) if k}}
            count += len(e["items"]) + sum(len(i) for i in e["view_items"].values())
            if "edges" in s:
                e["edges"] = s["edges"]
            if e["items"] or e["view_items"] or "edges" in e:
                out["sheet_items"].append(e)
    if "tables" in info:
        out["tables"] = []
        for t in info["tables"]:
            rows = [{"row": r, "cells": c} for r, c in enumerate(t["cells"], 1) if any(hit(x) for x in c)]
            count += len(rows)
            if rows:
                out["tables"].append({**{k: v for k, v in t.items() if k != "cells"}, "found_rows": rows})
    out.update(find=words, found=count)
    if not count:
        out["find_note"] = ("Nothing contains these words. A block is found by its NAME, not by the words drawn in it; the title "
                            "block is not searched.")
    return out


def draft_extras(doc: Any, include: list[str], units_factor: float = 1.0, sheet: str | None = None) -> dict:
    """The include= parts of get_draft_info, per working sheet where they belong to a sheet; `sheet` (a name from
    match_sheet) keeps one sheet only, tables included."""
    words = check_include(include)
    out: dict = {}
    kinds: tuple[str, ...] = ()
    if "dimensions" in words:
        kinds += ("dimension",)
    if "annotations" in words:
        kinds += _ANNOTATIONS
    if "blocks" in words:
        kinds += ("block",) + _GEOMETRY
    per_sheet = []
    if kinds or "edges" in words:
        for sh in items(doc.Sheets):
            if not _is_working(sh) or (sheet and str(safe(lambda: sh.Name)) != sheet):
                continue
            entry: dict = {"sheet": safe(lambda: sh.Name)}
            if kinds:
                entry["items"] = inventory(sh, kinds, units_factor)
                inside = {}
                for v in items(sh.DrawingViews):     # items placed INSIDE a view live on the view's own sheet
                    vs = safe(lambda: v.Sheet)
                    found = inventory(vs, kinds, units_factor) if vs is not None else []
                    if found:
                        inside[safe(lambda: str(v.Name))] = found
                entry["view_items"] = inside
            if "edges" in words:
                entry["edges"] = {safe(lambda: v.Name): edges_info(v) for v in items(sh.DrawingViews)}
            per_sheet.append(entry)
        out["sheet_items"] = per_sheet
        out["items_note"] = ("Ids are '<kind>:<key>' per sheet; pass the fingerprint back to make sure an id still "
                             "means the same item. Re-read after deletes. view_items = items placed inside a "
                             "view: pass view=<name> to move / delete them.")
    if "tables" in words:
        tables = tables_info(doc)
        if sheet:     # a table whose sheet can't be read stays listed
            tables = [t for t in tables if t.get("sheet") in (None, sheet)]
        out["tables"] = tables
    if "sheets" in words:
        out["sheet_list"] = sheets_info(doc)
    return out


# ---- move_drawing_items / delete_drawing_items ------------------------------------------------------------------
_WORKING = 0          # SheetSectionTypeConstants igWorkingSection
_MOVE_TOL_MM = 0.2


def item_refs(refs: list) -> list[tuple[str, str | None]]:
    """Ids as strings or {"id", "fingerprint"} dicts -> [(normalised id, fingerprint)]; duplicates refused."""
    if not refs:
        raise ValueError("items = ids from get_draft_info, e.g. ['dimension:20640'] (or {\"id\", \"fingerprint\"}).")
    out, seen = [], set()
    for r in refs:
        rid, fp = (r.get("id"), r.get("fingerprint")) if isinstance(r, dict) else (r, None)
        kind, key = parse_id(str(rid))
        norm = make_id(kind, key)
        if norm in seen:
            raise ValueError(f"'{norm}' is listed twice.")
        seen.add(norm)
        out.append((norm, fp))
    return out


def items_sheet(doc: Any, sheet: str | None, view: Any = None) -> Any:
    """Where the items live: a view's own sheet (items placed inside the view), else a WORKING sheet (default the
    active one). Background / internal sheets are refused (spec R5)."""
    if view is not None:
        return view.Sheet
    if not sheet:
        sh = doc.ActiveSheet
        if safe(lambda: int(sh.SectionType), 0) != _WORKING:
            raise ValueError(f"The active sheet '{safe(lambda: sh.Name)}' is not a working sheet (a background "
                             "sheet is shown): pass sheet=<name>.")
        return sh
    for sh in items(doc.Sheets):
        if (safe(lambda: sh.Name) or "").lower() == sheet.strip().lower():
            if safe(lambda: int(sh.SectionType)) != _WORKING:
                raise ValueError(f"'{sheet}' is a background / internal sheet: its items are never changed.")
            return sh
    raise ValueError(f"No sheet named '{sheet}'.")


def _resolve(sheet: Any, refs: list[tuple[str, str | None]]) -> list[tuple[str, Any]]:
    """Every id -> its object; refused (nothing changed) if any is missing or changed."""
    return [(rid, find_item(sheet, rid, fp)) for rid, fp in refs]


def delete_order(ids: list[str]) -> list[str]:
    """Fills first (they hang on their boundary lines), then the highest key first."""
    return sorted(ids, key=lambda i: (parse_id(i)[0] != "fill", -parse_id(i)[1]))


def delete_items(app: Any, doc: Any, sheet: str | None, refs: list, view: Any = None) -> dict:
    """Delete items by id, highest key first; all ids are checked before anything is deleted."""
    sh = items_sheet(doc, sheet, view)
    found = dict(_resolve(sh, item_refs(refs)))
    deleted, with_others = [], []
    for rid in delete_order(list(found)):
        kind, key = parse_id(rid)
        if not any(k == key for k, _ in _keyed(sh, kind)):   # went with an item deleted before (e.g. a fill's
            with_others.append(rid)                           # lines, a callout's leader)
            continue
        found[rid].Delete()
        deleted.append(rid)
    out = {"sheet": safe(lambda: str(sh.Name)), "deleted": deleted + with_others,
           "note": "Ids of the remaining items stay the same; re-read get_draft_info before reusing any."}
    if with_others:
        out["deleted_with_other_items"] = with_others
    return out


def _shift(before: tuple | None, after: tuple | None) -> tuple[float, float] | None:
    if not before or not after:
        return None
    return after[0] - before[0], after[1] - before[1]


def dimension_move(line_vertical: bool, dx_mm: float, dy_mm: float) -> tuple[float, str | None]:
    """A dimension moves only across its line (Move fails on dimensions, live 2026-12-09): (the shift used, the
    axis that was ignored or None)."""
    if line_vertical:
        return dx_mm, ("y" if dy_mm else None)
    return dy_mm, ("x" if dx_mm else None)


def _dimension_line(d: Any) -> tuple[bool, float]:
    """(line is vertical, its position across the line in sheet mm) from the dimension line's end key points."""
    ends = [k for k in (d.GetKeyPoint(i) for i in range(d.KeyPointCount)) if k[4] == 1]
    if len(ends) < 2:
        raise ValueError("this dimension has no straight dimension line to move (angle / radius)")
    vertical = abs(ends[0][0] - ends[1][0]) < abs(ends[0][1] - ends[1][1])
    return vertical, (ends[0][0] if vertical else ends[0][1]) * 1000


def _move_one(obj: Any, kind: str, dx_m: float, dy_m: float) -> str | None:
    if kind == "dimension":
        from .draft_dims import _place
        vertical, pos = _dimension_line(obj)
        shift, ignored = dimension_move(vertical, dx_m * 1000, dy_m * 1000)
        if not _place(obj, vertical, pos + shift):
            raise RuntimeError("Solid Edge did not move the dimension line")
        return ignored
    if kind in ("callout", "balloon"):   # Move doesn't move a balloon's text: move the last leader vertex
        n = int(obj.VertexCount)
        x, y, z = obj.GetVertex(n - 1)[:3]
        obj.SetVertex(n - 1, x + dx_m, y + dy_m, z)
        return None
    obj.Move(0.0, 0.0, dx_m, dy_m)
    return None


def move_items(app: Any, doc: Any, sheet: str | None, refs: list, dx: float, dy: float, units: str = "mm",
               view: Any = None) -> dict:
    """Move items by (dx, dy) sheet units (inside a view: on the sheet, converted to the view's scale). Each move
    is checked by the item's box; one that didn't move is reported in `not_moved`, the others stay moved."""
    from .draft_views import unit_factor
    f = unit_factor(units)
    sh = items_sheet(doc, sheet, view)
    k = float(view.ScaleFactor) if view is not None else 1.0
    dx_m, dy_m = float(dx) * f / 1000 / k, float(dy) * f / 1000 / k
    found = _resolve(sh, item_refs(refs))
    moved, not_moved = [], []
    for rid, obj in found:
        kind = parse_id(rid)[0]
        before = _box(obj)
        line_before = safe(lambda: _dimension_line(obj)) if kind == "dimension" else None
        try:
            ignored = _move_one(obj, kind, dx_m, dy_m)
        except Exception as e:   # noqa: BLE001 - reported per item
            not_moved.append({"id": rid, "error": str(e)})
            continue
        after = _box(obj)
        if line_before is not None:   # its box spans the extension lines too: check the line's position
            vertical, p0 = line_before
            p1 = _dimension_line(obj)[1]
            got, want_one = p1 - p0, (dx_m if vertical else dy_m) * 1000
            ok = abs(got - want_one) <= _MOVE_TOL_MM
        else:
            s = _shift(before, after)
            want = (dx_m * 1000, dy_m * 1000)
            ok = s is None or (abs(s[0] - want[0]) <= _MOVE_TOL_MM and abs(s[1] - want[1]) <= _MOVE_TOL_MM)
        if not ok:
            not_moved.append({"id": rid, "box_before_mm": list(before or ()), "box_after_mm": list(after or ()),
                              "note": "the item did not move by the asked amount"})
            continue
        moved.append({"id": rid, "fingerprint": fingerprint(kind, after), "box_mm": list(after) if after else None,
                      **({"note": f"a dimension moves only across its line: the {ignored} shift was not applied"}
                         if ignored else {})})
    return {"sheet": safe(lambda: str(sh.Name)), "moved": moved, "not_moved": not_moved, "units": units}
