"""Document-level reads that work on any doc type: variables, file properties, view capture.
All functions run on the COM worker thread and return plain data. Nothing here saves or computes."""
from __future__ import annotations

import datetime as dt
import math
import re
from pathlib import Path
from typing import Any

from ..core.safety import DEFAULT_SCRATCH, quiet_alerts, screen_paused, unique_scratch_path
from .part import _design_models
from .session import ASSEMBLY_TYPES, DRAFT_TYPES, PART_TYPES
from .visibility import is_visible, name_of, require_known, set_visible
from ..core.units import si_to_user, user_to_si
from ..core.util import enum_name, items, plain, safe

# VariableNameBy / VariableVarType (constant.tlb)
NAME_BY_BOTH = 2
VARTYPE_VARIABLE = 2
VARTYPE_BOTH = 3  # variables + dimensions


def _describe_var(obj: Any, uom: Any) -> dict:
    """Works for both Variable and Dimension objects from Variables.Query."""
    name = safe(lambda: obj.DisplayName) or safe(lambda: obj.Name)
    value_si = safe(lambda: float(obj.Value))
    unit_type = safe(lambda: obj.UnitsType)  # Variable only
    kind = "variable"
    if unit_type is None:  # Dimension: infer distance/angle from DimensionType name
        kind = "dimension"
        dim_type = enum_name("DimTypeConstants", safe(lambda: obj.DimensionType)) or ""
        unit_type = 2 if ("angle" in dim_type.lower() or "angular" in dim_type.lower()) else 1
    value, unit = si_to_user(unit_type, value_si)
    return {
        "name": name,
        "kind": kind,
        "value": value,
        "unit": unit,
        "formula": safe(lambda: obj.Formula) or "",
        "display": safe(lambda: uom.FormatUnit(unit_type, value_si)) if value_si is not None else None,
        "exposed": bool(safe(lambda: obj.Expose, 0)),
    }


# System variables Solid Edge adds for physical properties (noise in a variable listing)
PHYS_VAR_NAMES = {"mass", "volume", "area", "density", "accuracy",
                  "comx", "comy", "comz", "covx", "covy", "covz",
                  "ixx", "iyy", "izz", "ixy", "ixz", "iyz", "i1", "i2", "i3", "k1", "k2", "k3"}


def _is_phys_var(name: str | None) -> bool:
    n = (name or "").lower()
    return (n in PHYS_VAR_NAMES or n.startswith("principal") or n.startswith("physicalproperties_")
            or n == "surface_area")


def list_variables(doc: Any, name_filter: str = "*", include_dimensions: bool = False,
                   include_physical: bool = False) -> list[dict]:
    vartype = VARTYPE_BOTH if include_dimensions else VARTYPE_VARIABLE
    found = doc.Variables.Query(name_filter or "*", NAME_BY_BOTH, vartype, True)
    uom = safe(lambda: doc.UnitsOfMeasure)
    out = [_describe_var(v, uom) for v in items(found)]
    if not include_physical:
        out = [v for v in out if not _is_phys_var(v["name"])]
    return out


def _find_var_obj(doc: Any, name: str) -> Any:
    found = doc.Variables.Query(name, NAME_BY_BOTH, VARTYPE_BOTH, True)
    for v in items(found):
        if ((safe(lambda: v.DisplayName) or safe(lambda: v.Name) or "").lower()) == name.lower():
            return v
    return None


def get_variable(doc: Any, name: str) -> dict | None:
    obj = _find_var_obj(doc, name)
    return _describe_var(obj, safe(lambda: doc.UnitsOfMeasure)) if obj is not None else None


UNIT_TYPES = {"length": 1, "angle": 2, "scalar": 58}


def set_variable(doc: Any, name: str, value: float | None = None, formula: str | None = None,
                 create_if_missing: bool = False, unit: str = "length") -> dict:
    """Write. Caller must have checked require_scratch."""
    if (value is None) == (formula is None):
        raise ValueError("Give exactly one of value or formula.")
    uom = safe(lambda: doc.UnitsOfMeasure)
    obj = _find_var_obj(doc, name)
    if obj is None:
        if not create_if_missing:
            raise ValueError(f"No variable named '{name}'. Pass create_if_missing=true to create it.")
        unit_type = UNIT_TYPES.get(unit)
        if unit_type is None:
            raise ValueError(f"unit must be one of {list(UNIT_TYPES)}")
        # Verified: Variables.Add parses its formula text in the DOCUMENT's display units (inches in
        # CompanyPart), not SI. So for a numeric value create at "0" and then set .Value, which IS SI.
        doc.Variables.Add(name, formula if formula is not None else "0", unit_type)
        created = _find_var_obj(doc, name)
        if formula is None:
            created.Value = user_to_si(unit_type, float(value))
            created = _find_var_obj(doc, name)
        return {"document": doc.FullName, "created": True, "after": _describe_var(created, uom)}
    before = _describe_var(obj, uom)
    if formula is not None:
        obj.Formula = formula
    else:
        unit_type = 2 if before["unit"] == "deg" else (1 if before["unit"] == "mm" else 58)
        obj.Value = user_to_si(unit_type, float(value))
    return {"document": doc.FullName, "created": False, "before": before,
            "after": _describe_var(_find_var_obj(doc, name), uom)}


def set_file_property(doc: Any, name: str, value: Any, property_set: str = "Custom") -> dict:
    """Write. Caller must have checked require_scratch. Creates Custom properties if missing."""
    psets = doc.Properties
    pset = None
    for ps in items(psets):
        if (safe(lambda: ps.Name) or "").lower() == property_set.lower():
            pset = ps
            break
    if pset is None:
        raise ValueError(f"No property set '{property_set}'. Use get_file_properties to see the set names.")
    prop = None
    for p in items(pset):
        if (safe(lambda: p.Name) or "").lower() == name.lower():
            prop = p
            break
    before = plain(safe(lambda: prop.Value)) if prop is not None else None
    if prop is None:
        if pset.Name.lower() != "custom":
            raise ValueError(f"'{name}' doesn't exist in {pset.Name}; only Custom properties can be created.")
        pset.Add(name, value)
    else:
        prop.Value = value
    psets.Save()  # commits the property change to the (scratch) document
    after = None
    for p in items(pset):
        if (safe(lambda: p.Name) or "").lower() == name.lower():
            after = plain(safe(lambda: p.Value))
    return {"document": doc.FullName, "property_set": pset.Name, "name": name, "before": before, "after": after}


# ---- export / save / close ------------------------------------------------------
EXPORT_FORMATS = {
    "step": (".stp", PART_TYPES | ASSEMBLY_TYPES),
    "x_t": (".x_t", PART_TYPES | ASSEMBLY_TYPES),
    "stl": (".stl", PART_TYPES | ASSEMBLY_TYPES),
    "iges": (".igs", PART_TYPES | ASSEMBLY_TYPES),
    "pdf": (".pdf", DRAFT_TYPES),
    "dxf": (".dxf", DRAFT_TYPES),
    "dwg": (".dwg", DRAFT_TYPES),
}


def export(app: Any, doc: Any, fmt: str, file_name: str | None = None) -> dict:
    """SaveCopyAs into scratch\\exports. The open document is NOT re-pointed or changed (verified below)."""
    spec = EXPORT_FORMATS.get((fmt or "").lower())
    if spec is None:
        raise ValueError(f"format must be one of {list(EXPORT_FORMATS)}")
    ext, allowed = spec
    if doc.Type not in allowed:
        raise ValueError(f"{fmt} export isn't available for this document type.")
    # drop the scratch doc's own timestamp prefix so names don't double up (a new one is added)
    stem = Path(file_name).stem if file_name else re.sub(r"^\d{8}_\d{6}_", "", Path(doc.Name).stem)
    out = unique_scratch_path("exports", stem, ext)
    full_before, dirty_before = doc.FullName, bool(doc.Dirty)
    with quiet_alerts(app):
        doc.SaveCopyAs(str(out))
    if not out.exists():
        raise RuntimeError(f"SaveCopyAs returned but no file was written at {out}")
    return {"document": doc.FullName, "path": str(out), "format": fmt, "bytes": out.stat().st_size,
            "document_unchanged": doc.FullName == full_before and bool(doc.Dirty) == dirty_before}


def save_document(app: Any, doc: Any) -> dict:
    """Write. Caller must have checked require_scratch (so this only ever saves inside scratch)."""
    with quiet_alerts(app):
        doc.Save()
    return {"document": doc.FullName, "dirty": bool(doc.Dirty)}


def close_document(doc: Any, save: bool = False) -> dict:
    """Close a scratch doc. save=False discards changes without a prompt."""
    full = doc.FullName
    doc.Close(bool(save))
    return {"document": full, "closed": True, "saved": bool(save)}


def file_properties(doc: Any) -> dict:
    """All property sets (Summary, Project, Custom, ...). Read-only: never calls .Save()."""
    out: dict[str, dict] = {}
    for pset in items(doc.Properties):
        set_name = safe(lambda: pset.Name, "?")
        props = {}
        for p in items(pset):
            pname = safe(lambda: p.Name)
            if pname:
                props[pname] = plain(safe(lambda: p.Value))
        out[set_name] = props
    return out


# ---- view capture ----------------------------------------------------------
NAMED_VIEWS = {"iso": "Iso", "front": "Front", "top": "Top", "right": "Right",
               "left": "Left", "back": "Back", "bottom": "Bottom",
               "dimetric": "Dimetric", "trimetric": "Trimetric"}
# [LIVE] 2026-11-30: ApplyNamedView("Bottom") raised E_INVALIDARG (0x80070057) on a Company template part. Fallback for the
# three "far side" views: the opposite named view, then the camera turned 180 deg (screen_right for bottom, else up).
_OPPOSITE = {"bottom": ("top", "screen_right"), "back": ("front", "screen_up"), "left": ("right", "screen_up")}


def _apply_view(doc: Any, v: Any, view: str) -> None:
    key = view.lower()
    named = NAMED_VIEWS.get(key)
    if named is None:
        raise ValueError(f"Unknown view '{view}'. Use one of: current, {', '.join(NAMED_VIEWS)}")
    try:
        v.ApplyNamedView(named)
        return
    except Exception:  # noqa: BLE001
        if key not in _OPPOSITE:
            raise
    base, turn = _OPPOSITE[key]
    v.ApplyNamedView(NAMED_VIEWS[base])
    eye, target, up = (lambda c: (list(c[0:3]), list(c[3:6]), list(c[6:9])))(v.GetCamera())
    ax = up if turn == "screen_up" else _cross([t - e for t, e in zip(target, eye)], up)
    n = math.sqrt(sum(c * c for c in ax)) or 1.0
    center, _ = _model_center(doc, tuple(target))
    v.RotateCamera(180.0, *center, *[c / n for c in ax])


# View.RenderModeType (SeRenderModeType), gotchas G61. [LIVE] 2026-12-09: 1 / 6 / 8 set and read back and render in
# SaveAsImage; 11 (smooth boundary) read back as 8, so it is not offered. Display only, restored afterwards.
DISPLAY_MODES = {"wireframe": 1, "hidden_lines": 6, "shaded": 8}


def _check_capture_args(display: str, hide_bodies: list[str] | None, show_only: list[str] | None) -> None:
    if display.lower() != "current" and display.lower() not in DISPLAY_MODES:
        raise ValueError(f"Unknown display '{display}'. Use one of: current, {', '.join(DISPLAY_MODES)}")
    if hide_bodies and show_only:
        raise ValueError("Pass hide_bodies OR show_only, not both.")


def _apply_body_filter(doc: Any, hide_bodies: list[str] | None, show_only: list[str] | None) -> tuple[list, dict]:
    """Show / hide bodies for one capture. Returns ([(model, was visible)], report).
    Unknown names are reported, never guessed; show_only without one known body is refused."""
    wanted = {n.lower() for n in hide_bodies or show_only or []}
    saved = [(m, is_visible(m)) for m in _design_models(doc)]
    names = {name_of(m).lower() for m, _ in saved}
    if show_only:
        require_known([m for m, _ in saved], show_only)
        target = [(m, name_of(m).lower() in wanted) for m, _ in saved]
    else:   # the bodies the user had hidden stay hidden
        target = [(m, was and name_of(m).lower() not in wanted) for m, was in saved]
    set_visible(target)
    return saved, {"hidden_in_capture": [name_of(m) for m, _ in saved if not is_visible(m)],
                   "not_found": sorted(wanted - names)}


EDGE_MODES = {"wireframe", "hidden_lines"}   # sketches are hidden for these shots (when the caller allows it)


def _hide_sketches(doc: Any) -> list:
    """Hide every visible sketch profile; returns the ones hidden (to show again). Refusing profiles are skipped."""
    hidden = []
    for i in range(1, safe(lambda: doc.ProfileSets.Count, 0) + 1):
        profs = safe(lambda: doc.ProfileSets.Item(i).Profiles)
        for k in range(1, safe(lambda: profs.Count, 0) + 1):
            try:
                p = profs.Item(k)
                if bool(p.Visible):
                    p.Visible = False
                    hidden.append(p)
            except Exception:  # noqa: BLE001
                pass
    return hidden


def _show_sketches(hidden: list) -> bool:
    ok = True
    for p in hidden:
        try:
            p.Visible = True
        except Exception:  # noqa: BLE001 - reported in the result
            ok = False
    return ok


def capture_view(doc: Any, width: int = 1600, height: int = 1000, view: str = "current",
                 fit: bool = True, display: str = "current", hide_bodies: list[str] | None = None,
                 show_only: list[str] | None = None, hide_sketches: bool = False) -> dict:
    """Save the document's window as PNG in the scratch folder.

    3D docs: the camera (and the display mode / body visibility when changed for the shot) is saved
    first and restored in `finally`, so the user's view ends up exactly as before.
    Draft: captured as-is (no fit/view/display change). The CALLER checks the write rules before
    passing hide_bodies / show_only / hide_sketches (Body.Visible and Profile.Visible are stored in the part).
    """
    _check_capture_args(display, hide_bodies, show_only)
    if safe(lambda: doc.Windows.Count, 0) == 0:
        raise RuntimeError(f"'{doc.Name}' has no open window; open it in Solid Edge to capture it.")
    out_dir = DEFAULT_SCRATCH / "captures"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]  # ms: two captures in one second must not collide
    path = out_dir / f"{stamp}_{Path(doc.Name).stem}_{view}.png"
    win = doc.Windows.Item(1)

    if safe(lambda: doc.Type) in DRAFT_TYPES:
        if display.lower() != "current" or hide_bodies or show_only:
            raise ValueError("display / hide_bodies / show_only work on parts and assemblies, not drawings.")
        win.SaveAsImage(str(path), width, height)
        return {"path": str(path), "width": width, "height": height, "view": "current", "camera_restored": None}

    v = win.View
    cam = v.GetCamera()  # 11 values: eye xyz, target xyz, up xyz, perspective, scale/angle
    mode = display.lower()
    old_mode = v.RenderModeType if mode != "current" else None
    saved: list = []
    sketches: list = []
    report: dict = {}
    restored = False
    display_restored = None
    bodies_restored = None
    sketches_restored = None
    try:
        if hide_bodies or show_only or hide_sketches:
            with screen_paused(doc.Application):
                if hide_bodies or show_only:
                    saved, report = _apply_body_filter(doc, hide_bodies, show_only)
                if hide_sketches:
                    sketches = _hide_sketches(doc)
        if mode != "current":
            v.RenderModeType = DISPLAY_MODES[mode]
        if view and view.lower() != "current":
            _apply_view(doc, v, view)
        if fit:
            v.Fit()
        v.SaveAsImage(str(path), width, height)
    finally:
        try:
            v.SetCamera(*cam)
            restored = True
        except Exception:  # noqa: BLE001 - reported in the result
            restored = False
        if old_mode is not None:
            try:
                v.RenderModeType = old_mode
                display_restored = True
            except Exception:  # noqa: BLE001
                display_restored = False
        if saved or sketches:
            with screen_paused(doc.Application):
                if saved:
                    bodies_restored = not set_visible(saved)
                if sketches:
                    sketches_restored = _show_sketches(sketches)
    if not path.exists():
        raise RuntimeError(f"SaveAsImage returned but no file was written at {path}")
    out = {"path": str(path), "width": width, "height": height, "view": view, "display": mode,
           "camera_restored": restored}
    if display_restored is not None:
        out["display_restored"] = display_restored
    if saved:
        out.update(report, bodies_restored=bodies_restored)
    if hide_sketches:
        out["sketches_hidden_in_capture"] = len(sketches)
        if sketches:
            out["sketches_restored"] = sketches_restored
    return out


# ---- keep the whole model in view (camera only) ---------------------------------
def fit_view(doc: Any) -> bool:
    """Zoom-all (View.Fit) in the document's first window so the user keeps an overview of the whole model.
    User request 2026-11-24: while tools worked, the screen stayed zoomed in too close (template view / sketch
    planes) and the user couldn't see what happened. Camera only (same call rotate_view / capture_view use):
    geometry untouched, Dirty not set. Never raises; returns False when there is no 3D window to fit."""
    try:
        if safe(lambda: doc.Windows.Count, 0) == 0 or safe(lambda: doc.Type) in DRAFT_TYPES:
            return False
        doc.Windows.Item(1).View.Fit()
        return True
    except Exception:  # noqa: BLE001 - a view refresh must never fail the write that just succeeded
        return False


# ---- view orbit (camera only) ------------------------------------------------
def _model_center(doc: Any, fallback: tuple[float, float, float]) -> tuple[list[float], str]:
    """Center of the union bounding box of all design bodies (m); camera target if there are none."""
    lo, hi = [math.inf] * 3, [-math.inf] * 3
    models = safe(lambda: doc.Models)
    for m in (items(models) if models is not None else []):
        b = safe(lambda: m.Body)
        if b is None:
            continue
        r = safe(lambda: b.GetRange([0.0] * 3, [0.0] * 3))
        if not r:
            continue
        for i in range(3):
            lo[i], hi[i] = min(lo[i], r[0][i]), max(hi[i], r[1][i])
    if lo[0] == math.inf:
        return list(fallback), "camera target"
    return [(a + b) / 2 for a, b in zip(lo, hi)], "center of all bodies"


def _cross(a: list[float], b: list[float]) -> list[float]:
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


ORBIT_AXES = ("screen_up", "screen_right", "x", "y", "z")


def rotate_view(doc: Any, angle_deg: float, axis: str = "screen_up", start_view: str | None = None,
                fit: bool = True) -> dict:
    """Orbit the camera so ALL bodies appear to turn together by angle_deg about `axis` through their common
    center (like middle-mouse drag). Camera only: geometry is untouched. The view is LEFT rotated.

    axis: screen_up (like dragging left/right), screen_right (like dragging up/down), or model x / y / z.
    Positive angle = the model turns right-handed about the axis (so the camera turns the opposite way)."""
    if safe(lambda: doc.Type) in DRAFT_TYPES:
        raise ValueError("rotate_view works on parts and assemblies, not drafts.")
    if safe(lambda: doc.Windows.Count, 0) == 0:
        raise RuntimeError(f"'{doc.Name}' has no open window.")
    key = (axis or "").strip().lower()
    if key not in ORBIT_AXES:
        raise ValueError(f"axis must be one of: {', '.join(ORBIT_AXES)}")
    v = doc.Windows.Item(1).View
    before = v.GetCamera()
    if start_view:
        _apply_view(doc, v, start_view)
    cam = v.GetCamera()
    eye, target, up = list(cam[0:3]), list(cam[3:6]), list(cam[6:9])
    if key == "screen_up":
        ax = up
    elif key == "screen_right":
        ax = _cross([t - e for t, e in zip(target, eye)], up)
    else:
        ax = [1.0 if key == c else 0.0 for c in "xyz"]
    norm = math.sqrt(sum(c * c for c in ax)) or 1.0
    ax = [c / norm for c in ax]
    center, center_from = _model_center(doc, tuple(target))
    if angle_deg:
        v.RotateCamera(-float(angle_deg), *center, *ax)  # verified: RotateCamera takes DEGREES
    if fit:
        v.Fit()
    after = v.GetCamera()
    return {"document": doc.FullName, "angle_deg": angle_deg, "axis": key,
            "axis_vector": [round(c, 4) for c in ax], "start_view": start_view,
            "center_mm": [round(c * 1000, 2) for c in center], "center_from": center_from,
            "camera_before": [round(c, 5) for c in before[:9]], "camera_after": [round(c, 5) for c in after[:9]],
            "dirty": safe(lambda: bool(doc.Dirty))}
