"""Coordinate systems and body attributes (2026-12-13, explore/csys_attr_spike.py, offline scratch; G70).
- doc.CoordinateSystems.Add(x m, y m, z m, rx rad, ry rad, rz rad, False) -> "CoordinateSystem_n" (the part's base
  coordinate system is item 1).
- Model.AttributeSets.Add(set) -> AttributeSet.Add(name, type) -> Attribute.Value; types: 64 unicode string, 5 double,
  3 long, 11 boolean (12 = variant -> type mismatch). Read: AttributeSets.Item(i).SetName / Item(j).Name / .Value.
"""
from __future__ import annotations

import math
from typing import Any

from . import part
from .design import _factor
from ..core.util import safe

STRING, DOUBLE, LONG, BOOLEAN = 64, 5, 3, 11


def add_coordinate_system(doc: Any, origin: list[float], rotation_deg: list[float] | None = None,
                          units: str = "mm") -> dict:
    part._require_sync(doc)
    f = _factor(units)
    if len(origin or []) != 3:
        raise ValueError("origin must be [x, y, z].")
    rot = list(rotation_deg or [0.0, 0.0, 0.0])
    if len(rot) != 3:
        raise ValueError("rotation_deg must be [rx, ry, rz] (degrees about X, Y, Z).")
    o = [float(v) * f / 1000 for v in origin]
    cs = doc.CoordinateSystems.Add(o[0], o[1], o[2], *(math.radians(float(v)) for v in rot), False)
    return {"document": doc.FullName, "coordinate_system": safe(lambda: cs.Name), "origin": list(origin),
            "rotation_deg": rot, "units": units, "count": doc.CoordinateSystems.Count}


def _type_of(v: Any) -> int:
    if isinstance(v, bool):
        return BOOLEAN
    if isinstance(v, int):
        return LONG
    if isinstance(v, float):
        return DOUBLE
    return STRING


def set_attributes(doc: Any, body: str, values: dict, set_name: str = "Attributes") -> dict:
    """Store name -> value pairs on a body (an attribute set; existing names are overwritten)."""
    part._require_sync(doc)
    if not isinstance(values, dict) or not values:
        raise ValueError("values must be a non-empty {name: value} object.")
    m = part._model_named(doc, body)
    sets = m.AttributeSets
    s = None
    for i in range(1, sets.Count + 1):
        if safe(lambda i=i: sets.Item(i).SetName) == set_name:
            s = sets.Item(i)
    if s is None:
        s = sets.Add(set_name)
    existing = {safe(lambda j=j: s.Item(j).Name): j for j in range(1, s.Count + 1)}
    for k, v in values.items():
        if k in existing:
            s.Remove(k)
        a = s.Add(str(k), _type_of(v))
        a.Value = v if not isinstance(v, (list, dict)) else str(v)
    return {"document": doc.FullName, "body": safe(lambda: m.BodyName), "set": set_name,
            "attributes": _read_set(s)}


def _read_set(s: Any) -> dict:
    return {safe(lambda j=j: s.Item(j).Name): safe(lambda j=j: s.Item(j).Value) for j in range(1, s.Count + 1)}


def get_attributes(doc: Any, body: str | None = None) -> dict:
    out: dict[str, Any] = {"document": doc.FullName, "bodies": {}}
    for m in part._design_models(doc):
        name = safe(lambda: m.BodyName)
        if body and (name or "").lower() != body.lower():
            continue
        sets = safe(lambda: m.AttributeSets)
        if sets is None:
            continue
        found = {safe(lambda i=i: sets.Item(i).SetName): _read_set(sets.Item(i)) for i in range(1, sets.Count + 1)}
        if found:
            out["bodies"][name] = found
    return out
