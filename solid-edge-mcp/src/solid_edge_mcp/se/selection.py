"""What the user has selected in Solid Edge (read-only): each item resolved to its named design body.

[LIVE 2026-12-01, explore/selection_probe.py] Document.SelectSet items: a Face has .Body; a Body compares to
Model.Body by its fingerprint (volume + exact box); a Model (body picked in PathFinder) has .BodyName; an edge added
programmatically came back as its curve (Line3D: no .Body / .Parent) -> such items are placed by position (bodies
whose box contains the item). Features picked in PathFinder -> the bodies their faces belong to.
"""
from __future__ import annotations

from typing import Any

from . import part
from .design import _feature_owners, _fingerprint
from ..core.util import safe


def _kind(it: Any) -> str:
    return safe(lambda: it._oleobj_.GetTypeInfo().GetDocumentation(-1)[0]) or "?"


def _range_mm(it: Any) -> tuple[list[float], list[float]] | None:
    for meth in ("GetExactRange", "GetRange"):
        r = safe(lambda: getattr(it, meth)([0.0] * 3, [0.0] * 3))
        if r:
            return [v * 1000 for v in r[0]], [v * 1000 for v in r[1]]
    return None


def _by_position(boxes: dict[str, tuple], lo: list[float], hi: list[float], tol: float = 0.05) -> list[str]:
    return sorted(n for n, (bmn, bmx) in boxes.items()
                  if all(bmn[i] - tol <= lo[i] and hi[i] <= bmx[i] + tol for i in range(3)))


def get_selection(doc: Any, f: float = 1.0) -> dict:
    """Selected items of `doc` with their body names. f = mm per output unit (1 = mm, 25.4 = in)."""
    models = part._design_models(doc)
    prints = {safe(lambda m=m: _fingerprint(m.Body)): safe(lambda m=m: m.BodyName) for m in models}
    boxes = {}
    for m in models:
        mn, mx = part.body_range(m.Body)
        boxes[safe(lambda m=m: m.BodyName)] = ([v * 1000 for v in mn], [v * 1000 for v in mx])
    ss = doc.SelectSet
    items, bodies = [], set()
    for i in range(1, ss.Count + 1):
        it = ss.Item(i)
        kind = _kind(it)
        row: dict = {"n": i, "kind": kind}
        names: list[str] = []
        how = ""
        bn = safe(lambda: it.BodyName)
        if bn:                                                   # a Model (design body in PathFinder)
            names, how = [bn], "body"
        elif kind == "Body":
            names, how = [prints.get(safe(lambda: _fingerprint(it)), "?")], "body"
        else:
            b = safe(lambda: it.Body)
            if b is not None:                                    # a Face (or anything else with .Body)
                names, how = [prints.get(safe(lambda: _fingerprint(b)), "?")], "owner"
            else:
                owners = safe(lambda: _feature_owners(it, prints))
                if owners:                                       # a feature: the bodies its faces belong to
                    names, how = sorted(owners), "feature faces"
                    row["feature"] = safe(lambda: it.EdgebarName) or safe(lambda: it.Name)
        r = _range_mm(it)
        if r:
            row["min"] = [round(v / f, 4) for v in r[0]]
            row["max"] = [round(v / f, 4) for v in r[1]]
            if not names:                                        # edges / curves: by position
                names, how = _by_position(boxes, *r), "position (bodies whose box holds it)"
        if kind == "Face":
            row["area"] = safe(lambda: round(it.Area * 1e6 / f / f, 4))
            from .surfacing import normal_at_middle
            n = safe(lambda: normal_at_middle(it))
            if n:
                row["point_at_middle"] = [round(v / f, 4) for v in n[0]]
                row["normal"] = n[1]
        sp = safe(lambda: it.GetEndPoints([0.0] * 3, [0.0] * 3))
        if sp and kind != "Face":
            row["start"] = [round(v * 1000 / f, 4) for v in sp[0]]
            row["end"] = [round(v * 1000 / f, 4) for v in sp[1]]
        row["bodies"], row["found_by"] = names, how or "not resolved"
        bodies.update(n for n in names if n and n != "?")
        items.append(row)
    return {"document": doc.FullName, "count": len(items), "bodies": sorted(bodies), "items": items,
            "note": None if items else "Nothing is selected in this document."}
