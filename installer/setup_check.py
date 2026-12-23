"""First-run scan: does this PC / this user have everything the Solid Edge server, the skills and the chat panel need?

  setup_check.py --workspace <folder> [--company company.json] [--panel] [--report <file>] [--json]

Read only: registry and files, no COM, no network, installs nothing. Each line says what was found or how to get what is
missing. Run by setup.ps1 at the end of every setup, for the user who will use it; rerun it any time from the Start menu
("Set up Claude for Solid Edge"). Exit code 0 = the scan ran, whatever it found.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import shutil
import sys
import tempfile
import winreg
from pathlib import Path

import solid_edge_mcp
from solid_edge_mcp.core import se_install
from solid_edge_mcp.se import templates

OK, WARNING, MISSING = "OK", "CHECK", "MISSING"
MIN_YEAR = 2025
WEBVIEW2 = r"\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
NET48 = 528040
UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"


def _value(hive: int, key: str, name: str):
    try:
        with winreg.OpenKey(hive, key) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def _subkeys(hive: int, key: str) -> list[str]:
    try:
        with winreg.OpenKey(hive, key) as k:
            return [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
    except OSError:
        return []


def item(name: str, status: str, detail: str, fix: str = "") -> dict:
    return {"name": name, "status": status, "detail": detail, "fix": "" if status == OK else fix}


def check_solid_edge() -> list[dict]:
    d = se_install.describe()
    get = f"Install Solid Edge {MIN_YEAR} or later (IT)."
    if not d["found"]:
        return [item("Solid Edge", MISSING, "not found on this PC", get)]
    if d["year"] < MIN_YEAR:
        return [item("Solid Edge", MISSING, f"only {d['year']}; the server needs {MIN_YEAR} or later", get)]
    out = [item("Solid Edge", OK, f"{d['year']} in {d['install_dir']}")]
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, se_install.current().version_key))
    except OSError:
        out.append(item("Solid Edge first start", WARNING, "never started by this Windows user",
                        "Start Solid Edge once, then run this setup again."))
    return out


def check_template(name: str) -> dict:
    """A company template: wanted in both places, because Teamcenter on / off use different copies."""
    found, notes = [], []
    for label, tc, fix in (
            ("Teamcenter", True, "with Teamcenter on, open File > New once in Solid Edge so it downloads the templates"),
            ("local", False, f"copy the company templates into {templates.local_template_root()}")):
        try:
            templates.resolve_template(name, teamcenter=tc)
            found.append(label)
        except (ValueError, RuntimeError, OSError):
            notes.append(fix)
    short = Path(name).name
    if len(found) == 2:
        return item(f"Template {short}", OK, "Teamcenter copy and local copy")
    fix = "; ".join(notes)
    fix = fix[:1].upper() + fix[1:] + "."
    if found:
        return item(f"Template {short}", WARNING, f"only the {found[0]} copy", fix)
    return item(f"Template {short}", MISSING, "not found", fix)


def find_claude_code(home: Path) -> Path | None:
    """The same places the chat panel looks in (ClaudeSession.FindClaude)."""
    exe = home / ".local" / "bin" / "claude.exe"
    if exe.is_file():
        return exe
    found = sorted((home / ".vscode" / "extensions").glob("anthropic.claude-code-*/resources/native-binary/claude.exe"))
    return found[-1] if found else None


def find_claude_elsewhere() -> str | None:
    """Claude Code that can open the workspace, but in a place the chat panel doesn't look in."""
    packages = Path(os.environ.get("LOCALAPPDATA", "")) / "Packages"
    for app in (Path(os.environ.get("APPDATA", "")) / "Claude", *packages.glob("Claude_*/LocalCache/Roaming/Claude")):
        if any(app.glob("claude-code/*/claude.exe")) or any(app.glob("claude-code/*/*/claude.exe")):
            return "in the Claude desktop app (open the workspace in its Code tab)"
    return shutil.which("claude")


def has_desktop_app() -> bool:
    if (Path(os.environ.get("APPDATA", "")) / "Claude").is_dir():
        return True
    return any((Path(os.environ.get("LOCALAPPDATA", "")) / "Packages").glob("Claude_*"))


def check_claude(home: Path, panel: bool) -> list[dict]:
    exe, other = find_claude_code(home), find_claude_elsewhere()
    get = ("Install Claude Code: the \"Claude Code\" extension by Anthropic in VS Code, or claude.ai/install. "
           "It needs a paid Claude plan or an API account.")
    if exe:
        return [item("Claude Code", OK, str(exe))]
    if other and panel:
        return [item("Claude Code", WARNING, f"only {other}; the chat panel can't use that copy", get)]
    if other:
        return [item("Claude Code", OK, other)]
    if has_desktop_app():
        return [item("Claude Code", WARNING, "not found; the normal chat of the Claude desktop app can't use the skills or "
                     "the company rules", get)]
    return [item("Claude Code", MISSING, "not found", get)]


def check_panel() -> list[dict]:
    release = _value(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full", "Release") or 0
    webview = (_value(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node" + WEBVIEW2, "pv")
               or _value(winreg.HKEY_CURRENT_USER, "Software" + WEBVIEW2, "pv"))
    return [
        item(".NET Framework 4.8 (chat panel)", OK if release >= NET48 else MISSING,
             "installed" if release >= NET48 else "not found", "Install it with Windows Update (IT)."),
        item("WebView2 (chat panel)", OK if webview else MISSING, str(webview or "not found"),
             "Install the WebView2 Evergreen Runtime from Microsoft (IT)."),
    ]


def check_workspace(folder: Path) -> list[dict]:
    again = "Run this setup again and choose this folder."
    try:
        with tempfile.TemporaryFile(dir=folder):
            pass
    except OSError as e:
        return [item("Workspace", MISSING, f"can't write in {folder} ({e.strerror})", "Choose another folder.")]
    out = [item("Workspace", OK, str(folder))]
    try:
        cfg = json.loads((folder / ".mcp.json").read_text(encoding="utf-8-sig"))
        exe = Path(cfg["mcpServers"]["solid-edge"]["command"])
        out.append(item("Server connection", OK, str(exe)) if exe.is_file()
                   else item("Server connection", MISSING, f"{exe} doesn't exist", again))
    except (OSError, ValueError, KeyError, TypeError):
        out.append(item("Server connection", MISSING, "no solid-edge entry in .mcp.json", again))
    skills = sorted(p.parent.name for p in (folder / ".claude" / "skills").glob("*/SKILL.md"))
    out.append(item("Skills", OK, ", ".join(skills)) if skills else item("Skills", MISSING, "none", again))
    rules = (folder / ".claude" / "rules" / "design.md").is_file()
    out.append(item("Company rules", OK if rules else MISSING, "installed" if rules else "not found", again))
    return out


def check_blocks(folder: Path, names: list[str]) -> list[dict]:
    """The block files the drawings skill takes its notes from. CAD files, so not part of the installer."""
    missing = [n for n in names if not (folder / "blocks" / n).is_file()]
    if not names:
        return []
    return [item("Drawing note blocks", WARNING if missing else OK,
                 f"not in this workspace: {', '.join(missing)}" if missing else ", ".join(names),
                 f"Only for finish and grain notes on drawings: copy them from Teamcenter into {folder / 'blocks'}.")]


def check_old_version() -> list[dict]:
    """Until 2026-12-22 the program was installed for one user only. The number can be the same (1.0.5): the folder tells.
    Its uninstaller also removes the chat panel."""
    base = Path(sys.executable).resolve()
    for n in _subkeys(winreg.HKEY_CURRENT_USER, UNINSTALL):
        key = f"{UNINSTALL}\\{n}"
        title = str(_value(winreg.HKEY_CURRENT_USER, key, "DisplayName") or "")
        where = str(_value(winreg.HKEY_CURRENT_USER, key, "InstallLocation") or "")
        if title.startswith("Solid Edge MCP") and where and not base.is_relative_to(Path(where).resolve()):
            return [item("Older installation", WARNING, f"{title} is also installed, for this user only ({where})",
                         f"Remove \"{title}\" in Settings > Apps, not the one marked \"(all users)\". Then run this setup "
                         "again: removing it takes the chat panel away.")]
    return []


def scan(workspace: Path, template_names: list[str], panel: bool, home: Path | None = None,
         blocks: list[str] | None = None) -> list[dict]:
    out = check_solid_edge()
    out += [check_template(n) for n in template_names]
    out += check_claude(home or Path.home(), panel)
    if panel:
        out += check_panel()
    return out + check_workspace(workspace) + check_blocks(workspace, blocks or []) + check_old_version()


def as_text(items: list[dict], workspace: Path) -> str:
    todo = [i for i in items if i["status"] != OK]
    lines = [f"Claude for Solid Edge {solid_edge_mcp.__version__} - setup report {datetime.datetime.now():%Y-%m-%d %H:%M}",
             "", f"Your workspace: {workspace}",
             "Open this folder in Claude Code to work with your skills.", ""]
    lines.append("Everything needed is there." if not todo else f"{len(todo)} thing(s) to look at:")
    for i in todo:
        lines += [f"  [{i['status']}] {i['name']}: {i['detail']}", f"      {i['fix']}"]
    lines += ["", "Found:"] + [f"  [{OK}] {i['name']}: {i['detail']}" for i in items if i["status"] == OK]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--company")
    ap.add_argument("--panel", action="store_true")
    ap.add_argument("--report")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(errors="replace")   # a console code page may lack a letter of a folder name
    company = json.loads(Path(a.company).read_text(encoding="utf-8")) if a.company else {}
    workspace = Path(a.workspace)
    items = scan(workspace, list(company.get("templates", {}).values()), a.panel, blocks=company.get("blocks"))
    text = as_text(items, workspace)
    if a.report:
        Path(a.report).parent.mkdir(parents=True, exist_ok=True)
        Path(a.report).write_text(text, encoding="utf-8")
    print(json.dumps({"workspace": str(workspace), "items": items}, indent=1) if a.json else text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
