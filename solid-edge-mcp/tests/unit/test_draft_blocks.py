"""place_block argument rules (no Solid Edge)."""
import pytest

from solid_edge_mcp.se import draft_blocks as B


def test_library_must_be_an_existing_dft(tmp_path):
    with pytest.raises(ValueError, match=r"\.dft"):
        B.check_library(str(tmp_path / "blocks.par"))
    with pytest.raises(ValueError, match="not found"):
        B.check_library(str(tmp_path / "missing.dft"))
    f = tmp_path / "lib.dft"
    f.write_bytes(b"x")
    assert B.check_library(str(f)) == f


def test_exactly_one_placement():
    with pytest.raises(ValueError, match="place_mm.*view"):
        B.check_placement(None, None, None)
    with pytest.raises(ValueError, match="place_mm.*view"):
        B.check_placement([10, 10], "front", [5, 5])
    with pytest.raises(ValueError, match="at"):
        B.check_placement(None, "front", None)
    B.check_placement([10, 10], None, None)
    B.check_placement(None, "front", [5, 5])


def test_wrapper_and_imported():
    before = {"A"}
    after = {"A", "lib", "LABEL", "ARROW"}
    assert B.split_import(before, after, "lib") == ("lib", ["ARROW", "LABEL"])
    assert B.split_import(before, {"A", "LABEL"}, "lib") == (None, ["LABEL"])
