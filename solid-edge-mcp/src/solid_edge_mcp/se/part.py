"""Part reads (Phase 2) and synchronous multi-body modeling (Phase 5).
Runs on the COM worker thread; returns plain data. Read functions never compute or save.

Modeling is ALWAYS synchronous (user decision, 2026-11-23) and mirrors the user's workflow:
add_body("NAME") -> create geometry (add_panel or sketch_* + extrude) -> next add_body ...
Every write returns all bodies' volumes/boxes so each step can be checked numerically.
"""
from __future__ import annotations

import itertools
import math
import uuid
from contextlib import contextmanager
from typing import Any

from ..core import environment
from . import extent, templates
from ..core.safety import compute_delayed, quiet_alerts, register_tc_new_doc, require_allowed, unique_scratch_path
from ..core.units import mm_to_m, pt_mm
from ..core.util import enum_name, items, safe

PHYS_STATUS = {0: "out_of_date", 1: "up_to_date"}
PHYS_SOURCE = {0: "none", 1: "model", 2: "user_override"}
FACE_KINDS = {-1909484335: "plane", -114972029: "cylinder", -114972031: "cone", -114972025: "torus", -114972027: "sphere"}


def body_range(body: Any) -> tuple[list[float], list[float]]:
    """Axis-aligned box of a Body in meters (extent.py: Solid Edge's exact range, corrected on crowned faces).
    [LIVE 2026-11-24] GetRange is LOOSE on spline surfaces (a lofted D100 vase read as D124.9; exact D100.27);
    identical for planar / cylindrical bodies."""
    return extent.box(body)


def body_volume(body: Any, exact: bool = False) -> float:
    """Volume of a Body in m3. Default: Body.Volume (fast, ~ms). exact=True: the SHELL sum (solid minus void
    shells), falling back to Body.Volume.
    [LIVE 2026-12-01, explore/volume_truth_probe.py + volume_speed_probe.py] Body.Volume is approximate on swept /
    lofted spline bodies (a mitered swept ring +0.52 %, a loft -0.22 %, a mirrored copy of identical geometry read
    a different figure: tambour rings +0.25 %) but stable for an unchanged body; boxes / revolves exact. The shell
    sum is exact but SLOW on lofts (20 s per read, not cached; ms on boxes / sweeps) -> use exact only to settle
    a copy-vs-source mismatch (mirror_body / pattern_body)."""
    if not exact:
        return float(body.Volume)
    try:
        sh = body.Shells
        total = 0.0
        for k in range(1, sh.Count + 1):
            s = sh.Item(k)
            v = abs(float(s.Volume))
            total += -v if s.IsVoid else v
        if total > 0:
            return total
    except Exception:  # noqa: BLE001 - not a solid with shells: use the body's own figure
        pass
    return float(body.Volume)


def is_soft(body: Any) -> bool:
    """Has the body free-form faces (nothing flat, round or conical)? Body.Volume is only approximate then."""
    faces = body.Faces(1)
    return any(safe(lambda i=i: faces.Item(i).Geometry.Type) not in (None, *FACE_KINDS) for i in range(1, faces.Count + 1))


def volume_fits(body: Any, least: float, most: float) -> bool:
    """Does a combined body's volume (mm3) fit the bodies it came from? Theirs were read the quick way, up to 8 % off on wound or
    thin curved ones ([LIVE 2026-12-26]), and are gone now: outside the limits the exact volume decides, with that much room."""
    slack = 0.5 + 0.005 * most
    if least - slack <= body_volume(body) * 1e9 <= most + slack:
        return True
    return 0.9 * least <= body_volume(body, exact=True) * 1e9 <= 1.1 * most


def _union_range(ranges: list[tuple[list[float], list[float]]]) -> dict | None:
    if not ranges:
        return None
    mn = [min(r[0][i] for r in ranges) for i in range(3)]
    mx = [max(r[1][i] for r in ranges) for i in range(3)]
    return {"min_mm": pt_mm(mn), "max_mm": pt_mm(mx),
            "size_mm": [round((b - a) * 1000, 3) for a, b in zip(mn, mx)]}


def mass_properties(doc: Any) -> dict:
    """STORED physical properties (no recompute) + bounding box from body geometry.
    Only design bodies with geometry count (entries without a Body are invisible leftovers)."""
    per_model, ranges = [], []
    for m in items(doc.Models):
        body = safe(lambda: m.Body)
        if body is None:
            continue
        name = safe(lambda: m.BodyName) or safe(lambda: m.Name)
        r = m.GetPhysicalProperties(
            CenterOfGravity=[0.0] * 3, CenterOfVolume=[0.0] * 3,
            GlobalMomentsOfInteria=[0.0] * 6, PrincipalMomentsOfInteria=[0.0] * 3,
            PrincipalAxes=[0.0] * 9, RadiiOfGyration=[0.0] * 3,
        )
        status, density, _acc, volume, area, mass, cog = r[0], r[1], r[2], r[3], r[4], r[5], r[6]
        if cog is None:  # never computed (e.g. brand-new part): SE returns no arrays
            per_model.append({"name": name, "status": "not_computed", "density_kg_m3": None,
                              "volume_mm3": None, "area_mm2": None, "mass_kg": None, "center_of_mass_mm": None,
                              "geometry_volume_mm3": round(body_volume(body) * 1e9, 1)})
        else:
            per_model.append({
                "name": name,
                "status": PHYS_STATUS.get(status, f"status_{status}"),
                "density_kg_m3": round(density, 3),
                "volume_mm3": round(volume * 1e9, 1),
                "area_mm2": round(area * 1e6, 1),
                "mass_kg": round(mass, 4),
                "center_of_mass_mm": pt_mm(cog),
            })
        rng = safe(lambda: body_range(body))
        if rng:
            ranges.append(rng)
    if not per_model:
        return {"has_body": False, "note": "Part has no solid body."}
    computed = [p for p in per_model if p["status"] != "not_computed"]
    total_mass = sum(p["mass_kg"] for p in computed)
    com = None
    if total_mass > 0:
        com = [round(sum(p["center_of_mass_mm"][i] * p["mass_kg"] for p in computed) / total_mass, 3)
               for i in range(3)]
    if len(computed) < len(per_model):
        overall = "not_computed"
    else:
        overall = "up_to_date" if all(p["status"] == "up_to_date" for p in per_model) else "out_of_date"
    return {
        "has_body": True,
        "body_count": len(per_model),
        "status": overall,
        "source": PHYS_SOURCE.get(safe(lambda: doc.PhysicalPropertiesStatus), None),
        "mass_kg": round(total_mass, 4) if computed else None,
        "volume_mm3": round(sum(p["volume_mm3"] for p in computed), 1) if computed else None,
        "area_mm2": round(sum(p["area_mm2"] for p in computed), 1) if computed else None,
        "density_kg_m3": per_model[0]["density_kg_m3"] if len(per_model) == 1 else None,
        "center_of_mass_mm": com,
        "bbox_mm": _union_range(ranges),
        "bodies": per_model if len(per_model) > 1 else None,
        "note": "Stored values; not recomputed. If status is out_of_date, update mass properties in Solid Edge.",
    }


def _feature_status(f: Any) -> str | None:
    s = safe(lambda: f.Status)
    if isinstance(s, tuple):  # Status has an optional [out] Description
        s = s[0]
    name = enum_name("FeatureStatusConstants", s)
    if name and name.startswith("igFeature"):
        return name[len("igFeature"):].lower()  # ok / failed / warned / suppressed / rolledback
    return name


def list_features(doc: Any) -> dict:
    """PathFinder order (DesignEdgebarFeatures), includes synchronous + ordered features."""
    feats = []
    for i, f in enumerate(items(doc.DesignEdgebarFeatures), start=1):
        ftype = enum_name("FeatureTypeConstants", safe(lambda: f.Type), "ObjectType")
        feats.append({
            "index": i,
            "name": safe(lambda: f.EdgebarName) or safe(lambda: f.Name),
            "system_name": safe(lambda: f.SystemName),
            "type": ftype,
            "status": _feature_status(f),
            "suppressed": safe(lambda: bool(f.Suppress)),
        })
    return {
        "modeling_mode": {1: "synchronous", 2: "ordered"}.get(safe(lambda: doc.ModelingMode)),
        "count": len(feats),
        "features": feats,
    }


# ---- bodies (read) ------------------------------------------------------------
_NEW_FROM: dict[str, int] = {}                # document FullName -> models there were when only_new() began


@contextmanager
def only_new(doc: Any) -> Any:
    """While ONE new body is made in several steps: these look only at bodies made since, not at every body of the part each
    time (a leaning rod among 60 bodies: 17 s before, 2026-12-26). The caller compares the others itself, before and after."""
    key = doc.FullName
    first = key not in _NEW_FROM
    if first:
        _NEW_FROM[key] = doc.Models.Count
    try:
        yield
    finally:
        if first:
            _NEW_FROM.pop(key, None)


def models_gone(doc: Any, n: int) -> None:
    """An older body went away inside only_new(): the new ones moved up in the list."""
    if n > 0 and doc.FullName in _NEW_FROM:
        _NEW_FROM[doc.FullName] = max(0, _NEW_FROM[doc.FullName] - n)


def _design_models(doc: Any, every: bool = False) -> list[Any]:
    """Models that are real design bodies (have geometry). Verified 1:1 with PathFinder 'Design Bodies'. Inside only_new() the
    new ones, unless every."""
    past = 0 if every or not _NEW_FROM else _NEW_FROM.get(doc.FullName, 0)
    found = [doc.Models.Item(i) for i in range(past + 1, doc.Models.Count + 1)] if past else items(doc.Models)
    return [m for m in found if safe(lambda m=m: m.Body) is not None]


def _body_info(m: Any) -> dict:
    b = m.Body
    mn, mx = body_range(b)
    size = [round((q - p) * 1000, 3) for p, q in zip(mn, mx)]
    return {"name": safe(lambda: m.BodyName), "volume_mm3": round(body_volume(b) * 1e9, 2),
            "bbox_min_mm": pt_mm(mn), "bbox_max_mm": pt_mm(mx), "size_xyz_mm": size,
            "active": bool(safe(lambda: m.IsBodyActive, False))}


def list_bodies(doc: Any, include_construction: bool = False) -> dict:
    """Design bodies (and optionally construction bodies) with volume and model-axis bounding box."""
    out = [_body_info(m) for m in _design_models(doc)]
    empty = sum(1 for m in items(doc.Models) if safe(lambda: m.Body) is None)
    cons = []
    if include_construction:
        for c in items(doc.Constructions):
            if safe(lambda: c.Body) is not None:
                info = _body_info(c)
                info["construction"] = True
                cons.append(info)
    return {"document": safe(lambda: doc.FullName), "design_bodies": out,
            "construction_bodies": cons if include_construction else None,
            "entries_without_geometry_skipped": empty,
            "note": "size_xyz_mm is measured along the model X/Y/Z axes."}


RPC_E_SERVERFAULT = -2147417851  # 0x80010105 "The server threw an exception"


def _com_codes(e: Exception) -> set[int]:
    """HRESULTs of a COM error: the outer one and the EXCEPINFO scode, signed and unsigned."""
    args = getattr(e, "args", ())
    codes = {args[0]} if args and isinstance(args[0], int) else set()
    if len(args) > 2 and isinstance(args[2], tuple) and len(args[2]) > 5 and isinstance(args[2][5], int):
        codes.add(args[2][5])
    return codes | {c & 0xFFFFFFFF for c in codes}


def _is_server_fault(e: Exception) -> bool:
    """True for RPC_E_SERVERFAULT (also when it arrives inside the EXCEPINFO scode)."""
    return (RPC_E_SERVERFAULT & 0xFFFFFFFF) in _com_codes(e)


E_POINTER = 0x80004003


def _is_null_pointer(e: Exception) -> bool:
    """E_POINTER: [LIVE] 2026-12-09 (explore/cut_miss_spike.py, G60) = an extruded cut that removes no material of
    the bodies it may cut (profile beside them, over another body only, or a cut that only reaches a face)."""
    return E_POINTER in _com_codes(e)


def _bodies_snapshot(doc: Any) -> dict[str, float]:
    return {safe(lambda: m.BodyName): round(body_volume(m.Body) * 1e9, 3) for m in _design_models(doc)}


def _changes(before: dict[str, float], after: dict[str, float]) -> dict:
    """Which bodies were created / changed by an operation (the numerical check after every write)."""
    created = {n: v for n, v in after.items() if n not in before}
    changed = {n: round(after[n] - before[n], 3) for n in after if n in before and abs(after[n] - before[n]) > 1e-3}
    return {"created": created, "volume_change_mm3": changed,
            "unchanged": sorted(n for n in after if n in before and n not in changed)}


def _model_named(doc: Any, name: str) -> Any:
    hits = [m for m in _design_models(doc) if (safe(lambda m=m: m.BodyName) or "").lower() == name.lower()] if _NEW_FROM else []
    hits = hits or [m for m in items(doc.Models) if (safe(lambda m=m: m.BodyName) or "").lower() == name.lower() and safe(lambda m=m: m.Body) is not None]
    if not hits:
        names = [safe(lambda m=m: m.BodyName) for m in _design_models(doc, every=True)]
        raise ValueError(f"No design body named '{name}'. Bodies: {names}")
    if len(hits) > 1:
        raise ValueError(f"Several bodies are named '{name}'; rename one first.")
    return hits[0]


# =============================================================================
# Writes (synchronous, multi-body). Callers MUST run safety.require_scratch(app, doc) first
# (server.py does). Everything below runs on the COM worker thread.
# =============================================================================
igProfileClosed = 1
igLeft, igRight, igSymmetric = 1, 2, 3
igNormalSide, igReverseNormalSide = 2, 1
igLineStart, igLineEnd = 0, 1
igArcStart, igArcEnd = 1, 2
igQueryAll = 1
igPartType = 1
SIDES = {"normal": igRight, "reverse": igLeft, "symmetric": igSymmetric}  # verified: igRight = +normal

# COM-thread-only state:
_PROFILES: dict[str, tuple[str, Any]] = {}   # profile_id -> (document FullName, Profile)
_profile_ids = itertools.count(1)
_PENDING_BODY: dict[str, str] = {}            # document FullName -> body name reserved by add_body


def _other_body(pending: str | None, body: str | None) -> bool:
    """body= names another body than the one add_body just started (its own name again is fine)."""
    return bool(pending and body and body.strip().lower() != pending.lower())


def keep_a_body_active(doc: Any) -> None:
    """[LIVE 2026-12-26] Deleting the ACTIVE body leaves the part without one, and from then on every sketched cut fails with a bare
    0x80004005, on whatever body (gotchas G95). None is active: activate the first body with geometry."""
    if doc.FullName in _PENDING_BODY:
        return
    for i in range(doc.Models.Count, 0, -1):                 # the newest one is active most of the time
        m = doc.Models.Item(i)                               # a body used up by a union has no geometry, yet can say "active"
        if safe(lambda m=m: m.IsBodyActive and m.Body is not None, False):
            return
    first = next((m for m in items(doc.Models) if safe(lambda m=m: m.Body) is not None), None)
    if first is not None:
        safe(lambda: first.ActivateBody())


def _require_sync(doc: Any) -> None:
    if safe(lambda: doc.ModelingMode) != 1:
        raise ValueError("This part is in ordered mode; the modeling tools work on synchronous parts only.")
    keep_a_body_active(doc)


def new_part(app: Any, template: str, name: str) -> dict:
    """Create a SYNCHRONOUS part from `template`.

    OFFLINE (Teamcenter off): from a local template, saved at once as a new file in the scratch folder.
    ONLINE (Teamcenter on, user 2026-11-27): from a Teamcenter-stored template, kept IN MEMORY and never saved or
    closed here; the user saves it into Teamcenter. Documents.Add runs with alerts ON so any Teamcenter dialog is
    shown to the user instead of being auto-answered."""
    env = require_allowed(app, "new_part", "new_part")
    tc = env == environment.ONLINE
    tpath = templates.resolve_template(template, teamcenter=tc)
    if tpath.suffix.lower() != ".par":
        raise ValueError(f"Template must be a part template (.par): {tpath}")
    doc = app.Documents.Add("SolidEdge.PartDocument", str(tpath))
    if safe(lambda: doc.ModelingMode) != 1:
        doc.ModelingMode = 1  # always synchronous (user decision)
    # Design Intent (live rules) OFF for the whole modeling session (user rules 2026-11-23 / 2026-11-28: "turn that
    # off for safer design process") - synchronous moves then change only what they are told to.
    safe(lambda: doc.SuspendLiveRules(True))
    nxt = "add_body(name) for the first body, then add_panel or sketch_* + extrude."
    if tc:
        register_tc_new_doc(doc)
        return {"document": doc.Name, "environment": env, "saved": False, "template": str(tpath),
                "template_source": "teamcenter", "modeling_mode": "synchronous",
                "note": ("Kept unsaved (ONLINE): the user saves it into Teamcenter themselves. "
                         "Pass this name as `document` to the write tools while it stays unsaved."
                         + (f" `name` ('{name}') isn't used: the user names the item when saving." if name
                            and name != "part" else "")),
                "next": nxt}
    out = unique_scratch_path("", name or "part", ".par")
    with quiet_alerts(app):
        doc.SaveAs(str(out))
    return {"document": doc.FullName, "environment": env, "saved": True, "template": str(tpath),
            "template_source": "local", "modeling_mode": "synchronous", "next": nxt}


# ---- bodies (write) -------------------------------------------------------------
NAME_TAKEN = -2139422657     # Models.AddBody and Model.BodyName: the name was used in this part before


def give_name(doc: Any, m: Any, name: str) -> None:
    """[LIVE 2026-12-26] A union or an intersect uses its other bodies up but keeps their names blocked for good: a new body with such a name
    fails with a bare 'Exception occurred' (gotchas G96). used_up() frees them first; this is for those merged by hand."""
    try:
        m.BodyName = name
    except Exception as e:  # noqa: BLE001
        raise _taken(name, e) from e


def _taken(name: str, e: Exception) -> Exception:
    return ValueError(f"Solid Edge won't give the name '{name}' again in this part: a body with that name was merged into another one. "
                      f"Use another name, e.g. '{name} 2'.") if str(NAME_TAKEN) in str(e) else e


@contextmanager
def used_up(models: list[Any]) -> Any:
    """Around a call that uses these bodies up (union, intersect): they get throwaway names first, so that their own stay free.
    What is still there afterwards (refused, or not merged) has its own name again."""
    aside = []
    for m in models:
        old = m.BodyName
        if safe(lambda m=m: setattr(m, "BodyName", f"merged {uuid.uuid4().hex[:8]}") or True):
            aside.append((m, old))
    try:
        yield
    finally:
        for m, old in aside:
            if safe(lambda m=m: m.Body) is not None:
                safe(lambda m=m, old=old: setattr(m, "BodyName", old))


def add_body(doc: Any, name: str, known: dict[str, float] | None = None) -> dict:
    """Like clicking Add Body and typing the name. The body appears when its first geometry is created.
    known: the bodies there are (a caller that adds many keeps count itself: reading them all each time grows with the square)."""
    _require_sync(doc)
    name = (name or "").strip()
    if not name:
        raise ValueError("Body name is required.")
    pending = _PENDING_BODY.get(doc.FullName)
    if pending:
        raise ValueError(f"Body '{pending}' was added but has no geometry yet. Create its geometry first "
                         f"(add_panel, or sketch + extrude with mode=add).")
    existing = [(n or "").lower() for n in known] if known is not None else \
        [(safe(lambda m=m: m.BodyName) or "").lower() for m in _design_models(doc, every=True)]
    if name.lower() in existing:
        raise ValueError(f"A body named '{name}' already exists. Use body='{name}' to add to it.")
    try:
        doc.Models.AddBody(igPartType, name)
    except Exception as e:  # noqa: BLE001
        raise _taken(name, e) from e
    _PENDING_BODY[doc.FullName] = name
    return {"document": doc.FullName, "pending_body": name,
            "note": "Body reserved. Its first geometry (add_panel / extrude mode=add) creates it."}


def tiny_block(doc: Any, name: str) -> None:
    """A 1 mm helper body far away from everything."""
    add_body(doc, name)
    extrude(doc, sketch_rectangle(doc, "top", 50000.0, 50000.0, 1.0, 1.0)["profile_id"], 1.0, "normal", "add")


def rename_body(doc: Any, old: str, new: str) -> dict:
    m = _model_named(doc, old)
    new = (new or "").strip()
    if not new:
        raise ValueError("New name is required.")
    give_name(doc, m, new)
    return {"document": doc.FullName, "renamed": {old: safe(lambda: m.BodyName)}}


def _consume_pending(doc: Any, before: dict[str, float]) -> str:
    """After a base feature: check the pending body now exists under its name, then clear it."""
    name = _PENDING_BODY.pop(doc.FullName)
    after = _bodies_snapshot(doc)
    if name not in after or name in before:
        raise RuntimeError(f"Expected new body '{name}' after creating geometry, found {list(after)}.")
    return name


# ---- planes -----------------------------------------------------------------
_AXIS = {"top": 2, "right": 0, "front": 1}  # Top (xy) normal Z, Right (yz) normal X, Front (xz) normal Y


_PLANES: dict[str, tuple[str, Any, str]] = {}   # plane_id -> (document FullName, RefPlane, description)
_plane_ids = itertools.count(1)


def resolve_plane(doc: Any, plane: str, offset_mm: float = 0.0) -> tuple[Any, str]:
    """Base plane by its NORMAL (robust to template naming), or a plane_id from add_plane (e.g. 'PL1'),
    optionally offset (creates a parallel ref plane)."""
    key = (plane or "").strip().lower()
    pid = (plane or "").strip().upper()
    if pid in _PLANES:
        owner, rp, desc = _PLANES[pid]
        if owner != doc.FullName:
            raise ValueError(f"Plane {pid} belongs to {owner}, not {doc.FullName}.")
        if not offset_mm:
            return rp, f"{pid} ({desc})"
        if pid in _PLANE_FRAMES:
            o, n, x = _PLANE_FRAMES[pid]
            return (_frame_plane(doc, [a + offset_mm * b for a, b in zip(o, n)], n, x),
                    f"{pid} ({desc}) offset {offset_mm} mm")
        side = igNormalSide if offset_mm > 0 else igReverseNormalSide
        return (doc.RefPlanes.AddParallelByDistance(rp, mm_to_m(abs(offset_mm)), side),
                f"{pid} ({desc}) offset {offset_mm} mm")
    if key not in _AXIS:
        raise ValueError(f"plane must be one of: top, right, front, or a plane_id from add_plane (got '{plane}')")
    axis = _AXIS[key]
    base = None
    for i in range(1, min(3, doc.RefPlanes.Count) + 1):
        rp = doc.RefPlanes.Item(i)
        n = rp.GetNormal([0.0] * 3)
        if abs(abs(n[axis]) - 1.0) < 1e-6:
            base = rp
            break
    if base is None:
        raise RuntimeError(f"Could not find the default '{key}' reference plane.")
    if not offset_mm:
        return base, key
    side = igNormalSide if offset_mm > 0 else igReverseNormalSide
    rp = doc.RefPlanes.AddParallelByDistance(base, mm_to_m(abs(offset_mm)), side)
    return rp, f"{key} offset {offset_mm} mm"


_AXIS_NAMES = {"x": 0, "y": 1, "z": 2}
_BASE_BY_NORMAL = {2: "top", 0: "right", 1: "front"}
igPivotStart, igPivotEnd = 3, 4


def _plane_at_world(doc: Any, normal_axis: int, coord_mm: float) -> Any:
    """Plane parallel to a default plane, at world coordinate `coord_mm` along its normal axis
    (handles default planes whose normal points the negative way, e.g. Front = -Y)."""
    base, _ = resolve_plane(doc, _BASE_BY_NORMAL[normal_axis], 0.0)
    if not coord_mm:
        return base
    n = base.GetNormal([0.0] * 3)[normal_axis]
    side = igNormalSide if (coord_mm > 0) == (n > 0) else igReverseNormalSide
    return doc.RefPlanes.AddParallelByDistance(base, mm_to_m(abs(coord_mm)), side)


def _rotate(v: list[float], axis: int, deg: float) -> list[float]:
    """Right-hand rotation of vector v about world axis (0=X, 1=Y, 2=Z)."""
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    i, j = (axis + 1) % 3, (axis + 2) % 3
    out = list(v)
    out[i] = c * v[i] - s * v[j]
    out[j] = s * v[i] + c * v[j]
    return out


def sketch_plane(doc: Any, plane: str, offset_mm: float = 0.0, tilt_deg: float = 0.0,
                 tilt_axis: str | None = None, hinge_mm: float = 0.0) -> tuple[Any, str]:
    """Sketch plane: a default plane, optionally offset, optionally TILTED by tilt_deg about a hinge line.

    The hinge line lies in the (offset) plane, parallel to world axis `tilt_axis`, at world coordinate
    `hinge_mm` along the plane's other in-plane axis. Positive tilt = right-hand rule about +tilt_axis.
    Solid Edge's angle/side/pivot conventions are not documented, so the plane is created and its normal
    checked against the expected one; non-matching attempts are deleted and the next variant tried."""
    rp, desc = resolve_plane(doc, plane, offset_mm)
    if not tilt_deg:
        return rp, desc
    key = plane.strip().lower()
    normal_axis = _AXIS[key]
    t = _AXIS_NAMES.get((tilt_axis or "").strip().lower())
    if t is None or t == normal_axis:
        allowed = [a for a, i in _AXIS_NAMES.items() if i != normal_axis]
        raise ValueError(f"tilt_axis for the {key} plane must be one of {allowed} (an axis lying in the plane).")
    if not -89.0 <= tilt_deg <= 89.0:
        raise ValueError("tilt_deg must be between -89 and 89.")
    hinge_axis = 3 - normal_axis - t  # the remaining in-plane axis
    pivot = _plane_at_world(doc, hinge_axis, hinge_mm)
    expected = _rotate(list(rp.GetNormal([0.0] * 3)), t, tilt_deg)
    tried = []
    for sign in (1, -1):
        for side in (igNormalSide, igReverseNormalSide):
            for origin in (igPivotStart, igPivotEnd):
                try:
                    cand = doc.RefPlanes.AddAngularByAngle(rp, sign * math.radians(abs(tilt_deg)), side,
                                                           pivot, origin)
                except Exception as e:  # noqa: BLE001
                    tried.append(f"sign={sign} side={side} origin={origin}: {e!r}"[:160])
                    continue
                n = cand.GetNormal([0.0] * 3)
                if sum(a * b for a, b in zip(n, expected)) > 1 - 1e-6:
                    axis_name = "xyz"[t]
                    hinge_name = "xyz"[hinge_axis]
                    return cand, (f"{desc} tilted {tilt_deg} deg about {axis_name} "
                                  f"(hinge at {hinge_name}={hinge_mm} mm)")
                tried.append(f"sign={sign} side={side} origin={origin}: normal {[round(v, 4) for v in n]}")
                safe(lambda: cand.Delete())
    raise RuntimeError(f"Could not create the tilted plane with normal {[round(v, 4) for v in expected]}. "
                       f"Attempts: {tried}")


def plane_frame(doc: Any, rp: Any) -> dict:
    """Where a plane's sketch coordinates land in the model (mm): origin = sketch (0, 0), sketch_x / sketch_y =
    unit directions, normal = extrude 'normal' direction. Read from Solid Edge itself (Convert2DCoordinate on a
    helper profile), so it is exact for any tilted plane.
    [LIVE] Deleting that profile (or its ProfileSet) ALSO DELETES the reference plane it sits on (later calls:
    0x80010108 'object disconnected'), so the empty helper profile is kept, hidden."""
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    try:
        o = prof.Convert2DCoordinate(0.0, 0.0)
        px = prof.Convert2DCoordinate(1.0, 0.0)
        py = prof.Convert2DCoordinate(0.0, 1.0)
    finally:
        safe(lambda: setattr(prof, "Visible", False))
    n = rp.GetNormal([0.0] * 3)
    # full precision: directions rounded to 1e-6 shift a 700 mm corner by ~0.0007 mm (volume off by ~3 mm3)
    return {"origin_mm": [round(v * 1000, 9) for v in o],
            "sketch_x": [round(a - b, 12) for a, b in zip(px, o)],
            "sketch_y": [round(a - b, 12) for a, b in zip(py, o)],
            "normal": [round(v, 12) for v in n]}


# plane ids made from a point and directions: (point mm, normal, sketch x direction)
_PLANE_FRAMES: dict[str, tuple[list[float], list[float], list[float]]] = {}


def _frame_plane(doc: Any, point_mm: list[float], n: list[float], x: list[float]) -> Any:
    """Reference plane through a point with given normal and sketch x direction, exact to 1e-9 mm (2026-12-25,
    explore/csplane2_spike.py): parallel (distance 0) to the XY face of a temporary coordinate system
    (CoordinateSystem.Plane(4)), its XZ face (6) as pivot gives sketch x = x. The plane stays without it."""
    y = [n[1] * x[2] - n[2] * x[1], n[2] * x[0] - n[0] * x[2], n[0] * x[1] - n[1] * x[0]]
    cs = doc.CoordinateSystems.AddByMatrix([*x, 0.0, *y, 0.0, *n, 0.0, *(mm_to_m(v) for v in point_mm), 1.0])
    try:
        return doc.RefPlanes.AddParallelByDistance(cs.Plane(4), 0.0, igNormalSide, cs.Plane(6), igPivotEnd)
    finally:
        safe(lambda: cs.Delete())


def add_plane_at(doc: Any, point_mm: list[float], normal: list[float], x_dir: list[float] | None = None) -> dict:
    """Reference plane through any point, square to any direction. Sketch (0, 0) = the point."""
    _require_sync(doc)
    if len(point_mm or []) != 3 or len(normal or []) != 3 or (x_dir is not None and len(x_dir) != 3):
        raise ValueError("point, normal and x_dir are [x, y, z].")
    ln = math.sqrt(sum(v * v for v in normal))
    if ln < 1e-12:
        raise ValueError("normal must not be [0, 0, 0].")
    n = [v / ln for v in normal]
    x = list(x_dir) if x_dir else ([1.0, 0.0, 0.0] if abs(n[0]) < 0.9 else [0.0, 1.0, 0.0])
    k = sum(a * b for a, b in zip(x, n))
    x = [a - k * b for a, b in zip(x, n)]                        # the part of x_dir that lies in the plane
    lx = math.sqrt(sum(v * v for v in x))
    if lx < 1e-6:
        raise ValueError("x_dir must not run along the normal.")
    x = [v / lx for v in x]
    rp = _frame_plane(doc, point_mm, n, x)
    pid = f"PL{next(_plane_ids)}"
    desc = f"through {[round(v, 3) for v in point_mm]} mm, normal {[round(v, 6) for v in n]}"
    _PLANES[pid] = (doc.FullName, rp, desc)
    _PLANE_FRAMES[pid] = (list(point_mm), n, x)
    return {"document": doc.FullName, "plane_id": pid, "description": desc, **plane_frame(doc, rp),
            "use": f"sketch_* with plane='{pid}', then extrude (normal = along 'normal'). Sketch point (a, b) lands at "
                   "origin + a*sketch_x + b*sketch_y."}


def add_plane(doc: Any, base: str, offset_mm: float = 0.0, tilt_deg: float = 0.0, tilt_axis: str | None = None,
              hinge_mm: float = 0.0) -> dict:
    """Reference plane for angled / tilted panels (the user's way: make a plane at the right angle, then model
    on it). base top|front|right, offset along its normal, then tilted tilt_deg about a hinge line parallel to
    world axis tilt_axis (right-hand rule), lying in the offset plane at hinge_mm along the plane's other axis."""
    _require_sync(doc)
    key = (base or "").strip().lower()
    if key not in _AXIS:
        raise ValueError("base must be top, front or right.")
    # offset is a MODEL coordinate on the base plane's normal axis (front plane offset 380 -> y = 380), while
    # sketch_plane offsets along the plane's own normal (front's points to -Y): convert.
    base_rp, _ = resolve_plane(doc, key, 0.0)
    n_sign = 1.0 if base_rp.GetNormal([0.0] * 3)[_AXIS[key]] > 0 else -1.0
    rp, desc = sketch_plane(doc, key, offset_mm * n_sign, tilt_deg, tilt_axis, hinge_mm)
    desc = desc.replace(f"offset {offset_mm * n_sign} mm", f"at {'xyz'[_AXIS[key]]} = {offset_mm} mm")
    pid = f"PL{next(_plane_ids)}"
    _PLANES[pid] = (doc.FullName, rp, desc)
    return {"document": doc.FullName, "plane_id": pid, "description": desc, **plane_frame(doc, rp),
            "use": f"sketch_rectangle / sketch_circle / sketch_from_points with plane='{pid}', then extrude "
                   "(normal = along 'normal'). Sketch point (a, b) lands at origin + a*sketch_x + b*sketch_y."}


# ---- panels (sketch + extrude; never the Box command, user 2026-12-08) -------------------
def add_panel(doc: Any, x_mm: float, y_mm: float, z_mm: float, width_mm: float, depth_mm: float,
              height_mm: float, angle_deg: float = 0.0, known: dict[str, float] | None = None) -> dict:
    """Box-shaped body from corner (x, y, z) extending +X width, +Y depth, +Z height, as the NEW pending body.
    angle_deg turns it about the vertical line through the corner (counter-clockwise seen from +Z).
    Built as a closed 4-line sketch on the top plane at z, extruded height toward +Z (gotchas G54: the Box
    command, Models.AddBoxByTwoPoints, is not used any more).
    known: volume per body there is; only the new body is read then, and the caller compares the others at the end."""
    _require_sync(doc)
    if doc.FullName not in _PENDING_BODY:
        raise ValueError("Call add_body(name) first: add_panel creates the geometry of the new body.")
    if min(width_mm, depth_mm, height_mm) <= 0:
        raise ValueError("width_mm, depth_mm and height_mm must be positive.")
    before = _bodies_snapshot(doc) if known is None else known
    a = math.radians(angle_deg or 0.0)
    c, s = math.cos(a), math.sin(a)
    # model corners IN ORDER around the rectangle (counter-clockwise seen from +Z)
    ring = [(x_mm + u * c - v * s, y_mm + u * s + v * c)
            for u, v in ((0, 0), (width_mm, 0), (width_mm, depth_mm), (0, depth_mm))]
    rp, _ = resolve_plane(doc, "top", z_mm)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    o = prof.Convert2DCoordinate(0.0, 0.0)            # sketch (0,0) / unit x / unit y in model metres
    ex = [q - p for q, p in zip(prof.Convert2DCoordinate(1.0, 0.0), o)]
    ey = [q - p for q, p in zip(prof.Convert2DCoordinate(0.0, 1.0), o)]

    def to_sketch(px_mm: float, py_mm: float) -> tuple[float, float]:
        d = (mm_to_m(px_mm) - o[0], mm_to_m(py_mm) - o[1], mm_to_m(z_mm) - o[2])
        return sum(i * j for i, j in zip(d, ex)), sum(i * j for i, j in zip(d, ey))

    pts = [to_sketch(*q) for q in ring]
    lines = [prof.Lines2d.AddBy2Points(*p, *q) for p, q in zip(pts, pts[1:] + pts[:1])]
    for i, ln in enumerate(lines):
        prof.Relations2d.AddKeypoint(ln, igLineEnd, lines[(i + 1) % 4], igLineStart)
    status = prof.End(igProfileClosed)
    if status != 0:
        safe(lambda: prof.Delete())
        raise RuntimeError(f"Panel sketch is not a valid closed profile (Profile.End status={status}).")
    up = igRight if rp.GetNormal([0.0] * 3)[2] > 0 else igLeft    # igRight = along the plane normal
    doc.Models.AddFiniteExtrudedProtrusion(1, [prof], up, mm_to_m(height_mm))
    m = None
    if known is not None:
        m = doc.Models.Item(doc.Models.Count)                # the newest one; anything unexpected: the long way
        if safe(lambda: m.BodyName) == _PENDING_BODY[doc.FullName] and safe(lambda: m.Body) is not None:
            name = _PENDING_BODY.pop(doc.FullName)
        else:
            m = None
    if m is None:
        name = _consume_pending(doc, before)
        m = _model_named(doc, name)
    if known is None or not known:
        safe(lambda: setattr(doc.PMI, "ShowDimensions", False))  # user: hide the panels' live 3D dimensions
    info = _body_info(m)
    corners = ring
    expected_min = [round(min(p[0] for p in corners), 3), round(min(p[1] for p in corners), 3), round(z_mm, 3)]
    expected_max = [round(max(p[0] for p in corners), 3), round(max(p[1] for p in corners), 3),
                    round(z_mm + height_mm, 3)]
    expected_vol = round(width_mm * depth_mm * height_mm, 2)
    placed_ok = (all(abs(p - q) < 0.01 for p, q in zip(info["bbox_min_mm"], expected_min))
                 and all(abs(p - q) < 0.01 for p, q in zip(info["bbox_max_mm"], expected_max))
                 and abs(info["volume_mm3"] - expected_vol) < 0.5)
    return {"document": doc.FullName, "body": info, "angle_deg": angle_deg or 0.0,
            "expected_volume_mm3": expected_vol, "expected_min_mm": expected_min, "expected_max_mm": expected_max,
            "placement_check": "ok" if placed_ok else "MISMATCH",
            "changes": _changes(before, _bodies_snapshot(doc)) if known is None else {}}


# ---- sketches ---------------------------------------------------------------
def _register(doc: Any, prof: Any, plane_desc: str, segments: int) -> dict:
    status = prof.End(igProfileClosed)
    if status != 0:
        safe(lambda: prof.Delete())
        raise RuntimeError(f"Profile is not a valid closed profile (Profile.End status={status}).")
    pid = f"P{next(_profile_ids)}"
    _PROFILES[pid] = (doc.FullName, prof)
    return {"profile_id": pid, "document": doc.FullName, "plane": plane_desc, "segments": segments}


# Profiles drawn CLOCKWISE in their sketch axes (profile ids). Cutouts take a material side relative to the
# curve direction: igLeft = INSIDE only for counter-clockwise outlines. A clockwise outline cut with igLeft
# removed the RING between the body's outline and the profile and kept the core (GR-100 frame, 2026-11-28,
# twice) - extrude / revolve cuts pass igRight for these.
_PROFILE_CW: set[str] = set()
# Enclosed area (mm2) of profiles whose area is known (polygons, exact line + arc outlines): a cut that removes more
# than area x depth took the wrong material side (G77: a corner arc tangent to the body's faces at both ends kept
# the profile's material and removed the rest) and is redone with the other side.
_PROFILE_AREA: dict[str, float] = {}


def _signed_area(pts: list[tuple[float, float]]) -> float:
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))


def _cut_side(profile_id: str) -> int:
    """Material side for a cutout of this profile: the INSIDE of the closed outline."""
    return igRight if profile_id in _PROFILE_CW else igLeft


def _polygon_profile(doc: Any, plane: str, offset_mm: float, pts_mm: list[list[float]]) -> dict:
    if len(pts_mm) < 3:
        raise ValueError("A closed profile needs at least 3 points.")
    pts = [(mm_to_m(float(x)), mm_to_m(float(y))) for x, y in pts_mm]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        if math.dist(a, b) < 1e-7:
            raise ValueError(f"Two consecutive points are identical: {a}")
    rp, plane_desc = resolve_plane(doc, plane, offset_mm)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    lines = [prof.Lines2d.AddBy2Points(*a, *b) for a, b in zip(pts, pts[1:] + pts[:1])]
    rel = prof.Relations2d
    for i, ln in enumerate(lines):
        rel.AddKeypoint(ln, igLineEnd, lines[(i + 1) % len(lines)], igLineStart)
    info = _register(doc, prof, plane_desc, len(lines))
    if _signed_area(pts) < 0:
        _PROFILE_CW.add(info["profile_id"])
    _PROFILE_AREA[info["profile_id"]] = abs(_signed_area(pts)) * 1e6
    return info


def sketch_rectangle(doc: Any, plane: str, x_mm: float, y_mm: float, w_mm: float, h_mm: float,
                     offset_mm: float = 0.0, corner_radius_mm: float = 0.0) -> dict:
    if w_mm <= 0 or h_mm <= 0:
        raise ValueError("Width and height must be positive.")
    r = corner_radius_mm or 0.0
    if r <= 0:
        pts = [[x_mm, y_mm], [x_mm + w_mm, y_mm], [x_mm + w_mm, y_mm + h_mm], [x_mm, y_mm + h_mm]]
        return _polygon_profile(doc, plane, offset_mm, pts)
    if 2 * r > min(w_mm, h_mm) + 1e-9:
        raise ValueError("corner_radius_mm is larger than half the shorter side.")
    rp, plane_desc = resolve_plane(doc, plane, offset_mm)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    X, Y, W, H, R = (mm_to_m(v) for v in (x_mm, y_mm, w_mm, h_mm, r))
    L2, A2 = prof.Lines2d, prof.Arcs2d
    full = 2 * r >= min(w_mm, h_mm) - 1e-9  # straight segment would be zero length on that side
    segs = []  # counter-clockwise: bottom, BR arc, right, TR arc, top, TL arc, left, BL arc
    corners = [((X + W - R, Y + R), (X + W - R, Y), (X + W, Y + R)),
               ((X + W - R, Y + H - R), (X + W, Y + H - R), (X + W - R, Y + H)),
               ((X + R, Y + H - R), (X + R, Y + H), (X, Y + H - R)),
               ((X + R, Y + R), (X, Y + R), (X + R, Y))]
    lines_pts = [((X + R, Y), (X + W - R, Y)), ((X + W, Y + R), (X + W, Y + H - R)),
                 ((X + W - R, Y + H), (X + R, Y + H)), ((X, Y + H - R), (X, Y + R))]
    for i in range(4):
        a, b = lines_pts[i]
        if math.dist(a, b) > 1e-9:
            segs.append(("line", L2.AddBy2Points(*a, *b)))
        c, s, e = corners[i]
        segs.append(("arc", A2.AddByCenterStartEnd(*c, *s, *e)))
    rel = prof.Relations2d
    for i, (kind, obj) in enumerate(segs):
        nkind, nobj = segs[(i + 1) % len(segs)]
        end_idx = igLineEnd if kind == "line" else igArcEnd
        start_idx = igLineStart if nkind == "line" else igArcStart
        rel.AddKeypoint(obj, end_idx, nobj, start_idx)
    info = _register(doc, prof, plane_desc, len(segs))
    info["corner_radius_mm"] = r
    info["expected_area_mm2"] = round(w_mm * h_mm - (4 - math.pi) * r * r, 3)
    if full:
        info["note"] = "Radius equals half a side: that side is fully rounded (no straight segment)."
    return info


def sketch_circle(doc: Any, plane: str, cx_mm: float, cy_mm: float, diameter_mm: float,
                  offset_mm: float = 0.0) -> dict:
    if diameter_mm <= 0:
        raise ValueError("diameter must be positive.")
    rp, plane_desc = resolve_plane(doc, plane, offset_mm)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    prof.Circles2d.AddByCenterRadius(mm_to_m(cx_mm), mm_to_m(cy_mm), mm_to_m(diameter_mm / 2))
    info = _register(doc, prof, plane_desc, 1)
    info["expected_area_mm2"] = round(math.pi * (diameter_mm / 2) ** 2, 3)
    return info


# Loft origin of each SPLINE profile (its first point, meters): a B-spline section has no line/arc start to read.
_PROFILE_ORIGINS: dict[str, tuple[float, float]] = {}


def _spline_profile(doc: Any, plane: str, offset_mm: float, pts_mm: list[list[float]],
                    split_at: list[int] | None) -> dict:
    """Smooth closed outline through the points (verified 2026-11-27/28, explore/spline_loft_spike*.py):
    no split -> ONE closed tangent-continuous B-spline (BSplineCurves2d.AddByPointsWithCloseOption);
    split_at -> the same ONE closed spline, then SPLIT at the split points (BSplineCurve2d.SplitAtPoints, then
    SplitAtPoint on the piece holding each further point): pieces of one curve = SMOOTH joints (spike 16; a loft
    through them merges into one smooth face). Pieces give a loft fixed matching points (deep U sections whose
    arms drift fold as one closed spline). Fallback if a split call fails: OPEN B-splines between the split
    indices joined end-to-start by keypoints (joints are corners -> visible crease lines, spike 14). A B-spline's
    keypoints are its FIT POINTS, so its end is keypoint n-1 (index 1 = 2nd point -> Profile.End -103).
    Tangent relations between open pieces solve but the loft then makes nothing (spike 15): not used."""
    pts: list[tuple[float, float]] = []
    for x, y in pts_mm:
        p = (mm_to_m(float(x)), mm_to_m(float(y)))
        if not pts or math.dist(p, pts[-1]) > 1e-7:
            pts.append(p)
    if len(pts) > 1 and math.dist(pts[0], pts[-1]) < 1e-7:
        pts.pop()
    n = len(pts)
    if n < 4:
        raise ValueError("A smooth outline needs at least 4 distinct points.")
    rp, plane_desc = resolve_plane(doc, plane, offset_mm)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)

    def flat(seq: list[tuple[float, float]]) -> list[float]:
        return [v for p in seq for v in p]
    joints = ""
    if not split_at:
        prof.BSplineCurves2d.AddByPointsWithCloseOption(4, n, flat(pts), True)
        pieces = 1
    else:
        idx = sorted({0, *[int(i) % n for i in split_at]})
        if len(idx) < 2:
            raise ValueError("split_at needs at least one index other than 0.")
        bounds = idx + [n]
        for a, b in zip(bounds, bounds[1:]):
            if b - a < 2:
                raise ValueError(f"split_at: the piece from point {a} to {b} needs at least 3 points.")
        if _split_closed_spline(prof, pts, idx):
            pieces, joints = len(idx), " (smooth joints)"
        else:   # fallback: open pieces joined by keypoints (corner joints)
            for k in range(prof.BSplineCurves2d.Count, 0, -1):
                prof.BSplineCurves2d.Item(k).Delete()
            curves = []
            for a, b in zip(bounds, bounds[1:]):
                run = [pts[i % n] for i in range(a, b + 1)]
                curves.append((prof.BSplineCurves2d.AddByPoints(4, len(run), flat(run)), len(run)))
            rel = prof.Relations2d
            for i, (c, k) in enumerate(curves):
                rel.AddKeypoint(c, k - 1, curves[(i + 1) % len(curves)][0], igLineStart)
            pieces, joints = len(curves), " (corner joints: the split call failed)"
    info = _register(doc, prof, plane_desc, pieces)
    _PROFILE_ORIGINS[info["profile_id"]] = pts[0]
    if _signed_area(pts) < 0:
        _PROFILE_CW.add(info["profile_id"])
    info["curve"] = "smooth spline" + (f" in {pieces} pieces{joints}" if pieces > 1 else " (closed)")
    return info


def _split_closed_spline(prof: Any, pts: list[tuple[float, float]], idx: list[int]) -> bool:
    """ONE closed spline through pts, split at pts[i] for i in idx (idx[0] = 0). True when it ends in
    len(idx) pieces; False (caller rebuilds) on any failure. SplitAtPoint on the CLOSED curve fails
    (E_INVALIDARG, spike 16), so the first cut is SplitAtPoints(two points); each later cut is tried on every
    piece: SplitAtPoint raises E_INVALIDARG on a piece the point isn't on (GetClosestPoint raises E_UNEXPECTED
    on spline pieces, so it can't pick the piece; explore/split_spline_probe.py)."""
    curves = prof.BSplineCurves2d
    try:
        c = curves.AddByPointsWithCloseOption(4, len(pts), [v for p in pts for v in p], True)
        p0, p1 = pts[idx[0]], pts[idx[1]]
        c.SplitAtPoints(p0[0], p0[1], p1[0], p1[1])
        for i in idx[2:]:
            x, y = pts[i]
            before = curves.Count
            for k in range(1, before + 1):
                try:
                    curves.Item(k).SplitAtPoint(x, y)
                except Exception:  # noqa: BLE001
                    continue
                if curves.Count > before:
                    break
            if curves.Count == before:
                return False
        return curves.Count == len(idx)
    except Exception:  # noqa: BLE001
        return False


def sketch_from_points(doc: Any, plane: str, points_mm: list[list[float]], offset_mm: float = 0.0,
                       smooth: bool = False, split_at: list[int] | None = None,
                       splines: list[dict] | None = None) -> dict:
    if splines:
        if smooth or split_at:
            raise ValueError("splines give the exact curves: leave smooth and split_at out.")
        from . import sketch_exact
        return sketch_exact.draw_splines(doc, plane, points_mm, splines, offset_mm)
    if smooth:
        return _spline_profile(doc, plane, offset_mm, points_mm, split_at)
    if split_at:
        raise ValueError("split_at only applies with smooth=true.")
    if any(len(p) > 2 and abs(float(p[2])) > 1e-9 for p in points_mm):
        from . import sketch_exact
        return sketch_exact.draw_bulge(doc, plane, points_mm, offset_mm)
    return _polygon_profile(doc, plane, offset_mm, points_mm)


# ---- extrude ----------------------------------------------------------------
def _check_cut_side(doc: Any, profile_id: str, names: list[str], models: list[Any], before: dict[str, float],
                    depth_mm: float | None) -> str | None:
    """A cut of a known-area profile may remove at most area x depth per body (through all: x each body's largest
    size). More = Solid Edge took the OUTSIDE of the profile (G77: an outline whose ends sit exactly on the body's
    faces, e.g. a corner arc tangent to both faces). Deleting a synchronous cut does not bring the material back,
    so this is reported, never hidden."""
    area = _PROFILE_AREA.get(profile_id)
    if not area:
        return None
    reach = (depth_mm * len(models)) if depth_mm else sum(max(_body_info(m)["size_xyz_mm"]) for m in models)
    now = _bodies_snapshot(doc)
    removed = sum(before[n] - now.get(n, 0.0) for n in names if n in before)
    if removed <= area * reach * 1.02 + 1.0:
        return None
    return (f"WRONG SIDE: the cut removed {removed:.0f} mm3, more than the profile can ({area * reach:.0f}): Solid "
            "Edge kept the profile's material and cut away the rest. Tell the user to press Undo once in Solid "
            "Edge. Then draw the outline so it runs ~0.5 mm PAST the body's faces (an outline ending exactly on a "
            "face confuses the cut side) and cut again.")

def extrude(doc: Any, profile_id: str, distance_mm: float | None, direction: str = "normal",
            mode: str = "add", through_all: bool = False, body: str | None = None,
            cut_bodies: list[str] | None = None) -> dict:
    """mode=add: into the pending new body (after add_body), or into existing body `body`.
    mode=cut: removes material ONLY from `cut_bodies` (names), finite or through-all."""
    _require_sync(doc)
    entry = _PROFILES.get(profile_id)
    if entry is None:
        raise ValueError(f"Unknown profile_id '{profile_id}'. Open profiles: {list(_PROFILES)}")
    owner, prof = entry
    if owner != doc.FullName:
        raise ValueError(f"Profile {profile_id} belongs to {owner}, not {doc.FullName}.")
    side = SIDES.get((direction or "").lower())
    if side is None:
        raise ValueError("direction must be normal, reverse or symmetric")
    mode = (mode or "").lower()
    if mode not in ("add", "cut"):
        raise ValueError("mode must be add or cut")
    if through_all and mode != "cut":
        raise ValueError("through_all is only for mode=cut")
    if mode == "cut" and side == igSymmetric:
        raise ValueError("Cuts take direction normal or reverse.")
    if not through_all and (distance_mm is None or distance_mm <= 0):
        raise ValueError("distance must be > 0 (or use through_all for cuts)")
    depth = mm_to_m(distance_mm) if distance_mm else 0.0
    before = _bodies_snapshot(doc)
    fault_note = side_warning = None
    pending = _PENDING_BODY.get(doc.FullName)

    if mode == "add":
        if _other_body(pending, body):
            raise ValueError(f"Body '{pending}' is waiting for its first shape (add_body): make that first, then add to '{body}'.")
        if not pending:
            if not body:
                names = list(before)
                raise ValueError(f"Say where the material goes: call add_body(name) for a new body, or pass "
                                 f"body= one of {names}.")
            _model_named(doc, body).ActivateBody()  # verified: base feature then merges into the active body
        doc.Models.AddFiniteExtrudedProtrusion(1, [prof], side, depth)
        target = _consume_pending(doc, before) if pending else body
        result_target = {"new_body" if pending else "added_to_body": target}
    else:
        if not cut_bodies:
            raise ValueError(f"Name the bodies to cut with cut_bodies=[...]. Bodies: {list(before)}")
        models = [_model_named(doc, n) for n in cut_bodies]
        arr = [m.Body for m in models]  # verified: Body objects, not Models
        coll = models[0].ExtrudedCutouts
        mat = _cut_side(profile_id)
        try:
            if through_all:
                coll.AddThroughAllMultiBody(1, [prof], mat, side, len(arr), arr)
            else:
                coll.AddFiniteMultiBody(1, [prof], mat, side, depth, len(arr), arr)
            side_warning = _check_cut_side(doc, profile_id, cut_bodies, models, before,
                                           None if through_all else distance_mm)
        except Exception as e:  # noqa: BLE001
            # gotchas G32: the cut can raise RPC_E_SERVERFAULT (0x80010105) and STILL be applied. Accept it only when
            # a named body really lost material; otherwise it is a real failure.
            if _is_null_pointer(e):
                boxes = {n: _body_info(m) for n, m in zip(cut_bodies, models)}
                where = {n: {"min_mm": b["bbox_min_mm"], "max_mm": b["bbox_max_mm"]} for n, b in boxes.items()}
                raise ValueError(
                    f"The cut removes no material from {cut_bodies} (Solid Edge 0x80004003): the outline must "
                    "overlap those bodies AND the cut must run INTO them. direction='normal' cuts along the sketch "
                    "plane's normal (top plane: up), 'reverse' the other way; a cut that only reaches a face removes "
                    f"nothing. Nothing changed; the profile {profile_id} can be used again. Bodies: {where}") from None
            if not _is_server_fault(e):
                raise
            check = _bodies_snapshot(doc)
            lost = [n for n in cut_bodies if n in check and n in before
                    and check[n] < before[n] - 0.5]
            if not lost:
                raise
            fault_note = ("Solid Edge reported an internal fault (0x80010105) but the cut WAS applied "
                          f"(material removed from {lost}). Check the cut looks right (capture_view).")
        result_target = {"cut_bodies": cut_bodies}
    safe(lambda: setattr(prof, "Visible", False))
    safe(lambda: setattr(doc.PMI, "ShowDimensions", False))  # user: live 3D dimensions hidden (as add_panel)
    del _PROFILES[profile_id]
    _PROFILE_CW.discard(profile_id)
    _PROFILE_AREA.pop(profile_id, None)
    after = _bodies_snapshot(doc)
    changes = _changes(before, after)
    if mode == "cut":
        untouched = [n for n in cut_bodies if n not in changes["volume_change_mm3"]]
        if untouched:
            changes["warning"] = f"No material was removed from: {untouched} (does the profile overlap them?)"
        stray = [n for n in changes["volume_change_mm3"] if n not in cut_bodies]
        if stray:
            changes["warning_other_bodies_changed"] = stray
    out = {"document": doc.FullName, **result_target, "changes": changes,
           "bodies": [_body_info(m) for m in _design_models(doc)]}
    if fault_note:
        out["note"] = fault_note
    if side_warning:
        out["warning"] = side_warning
    return out


# ---- revolve ------------------------------------------------------------------
# Verified explore/revolve_spike.py 2026-11-24: one profile = closed outline + an axis line (own edge or a separate
# line) via Profile.SetAxisOfRevolution; Models.AddFiniteRevolvedProtrusionSync(1, [prof], axis, igRight, angle_RAD)
# after AddBody = new body. Turned leg volume exact. Angle 360 (degrees) -> E_FAIL: radians.
def _pappus(pts: list[tuple[float, float]], a: tuple[float, float], b: tuple[float, float]) -> tuple[float, float]:
    """(area, centroid distance from the axis line) of a simple polygon (mm)."""
    area2 = cx = cy = 0.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
        c = x1 * y2 - x2 * y1
        area2 += c
        cx += (x1 + x2) * c
        cy += (y1 + y2) * c
    area = area2 / 2
    cx, cy = cx / (3 * area2), cy / (3 * area2)
    ux, uy = b[0] - a[0], b[1] - a[1]
    dist = abs(ux * (cy - a[1]) - uy * (cx - a[0])) / math.hypot(ux, uy)
    return abs(area), dist


def revolve(doc: Any, plane: str, points_mm: list[list[float]], axis_mm: list[list[float]], angle_deg: float = 360.0,
            mode: str = "add", body: str | None = None, cut_bodies: list[str] | None = None,
            offset_mm: float = 0.0) -> dict:
    """Revolve a closed outline (sketch 2D points on `plane`) about the axis line through axis_mm[0] -> axis_mm[1]
    (same sketch 2D coords). mode=add: new pending body (after add_body) or existing `body`; mode=cut: only
    `cut_bodies`. The outline must lie on ONE side of the axis (it may touch it)."""
    _require_sync(doc)
    arcs = any(len(p) > 2 and abs(float(p[2])) > 1e-9 for p in points_mm)
    if len(points_mm) < (2 if arcs else 3):
        raise ValueError("points needs at least 3 [a, b] points (closed outline, half cross-section).")
    if not axis_mm or len(axis_mm) != 2:
        raise ValueError("axis needs two [a, b] points on the axis line.")
    pts = [(float(p[0]), float(p[1])) for p in points_mm]
    a, b = (float(axis_mm[0][0]), float(axis_mm[0][1])), (float(axis_mm[1][0]), float(axis_mm[1][1]))
    if math.dist(a, b) < 1e-6:
        raise ValueError("The two axis points are the same.")
    from .shape_geom import outline_moments, outline_points
    side_vals = [((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) / math.dist(a, b)
                 for p in (outline_points([list(p) for p in points_mm]) if arcs else pts)]
    if min(side_vals) < -1e-6 and max(side_vals) > 1e-6:
        raise ValueError("The outline crosses the axis; give only the half cross-section on one side of it.")
    if not 0 < float(angle_deg) <= 360:
        raise ValueError("angle_deg must be in (0, 360].")
    mode = (mode or "").lower()
    if mode not in ("add", "cut"):
        raise ValueError("mode must be add or cut")
    pending = _PENDING_BODY.get(doc.FullName)
    if mode == "add" and not pending and not body:
        raise ValueError("Call add_body(name) first (new body) or pass body= an existing body.")
    if mode == "add" and _other_body(pending, body):
        raise ValueError(f"Body '{pending}' is waiting for its first shape (add_body): make that first, then add to '{body}'.")
    if mode == "cut" and not cut_bodies:
        raise ValueError("mode=cut needs cut_bodies=[...].")
    rp, plane_desc = resolve_plane(doc, plane, offset_mm)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    m_pts = [(mm_to_m(x), mm_to_m(y)) for x, y in pts]
    if arcs:
        from . import sketch_exact
        sketch_exact.add_segments(prof, sketch_exact.bulge_segments(points_mm)[0])     # counter-clockwise
    else:
        lines = [prof.Lines2d.AddBy2Points(*p, *q) for p, q in zip(m_pts, m_pts[1:] + m_pts[:1])]
        for i, ln in enumerate(lines):
            prof.Relations2d.AddKeypoint(ln, igLineEnd, lines[(i + 1) % len(lines)], igLineStart)
    axis_line = prof.Lines2d.AddBy2Points(mm_to_m(a[0]), mm_to_m(a[1]), mm_to_m(b[0]), mm_to_m(b[1]))
    ax = prof.SetAxisOfRevolution(axis_line)
    status = prof.End(igProfileClosed)
    if status != 0:
        safe(lambda: setattr(prof, "Visible", False))
        raise RuntimeError(f"Revolve profile is not valid (Profile.End status={status}).")
    ang = math.radians(float(angle_deg))
    before = _bodies_snapshot(doc)
    if mode == "add":
        if not pending:
            _model_named(doc, body).ActivateBody()
        doc.Models.AddFiniteRevolvedProtrusionSync(1, [prof], ax, igRight, ang)
        target = _consume_pending(doc, before) if pending else body
        result_target = {"new_body" if pending else "added_to_body": target}
    else:
        models = [_model_named(doc, n) for n in cut_bodies]
        mat = igRight if not arcs and _signed_area(m_pts) < 0 else igLeft   # inside of the outline (see _PROFILE_CW)
        models[0].RevolvedCutouts.AddFiniteMultiBodySync(1, [prof], ax, mat, igRight, ang, len(models),
                                                         [x.Body for x in models])
        result_target = {"cut_bodies": cut_bodies}
    safe(lambda: setattr(prof, "Visible", False))
    safe(lambda: setattr(doc.PMI, "ShowDimensions", False))
    after = _bodies_snapshot(doc)
    if arcs:
        area, ma, mb = outline_moments([list(p) for p in points_mm])
        dist = abs((b[0] - a[0]) * (mb / area - a[1]) - (b[1] - a[1]) * (ma / area - a[0])) / math.dist(a, b)
        area = abs(area)
    else:
        area, dist = _pappus(pts, a, b)
    expected = area * dist * ang
    changes = _changes(before, after)
    if mode == "add" and pending:
        got = after[target]
    elif mode == "add":
        got = after[target] - before[target]
    else:
        got = -sum(changes["volume_change_mm3"].get(n, 0.0) for n in cut_bodies)
    ok = abs(got - expected) < max(0.5, expected * 1e-6)
    return {"document": doc.FullName, **result_target, "plane": plane_desc, "angle_deg": float(angle_deg),
            "volume_mm3": round(got, 3), "expected_mm3": round(expected, 3),
            "check": "ok" if ok else "MISMATCH (overlap with existing material, or outline touches itself?)",
            "changes": changes, "bodies": [_body_info(m) for m in _design_models(doc)]}


# ---- loft ---------------------------------------------------------------------
# Verified explore/loft_spike.py 2026-11-24: Models.AddLoftedProtrusion works in synchronous parts ONLY with explicitly
# typed arrays (plain Python lists -> E_FAIL): VT_ARRAY|VT_DISPATCH profiles, VT_ARRAY|VT_I4 types (48 = profile
# based), VT_ARRAY|VT_VARIANT of VT_ARRAY|VT_R8 origins (a vertex of each section, its own 2D coords, meters), empty
# segment maps, tangents igNone 44. Square->square and circle->circle frustums exact.
def _profile_origin(prof: Any) -> tuple[float, float]:
    """A start vertex of a section (2D, meters): first line's start point, else a point on the first circle/arc."""
    if safe(lambda: prof.Lines2d.Count, 0):
        ln = prof.Lines2d.Item(1)
        return tuple(ln.GetStartPoint())
    if safe(lambda: prof.Circles2d.Count, 0):
        c = prof.Circles2d.Item(1)
        cx, cy = c.GetCenterPoint()
        return (cx + c.Radius, cy)
    if safe(lambda: prof.Arcs2d.Count, 0):
        return tuple(prof.Arcs2d.Item(1).GetStartPoint())
    raise RuntimeError("Section has no lines, circles or arcs.")


def loft(doc: Any, profile_ids: list[str], body: str | None = None) -> dict:
    """Loft through 2+ section profiles (from sketch_*), in order, into the pending new body (add_body) or `body`."""
    import pythoncom
    from win32com.client import VARIANT
    _require_sync(doc)
    if not profile_ids or len(profile_ids) < 2:
        raise ValueError("Give at least 2 profile_ids (sections, in order).")
    profs = []
    for pid in profile_ids:
        entry = _PROFILES.get(pid)
        if entry is None:
            raise ValueError(f"Unknown profile_id '{pid}'. Open profiles: {list(_PROFILES)}")
        if entry[0] != doc.FullName:
            raise ValueError(f"Profile {pid} belongs to {entry[0]}, not {doc.FullName}.")
        profs.append(entry[1])
    pending = _PENDING_BODY.get(doc.FullName)
    if _other_body(pending, body):
        raise ValueError(f"Body '{pending}' is waiting for its first shape (add_body): make that first, then add to '{body}'.")
    if not pending and not body:
        raise ValueError("Call add_body(name) first (new body) or pass body= an existing body.")
    before = _bodies_snapshot(doc)
    if not pending:
        _model_named(doc, body).ActivateBody()
    vt = pythoncom
    n = len(profs)
    origins = [VARIANT(vt.VT_ARRAY | vt.VT_R8, list(_PROFILE_ORIGINS.get(pid) or _profile_origin(p)))
               for pid, p in zip(profile_ids, profs)]
    try:
        with compute_delayed(doc.Application, False):        # G98
            doc.Models.AddLoftedProtrusion(
                n, VARIANT(vt.VT_ARRAY | vt.VT_DISPATCH, [p._oleobj_ for p in profs]),
                VARIANT(vt.VT_ARRAY | vt.VT_I4, [48] * n), VARIANT(vt.VT_ARRAY | vt.VT_VARIANT, origins),
                VARIANT(vt.VT_ARRAY | vt.VT_VARIANT, []), igRight, 44, 0.0, None, 44, 0.0, None, 44, 0.0, 44, 0.0)
    except Exception:
        # [LIVE 2026-11-28] a loft that RAISES spends the AddBody reservation like a silent failure: clear it so
        # the caller can add_body again (else the next add_body is refused as 'pending').
        if pending:
            _PENDING_BODY.pop(doc.FullName, None)
        raise
    # [LIVE 2026-11-27] a loft that can't be built often raises NOTHING and just adds no material: check it.
    hint = ("The loft made no solid (the sections twist or fold between each other). Smooth sections of very "
            "different shapes: pass split_at (matching points) to sketch_from_points, or loft fewer sections at a time.")
    if pending:
        try:
            target = _consume_pending(doc, before)
        except RuntimeError:
            # [LIVE 2026-11-28 spike 20] after a FAILED loft Solid Edge's AddBody reservation is spent: even a
            # known-good loft into it then fails. So the body is NOT kept pending: call add_body again.
            raise RuntimeError(hint + f" Body '{pending}' was not created: call add_body again before the next "
                                      "attempt.") from None
    else:
        target = body
        if _bodies_snapshot(doc).get(body, 0.0) <= before.get(body, 0.0) + 1e-3:
            raise RuntimeError(hint)
    for pid, p in zip(profile_ids, profs):
        safe(lambda: setattr(p, "Visible", False))
        _PROFILES.pop(pid, None)
        _PROFILE_ORIGINS.pop(pid, None)
    safe(lambda: setattr(doc.PMI, "ShowDimensions", False))
    after = _bodies_snapshot(doc)
    return {"document": doc.FullName, ("new_body" if pending else "added_to_body"): target,
            "sections": len(profs), "changes": _changes(before, after),
            "bodies": [_body_info(m) for m in _design_models(doc)]}


# ---- sweep --------------------------------------------------------------------
# Verified explore/sweep_spike.py 2026-11-24: OPEN path profile (End(0)) of lines + arcs joined by keypoint relations,
# section = closed profile square to the path start, Models.AddSweptProtrusion with typed arrays (as loft).
# D20 bar along 150 + R50 quarter arc + 200: volume = pi r^2 * length exactly.
def _fillet_path(pts: list[tuple[float, float]], r: float) -> tuple[list[tuple], float]:
    """Polyline -> segments [('line', p, q) | ('arc', center, start, end, ccw)] with corners rounded at radius r
    (r = 0: sharp corners). Returns (segments, total length)."""
    if r <= 0:
        segs = [("line", p, q) for p, q in zip(pts, pts[1:])]
        return segs, sum(math.dist(p, q) for p, q in zip(pts, pts[1:]))
    from .spine import touching
    if len(pts) > 3 and math.dist(pts[0], pts[-1]) > 1e-6:
        pts = [tuple(map(float, q)) for q in touching(pts, [r] * (len(pts) - 2))]
    segs: list[tuple] = []
    length = 0.0
    start = pts[0]
    for i in range(1, len(pts) - 1):
        p0, p, p1 = pts[i - 1], pts[i], pts[i + 1]
        u = ((p[0] - p0[0]) / math.dist(p0, p), (p[1] - p0[1]) / math.dist(p0, p))
        v = ((p1[0] - p[0]) / math.dist(p, p1), (p1[1] - p[1]) / math.dist(p, p1))
        cross = u[0] * v[1] - u[1] * v[0]
        turn = math.acos(max(-1.0, min(1.0, u[0] * v[0] + u[1] * v[1])))
        if abs(cross) < 1e-9:
            continue  # straight through
        d = r * math.tan(turn / 2)
        if d > min(math.dist(start, p), math.dist(p, p1)) + 1e-9:
            raise ValueError(f"bend_radius {r} is too large for the corner at {p} (segments too short).")
        t1 = (p[0] - u[0] * d, p[1] - u[1] * d)
        t2 = (p[0] + v[0] * d, p[1] + v[1] * d)
        n = (-u[1], u[0]) if cross > 0 else (u[1], -u[0])
        c = (t1[0] + n[0] * r, t1[1] + n[1] * r)
        if math.dist(start, t1) > 1e-9:
            segs.append(("line", start, t1))
            length += math.dist(start, t1)
        segs.append(("arc", c, t1, t2, cross > 0))
        length += r * turn
        start = t2
    if math.dist(start, pts[-1]) > 1e-9:
        segs.append(("line", start, pts[-1]))
        length += math.dist(start, pts[-1])
    return segs, length


def sweep(doc: Any, plane: str, path_mm: list[list[float]], section_id: str, bend_radius_mm: float = 0.0,
          offset_mm: float = 0.0, body: str | None = None) -> dict:
    """Sweep the closed section profile `section_id` along a path (polyline on `plane`, corners rounded at bend_radius_mm) into
    the pending new body (add_body) or `body`. The last point = the first one: a closed ring ([LIVE 2026-12-25] lines, bends and
    mitres all close cleanly when the path starts inside a straight run)."""
    import pythoncom
    from win32com.client import VARIANT
    _require_sync(doc)
    if not path_mm or len(path_mm) < 2:
        raise ValueError("path needs at least 2 [a, b] points.")
    pts = [(float(p[0]), float(p[1])) for p in path_mm]
    for a, b in zip(pts, pts[1:]):
        if math.dist(a, b) < 1e-6:
            raise ValueError(f"Two consecutive path points are the same: {a}")
    closed = len(pts) > 3 and math.dist(pts[0], pts[-1]) < 1e-6
    segs, length = _fillet_path(pts, float(bend_radius_mm or 0.0))
    entry = _PROFILES.get(section_id)
    if entry is None:
        raise ValueError(f"Unknown section profile_id '{section_id}'. Open profiles: {list(_PROFILES)}")
    if entry[0] != doc.FullName:
        raise ValueError(f"Profile {section_id} belongs to {entry[0]}, not {doc.FullName}.")
    sec = entry[1]
    pending = _PENDING_BODY.get(doc.FullName)
    if _other_body(pending, body):
        raise ValueError(f"Body '{pending}' is waiting for its first shape (add_body): make that first, then add to '{body}'.")
    if not pending and not body:
        raise ValueError("Call add_body(name) first (new body) or pass body= an existing body.")
    rp, plane_desc = resolve_plane(doc, plane, offset_mm)
    prof = doc.ProfileSets.Add().Profiles.Add(rp)
    k = 1 / 1000
    objs = []  # (object, start index, end index)
    for s in segs:
        if s[0] == "line":
            obj = prof.Lines2d.AddBy2Points(s[1][0] * k, s[1][1] * k, s[2][0] * k, s[2][1] * k)
            objs.append((obj, igLineStart, igLineEnd))
        else:
            _, c, t1, t2, ccw = s
            if ccw:
                obj = prof.Arcs2d.AddByCenterStartEnd(c[0] * k, c[1] * k, t1[0] * k, t1[1] * k, t2[0] * k, t2[1] * k)
                objs.append((obj, igArcStart, igArcEnd))
            else:  # Arcs2d go counter-clockwise from start to end: draw t2 -> t1 and connect reversed
                obj = prof.Arcs2d.AddByCenterStartEnd(c[0] * k, c[1] * k, t2[0] * k, t2[1] * k, t1[0] * k, t1[1] * k)
                objs.append((obj, igArcEnd, igArcStart))
    for (a, _, a_end), (b, b_start, _) in zip(objs, objs[1:] + (objs[:1] if closed else [])):
        prof.Relations2d.AddKeypoint(a, a_end, b, b_start)
    status = prof.End(1 if closed else 0)
    if status != 0:
        safe(lambda: setattr(prof, "Visible", False))
        raise RuntimeError(f"Sweep path is not valid (Profile.End status={status}).")
    before = _bodies_snapshot(doc)
    if not pending:
        _model_named(doc, body).ActivateBody()
    vt = pythoncom
    origin = VARIANT(vt.VT_ARRAY | vt.VT_R8, list(_profile_origin(sec)))
    with compute_delayed(doc.Application, False):            # a sweep along a wide arc raised with it held back (G98)
        doc.Models.AddSweptProtrusion(
            1, VARIANT(vt.VT_ARRAY | vt.VT_DISPATCH, [prof._oleobj_]), VARIANT(vt.VT_ARRAY | vt.VT_I4, [48]),
            1, VARIANT(vt.VT_ARRAY | vt.VT_DISPATCH, [sec._oleobj_]), VARIANT(vt.VT_ARRAY | vt.VT_I4, [48]),
            VARIANT(vt.VT_ARRAY | vt.VT_VARIANT, [origin]), VARIANT(vt.VT_ARRAY | vt.VT_VARIANT, []),
            igRight, 44, 0.0, None, 44, 0.0, None)
    target = _consume_pending(doc, before) if pending else body
    for p in (prof, sec):
        safe(lambda: setattr(p, "Visible", False))
    _PROFILES.pop(section_id, None)
    safe(lambda: setattr(doc.PMI, "ShowDimensions", False))
    after = _bodies_snapshot(doc)
    vol = after[target] - (0.0 if pending else before[target])
    return {"document": doc.FullName, ("new_body" if pending else "added_to_body"): target, "path_plane": plane_desc,
            "path_length_mm": round(length, 4), "volume_mm3": round(vol, 3),
            "check_hint": "volume should equal section area x path_length_mm (section square to the path).",
            "changes": _changes(before, after), "bodies": [_body_info(m) for m in _design_models(doc)]}


# ---- edges + rounds ---------------------------------------------------------
_AXIS_IDX = {"x": 0, "y": 1, "z": 2}


def find_edges(doc: Any, body: str, parallel_to: str | None = None,
               within_bbox_mm: dict | None = None) -> list[tuple[Any, dict]]:
    """Straight/curved edges of one named body matching ALL given selectors."""
    model = _model_named(doc, body)
    axis = _AXIS_IDX.get(parallel_to.lower()) if parallel_to else None
    if parallel_to and axis is None:
        raise ValueError("parallel_to must be x, y or z")
    box = None
    if within_bbox_mm:
        box = ([mm_to_m(v) for v in within_bbox_mm["min"]], [mm_to_m(v) for v in within_bbox_mm["max"]])
    tol = 1e-6
    out = []
    for e in items(model.Body.Edges(igQueryAll)):
        ends = safe(lambda: e.GetEndPoints([0.0] * 3, [0.0] * 3))
        rng = safe(lambda: e.GetRange([0.0] * 3, [0.0] * 3))
        if axis is not None:
            if not ends:
                continue
            d = [ends[1][k] - ends[0][k] for k in range(3)]
            n = math.sqrt(sum(v * v for v in d))
            if n < 1e-9 or abs(d[axis]) / n < 0.999:  # straight and aligned
                continue
        if box is not None:
            if not rng or any(rng[0][k] < box[0][k] - tol or rng[1][k] > box[1][k] + tol for k in range(3)):
                continue
        desc: dict = {}
        if ends:
            desc = {"start_mm": pt_mm(ends[0]), "end_mm": pt_mm(ends[1]),
                    "chord_length_mm": round(math.dist(ends[0], ends[1]) * 1000, 3)}
        out.append((e, desc))
    return out


def edges_near(doc: Any, body: str, points_mm: list[list[float]], reach_mm: float = 0.2) -> list[tuple[Any, dict]]:
    """The edge at each point (straight or curved), every edge once. A point up to 3 mm beside its edge is fine when no other edge is
    nearly as close (4 times as far or more); otherwise a point with no edge in reach is an error."""
    found = [(e, d, safe(lambda e=e: _edge_line(e)) or []) for e, d in find_edges(doc, body)]
    out: list[tuple[Any, dict]] = []
    seen: set[int] = set()
    for p in points_mm:
        gaps = [min((_gap_to(p, a, b) for a, b in zip(ln, ln[1:])), default=math.inf) for _, _, ln in found]
        k = min(range(len(gaps)), key=gaps.__getitem__) if gaps else None
        if k is None or gaps[k] > reach_mm and (gaps[k] > 3.0 or sorted(gaps)[1:2] < [4 * gaps[k]]):
            ln = found[k][2] if k is not None else []
            q = min((_nearest(p, a, b) for a, b in zip(ln, ln[1:])), key=lambda q: math.dist(p, q), default=None)
            raise ValueError(f"near: no edge of '{body}' at {[round(v, 3) for v in p]} mm"
                             + (f" (the nearest one is {gaps[k]:.3f} mm away, at {[round(v, 3) for v in q]} mm)." if q else "."))
        if k not in seen:
            seen.add(k)
            out.append(found[k][:2])
    return out


def _edge_line(e: Any, n: int = 65) -> list[list[float]]:
    t0, t1 = e.GetParamExtents()
    r = e.GetPointAtParam(n, [t0 + (t1 - t0) * i / (n - 1) for i in range(n)], [0.0] * 3 * n)
    flat = r[-1] if isinstance(r[0], (tuple, list)) else r
    return [[float(v) * 1000 for v in flat[i:i + 3]] for i in range(0, 3 * n, 3)]


def _gap_to(p: list[float], a: list[float], b: list[float]) -> float:
    return math.dist(p, _nearest(p, a, b))


def _nearest(p: list[float], a: list[float], b: list[float]) -> list[float]:
    """The point of the line a - b closest to p."""
    d = [y - x for x, y in zip(a, b)]
    ln = sum(v * v for v in d)
    t = max(0.0, min(1.0, sum((q - x) * v for q, x, v in zip(p, a, d)) / ln)) if ln else 0.0
    return [x + t * v for x, v in zip(a, d)]


def add_round(doc: Any, body: str, radius_mm: float, parallel_to: str | None = None,
              within_bbox_mm: dict | None = None, dry_run: bool = True, near_mm: list[list[float]] | None = None,
              sharp: bool = False) -> dict:
    from . import dome                                        # it builds on this module
    _require_sync(doc)
    if not (parallel_to or within_bbox_mm or near_mm or sharp):
        raise ValueError("Give at least one selector: near, sharp, parallel_to and/or within_bbox_mm.")
    if near_mm and (parallel_to or within_bbox_mm or sharp):
        raise ValueError("near picks the edges by itself; don't combine it with sharp, parallel_to or a box.")
    if radius_mm <= 0:
        raise ValueError("radius must be > 0")
    found = edges_near(doc, body, near_mm) if near_mm else find_edges(doc, body, parallel_to, within_bbox_mm)
    if sharp:
        found = [x for x in found if (safe(lambda x=x: dome._turn(x[0])) or 0.0) > 3]
    result = {"document": doc.FullName, "body": body, "radius_mm": radius_mm, "edge_count": len(found),
              "edges": [d for _, d in found]}
    if dry_run:
        result["dry_run"] = True
        result["note"] = "Nothing changed. Call again with dry_run=false to round these edges."
        return result
    if not found:
        raise ValueError("No edges matched the selectors; nothing to round.")
    before = _bodies_snapshot(doc)
    edges = [e for e, _ in found]
    if sharp:
        lines = [_edge_line(e) for e in edges]
        lost, _ = dome.round_edges(doc, body, [(radius_mm, ln, f"the edge at {[round(v, 1) for v in ln[len(ln) // 2]]}") for ln in lines])
        if len(lost) == len(edges):
            raise RuntimeError(f"Solid Edge refused a radius of {radius_mm:g} mm on all {len(edges)} edges: try a smaller one.")
        result.update({"check": "LOOK" if lost else "ok"}, **({"problems": [f"still sharp: {x} mm" for x in lost]} if lost else {}))
    else:
        # Verified: one edge per set, one radius per set ([[all edges]] as ONE set rounds only the first edge).
        _model_named(doc, body).Rounds.Add(len(edges), edges, [mm_to_m(radius_mm)] * len(edges))
    result.update({"dry_run": False, "changes": _changes(before, _bodies_snapshot(doc)),
                   "body_after": _body_info(_model_named(doc, body))})
    return result
