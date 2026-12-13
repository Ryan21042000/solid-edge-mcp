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


class _Occ:
    """Fake BlockOccurrence: Scale is a METHOD that resizes, ScaleFactor the read-only value."""
    def __init__(self):
        self.ScaleFactor = 2.0
        self.resized = False

        class _B:
            Name = "LABEL"
        self.Block = _B()

    def Scale(self, factor):   # noqa: N802 - COM name
        self.resized = True

    def GetOrigin(self):   # noqa: N802
        return (0.1, 0.2)


def test_block_listing_reads_scalefactor_never_calls_scale():
    from solid_edge_mcp.se import draft_items as di
    occ = _Occ()
    out = di._block(occ)
    assert out["scale"] == 2.0 and not occ.resized
    assert out["position_mm"] == [100.0, 200.0]
