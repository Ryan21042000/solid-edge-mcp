"""Part templates for the live tests come from THIS machine, never from the repo (company template names stay
out of git). Set them once:
- env SE_MCP_TEST_PART_TEMPLATE = full path of a LOCAL part template (offline tests), and
  env SE_MCP_TEST_TC_PART_TEMPLATE = a Teamcenter-stored part template, relative to the Teamcenter template root
  (online tests, e.g. r"<folder>\<name>.par");
- or tests/live/local_templates.json (gitignored): {"local_part": "...", "tc_part": "..."}."""
from __future__ import annotations

import json
import os
from pathlib import Path

_FILE = Path(__file__).with_name("local_templates.json")


def _get(env: str, key: str) -> str:
    value = os.environ.get(env)
    if not value and _FILE.exists():
        value = json.loads(_FILE.read_text(encoding="utf-8")).get(key)
    if not value:
        raise SystemExit(f"Live tests need a part template: set {env} or '{key}' in {_FILE}.")
    return value


def local_part_template() -> str:
    """Full path of a local part template (offline)."""
    return _get("SE_MCP_TEST_PART_TEMPLATE", "local_part")


def tc_part_template() -> str:
    """Teamcenter-stored part template, relative to the Teamcenter template root (online)."""
    return _get("SE_MCP_TEST_TC_PART_TEMPLATE", "tc_part")
