"""Session-level, read-only queries. Every function here runs ON the COM worker thread
(pass it to ComWorker.run/submit) and returns plain Python data."""
from __future__ import annotations

from .. import __version__

import os
from typing import Any

from ..core import environment, se_install
from ..core.safety import (DEFAULT_SCRATCH, edit_grant, is_tc_new_doc, is_under, server_may_modify,
                           teamcenter_hints)
from ..core.util import enum_name, items, safe

DOC_TYPES = {
    1: "part", 2: "draft", 3: "assembly", 4: "sheetmetal", 5: "unknown", 6: "weldment",
    7: "weldment_assembly", 8: "sync_part", 9: "sync_sheetmetal", 10: "sync_assembly",
    11: "assembly_viewer", 12: "part_viewer", 13: "draft_viewer",
}
PART_TYPES = {1, 4, 8, 9}        # part / sheet metal (ordered + sync)
ASSEMBLY_TYPES = {3, 6, 7, 10}
DRAFT_TYPES = {2}
DOC_STATUS = {0: "available", 1: "in_work", 2: "in_review", 3: "released", 4: "baselined",
              5: "obsolete", 6: "unknown"}


class DocumentNotFound(LookupError):
    pass


def resolve_document(app: Any, document: str | None) -> Any:
    """Find an open document by full path or file name; None means the active document.

    Re-resolved on every job: the user works in the same session, so the active
    document can change between calls.
    """
    if not document:
        doc = safe(lambda: app.ActiveDocument)
        if doc is None:
            raise DocumentNotFound("No active document in Solid Edge.")
        return doc
    want = document.strip().strip('"')
    want_path = os.path.normcase(os.path.abspath(want)) if (os.sep in want or "/" in want) else None
    by_name = []
    for d in items(app.Documents):
        full = safe(lambda: d.FullName, "") or ""
        if want_path and full and os.path.normcase(full) == want_path:
            return d
        if (safe(lambda: d.Name, "") or "").lower() == os.path.basename(want).lower():
            by_name.append(d)
    if len(by_name) == 1:
        return by_name[0]
    open_docs = [safe(lambda: d.FullName) or safe(lambda: d.Name) for d in items(app.Documents)]
    if len(by_name) > 1:
        raise DocumentNotFound(f"'{document}' matches several open documents; use the full path. Open: {open_docs}")
    raise DocumentNotFound(f"'{document}' is not open in Solid Edge. Open documents: {open_docs}")


def describe_document(doc: Any, app_caption: str = "", env: str | None = None) -> dict:
    full = safe(lambda: doc.FullName, "") or ""
    dtype = safe(lambda: doc.Type)
    env = env or environment.current(doc.Application)
    return {
        "name": safe(lambda: doc.Name),
        "full_path": full,
        "type": DOC_TYPES.get(dtype, f"type_{dtype}"),
        "read_only": safe(lambda: bool(doc.ReadOnly)),
        "dirty": safe(lambda: bool(doc.Dirty)),
        "status": DOC_STATUS.get(safe(lambda: doc.Status), None),
        "teamcenter": teamcenter_hints(full, app_caption),
        "in_scratch_folder": bool(full) and is_under(full, str(DEFAULT_SCRATCH)),
        # unsaved part new_part made ONLINE: the write tools may change it (the user saves it)
        "server_created_unsaved": is_tc_new_doc(doc),
        # can the write tools change this document in the current environment?
        "server_may_modify": server_may_modify(env, doc),
    }


def session_info(app: Any) -> dict:
    caption = safe(lambda: app.Caption, "") or ""
    active = safe(lambda: app.ActiveDocument)
    active_full = safe(lambda: active.FullName) if active is not None else None
    env = environment.current(app)
    out = []
    for doc in items(app.Documents):
        d = describe_document(doc, caption, env)
        d["active"] = bool(active_full) and d["full_path"] == active_full
        out.append(d)
    info = {
        "version": app.Version,
        "server_version": __version__,
        "caption": caption,
        "environment": env,
        "environment_rules": environment.describe(env),
        "install": se_install.describe(),
    }
    running = str(info["version"] or "").split(".")[0]
    if running.isdigit() and int(running) != se_install.current().version:
        info["install_warning"] = (f"Solid Edge {running} is running, but the server uses the installation of "
                                   f"version {se_install.current().version}. Set SE_MCP_SE_VERSION={running} "
                                   f"and reconnect the server.")
    if env == environment.ONLINE:   # one yes per Solid Edge session (allow_editing)
        grant = edit_grant(app)
        info["saved_part_editing"] = (f"allowed until Solid Edge closes (since {grant['granted_at'][:16]})" if grant
                                      else "not allowed yet: ask the user once, then allow_editing")
    info["document_count"] = len(out)
    info["documents"] = out
    return info


def document_details(app: Any, doc: Any) -> dict:
    """describe_document + units, modeling mode, versions."""
    caption = safe(lambda: app.Caption, "") or ""
    env = environment.current(app)
    info = describe_document(doc, caption, env)
    info["environment"] = env
    uom = safe(lambda: doc.UnitsOfMeasure)
    units = {}
    if uom is not None:
        for label, unit_type in (("length", 1), ("angle", 2), ("mass", 3)):
            u = safe(lambda: uom.Item(unit_type))
            if u is None:
                continue
            units[label] = {
                "units_code": safe(lambda: u.Units),
                "precision": safe(lambda: u.Precision),
                # sample: how 1 SI unit is displayed, which reveals the active unit (e.g. "1000.00 mm")
                "sample_display_of_1_SI": safe(lambda: uom.FormatUnit(unit_type, 1.0)),
            }
    info["units"] = units
    dtype = safe(lambda: doc.Type)
    if dtype in PART_TYPES:
        info["modeling_mode"] = {1: "synchronous", 2: "ordered"}.get(safe(lambda: doc.ModelingMode))
    info["created_version"] = safe(lambda: doc.CreatedVersion)
    info["last_saved_version"] = safe(lambda: doc.LastSavedVersion)
    info["active"] = safe(lambda: app.ActiveDocument.FullName) == info["full_path"]
    return info


__all__ = ["resolve_document", "session_info", "document_details", "describe_document",
           "DocumentNotFound", "DOC_TYPES", "PART_TYPES", "ASSEMBLY_TYPES", "DRAFT_TYPES", "enum_name"]
