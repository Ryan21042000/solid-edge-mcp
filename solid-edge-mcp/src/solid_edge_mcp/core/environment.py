"""The server's two working environments (user rule 2026-11-27). Single source of truth for what each allows.

ONLINE  = Solid Edge in Teamcenter mode (its caption shows "Teamcenter", e.g. "Solid Edge 2026 - Teamcenter", or
          Solid Edge itself says the mode is on: a session switched on by a program keeps its old caption, G101).
OFFLINE = Teamcenter off.

Detection errs on the safe side: either sign is enough, and if the caption can't be read, the environment is ONLINE
(the stricter one). Solid Edge's own Teamcenter "Offline mode" still shows Teamcenter in the caption, so it counts
as ONLINE here. No COM objects or safety imports in this module (safety.py builds the guards on top of it).
"""
from __future__ import annotations

from typing import Any

ONLINE, OFFLINE = "online", "offline"

# Actions a write tool can need. "modify" = geometry / bodies / variables on an allowed document.
# "open_document" = open a Teamcenter document read-only (open_from_teamcenter; needs Teamcenter on).
ACTIONS = ("new_part", "new_drawing", "modify", "save", "close", "file_properties", "export", "open_document")

POLICY: dict[str, dict[str, Any]] = {
    ONLINE: {
        "label": "ONLINE (Teamcenter on)",
        "templates": "Teamcenter-stored templates (Solid Edge's local copy in the SEEC cache)",
        "new_part": "created from a Teamcenter-stored template, kept UNSAVED in memory; returns its name (e.g. 'Part4')",
        "server_may_modify": "parts and drawings that have never been saved (new_part's / new_drawing's or ones "
                             "the user opened as new); a checked-out saved / Teamcenter part or drawing the user "
                             "asked to change (allow_editing, once per Solid Edge session)",
        "saving": "the user saves (into Teamcenter) and closes; the server never does",
        "allowed": {"new_part": True, "new_drawing": True, "modify": True, "save": False, "close": False,
                    "file_properties": False, "export": False, "open_document": True},
    },
    OFFLINE: {
        "label": "OFFLINE (Teamcenter off)",
        "templates": "local templates (the Solid Edge Template folder)",
        "new_part": "created from a local template and saved at once in the scratch folder (C:\\SE_MCP_Scratch)",
        "server_may_modify": "files in the scratch folder (C:\\SE_MCP_Scratch) and parts / drawings that have never "
                             "been saved",
        "saving": "save_scratch / close_scratch on scratch files",
        "allowed": {"new_part": True, "new_drawing": True, "modify": True, "save": True, "close": True,
                    "file_properties": True, "export": True, "open_document": False},
    },
}

WHY_NOT_ONLINE = {
    "save": "saving is the user's job online (they save into Teamcenter)",
    "close": "the user closes documents online",
    "file_properties": "it commits the property sets; Teamcenter properties are the user's",
    "export": "exports run offline only",
}


def from_caption(caption: str | None) -> str:
    """'online' if the Solid Edge caption shows Teamcenter mode, else 'offline'. None (unreadable) -> online."""
    if caption is None:
        return ONLINE
    return ONLINE if "teamcenter" in caption.lower() else OFFLINE


def current(app: Any) -> str:
    """The environment of the attached Solid Edge session (runs on the COM thread)."""
    try:
        caption = app.Caption or ""
    except Exception:  # noqa: BLE001  can't tell -> the stricter environment
        return ONLINE
    if from_caption(caption) == ONLINE:
        return ONLINE
    from ..se.tc_open import mode_is_on  # the only module that may ask Solid Edge about Teamcenter
    return ONLINE if mode_is_on(app) else OFFLINE


def allowed(env: str, action: str) -> bool:
    return bool(POLICY[env]["allowed"].get(action, False))


def describe(env: str) -> dict:
    """Short rules of one environment, for session info and tool results."""
    p = POLICY[env]
    return {"environment": env, "label": p["label"], "templates": p["templates"], "new_part": p["new_part"],
            "server_may_modify": p["server_may_modify"], "saving": p["saving"],
            "not_available": [a for a, ok in p["allowed"].items() if not ok]}


def refusal(env: str, action: str, tool: str | None = None) -> str:
    """Message for an action the environment doesn't allow, naming the environment and the way out."""
    what = f"'{tool}'" if tool else action.replace("_", " ")
    if env == ONLINE:
        why = WHY_NOT_ONLINE.get(action, "not available online")
        return f"{what} isn't available {POLICY[ONLINE]['label']}: {why}. It works OFFLINE (turn Teamcenter off)."
    if action == "open_document":
        return f"{what} needs Teamcenter on: it opens documents stored in Teamcenter."
    return f"{what} isn't available {POLICY[OFFLINE]['label']}."
