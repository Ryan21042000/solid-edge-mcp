"""stretch: where the cuts go (no Solid Edge). Face ends are (start, end) along the axis in mm-like numbers."""
from __future__ import annotations

import pytest

from solid_edge_mcp.se.steering import _open_spans, _pick_cuts

# A 76-long part centred on 0: a long panel with slanted ends (its end faces span 37.25..38), a two-piece end body
# (pieces 37.25..38 at both ends), a member 74.5 long and one 72.5 long.
PART = [(-38, 38), (37.25, 38), (-38, -37.25), (37.25, 38), (-38, -37.25), (-37.25, 37.25), (-36.25, 36.25)]


def spans(ends, lo=-38, hi=38):
    return _open_spans(ends, lo, hi)


def test_open_spans_between_face_ends():
    assert spans(PART) == [(-38, -37.25), (-37.25, -36.25), (-36.25, 36.25), (36.25, 37.25), (37.25, 38)]


def test_close_face_ends_merge():
    assert spans([(-38, 38), (10.0, 10.004)]) == [(-38, 10.004), (10.004, 38)]


def test_centered_shrink_cuts_both_ends_in_the_long_middle_span():
    assert _pick_cuts(spans(PART), -38, 38, m_lo=6, m_hi=-6, cut=None) == (0.0, 0.0)


def test_small_growth_still_cuts_in_the_middle_not_near_an_end():
    # the 1-long span next to the end would leave the 72.5 member behind
    assert _pick_cuts(spans(PART), -38, 38, m_lo=-1, m_hi=1, cut=None) == (0.0, 0.0)


def test_a_middle_divider_stays_whole_each_end_cuts_its_own_half():
    ends = PART + [(-0.375, 0.375)]
    c_lo, c_hi = _pick_cuts(spans(ends), -38, 38, m_lo=6, m_hi=-6, cut=None)
    assert c_lo == pytest.approx((-36.25 - 0.375) / 2)
    assert c_hi == pytest.approx((0.375 + 36.25) / 2)


def test_keep_min_moves_only_the_high_end():
    c_lo, c_hi = _pick_cuts(spans(PART), -38, 38, m_lo=0.0, m_hi=-12, cut=None)
    assert c_lo is None and c_hi == 0.0


def test_shrink_longer_than_every_span_is_refused_with_the_spans():
    ends = [(-38, 38)] + [(x, x + 1) for x in range(-35, 36, 10)]     # spans at most 9 long
    with pytest.raises(ValueError, match="No open span is longer than the 12"):
        _pick_cuts(spans(ends), -38, 38, m_lo=0.0, m_hi=-12, cut=None)


def test_one_span_too_short_for_both_ends_together():
    ends = [(-10, 10), (-10, -4), (4, 10)]          # spans 6, 8, 6: only the middle one fits a 6 shrink
    with pytest.raises(ValueError, match="cut each end in its own span"):
        _pick_cuts(spans(ends, -10, 10), -10, 10, m_lo=6, m_hi=-6, cut=None)


def test_given_cut_on_a_face_end_is_refused():
    with pytest.raises(ValueError, match="face end"):
        _pick_cuts(spans(PART), -38, 38, m_lo=6, m_hi=-6, cut=[36.25])


def test_given_cuts_low_then_high():
    assert _pick_cuts(spans(PART), -38, 38, m_lo=6, m_hi=-6, cut=[-10, 10]) == (-10, 10)
    with pytest.raises(ValueError, match="lower value first"):
        _pick_cuts(spans(PART), -38, 38, m_lo=6, m_hi=-6, cut=[10, -10])


def test_given_cut_in_units():
    assert _pick_cuts(spans(PART), -38, 38, m_lo=0.0, m_hi=5, cut=[0.5], f=2.0, units="half") == (None, 1.0)
