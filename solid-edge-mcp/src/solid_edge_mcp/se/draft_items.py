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
    for k, obj in _keyed(sheet, kind):
        if k == key:
            if fingerprint_ and fingerprint(kind, _box(obj)) != fingerprint_:
                raise ValueError(f"'{item_id}' has changed or moved since it was listed; re-read get_draft_info.")
            return obj
    raise ValueError(f"No {kind} '{item_id}' on sheet '{safe(lambda: sheet.Name)}'; re-read get_draft_info.")


def _text_of(obj: Any) -> str | None:
    for attr in ("Text", "BalloonDisplayedText", "BalloonText"):
        t = safe(lambda: getattr(obj, attr))
        if t:
            return str(t)
    return None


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
    return out


def _block(b: Any) -> dict:
    origin = safe(lambda: b.GetOrigin())
    return {"name": safe(lambda: b.Block.Name), "scale": safe(lambda: b.Scale),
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
                e["text"] = _text_of(obj)
            elif kind == "block":
                e.update(_block(obj))
            out.append(e)
    return out


def tables_info(doc: Any, max_rows: int = 60) -> list[dict]:
    """The draft's tables: index (1-based), name, header row, rows x columns, cell values (up to max_rows)."""
    out = []
    for i, t in enumerate(items(safe(lambda: doc.Tables)) if safe(lambda: doc.Tables) is not None else [], 1):
        rows, cols = safe(lambda: int(t.Rows.Count), 0), safe(lambda: int(t.Columns.Count), 0)
        header = [safe(lambda: t.Columns.Item(c).HeaderRowValue) for c in range(1, cols + 1)]
        cells = [[safe(lambda: t.Cell(r, c).value) for c in range(1, cols + 1)]
                 for r in range(1, min(rows, max_rows) + 1)]
        out.append({"index": i, "name": safe(lambda: t.Name), "header": header, "rows": rows, "columns": cols,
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


def draft_extras(doc: Any, include: list[str], units_factor: float = 1.0) -> dict:
    """The include= parts of get_draft_info, per working sheet where they belong to a sheet."""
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
            section = enum_name("SheetSectionTypeConstants", safe(lambda: sh.SectionType)) or ""
            if not section.endswith("WorkingSection"):
                continue
            entry: dict = {"sheet": safe(lambda: sh.Name)}
            if kinds:
                entry["items"] = inventory(sh, kinds, units_factor)
            if "edges" in words:
                entry["edges"] = {safe(lambda: v.Name): edges_info(v) for v in items(sh.DrawingViews)}
            per_sheet.append(entry)
        out["sheet_items"] = per_sheet
        out["items_note"] = ("Ids are '<kind>:<key>' per sheet; pass the fingerprint back to make sure an id still "
                             "means the same item. Re-read after deletes.")
    if "tables" in words:
        out["tables"] = tables_info(doc)
    if "sheets" in words:
        out["sheet_list"] = sheets_info(doc)
    return out
