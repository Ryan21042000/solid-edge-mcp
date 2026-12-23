"""Template lookup (no COM; plain files and registry).

User rule 2026-11-27: ONLINE (Solid Edge in Teamcenter mode), use the TEAMCENTER-STORED templates. Solid Edge keeps
a local copy of them under <SEEC cache>\\<server>\\<user>\\Admin\\Solid Edge Templates; we only READ those files
(Documents.Add uses a template without changing it; verified by hash 2026-11-27). OFFLINE the local template
folder (HKLM ...\\TemplatePath, normally C:\\Solid Edge 2026\\Template) is used.
"""
from __future__ import annotations

import os
import winreg
from pathlib import Path

from ..core import se_install
from ..core.safety import SE_VERSION_KEY, is_under, seec_cache_path

KINDS = {".par": "part", ".asm": "assembly", ".dft": "draft", ".psm": "sheetmetal"}
LOCAL_FALLBACK = se_install.current().install_dir / "Template"
TC_FOLDER_NAME = "Solid Edge Templates"


def local_template_root() -> Path:
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, SE_VERSION_KEY + r"\TemplatePath") as k:
            return Path(winreg.QueryValueEx(k, "")[0])
    except OSError:
        return LOCAL_FALLBACK


def _hkcu_value(subkey: str, name: str) -> str | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, SE_VERSION_KEY + "\\" + subkey) as k:
            value, _ = winreg.QueryValueEx(k, name)
            return str(value) if value else None
    except OSError:
        return None


def teamcenter_template_root() -> Path | None:
    """Solid Edge's local copy of the Teamcenter-stored templates, or None if it can't be found.
    1) the folder of the TC default templates (HKCU ...\\Global\\Templates TCPartTradTemplate etc.);
    2) <SEEC cache>\\<server>\\<user>\\Admin\\Solid Edge Templates from General\\SEEC_Active_Project."""
    for name in ("TCPartTradTemplate", "TCAsmTradTemplate", "TCDraftTemplate", "TCPsmTradTemplate"):
        value = _hkcu_value(r"Global\Templates", name)
        if not value or not os.path.isabs(value):
            continue
        for parent in Path(value).parents:
            if parent.name.lower() == TC_FOLDER_NAME.lower() and parent.is_dir():
                return parent
    cache, project = seec_cache_path(), _hkcu_value("General", "SEEC_Active_Project")
    if cache and project:
        parts = Path(project).parts
        if len(parts) >= 2:
            candidate = Path(cache) / parts[0] / parts[1] / "Admin" / TC_FOLDER_NAME
            if candidate.is_dir():
                return candidate
    return None


def _root(teamcenter: bool) -> Path:
    if not teamcenter:
        return local_template_root()
    root = teamcenter_template_root()
    if root is None:
        raise RuntimeError("ONLINE (Teamcenter on), but the local copy of the Teamcenter-stored templates "
                           "wasn't found (SEEC cache ...\\Admin\\Solid Edge Templates). Open File > New once in "
                           "Solid Edge so it downloads them, then try again.")
    return root


def _is_obsolete(path: Path, root: Path) -> bool:
    return any(p.lower() == "obsolete" for p in path.relative_to(root).parts[:-1])


def list_templates(kind: str | None = None, teamcenter: bool = False, include_obsolete: bool = False) -> list[dict]:
    """Template files of the active source: Teamcenter-stored ones in Teamcenter mode, local ones otherwise."""
    root = _root(teamcenter)
    out = []
    for p in sorted(root.rglob("*")):
        k = KINDS.get(p.suffix.lower())
        if not k or (kind and kind.lower() != k) or not p.is_file():
            continue
        obsolete = _is_obsolete(p, root)
        if obsolete and not include_obsolete:
            continue
        folder = str(p.parent.relative_to(root))
        entry = {"path": str(p), "folder": "(top)" if folder == "." else folder, "kind": k,
                 "source": "teamcenter" if teamcenter else "local"}
        if obsolete:
            entry["obsolete"] = True
        out.append(entry)
    return out


def _by_name(root: Path, name: str) -> list[Path]:
    """Templates called `name`; without an extension ('Part') any template file with that name counts."""
    want = name.lower()
    bare = Path(want).suffix not in KINDS
    return [p for p in root.rglob("*") if p.suffix.lower() in KINDS
            and (p.stem if bare else p.name).lower() == want and p.is_file() and not _is_obsolete(p, root)]


def resolve_template(template: str, teamcenter: bool) -> Path:
    """Turn the template argument into an existing .par file.

    Accepts a full path, a path relative to the template folder (e.g. 'MyCompany\\Part.par') or a unique
    file name ('Part.par', or just 'Part'). In Teamcenter mode the file must be a Teamcenter-stored template; a local path is
    refused with the Teamcenter equivalent named in the message."""
    root = _root(teamcenter)
    raw = Path(template.strip().strip('"'))
    if raw.is_absolute():
        if not raw.is_file():
            raise ValueError(f"Template not found: {raw}")
        if teamcenter and not is_under(str(raw), str(root)):
            hint = ""
            local = local_template_root()
            rel = raw.relative_to(local) if is_under(str(raw), str(local)) else None
            if rel is not None and (root / rel).is_file():
                hint = f" Use the Teamcenter one: {root / rel}"
            elif (matches := _by_name(root, raw.name)):
                hint = f" Use the Teamcenter one: {matches[0]}"
            raise ValueError(f"ONLINE (Teamcenter on): use a Teamcenter-stored template (folder {root}), "
                             f"not the local {raw}.{hint}")
        return raw
    if (root / raw).is_file():
        return root / raw
    matches = _by_name(root, raw.name)
    if len(matches) == 1:
        return matches[0]
    where = "Teamcenter-stored" if teamcenter else "local"
    if matches:
        raise ValueError(f"'{template}' matches several {where} templates; give the folder too: "
                         f"{[str(m.relative_to(root)) for m in matches]}")
    raise ValueError(f"No {where} template '{template}' under {root}. Call list_templates to see them.")
