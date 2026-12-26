"""The part the server works in comes to the front, the user's window comes back (gotchas G85).

Solid Edge models only in the ACTIVE document. When the user has a drawing (or another part) in front, a write into a part
first activates that part and, when the tool or the whole build_steps batch is done, activates the user's document again. All of it runs
on the COM thread (one job at a time), so one remembered window is enough."""
from __future__ import annotations

import logging
from typing import Any

from .util import safe

log = logging.getLogger("se-mcp")
_left: dict[str, str] = {}              # "user": the document the user had in front, "ours": the one put there instead


def _same(a: str | None, b: str | None) -> bool:
    return bool(a) and bool(b) and a.lower() == b.lower()


def _id(doc: Any) -> str | None:
    return safe(lambda: doc.FullName) or safe(lambda: doc.Name)


def bring(app: Any, doc: Any) -> bool:
    """Make `doc` the active document. True = the user had another one in front."""
    active, ours = _id(safe(lambda: app.ActiveDocument)), _id(doc)
    if not active or not ours or _same(active, ours):
        return False
    try:
        doc.Activate()
    except Exception as exc:  # noqa: BLE001 - the write then says itself what is wrong
        log.warning("could not activate %s: %s", ours, exc)
        return False
    _left.update(user=active, ours=ours)
    return True


def give_back(app: Any) -> str | None:
    """The user's window in front again; its name, or None (nothing to do: no switch, the user went elsewhere, closed it)."""
    user, ours = _left.pop("user", None), _left.pop("ours", None)
    if not user or not _same(_id(safe(lambda: app.ActiveDocument)), ours):
        return None
    docs = safe(lambda: app.Documents)
    for i in range(1, (safe(lambda: docs.Count) or 0) + 1):
        d = safe(lambda i=i: docs.Item(i))
        if d is not None and _same(_id(d), user):
            try:
                d.Activate()
                return safe(lambda: d.Name)
            except Exception as exc:  # noqa: BLE001 - only the window; the work is done
                log.warning("could not go back to %s: %s", user, exc)
                return None
    return None
