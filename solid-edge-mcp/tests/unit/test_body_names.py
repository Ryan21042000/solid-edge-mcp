"""Names of bodies that a union or an intersect uses up stay free for new bodies (gotchas G96)."""
from types import SimpleNamespace as NS

import pytest

from solid_edge_mcp.se import part


class Part:
    """Solid Edge as it behaves: the name a body has when it is used up is blocked from then on."""

    def __init__(self, *names):
        self.blocked, self.Models = set(), self
        self.models = [Model(self, n) for n in names]

    def use_up(self, m):
        self.blocked.add(m.name)
        m.Body = None

    def AddBody(self, _kind, name):
        if name in self.blocked:
            raise OSError((-2147352567, "Exception occurred.", (0, None, None, None, 0, part.NAME_TAKEN), None))


class Model:
    def __init__(self, doc, name):
        self.doc, self.name, self.Body = doc, name, NS()

    @property
    def BodyName(self):
        return self.name

    @BodyName.setter
    def BodyName(self, name):
        self.doc.AddBody(1, name)
        self.name = name


def test_a_used_up_name_is_free_again():
    doc = Part("RAIL", "HEAD")
    with part.used_up([doc.models[1]]):
        doc.use_up(doc.models[1])
    doc.AddBody(1, "HEAD")                                   # not blocked
    part.give_name(doc, doc.models[0], "HEAD")
    assert doc.models[0].name == "HEAD"


def test_a_refused_call_gives_the_names_back():
    doc = Part("RAIL", "HEAD", "BOLT")
    with pytest.raises(RuntimeError), part.used_up(doc.models[1:]):
        raise RuntimeError("refused")
    assert [m.name for m in doc.models] == ["RAIL", "HEAD", "BOLT"]


def test_a_blocked_name_is_explained():
    doc = Part("RAIL", "HEAD")
    doc.use_up(doc.models[1])                                # merged by hand
    with pytest.raises(ValueError, match="another name, e.g. 'HEAD 2'"):
        part.give_name(doc, doc.models[0], "HEAD")


class Many:
    """A part whose list of bodies counts how often it is read."""
    FullName = "many"

    def __init__(self, names):
        self.list, self.read = [NS(BodyName=n, Body=NS()) for n in names], 0
        self.Models = self

    @property
    def Count(self):
        return len(self.list)

    def Item(self, i):
        self.read += 1
        return self.list[i - 1]


def test_steps_inside_a_tool_look_only_at_the_new_body():
    doc = Many([f"B{i}" for i in range(60)])
    with part.only_new(doc):
        assert part._design_models(doc) == []
        doc.list.append(NS(BodyName="NEW", Body=NS()))
        with part.only_new(doc):                             # a tool inside a tool keeps the first start
            assert [m.BodyName for m in part._design_models(doc)] == ["NEW"]
        doc.read = 0
        assert part._model_named(doc, "new").BodyName == "NEW" and doc.read == 1
        assert part._model_named(doc, "B7").BodyName == "B7"           # an older one is still found by its name
        assert len(part._design_models(doc, every=True)) == 61
        doc.list.pop(0)
        part.models_gone(doc, 1)
        assert [m.BodyName for m in part._design_models(doc)] == ["NEW"]
    assert len(part._design_models(doc)) == 60


@pytest.mark.parametrize("quick,exact,fits", [(100.0, 100.0, True), (106.5, 101.0, True), (106.5, 125.0, False), (40.0, 41.0, False)])
def test_a_combined_volume_is_judged_by_the_exact_one_when_in_doubt(quick, exact, fits):
    shell = NS(Volume=exact / 1e9, IsVoid=False)
    body = NS(Volume=quick / 1e9, Shells=NS(Count=1, Item=lambda i: shell))
    assert part.volume_fits(body, 60.0, 100.0) is fits


@pytest.mark.parametrize("spent", [False, True])
def test_a_block_that_lands_on_another_body_is_undone(monkeypatch, spent):
    from solid_edge_mcp.se import shape_copy
    undone, steps = [], iter([4, 6])
    doc = NS(FullName="p", UndoTransactionCount=lambda: next(steps), Undo=undone.append)
    monkeypatch.setattr(part, "_PENDING_BODY", {"p": "TUBE"})
    monkeypatch.setattr(part, "sketch_rectangle", lambda *a: {"profile_id": "P1"})

    def extrude(*_):
        part._PENDING_BODY.pop("p")
        if spent:
            raise RuntimeError("Expected new body")
    monkeypatch.setattr(part, "extrude", extrude)
    shape_copy.close_pending(doc)
    assert undone == ([2] if spent else []) and not part._PENDING_BODY
