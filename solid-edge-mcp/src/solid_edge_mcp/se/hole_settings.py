"""Hole settings profile (user request 2026-11-24: "create your own hole setting profile").

Our OWN named hole presets live in `hole_settings.json` (per-user data folder, env SE_MCP_HOLE_SETTINGS overrides).
It was seeded by importing the user's Solid Edge "Saved Settings" for the Hole command, which Solid Edge keeps in
`C:\\Solid Edge 2026\\Preferences\\Custom.XML` (<SavedHole name="...">). Custom.XML is only ever READ, never written.

Entry format (lengths in mm, angles in degrees):
  {"name", "hole_type": simple|counterbore|countersink, "diameter_mm", "through": bool, "depth_mm" (blind),
   "bottom_angle_deg", "counterbore_diameter_mm", "counterbore_depth_mm", "countersink_diameter_mm",
   "countersink_angle_deg", "source", "note"}
"""
from __future__ import annotations

import json
import os
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path
from typing import Any

from ..core import se_install
from ..core.paths import DATA_DIR

OWN_FILE = Path(os.environ.get("SE_MCP_HOLE_SETTINGS", DATA_DIR / "hole_settings.json"))
SE_CUSTOM_XML = se_install.current().preferences_dir / "Custom.XML"
TYPES = ("simple", "counterbore", "countersink")
_SE_TYPES = {"simple": "simple", "counterbore": "counterbore", "countersink": "countersink"}


def _num(h: Any, tag: str) -> float:
    try:
        return float((h.findtext(tag) or "0").strip())
    except ValueError:
        return 0.0


def read_solid_edge_saved_holes(path: Path = SE_CUSTOM_XML) -> list[dict]:
    """READ-ONLY parse of Solid Edge's saved hole settings, normalized to mm. Unsupported ones are returned
    with `unsupported` set (and no geometry)."""
    root = ET.parse(path).getroot()
    out = []
    for h in root.iter("SavedHole"):
        name = (h.get("name") or "").strip()
        se_type = (h.findtext("Type") or "").strip()
        unit = (h.findtext("Unit") or "").strip()
        k = 25.4 if unit.startswith("Standard") else 1.0
        extent = (h.findtext("Extent") or "").strip()
        rec: dict[str, Any] = {"name": name, "source": f"Solid Edge saved setting (Custom.XML), imported {date.today()}",
                               "se_unit": "in" if k != 1.0 else "mm", "se_extent": extent}
        t = _SE_TYPES.get(se_type.lower())
        if t is None:
            rec["unsupported"] = f"hole type {se_type} not supported yet"
            out.append(rec)
            continue
        through = extent in ("ThroughAllHole", "ThroughNextHole")
        rec.update({"hole_type": t, "diameter_mm": round(_num(h, "Diameter") * k, 4), "through": through,
                    "depth_mm": None if through else round(_num(h, "Depth") * k, 4),
                    "bottom_angle_deg": 0.0 if through else _num(h, "Bottom_Angle")})
        if extent == "ThroughNextHole":
            rec["note"] = "Solid Edge extent was Through Next; cut as through (only this body is cut)."
        if t == "counterbore":
            rec["counterbore_diameter_mm"] = round(_num(h, "Counterbore_Diameter") * k, 4)
            rec["counterbore_depth_mm"] = round(_num(h, "Counterbore_Depth") * k, 4)
        if t == "countersink":
            rec["countersink_diameter_mm"] = round(_num(h, "Countersink_Diameter") * k, 4)
            rec["countersink_angle_deg"] = _num(h, "Countersink_Angle") or 82.0
        out.append(rec)
    return out


def load() -> list[dict]:
    if not OWN_FILE.is_file():
        return []
    return json.loads(OWN_FILE.read_text(encoding="utf-8")).get("settings", [])


def _write(settings: list[dict]) -> None:
    data = {"about": "Claude's own hole settings profile for the Solid Edge MCP. Lengths mm, angles degrees. "
                     "Seeded from Solid Edge saved settings (Custom.XML, read-only); edit via save_hole_setting.",
            "settings": sorted(settings, key=lambda s: s["name"].lower())}
    tmp = OWN_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(OWN_FILE)


def find(name: str) -> dict:
    key = (name or "").strip().lower()
    hits = [s for s in load() if s["name"].strip().lower() == key]
    if not hits:
        close = [s["name"] for s in load() if key and key in s["name"].lower()][:10]
        raise ValueError(f"No hole setting named '{name}'." + (f" Similar: {close}" if close else
                                                                " Use list_hole_settings."))
    s = hits[0]
    if s.get("unsupported"):
        raise ValueError(f"Hole setting '{s['name']}': {s['unsupported']}.")
    return s


def list_settings(filter_text: str | None = None) -> dict:
    items = load()
    if filter_text:
        items = [s for s in items if filter_text.lower() in s["name"].lower()]
    return {"file": str(OWN_FILE), "count": len(items), "settings": items}


def save_setting(name: str, hole_type: str, diameter_mm: float, through: bool, depth_mm: float | None,
                 bottom_angle_deg: float = 0.0, counterbore_diameter_mm: float | None = None,
                 counterbore_depth_mm: float | None = None, countersink_diameter_mm: float | None = None,
                 countersink_angle_deg: float | None = None, note: str | None = None,
                 overwrite: bool = False) -> dict:
    """Add (or with overwrite=true replace) one preset in OUR profile file. Validation mirrors add_hole_feature."""
    name = (name or "").strip()
    if not name:
        raise ValueError("name is required.")
    t = (hole_type or "").strip().lower()
    if t not in TYPES:
        raise ValueError(f"hole_type must be one of {TYPES}.")
    if not diameter_mm or diameter_mm <= 0:
        raise ValueError("diameter must be positive.")
    if through == (depth_mm is not None and depth_mm > 0):
        raise ValueError("Give either depth (blind) or through=true.")
    rec: dict[str, Any] = {"name": name, "hole_type": t, "diameter_mm": round(diameter_mm, 4), "through": through,
                           "depth_mm": None if through else round(depth_mm, 4),
                           "bottom_angle_deg": 0.0 if through else float(bottom_angle_deg or 0.0),
                           "source": f"Claude (save_hole_setting), {date.today()}"}
    if t == "counterbore":
        if not counterbore_diameter_mm or not counterbore_depth_mm:
            raise ValueError("counterbore needs counterbore_diameter and counterbore_depth.")
        rec["counterbore_diameter_mm"] = round(counterbore_diameter_mm, 4)
        rec["counterbore_depth_mm"] = round(counterbore_depth_mm, 4)
    if t == "countersink":
        if not countersink_diameter_mm:
            raise ValueError("countersink needs countersink_diameter.")
        rec["countersink_diameter_mm"] = round(countersink_diameter_mm, 4)
        rec["countersink_angle_deg"] = float(countersink_angle_deg or 82.0)
    if note:
        rec["note"] = note
    settings = load()
    existing = [s for s in settings if s["name"].strip().lower() == name.lower()]
    if existing and not overwrite:
        raise ValueError(f"A hole setting named '{name}' already exists: {existing[0]}. Pass overwrite=true "
                         "to replace it.")
    settings = [s for s in settings if s["name"].strip().lower() != name.lower()] + [rec]
    _write(settings)
    return {"file": str(OWN_FILE), "saved": rec, "replaced": existing[0] if existing else None}


def import_from_solid_edge() -> dict:
    """Seed / refresh our profile from Solid Edge's saved settings. Entries we created ourselves are kept;
    imported entries are refreshed; Custom.XML is only read."""
    se = read_solid_edge_saved_holes()
    mine = [s for s in load() if not str(s.get("source", "")).startswith("Solid Edge")]
    mine_names = {s["name"].lower() for s in mine}
    imported = [s for s in se if s["name"].lower() not in mine_names]
    _write(mine + imported)
    return {"file": str(OWN_FILE), "imported": len(imported), "kept_own": len(mine),
            "unsupported": [s["name"] for s in imported if s.get("unsupported")]}
