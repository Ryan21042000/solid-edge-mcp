"""The ONLY place unit conversions happen. Solid Edge internal units: m, rad, kg (SI).
MCP tools take and return mm, deg, kg, mm², mm³, kg/m³."""
from __future__ import annotations

import math
from typing import Iterable

MM_PER_M = 1000.0


def m_to_mm(v: float) -> float:
    return v * MM_PER_M


def mm_to_m(v: float) -> float:
    return v / MM_PER_M


def rad_to_deg(v: float) -> float:
    return math.degrees(v)


def deg_to_rad(v: float) -> float:
    return math.radians(v)


def pt_mm(p: Iterable[float], nd: int = 3) -> list[float]:
    """Point/vector in m -> mm, rounded."""
    return [round(v * MM_PER_M, nd) for v in p]


# UnitTypeConstants -> (label, factor from SI)
_BY_UNIT_TYPE: dict[int, tuple[str, float]] = {
    1: ("mm", 1e3),          # igUnitDistance
    2: ("deg", 180 / math.pi),  # igUnitAngle
    3: ("kg", 1.0),          # igUnitMass
    13: ("mm2", 1e6),        # igUnitArea
    16: ("kg/m3", 1.0),      # igUnitDensity
    43: ("kg*mm2", 1e6),     # igUnitMassMomentOfInertia (SI kg*m2)
    56: ("mm3", 1e9),        # igUnitVolume
    58: ("", 1.0),           # igUnitScalar
}


def user_to_si(unit_type: int | None, value: float) -> float:
    """Inverse of si_to_user (mm -> m, deg -> rad, ...). Unknown types pass through."""
    if unit_type in _BY_UNIT_TYPE:
        return value / _BY_UNIT_TYPE[unit_type][1]
    return value


def si_to_user(unit_type: int | None, value: float | None) -> tuple[float | None, str]:
    """Convert an SI value to boundary units given a UnitTypeConstants value.
    Unknown unit types are returned unchanged with label 'SI(<type>)'."""
    if value is None:
        return None, ""
    if unit_type in _BY_UNIT_TYPE:
        label, factor = _BY_UNIT_TYPE[unit_type]
        return round(value * factor, 6), label
    return value, f"SI({unit_type})"
