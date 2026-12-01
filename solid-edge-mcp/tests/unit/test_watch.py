"""Change detection diff (se/watch.py) - no Solid Edge."""
from __future__ import annotations

from solid_edge_mcp.se.watch import diff

A = (1000.0, 0, 0, 0, 10, 10, 10)


def test_no_change_is_empty():
    assert diff({"A": A}, {"A": A}) == {}


def test_added_removed_resized_moved():
    before = {"A": A, "B": A, "C": A}
    now = {"A": (1500.0,) + A[1:], "B": (1000.0, 5, 0, 0, 15, 10, 10), "D": A}
    d = diff(before, now)
    assert d["added"] == ["D"] and d["removed"] == ["C"]
    ch = {c["body"]: c for c in d["changed"]}
    assert ch["A"]["volume_change_mm3"] == 500.0 and not ch["A"]["box_changed"]
    assert ch["B"]["box_changed"] and ch["B"]["volume_change_mm3"] == 0.0


def test_tiny_noise_is_ignored():
    assert diff({"A": A}, {"A": (1000.2, 0, 0, 0.004, 10, 10, 10)}) == {}
