"""Which bodies a feature belongs to: every body is measured once, not once per face."""
from types import SimpleNamespace

from solid_edge_mcp.se import design


def _feature(*bodies):
    faces = [SimpleNamespace(Body=b) for b in bodies]
    return SimpleNamespace(Faces=lambda kind: SimpleNamespace(Count=len(faces), Item=lambda i: faces[i - 1]))


def test_a_body_is_measured_once_for_all_its_faces(monkeypatch):
    measured = []
    monkeypatch.setattr(design, "_fingerprint", lambda b: measured.append(b.Tag) or (b.Tag,))
    a, b, prints, known = SimpleNamespace(Tag=1), SimpleNamespace(Tag=2), {(1,): "SEAT", (2,): "BACK"}, {}
    assert design._feature_owners(_feature(*[a] * 50), prints, known) == {"SEAT"}
    assert design._feature_owners(_feature(a, b, b, a), prints, known) == {"SEAT", "BACK"}
    assert measured == [1, 2]
    assert design._feature_owners(_feature(), prints, known) is None


def test_a_body_without_a_tag_is_still_measured(monkeypatch):
    monkeypatch.setattr(design, "_fingerprint", lambda b: ("x",))
    assert design._feature_owners(_feature(SimpleNamespace(), SimpleNamespace()), {("x",): "SEAT"}) == {"SEAT"}
    assert design._feature_owners(_feature(SimpleNamespace(Tag=7)), {}) == {"?"}            # unknown body: never taken for ours
