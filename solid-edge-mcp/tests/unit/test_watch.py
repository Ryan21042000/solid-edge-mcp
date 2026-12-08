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


# ---- bodies_now (speed plan 2026-12-08, Task 4): snapshot -> compact body state in write results ----
from solid_edge_mcp.se.watch import shape_bodies_now  # noqa: E402

PANEL = (5_000.0, 0.0, 0.0, 0.0, 914.4, 304.8, 19.05)   # (volume mm3, min xyz mm, max xyz mm)


def test_bodies_now_mm():
    assert shape_bodies_now({"Top": PANEL}) == {"units": "mm", "Top": [0.0, 0.0, 0.0, 914.4, 304.8, 19.1]}


def test_bodies_now_inches():
    assert shape_bodies_now({"Top": PANEL}, "in") == {"units": "in", "Top": [0.0, 0.0, 0.0, 36.0, 12.0, 0.75]}


def test_bodies_now_cap():
    out = shape_bodies_now({f"B{i}": PANEL for i in range(61)})
    assert out["count"] == 61 and "B0" not in out and "list_bodies" in out["note"]


def test_bodies_now_unknown_units_fall_back_to_mm():
    assert shape_bodies_now({"Top": PANEL}, None)["units"] == "mm"
