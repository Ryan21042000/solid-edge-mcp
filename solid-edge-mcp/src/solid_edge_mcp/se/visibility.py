"""Show / hide design bodies in ONE step: the part's own Show Only / Show / Hide (gotchas G83).

Switching Body.Visible gives the same picture, but it is one redraw per body: the user watched the model come apart
and together again around every shot (user 2026-12-24). It is only the fallback here."""
from __future__ import annotations

import logging
from typing import Any

import pythoncom
from win32com.client import VARIANT

from ..core.util import safe

log = logging.getLogger(__name__)


def name_of(model: Any) -> str:
    return safe(lambda: model.BodyName) or ""


def is_visible(model: Any) -> bool:
    return safe(lambda: bool(model.Body.Visible), True)


def _objects(models: list[Any]) -> Any:
    return VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, [m._oleobj_ for m in models])


def require_known(models: list[Any], names: list[str]) -> None:
    """Show Only needs at least one real body: with none the whole model would disappear."""
    known = [name_of(m) for m in models]
    if not {n.lower() for n in names} & {k.lower() for k in known}:
        raise ValueError(f"No body named {', '.join(names)}. Bodies: {', '.join(known)}")


def set_visible(doc: Any, wanted: list[tuple[Any, bool]], only: bool = False) -> list[str]:
    """Give each body in `wanted` = [(model, visible)] that visibility. Returns the bodies that refused, with why.

    only=True (wanted = every design body) is one Show Only of the visible ones; otherwise one Show and / or one Hide
    with just the bodies that change. Siemens documents nothing about these calls, so the bodies are read back
    afterwards and any that is still wrong is switched by itself."""
    show = [m for m, on in wanted if on and not is_visible(m)]
    hide = [m for m, on in wanted if not on and is_visible(m)]
    keep = [m for m, on in wanted if on]
    commands = [("ShowOnly", keep)] if only and keep and (show or hide) else [("Show", show), ("Hide", hide)]
    for command, models in commands:
        if models:
            try:
                getattr(doc, command)(len(models), _objects(models))
            except Exception as exc:  # noqa: BLE001 - the read-back below puts it right
                log.warning("%s of %d bodies refused: %s", command, len(models), exc)
    wrong = [(m, on) for m, on in wanted if is_visible(m) != on]
    if wrong:
        log.warning("%s left %d bodies wrong, switched one by one", "/".join(c for c, m in commands if m), len(wrong))
    refused = []
    for m, on in wrong:
        try:
            m.Body.Visible = on
        except Exception as exc:  # noqa: BLE001 - reported by the caller
            refused.append(f"{name_of(m)}: {exc}")
    return refused
