"""Change detection: did someone (the user, in Solid Edge) change a part since this server's last write to it?

After every server write the part's bodies are remembered (name -> volume + loose box); the next write, check_changes
and get_selection compare the part against that. Kept in this server process only (gone after a restart).
Cheap on purpose: Body.Volume and GetRange are ms per body (the exact shell volume / exact range are not used: G47).
"""
from __future__ import annotations

from typing import Any

from . import part
from .session import resolve_document
from ..core.util import safe

_KNOWN: dict[str, dict[str, tuple]] = {}   # document FullName (lower) -> {body name: (volume mm3, box mm...)}
VOL_TOL_MM3 = 0.5
BOX_TOL_MM = 0.01


def snapshot(doc: Any) -> dict[str, tuple]:
    out = {}
    for m in part._design_models(doc):
        b = m.Body
        lo, hi = b.GetRange([0.0] * 3, [0.0] * 3)[:2]
        out[safe(lambda: m.BodyName) or "?"] = (round(b.Volume * 1e9, 1),) + tuple(
            round(v * 1000, 3) for v in list(lo) + list(hi))
    return out


def _doc(app: Any, document: str | None) -> Any | None:
    if not document:
        return None
    return safe(lambda: resolve_document(app, document))


def remember(app: Any, document: str | None) -> None:
    """Store the part's current state as 'what the server last left'. Never raises."""
    doc = _doc(app, document)
    if doc is None:
        return
    snap = safe(lambda: snapshot(doc))
    if snap is not None:
        _KNOWN[doc.FullName.lower()] = snap


def forget(document_fullname: str) -> None:
    _KNOWN.pop((document_fullname or "").lower(), None)


def diff(before: dict[str, tuple], now: dict[str, tuple]) -> dict:
    added = sorted(set(now) - set(before))
    removed = sorted(set(before) - set(now))
    changed = []
    for name in sorted(set(before) & set(now)):
        a, b = before[name], now[name]
        dv = b[0] - a[0]
        moved = any(abs(p - q) > BOX_TOL_MM for p, q in zip(a[1:], b[1:]))
        if abs(dv) > VOL_TOL_MM3 or moved:
            changed.append({"body": name, "volume_change_mm3": round(dv, 1), "box_changed": moved,
                            "box_min_mm": list(b[1:4]), "box_max_mm": list(b[4:7])})
    return {"added": added, "removed": removed, "changed": changed} if (added or removed or changed) else {}


def compare(app: Any, document: str | None) -> dict | None:
    """Changes since the server's last write to this part: {} = none, None = the server never wrote to it in this
    session (nothing to compare). Never raises."""
    doc = _doc(app, document)
    if doc is None:
        return None
    before = _KNOWN.get(doc.FullName.lower())
    if before is None:
        return None
    now = safe(lambda: snapshot(doc))
    return None if now is None else diff(before, now)
