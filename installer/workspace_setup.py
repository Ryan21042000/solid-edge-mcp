"""Put the company design skills and rules into a design workspace. Run by setup.ps1; safe to run again (updates).

  workspace_setup.py install --source <skills folder> --dest <workspace> --version <x.y.z> --python <server's python.exe>
  workspace_setup.py stage   --source <repo>\\skills --out <folder>          (build_exe.ps1: what the .exe ships)

What an update does with each shipped file:
  - unchanged since the last install          -> replaced
  - changed on this PC, same in the update    -> kept
  - changed on this PC AND in the update      -> the PC's copy goes to .claude\\skills-backup\\<date>\\, then replaced
  - no longer shipped                         -> removed (a changed one is backed up first)
Files that never came from here are not touched, and an existing CLAUDE.md never is (Claude Code loads
.claude\\rules\\*.md by itself). A skill switched off in the chat panel (.claude\\skills-off) is updated there and stays off.
No Solid Edge, no network; standard library only.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import sys
from pathlib import Path

SKILLS = ("casegoods", "docs-review", "drawing-check", "drawings", "edit-part", "shop-drawing", "standards")
INCLUDE = (".claude/rules", ".claude/commands", ".claude/scripts", "connectors/solid-edge.md",
           *(f".claude/skills/{s}" for s in SKILLS))
SUFFIXES = {".md", ".py"}
MANIFEST = ".claude/company-skills.json"
# The skills name the server's Python by the per-user folder; the copy on each PC gets that PC's real path.
PYTHON_IN_SKILLS = (r"%LOCALAPPDATA%\Programs\Solid Edge MCP\python\python.exe",
                    r"$env:LOCALAPPDATA\Programs\Solid Edge MCP\python\python.exe")
STARTER = """# My design workspace

Claude reads this file at the start of every chat. Put your own rules here, one short line each.
The company rules and skills are in the `.claude` folder; updates replace them, so keep your own rules in this file.
"""


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def package_files(source: Path, python: str | None = None) -> dict[str, bytes]:
    """{path relative to the workspace: content} of everything that is shipped."""
    out: dict[str, bytes] = {}
    for item in INCLUDE:
        p = source / item
        if not p.exists():
            raise FileNotFoundError(f"The skills package is incomplete: {p} is missing.")
        for f in [p] if p.is_file() else sorted(p.rglob("*")):
            if not f.is_file() or f.suffix.lower() not in SUFFIXES or "__pycache__" in f.parts:
                continue
            data = f.read_bytes()
            if python and f.suffix.lower() == ".md":
                for old in PYTHON_IN_SKILLS:
                    data = data.replace(old.encode(), python.encode("utf-8"))
            out[f.relative_to(source).as_posix()] = data
    return out


def is_development_workspace(dest: Path) -> bool:
    """The skills folder of the project itself: it is the source of the skills, never a target."""
    return dest.name.lower() == "skills" and (dest.parent / "installer" / "workspace_setup.py").is_file()


def _target(dest: Path, rel: str) -> Path:
    parts = rel.split("/")
    if parts[:2] == [".claude", "skills"]:
        off = dest / ".claude" / "skills-off" / parts[2]
        if off.is_dir() and not (dest / ".claude" / "skills" / parts[2]).is_dir():
            return off.joinpath(*parts[3:])
    return dest.joinpath(*parts)


def install(source: Path, dest: Path, version: str, python: str | None = None) -> dict:
    dest = dest.resolve()
    if is_development_workspace(dest):
        return {"skipped": "development workspace: its own skills are left alone", "skills": []}
    files = package_files(source, python)
    manifest = dest / MANIFEST
    before: dict[str, str] = json.loads(manifest.read_text(encoding="utf-8"))["files"] if manifest.is_file() else {}

    write: dict[str, bytes] = {}
    back_up: list[Path] = []
    kept: list[str] = []
    for rel, data in files.items():
        path, shipped = _target(dest, rel), _hash(data)
        if path.is_file():
            here = _hash(path.read_bytes())
            if here == shipped:
                continue
            if here != before.get(rel):
                if before.get(rel) == shipped:
                    kept.append(rel)
                    continue
                back_up.append(path)
        write[rel] = data
    gone = [_target(dest, rel) for rel in before if rel not in files]
    gone_hash = {_target(dest, rel): h for rel, h in before.items() if rel not in files}
    remove = [p for p in gone if p.is_file()]
    back_up += [p for p in remove if _hash(p.read_bytes()) != gone_hash[p]]

    folder = None
    if back_up:                                           # every copy is safe before the first file changes
        folder = dest / ".claude" / "skills-backup" / f"update-{datetime.datetime.now():%Y%m%d-%H%M%S}"
        for p in back_up:
            copy = folder / p.relative_to(dest)
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_bytes(p.read_bytes())
    for rel, data in write.items():
        p = _target(dest, rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    for p in remove:
        p.unlink()
    if not (dest / "CLAUDE.md").exists():
        (dest / "CLAUDE.md").write_text(STARTER, encoding="utf-8")
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps({"version": version, "files": {r: _hash(d) for r, d in files.items()}}, indent=1),
                        encoding="utf-8")
    return {"skills": list(SKILLS), "written": len(write), "removed": len(remove), "kept_changed": kept,
            "backed_up": [str(p.relative_to(dest)) for p in back_up], "backup_folder": str(folder) if folder else None}


def stage(source: Path, out: Path) -> int:
    files = package_files(source)
    for rel, data in files.items():
        p = out.joinpath(*rel.split("/"))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    return len(files)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("install")
    for a in ("--source", "--dest", "--version", "--python"):
        i.add_argument(a, required=True)
    s = sub.add_parser("stage")
    for a in ("--source", "--out"):
        s.add_argument(a, required=True)
    a = ap.parse_args(argv)
    if a.cmd == "stage":
        print(f"  {stage(Path(a.source), Path(a.out))} skill files")
        return 0
    r = install(Path(a.source), Path(a.dest), a.version, a.python)
    if r.get("skipped"):
        print(f"  Skipped: {r['skipped']}")
        return 0
    print(f"  {len(r['skills'])} skills: {', '.join(r['skills'])}")
    print(f"  {r['written']} files written, {r['removed']} removed")
    if r["kept_changed"]:
        print(f"  Kept your changed files: {', '.join(r['kept_changed'])}")
    if r["backup_folder"]:
        print(f"  Your changed files were copied first to {r['backup_folder']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
