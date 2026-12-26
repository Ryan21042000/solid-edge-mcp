"""Every name a module uses is defined or imported there: a missing import only shows when that line runs, often live only."""
import ast
import builtins
from pathlib import Path

import pytest

import solid_edge_mcp

ROOT = Path(solid_edge_mcp.__file__).parent
FILES = sorted(p for p in ROOT.rglob("*.py"))


def missing(source: str) -> set[str]:
    tree = ast.parse(source)
    known = set(dir(builtins)) | {"__file__", "__name__", "__doc__", "__path__"}
    for n in ast.walk(tree):                                 # wherever it is defined in the file: enough to find a forgotten import
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            known |= {(a.asname or a.name).split(".")[0] for a in n.names}
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            known.add(n.name)
        elif isinstance(n, ast.arg):
            known.add(n.arg)
        elif isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            known.add(n.id)
        elif isinstance(n, ast.ExceptHandler) and n.name:
            known.add(n.name)
        elif isinstance(n, (ast.Global, ast.Nonlocal)):
            known |= set(n.names)
        elif isinstance(n, (ast.MatchAs, ast.MatchStar)) and n.name:
            known.add(n.name)
    return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)} - known


@pytest.mark.parametrize("path", FILES, ids=lambda p: str(p.relative_to(ROOT)))
def test_every_name_is_defined(path):
    assert not missing(path.read_text(encoding="utf-8-sig"))


def test_it_notices_a_forgotten_import():
    assert missing("def f():\n    return part.x\n") == {"part"} and not missing("from . import part\ny = part.x\n")
