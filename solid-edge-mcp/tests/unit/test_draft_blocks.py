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


COMMON = {"sheet": None, "place_mm": None, "view": None, "at": None, "body": None, "offset": None, "scale": 1.0,
          "rotation_deg": 0.0}


def test_body_placement_rules():
    B.check_placement(None, "front", None, "TOP")
    B.check_placement(None, "front", None, "TOP", [0, 5])
    with pytest.raises(ValueError, match="one of them"):
        B.check_placement(None, "front", [1, 1], "TOP")
    with pytest.raises(ValueError, match="goes with body"):
        B.check_placement(None, "front", [1, 1], None, [0, 5])
    with pytest.raises(ValueError, match="inside a view"):
        B.check_placement([1, 1], None, None, "TOP")


def test_several_placements_take_the_calls_defaults():
    todo = B.placements(None, [{"block": "A", "body": "TOP"}, {"block": "B", "view": "right", "at": [1, 2]},
                               {"block": "C", "place_mm": [5, 5]}], {**COMMON, "view": "front"})
    assert [(d["block"], d["view"]) for d in todo] == [("A", "front"), ("B", "right"), ("C", None)]
    with pytest.raises(ValueError, match="blocks\\[2\\]"):
        B.placements(None, [{"block": "A", "view": "front", "body": "TOP"}, {"block": "B"}], COMMON)
    with pytest.raises(ValueError, match="allowed keys"):
        B.placements(None, [{"block": "A", "veiw": "front"}], COMMON)
    with pytest.raises(ValueError, match="inside each entry"):
        B.placements(None, [{"block": "A"}], {**COMMON, "body": "TOP"})
    with pytest.raises(ValueError, match="Give block"):
        B.placements("A", [{"block": "A"}], COMMON)


def test_fits():
    assert B.fits((1, 1, 9, 9), (0, 0, 10, 10)) is True
    assert B.fits((-1, 1, 9, 9), (0, 0, 10, 10)) is False
    assert B.fits(None, (0, 0, 1, 1)) is None


def test_library_names_cached_until_the_file_changes(tmp_path, monkeypatch):
    monkeypatch.setattr(B, "CACHE", tmp_path / "data" / "cache.json")
    lib = tmp_path / "lib.dft"
    lib.write_bytes(b"x")
    assert B.cached_names(lib) is None
    B.remember_names(lib, ["ARROW"])
    assert B.cached_names(lib) == ["ARROW"]
    lib.write_bytes(b"changed")
    assert B.cached_names(lib) is None


class _Coll:
    def __init__(self, xs=()):
        self.xs = list(xs)

    @property
    def Count(self):  # noqa: N802
        return len(self.xs)

    def Item(self, i):  # noqa: N802
        return self.xs[i - 1]


class _FakeOcc:
    """A block 0.2 x 0.04 m whose origin is its lower-left corner."""
    def __init__(self, x, y):
        self.x, self.y, self.Key = x, y, "77"

    def GetOrigin(self):  # noqa: N802
        return (self.x, self.y)

    def SetOrigin(self, x, y):  # noqa: N802
        self.x, self.y = x, y

    def Range(self):  # noqa: N802
        return (self.x, self.y, self.x + 0.2, self.y + 0.04)


class _Occs(_Coll):
    def Add(self, name, x, y, *rest):  # noqa: N802
        self.xs.append(_FakeOcc(x, y))
        return self.xs[-1]


def test_block_box_is_centred_on_the_body():
    from types import SimpleNamespace as NS
    space = NS(BlockOccurrences=_Occs(), Name="vs")
    doc = NS(Blocks=NS(Item=lambda n: NS(Name=n, DefaultView=NS(Name="View1"))))
    t = {"sheet": NS(Name="S"), "target": space, "x": 0.5, "y": -0.3, "where": {"view": "V", "body": "TOP"},
         "body_box": (300.0, -400.0, 700.0, -200.0)}
    out = B._place(doc, {**COMMON, "block": "A"}, t, [])
    assert out["box_mm"] == (400.0, -320.0, 600.0, -280.0) and out["fits_body"] is True


def test_a_body_hidden_behind_others_is_not_seen():
    assert not B.seen((0.0, 0.0, 0.0, 0.0)) and not B.seen(None)
    assert B.seen((-0.6, 0.02, 0.6, 0.02))          # edge-on: one size is 0
