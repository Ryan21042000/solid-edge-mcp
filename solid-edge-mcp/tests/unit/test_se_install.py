"""Solid Edge installation lookup works for any version (2025 test device, 2026 here)."""
from pathlib import Path

import pytest

from solid_edge_mcp.core import se_install


def _fake_registry(monkeypatch, versions, values):
    monkeypatch.setattr(se_install, "_installed_versions", lambda: sorted(versions, reverse=True))
    monkeypatch.setattr(se_install, "_hklm_value", lambda v, name: values.get(v, {}).get(name))
    se_install.current.cache_clear()


def test_2025_only(monkeypatch, tmp_path):
    prog = tmp_path / "Solid Edge 2025" / "Program"
    prog.mkdir(parents=True)
    _fake_registry(monkeypatch, [225], {225: {"InstallPath": str(prog)}})
    monkeypatch.delenv("SE_MCP_SE_VERSION", raising=False)
    inst = se_install.current()
    assert inst.version == 225 and inst.year == 2025
    assert inst.program_dir == prog
    assert inst.install_dir == prog.parent
    assert inst.preferences_dir == prog.parent / "Preferences"
    assert inst.version_key.endswith(r"Solid Edge\Version 225")
    se_install.current.cache_clear()


def test_newest_installed_wins_and_env_override(monkeypatch, tmp_path):
    p25, p26 = tmp_path / "a" / "Program", tmp_path / "b" / "Program"
    p25.mkdir(parents=True)
    p26.mkdir(parents=True)
    _fake_registry(monkeypatch, [225, 226], {225: {"InstallPath": str(p25)}, 226: {"InstallPath": str(p26)}})
    monkeypatch.delenv("SE_MCP_SE_VERSION", raising=False)
    assert se_install.current().version == 226
    for value in ("2025", "225"):
        monkeypatch.setenv("SE_MCP_SE_VERSION", value)
        se_install.current.cache_clear()
        assert se_install.current().version == 225
    se_install.current.cache_clear()


def test_leftover_key_without_program_folder_is_skipped(monkeypatch, tmp_path):
    p25 = tmp_path / "Program"
    p25.mkdir()
    _fake_registry(monkeypatch, [226, 225], {226: {"InstallPath": str(tmp_path / "gone")},
                                             225: {"InstallPath": str(p25)}})
    monkeypatch.delenv("SE_MCP_SE_VERSION", raising=False)
    assert se_install.current().version == 225
    se_install.current.cache_clear()


def test_real_machine_has_type_libraries():
    se_install.current.cache_clear()
    inst = se_install.current()
    if not inst.program_dir.is_dir():
        pytest.skip("Solid Edge is not installed on this PC")
    assert (Path(inst.program_dir) / "constant.tlb").is_file(), se_install.describe()
