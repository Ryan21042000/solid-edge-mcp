"""Change detection: did someone (the user, in Solid Edge) change a part since this server's last write to it?

After every server write the part's bodies are remembered (name -> volume + box); the next write, check_changes
and get_selection compare the part against that. Kept in this server process only (gone after a restart).
Cheap on purpose: Body.Volume and GetExactRange are ms per body (the exact shell volume is not used: G47). [LIVE 2026-12-25]
GetRange was up to 25 mm too big on free-form bodies, GetExactRange takes 1 ms.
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
        lo, hi = part.body_range(b)
        out[safe(lambda: m.BodyName) or "?"] = (round(b.Volume * 1e9, 1),) + tuple(
            round(v * 1000, 3) for v in list(lo) + list(hi))
    return out


def _doc(app: Any, document: str | None) -> Any | None:
    if not document:
        return None
    return safe(lambda: resolve_document(app, document))


def remember(app: Any, document: str | None) -> dict[str, tuple] | None:
    """Store the part's current state as 'what the server last left' and return it (None if unreadable).
    Never raises."""
    doc = _doc(app, document)
    if doc is None:
        return None
    snap = safe(lambda: snapshot(doc))
    if snap is not None:
        _KNOWN[doc.FullName.lower()] = snap
    return snap


BODIES_NOW_CAP = 60
_IN_PER_MM = 1 / 25.4


def shape_bodies_now(snap: dict[str, tuple], units: str | None = "mm", cap: int = BODIES_NOW_CAP) -> dict:
    """Compact body state for write results (speed plan 2026-12-08): {"units", name: [min xyz, max xyz]}.
    snap = snapshot() (volume mm3, box mm). Over `cap` bodies only a count + note, so huge parts don't flood the
    result."""
    u = "in" if (units or "").lower() == "in" else "mm"
    if len(snap) > cap:
        return {"units": u, "count": len(snap), "note": f"more than {cap} bodies: call list_bodies"}
    k, nd = (_IN_PER_MM, 3) if u == "in" else (1.0, 1)
    out: dict[str, Any] = {"units": u}
    for name, t in snap.items():
        out[name] = [round(v * k, nd) + 0.0 for v in t[1:7]]   # + 0.0: no -0.0
    return out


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
