"""Solid Edge's computing held back while a tool works, and always on again afterwards (gotchas G98)."""
import pytest

from solid_edge_mcp.core import safety


class App:
    def __init__(self, busy=0):
        self.on, self.busy, self.log = False, busy, []

    @property
    def DelayCompute(self):
        return self.on

    @DelayCompute.setter
    def DelayCompute(self, v):
        if not v and self.busy:
            self.busy -= 1
            raise OSError("busy")
        self.on = v
        self.log.append(v)


def test_on_inside_off_outside_and_off_for_a_part_of_it():
    app = App()
    with safety.compute_delayed(app):
        assert app.on
        with safety.compute_delayed(app, False):
            assert not app.on
        assert app.on
    assert not app.on


def test_off_after_an_error_and_when_solid_edge_is_busy(monkeypatch):
    monkeypatch.setattr(safety.time, "sleep", lambda s: None)
    app = App(busy=2)
    with pytest.raises(RuntimeError), safety.compute_delayed(app):
        raise RuntimeError
    assert not app.on


def test_a_call_that_needs_results_leaves_a_normal_solid_edge_alone():
    app = App()
    with safety.compute_delayed(app, False):
        pass
    assert app.log == []


def test_left_on_by_somebody_it_ends_off():
    app = App()
    app.on = True
    with safety.compute_delayed(app):
        pass
    assert not app.on
