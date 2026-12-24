"""Which design bodies are visible, and switching them.

Callers switch inside `safety.screen_paused`, so the user sees one change like Show Only, not one redraw per body
(user 2026-12-24). PartDocument.ShowOnly / Show / Hide themselves are not used: they take features only, and Show Only
also hides planes, coordinate systems and construction bodies (gotchas G83)."""
from __future__ import annotations

from typing import Any

from ..core.util import safe


def name_of(model: Any) -> str:
    return safe(lambda: model.BodyName) or ""


def is_visible(model: Any) -> bool:
    return safe(lambda: bool(model.Body.Visible), True)


def require_known(models: list[Any], names: list[str]) -> None:
    """Showing only unknown bodies would make the whole model disappear."""
    known = [name_of(m) for m in models]
    if not {n.lower() for n in names} & {k.lower() for k in known}:
        raise ValueError(f"No body named {', '.join(names)}. Bodies: {', '.join(known)}")


def set_visible(wanted: list[tuple[Any, bool]]) -> list[str]:
    """Give each body in `wanted` = [(model, visible)] that visibility. Returns the bodies that refused, with why."""
    refused = []
    for m, on in wanted:
        if is_visible(m) != on:
            try:
                m.Body.Visible = on
            except Exception as exc:  # noqa: BLE001 - reported by the caller
                refused.append(f"{name_of(m)}: {exc}")
    return refused
