"""The installer's Python: skills into a workspace (workspace_setup.py) and the first-run scan (setup_check.py)."""
import importlib.util
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
if not (ROOT / "installer" / "workspace_setup.py").is_file():
    pytest.skip("the installer folder is not part of this copy", allow_module_level=True)


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "installer" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ws = _load("workspace_setup")
chk = _load("setup_check")
PY = r"C:\Program Files\Solid Edge MCP\python\python.exe"
SKILL = ".claude/skills/casegoods/SKILL.md"
RULES = ".claude/rules/design.md"


@pytest.fixture
def package(tmp_path):
    src = tmp_path / "package"
    for rel in ws.INCLUDE:
        f = src / rel if rel.endswith(".md") else src / rel / ("SKILL.md" if "/skills/" in rel else "design.md")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(f"v1 {rel}", encoding="utf-8")
    (src / SKILL).write_text(r"v1 run `%LOCALAPPDATA%\Programs\Solid Edge MCP\python\python.exe -I x.py`", encoding="utf-8")
    return src


def _install(package, dest, version="1.0.6"):
    dest.mkdir(exist_ok=True)
    return ws.install(package, dest, version, PY)


def test_first_install_puts_skills_rules_and_a_starter_file(package, tmp_path):
    dest = tmp_path / "ws"
    r = _install(package, dest)
    assert r["skills"] == list(ws.SKILLS) and not r["backed_up"]
    assert (dest / RULES).is_file() and (dest / "CLAUDE.md").is_file()
    assert (dest / SKILL).read_text(encoding="utf-8") == rf"v1 run `{PY} -I x.py`"   # this PC's Python


def test_users_own_files_are_never_touched(package, tmp_path):
    dest = tmp_path / "ws"
    (dest / ".claude/skills/my-skill").mkdir(parents=True)
    (dest / ".claude/skills/my-skill/SKILL.md").write_text("mine", encoding="utf-8")
    (dest / "CLAUDE.md").write_text("my rules", encoding="utf-8")
    _install(package, dest)
    _install(package, dest, "1.0.7")
    assert (dest / "CLAUDE.md").read_text(encoding="utf-8") == "my rules"
    assert (dest / ".claude/skills/my-skill/SKILL.md").read_text(encoding="utf-8") == "mine"


def test_update_replaces_unchanged_keeps_or_backs_up_changed(package, tmp_path):
    dest = tmp_path / "ws"
    _install(package, dest)
    (dest / SKILL).write_text("lesson learned here", encoding="utf-8")                # changed here and in the update
    drawings = ".claude/skills/drawings/SKILL.md"
    (dest / drawings).write_text("another lesson", encoding="utf-8")                  # changed here only
    (package / SKILL).write_text("v2", encoding="utf-8")
    (package / RULES).write_text("v2 rules", encoding="utf-8")
    r = _install(package, dest, "1.0.7")
    assert (dest / RULES).read_text(encoding="utf-8") == "v2 rules"
    assert (dest / SKILL).read_text(encoding="utf-8") == "v2"
    assert (Path(r["backup_folder"]) / SKILL).read_text(encoding="utf-8") == "lesson learned here"
    assert r["kept_changed"] == [drawings] and (dest / drawings).read_text(encoding="utf-8") == "another lesson"
    assert not _install(package, dest, "1.0.7")["written"]                            # again = nothing to do


def test_hand_copied_skills_are_backed_up_on_the_first_install(package, tmp_path):
    dest = tmp_path / "ws"
    (dest / SKILL).parent.mkdir(parents=True)
    (dest / SKILL).write_text("copied by hand", encoding="utf-8")
    r = _install(package, dest)
    assert (Path(r["backup_folder"]) / SKILL).read_text(encoding="utf-8") == "copied by hand"


def test_switched_off_skill_is_updated_and_stays_off(package, tmp_path):
    dest = tmp_path / "ws"
    _install(package, dest)
    (dest / ".claude/skills-off").mkdir()
    (dest / ".claude/skills/casegoods").rename(dest / ".claude/skills-off/casegoods")
    (package / SKILL).write_text("v2", encoding="utf-8")
    _install(package, dest, "1.0.7")
    assert not (dest / ".claude/skills/casegoods").exists()
    assert (dest / ".claude/skills-off/casegoods/SKILL.md").read_text(encoding="utf-8") == "v2"


def test_file_no_longer_shipped_is_removed(package, tmp_path):
    dest, extra = tmp_path / "ws", ".claude/skills/casegoods/references/old.md"
    (package / extra).parent.mkdir()
    (package / extra).write_text("old", encoding="utf-8")
    _install(package, dest)
    (package / extra).unlink()
    assert _install(package, dest, "1.0.7")["removed"] == 1 and not (dest / extra).exists()


def test_the_projects_own_skills_folder_is_never_a_target():
    before = (ROOT / "skills" / RULES).read_bytes()
    assert ws.install(ROOT / "skills", ROOT / "skills", "9.9.9", PY)["skipped"]
    assert (ROOT / "skills" / RULES).read_bytes() == before and not (ROOT / "skills" / ws.MANIFEST).exists()


def test_a_workspace_inside_a_project_copy_gets_the_skills(package, tmp_path):
    (tmp_path / "installer").mkdir()
    (tmp_path / "installer" / "workspace_setup.py").write_text("")
    assert _install(package, tmp_path / "my workspace")["skills"] == list(ws.SKILLS)


def test_real_package_has_no_developer_paths_or_missing_files():
    files = ws.package_files(ROOT / "skills", PY)
    text = {k: v.decode("utf-8") for k, v in files.items() if k.endswith(".md")}
    assert not [k for k, t in text.items() if re.search(r"tadoan|LOCALAPPDATA.{0,3}\\Programs\\Solid Edge MCP\\python", t)]
    assert all(f".claude/skills/{s}/SKILL.md" in files for s in ws.SKILLS)
    # every new part / drawing names a KH template the server accepts (with its extension)
    for t in text.values():
        for name in re.findall(r"template=\"?([^\s\",)]+)", t):
            assert name.lower().endswith((".par", ".dft")) or name.startswith("<"), name


def test_company_templates_match_the_rules():
    names = json.loads((ROOT / "installer" / "company.json").read_text(encoding="utf-8"))["templates"].values()
    rules = (ROOT / "skills" / RULES).read_text(encoding="utf-8").replace("\\\\", "\\")
    assert all(n in rules for n in names)


def test_scan_reports_what_is_missing_and_how_to_get_it(tmp_path, monkeypatch):
    monkeypatch.setattr(chk, "has_desktop_app", lambda: False)
    monkeypatch.setattr(chk, "find_claude_elsewhere", lambda: None)
    monkeypatch.setattr(chk.templates, "resolve_template", lambda n, teamcenter: (_ for _ in ()).throw(ValueError("no")))
    items = {i["name"]: i for i in chk.scan(tmp_path, [r"Hospitality\KH_Part.par"], False, home=tmp_path)}
    for name in ("Claude Code", "Template KH_Part.par", "Server connection", "Skills", "Company rules"):
        assert items[name]["status"] == chk.MISSING and items[name]["fix"], name
    text = chk.as_text(list(items.values()), tmp_path)
    assert str(tmp_path) in text and "File > New" in text


def test_scan_is_clean_after_an_install(package, tmp_path, monkeypatch):
    dest = tmp_path / "ws"
    _install(package, dest)
    exe = tmp_path / "python.exe"
    exe.write_text("")
    (dest / ".mcp.json").write_text(json.dumps({"mcpServers": {"solid-edge": {"command": str(exe)}}}), encoding="utf-8")
    assert {i["status"] for i in chk.check_workspace(dest)} == {chk.OK}


def test_template_in_one_place_only_is_a_warning(monkeypatch):
    def resolve(name, teamcenter):
        if teamcenter:
            raise RuntimeError("not downloaded")
        return Path(name)
    monkeypatch.setattr(chk.templates, "resolve_template", resolve)
    i = chk.check_template(r"Hospitality\KH_Part.par")
    assert i["status"] == chk.WARNING and "local" in i["detail"] and "File > New" in i["fix"]


def test_template_name_without_extension(tmp_path, monkeypatch):
    from solid_edge_mcp.se import templates
    (tmp_path / "Mine").mkdir()
    for n in ("Part.par", "Part.txt", "Sheet.dft"):
        (tmp_path / "Mine" / n).write_text("")
    monkeypatch.setattr(templates, "_root", lambda teamcenter: tmp_path)
    assert templates.resolve_template("Part", False) == tmp_path / "Mine" / "Part.par"
    assert templates.resolve_template(r"Mine\Sheet", True) == tmp_path / "Mine" / "Sheet.dft"
    with pytest.raises(ValueError):
        templates.resolve_template("Other", False)


def test_solid_edge_older_than_2025_is_not_ok(monkeypatch):
    monkeypatch.setattr(chk.se_install, "describe", lambda: {"found": True, "year": 2023, "install_dir": "x"})
    (i,) = chk.check_solid_edge()
    assert i["status"] == chk.MISSING and "2023" in i["detail"] and "2025" in i["fix"]


def test_claude_code_inside_the_desktop_app_is_enough_without_the_panel(tmp_path, monkeypatch):
    exe = tmp_path / "Claude" / "claude-code" / "2.1.355" / "3a05" / "claude.exe"
    exe.parent.mkdir(parents=True)
    exe.write_text("")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    (i,) = chk.check_claude(tmp_path, panel=False)
    assert i["status"] == chk.OK and "Code tab" in i["detail"]
    (i,) = chk.check_claude(tmp_path, panel=True)   # the panel doesn't look for that copy
    assert i["status"] == chk.WARNING and "chat panel" in i["detail"] and i["fix"]


def test_drawing_note_blocks_are_checked(tmp_path):
    names = json.loads((ROOT / "installer" / "company.json").read_text(encoding="utf-8"))["blocks"]
    (i,) = chk.check_blocks(tmp_path, names)
    assert i["status"] == chk.WARNING and all(n in i["detail"] for n in names) and str(tmp_path / "blocks") in i["fix"]
    (tmp_path / "blocks").mkdir()
    for n in names:
        (tmp_path / "blocks" / n).write_text("")
    assert chk.check_blocks(tmp_path, names)[0]["status"] == chk.OK
    assert chk.check_blocks(tmp_path, []) == []


@pytest.mark.parametrize("typed, folder, panel", [(None, "last", "False"), ("{tmp}\\typed\ny\nn\n", "typed", "True")])
def test_install_cmd_without_a_keyboard_keeps_a_workspace(tmp_path, typed, folder, panel):
    """Claude starts Install.cmd with nobody at the keyboard: no answer = the default, never an empty workspace."""
    for d in ("installer", "last", "data"):
        (tmp_path / d).mkdir()
    (tmp_path / "data" / "panel_workspace.txt").write_text(str(tmp_path / "last"), encoding="utf-8")
    shutil.copy(ROOT / "Install.cmd", tmp_path)
    script = (ROOT / "installer" / "setup.ps1").read_text(encoding="utf-8-sig")
    questions = script[:script.index("# ---- 1. prerequisites")]   # the test installs nothing
    (tmp_path / "installer" / "setup.ps1").write_text(
        questions + 'Write-Host "ANSWERS [$Workspace] [$AddIn] [$Desktop]"; exit 0\n', encoding="utf-8-sig")
    stdin = {"stdin": subprocess.DEVNULL} if typed is None else {"input": typed.format(tmp=tmp_path)}
    r = subprocess.run(["cmd", "/d", "/c", str(tmp_path / "Install.cmd")], capture_output=True, text=True, timeout=60,
                       env={**os.environ, "SE_MCP_DATA": str(tmp_path / "data")}, **stdin)
    assert f"ANSWERS [{tmp_path / folder}] [{panel}] [False]" in r.stdout and not r.stderr.strip(), r.stdout + r.stderr


def test_older_installation_with_the_same_number_is_named_exactly(tmp_path, monkeypatch):
    """1.0.5 exists twice: for one user (until 2026-12-22) and for all users. Settings > Apps lists both."""
    values = {"DisplayName": "Solid Edge MCP 1.0.5", "InstallLocation": str(tmp_path / "Programs" / "Solid Edge MCP")}
    monkeypatch.setattr(chk, "_subkeys", lambda hive, key: ["{ID}_is1"])
    monkeypatch.setattr(chk, "_value", lambda hive, key, name: values.get(name))
    (i,) = chk.check_old_version()
    assert i["status"] == chk.WARNING and values["InstallLocation"] in i["detail"]
    assert '"Solid Edge MCP 1.0.5"' in i["fix"] and "(all users)" in i["fix"]
    values["InstallLocation"] = str(Path(chk.sys.executable).parent)   # the installation this scan runs from
    assert chk.check_old_version() == []
    iss = (ROOT / "installer" / "SolidEdgeMCP.iss").read_text(encoding="utf-8")
    assert "UninstallDisplayName=Solid Edge MCP {#AppVersion}{code:ForAllUsers}" in iss and "' (all users)'" in iss
