"""Assembly reads. Runs on the COM worker thread; returns plain data. Never computes or saves."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from ..core.units import pt_mm, rad_to_deg
from ..core.util import enum_name, items, safe

DEFAULT_MAX_NODES = 3000


def _status(occ: Any) -> str | None:
    name = enum_name("OccurrenceStatusConstants", safe(lambda: occ.Status))
    return name.replace("seOccurrenceStatus", "").lower() if name else None


def occurrence_tree(asm: Any, recursive: bool = True, max_depth: int = 5,
                    max_nodes: int = DEFAULT_MAX_NODES) -> dict:
    """Component tree + flat quantity rollup.

    Sub-assemblies are expanded through OccurrenceDocument (the loaded sub-assembly doc),
    so child origins are relative to their parent sub-assembly.
    """
    rollup_all: dict[str, int] = defaultdict(int)
    rollup_bom: dict[str, int] = defaultdict(int)
    counter = {"nodes": 0, "truncated": False}

    def walk(doc: Any, depth: int, mult: int) -> list[dict]:
        nodes = []
        for occ in items(doc.Occurrences):
            if counter["nodes"] >= max_nodes:
                counter["truncated"] = True
                break
            counter["nodes"] += 1
            qty = safe(lambda: int(occ.Quantity), 1) or 1
            file = safe(lambda: occ.OccurrenceFileName, "") or ""
            in_bom = safe(lambda: bool(occ.IncludeInBom), True)
            ref_only = safe(lambda: bool(occ.ReferenceOnly), False)
            is_sub = safe(lambda: bool(occ.Subassembly), False)
            t = safe(lambda: occ.GetTransform())
            node = {
                "name": safe(lambda: occ.Name),
                "file": file,
                "quantity": qty,
                "is_subassembly": is_sub,
                "visible": safe(lambda: bool(occ.Visible)),
                "include_in_bom": in_bom,
                "reference_only": ref_only,
                "has_suppression_variable": safe(lambda: bool(occ.HasSuppressionVariable())),
                "status": _status(occ),
                "origin_mm": pt_mm(t[:3]) if t else None,
                "rotation_deg": [round(rad_to_deg(a), 3) for a in t[3:]] if t else None,
            }
            rollup_all[file] += qty * mult
            if in_bom and not ref_only:
                rollup_bom[file] += qty * mult
            if is_sub and recursive:
                if depth < max_depth:
                    sub = safe(lambda: occ.OccurrenceDocument)
                    if sub is not None:
                        node["children"] = walk(sub, depth + 1, mult * qty)
                    else:
                        node["children_note"] = "sub-assembly document not loaded"
                else:
                    node["children_note"] = f"max_depth {max_depth} reached"
            nodes.append(node)
        return nodes

    tree = walk(asm, 1, 1)
    return {
        "document": safe(lambda: asm.Name),
        "node_count": counter["nodes"],
        "truncated": counter["truncated"],
        "tree": tree,
        "rollup_bom": dict(sorted(rollup_bom.items())),
        "rollup_all": dict(sorted(rollup_all.items())),
    }


def mass_properties(asm: Any) -> dict:
    """Stored assembly physical properties (GetAssemblyPhysicalProperties, no Update)."""
    pp = asm.PhysicalProperties
    r = pp.GetAssemblyPhysicalProperties(
        CenterOfMass=[0.0] * 3, CenterOfVolume=[0.0] * 3, GlobalMoments=[0.0] * 6,
        PrincipalAxis1=[0.0] * 3, PrincipalAxis2=[0.0] * 3, PrincipalAxis3=[0.0] * 3,
        PrincipalMoments=[0.0] * 3, RadiiOfGyration=[0.0] * 3,
    )
    mass, volume, area, com = r[0], r[1], r[2], r[3]
    is_sick, update_status = r[-2], r[-1]
    ranges = []
    for occ in items(asm.Occurrences):
        if not safe(lambda: bool(occ.Visible), True):
            continue
        rng = safe(lambda: occ.GetRangeBox([0.0] * 3, [0.0] * 3))
        if rng:
            ranges.append((list(rng[0]), list(rng[1])))
    bbox = None
    if ranges:
        mn = [min(x[0][i] for x in ranges) for i in range(3)]
        mx = [max(x[1][i] for x in ranges) for i in range(3)]
        bbox = {"min_mm": pt_mm(mn), "max_mm": pt_mm(mx),
                "size_mm": [round((b - a) * 1000, 3) for a, b in zip(mn, mx)]}
    return {
        "mass_kg": round(mass, 4),
        "volume_mm3": round(volume * 1e9, 1),
        "area_mm2": round(area * 1e6, 1) if area >= 0 else None,  # -1 = not computed
        "center_of_mass_mm": pt_mm(com),
        "is_sick": bool(is_sick),
        "update_status_raw": update_status,
        "bbox_mm": bbox,
        "note": "Stored values; not recomputed. bbox = union of visible top-level occurrences.",
    }
