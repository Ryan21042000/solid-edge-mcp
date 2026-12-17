"""Drawing views round 2 (2026-12-09, spec dev/docs/specs/2026-12-09-drawing-views-design.md): find a view, the
outline of its visible bodies, per-view body visibility, target sheets; section / detail / component views.
Runs on the COM worker thread, returns plain data. API facts: gotchas G58.

Coordinates: a view's own 2D space is FULL SIZE (metres, `GetRange2d` of its members); `ViewToSheet` maps it to
the sheet (metres). Positions the tools take are model mm measured from the left / bottom of the outline of the
VISIBLE bodies in the view.
"""
from __future__ import annotations

from typing import Any

from ..core.util import enum_name, items, safe
from . import draft_layout as L

Box = L.Box
_WORKING = 0       # SheetSectionTypeConstants igWorkingSection
_PART = 1          # ModelMember ComponentType of the part itself
_BODY = 7          # ModelMember ComponentType of a design body
_PRINCIPAL = 1     # DrawingViewTypeConstants igPrincipleView
UNITS = {"mm": 1.0, "in": 25.4}


def unit_factor(units: str | None) -> float:
    f = UNITS.get((units or "mm").lower())
    if f is None:
        raise ValueError(f"units must be 'mm' or 'in', got {units!r}.")
    return f


# ---- sheets / views ---------------------------------------------------------------------------------------------
def _working(doc: Any) -> list[Any]:
    return [sh for sh in items(doc.Sheets) if safe(lambda: int(sh.SectionType)) == _WORKING]


def _orientation_word(v: Any) -> str | None:
    o = safe(lambda: v.ViewOrientation())
    if not o:
        return None
    name = enum_name("ViewOrientationConstants", o[-1]) or ""
    name = name[2:] if name.startswith("ig") else name
    return name[:-4].lower() if name.endswith("View") else name.lower()


def find_view(doc: Any, view: str, sheet: str | None = None) -> tuple[Any, Any]:
    """(sheet, view) for a view NAME, or an orientation word ("front", "top" ...) unique on one sheet. `sheet` limits
    the search to that working sheet; else the active sheet first, then every working sheet."""
    want = (view or "").strip()
    if not want:
        raise ValueError("Name the view: its name (get_draft_info) or 'front' / 'top' / 'right' ...")
    sheets = _working(doc)
    if sheet:
        sheets = [s for s in sheets if (safe(lambda: s.Name) or "").lower() == sheet.strip().lower()]
        if not sheets:
            raise ValueError(f"No working sheet named '{sheet}'. Working sheets: {[s.Name for s in _working(doc)]}")
    else:
        active = safe(lambda: doc.ActiveSheet.Name)
        sheets.sort(key=lambda s: safe(lambda: s.Name) != active)
    for sh in sheets:
        for v in items(sh.DrawingViews):
            if (safe(lambda: v.Name) or "").lower() == want.lower():
                return sh, v
    for sh in sheets:
        hits = [v for v in items(sh.DrawingViews) if _orientation_word(v) == want.lower()]
        main = [v for v in hits if safe(lambda: int(v.DrawingViewType)) == _PRINCIPAL]
        if len(hits) > 1 and len(main) == 1:   # a detail / section of the front is "front" too: the main view wins
            hits = main
        if len(hits) == 1:
            return sh, hits[0]
        if len(hits) > 1:
            raise ValueError(f"Several '{want}' views on sheet '{sh.Name}': {[v.Name for v in hits]}. Pass the name.")
    names = {s.Name: [v.Name for v in items(s.DrawingViews)] for s in sheets}
    raise ValueError(f"No view '{want}'. Views by sheet: {names}")


def target_sheet(doc: Any, name: str | None, source: Any) -> Any:
    """The working sheet named `name` (None / the source's name -> `source`); a new name adds a working sheet after
    the last one with the source sheet's background. Background / internal sheet names are refused."""
    if not name or name.strip().lower() == (safe(lambda: source.Name) or "").lower():
        return source
    want = name.strip().lower()
    for sh in items(doc.Sheets):
        if (safe(lambda: sh.Name) or "").lower() == want:
            if safe(lambda: int(sh.SectionType)) != _WORKING:
                raise ValueError(f"'{name}' is a background / internal sheet, not a working sheet.")
            return sh
    last = _working(doc)[-1]
    new = doc.Sheets.AddSheet(name.strip(), _WORKING, None, last)
    bg = safe(lambda: source.Background)
    if bg is not None:
        new.Background = bg
    su, nu = source.SheetSetup, new.SheetSetup   # a new sheet starts at a default paper size (A2 seen, G58)
    nu.SheetSizeOption = su.SheetSizeOption
    nu.SheetWidth, nu.SheetHeight = su.SheetWidth, su.SheetHeight
    return new


# ---- bodies / outline -------------------------------------------------------------------------------------------
def body_members(v: Any) -> dict[str, Any]:
    """Design bodies of the view's part, by name (construction bodies / planes left out)."""
    out: dict[str, Any] = {}
    for top in items(v.ModelMembers):
        if safe(lambda: int(top.ComponentType)) != _PART:
            continue
        for m in items(top.ModelMembers):
            if safe(lambda: int(m.ComponentType)) == _BODY:
                out[str(m.ComponentName)] = m
    return out


def visible_outline_view(v: Any) -> Box:
    """Outline of the shown bodies in the view's own 2D space (metres, full size)."""
    boxes = [safe(lambda: m.GetRange2d()) for m in body_members(v).values() if safe(lambda: bool(m.DisplayPart))]
    boxes = [b for b in boxes if b]
    if not boxes:   # no body ranges (e.g. a detail view): the view's sheet box without its border
        r = v.Range()
        e = L.BORDER / 2 / 1000
        p, q = v.SheetToView(r[0] + e, r[1] + e), v.SheetToView(r[2] - e, r[3] - e)
        return (min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1]))
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def visible_outline_mm(v: Any) -> Box:
    """Outline of the shown bodies on the sheet (mm)."""
    x0, y0, x1, y1 = visible_outline_view(v)
    a, b = v.ViewToSheet(x0, y0), v.ViewToSheet(x1, y1)
    return (min(a[0], b[0]) * 1000, min(a[1], b[1]) * 1000, max(a[0], b[0]) * 1000, max(a[1], b[1]) * 1000)


def model_to_sheet(v: Any, xy_mm: tuple[float, float]) -> tuple[float, float]:
    """Sheet mm of a point given in model mm from the left / bottom of the visible outline."""
    x0, y0, _, _ = visible_outline_view(v)
    p = v.ViewToSheet(x0 + xy_mm[0] / 1000, y0 + xy_mm[1] / 1000)
    return (p[0] * 1000, p[1] * 1000)


def outline_size_mm(v: Any) -> tuple[float, float]:
    x0, y0, x1, y1 = visible_outline_view(v)
    return ((x1 - x0) * 1000, (y1 - y0) * 1000)


def set_bodies(v: Any, show: list[str] | None = None, hide: list[str] | None = None,
               only: list[str] | None = None) -> dict:
    """Show / hide bodies in ONE view (the part is not touched), then Update."""
    if not (show or hide or only):
        raise ValueError("Give only=[...] (show these, hide the rest), show=[...] and / or hide=[...].")
    bodies = body_members(v)
    unknown = [n for n in (show or []) + (hide or []) + (only or []) if n not in bodies]
    if unknown:
        raise ValueError(f"Not a body of this view's part: {unknown}. Bodies: {sorted(bodies)}")
    want = {n: bool(safe(lambda: m.DisplayPart)) for n, m in bodies.items()}
    if only:
        want = {n: n in only for n in bodies}
    for n in show or []:
        want[n] = True
    for n in hide or []:
        want[n] = False
    if not any(want.values()):
        raise ValueError("That would hide every body in the view.")
    for n, m in bodies.items():
        if bool(safe(lambda: m.DisplayPart)) != want[n]:
            m.DisplayPart = want[n]
    v.Update()
    return {"view": str(v.Name), "shown": sorted(n for n, s in want.items() if s),
            "hidden": sorted(n for n, s in want.items() if not s)}


# ---- making room and placing a new view -------------------------------------------------------------------------
_RESCALABLE_TYPES = {1, 3, 4, 8, 9}   # principal, auxiliary, section, revolved section, broken (not iso / detail)


def rescalable(v: Any) -> bool:
    """Main model views that shrink together (orthographic part views and sections); details and pictorial views
    keep their own scale and only slide."""
    if safe(lambda: int(v.DrawingViewType)) not in _RESCALABLE_TYPES:
        return False
    o = safe(lambda: v.ViewOrientation())
    return not o or not (6 < int(o[-1]) < 100)


def _box(v: Any) -> Box:
    r = v.Range()
    return (r[0] * 1000, r[1] * 1000, r[2] * 1000, r[3] * 1000)


def _center_on(v: Any, cx_mm: float, cy_mm: float) -> None:
    ox, oy = v.GetOrigin()
    r = v.Range()
    v.SetOrigin(ox + cx_mm / 1000 - (r[0] + r[2]) / 2, oy + cy_mm / 1000 - (r[1] + r[3]) / 2)


def _restore(views: dict[str, Any], before: dict) -> None:
    for _ in range(2):   # twice, like the moves: a parent view can drag its folded views
        for n, (o, s, _) in before.items():
            safe(lambda: setattr(views[n], "ScaleFactor", s))
            safe(lambda: views[n].SetOrigin(*o))


def apply_moves(views: dict[str, Any], moves: dict[str, tuple[Box, float]], undo: list | None = None) -> list[dict]:
    """Rescale (factor) and move each view so its box lands on the planned box. All or nothing: if any step fails,
    every view touched so far gets its old origin and scale back, then the error is raised. `undo` (a list) gets a
    callable that puts them back later, for a failure after this step."""
    before = {n: (views[n].GetOrigin(), float(views[n].ScaleFactor), _box(views[n])) for n in moves}
    if undo is not None:
        undo.append(lambda: _restore(views, before))
    try:
        for n, (_, f) in moves.items():
            if abs(f - 1.0) > 1e-9:
                views[n].ScaleFactor = before[n][1] * f
        for _ in range(2):   # twice: moving a parent view can drag the views folded from it
            for n, (b, _) in moves.items():
                _center_on(views[n], (b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
    except Exception:
        _restore(views, before)
        raise
    return [{"view": n, "from_box_mm": [round(x, 1) for x in before[n][2]],
             "to_box_mm": [round(x, 1) for x in _box(views[n])],
             **({"scale_from": L.scale_text(before[n][1]), "scale_to": L.scale_text(float(views[n].ScaleFactor))}
                if abs(f - 1.0) > 1e-9 else {})}
            for n, (_, f) in moves.items()]


def place_new_view(sh: Any, new: Any, near_mm: tuple[float, float], place_mm: list[float] | None = None,
                   align_to: Any = None, axis: str | None = None) -> dict:
    """Put a just-created view in free room on its sheet, sliding / shrinking the other views first if needed.
    Raises ValueError (nothing moved) when there's no room even at half scale. align_to / axis: the new view is
    aligned to that view on that axis ("y" = same height, a section from a vertical cut): it keeps that line,
    since moving across it drags the source (live 2026-12-09). Any view that still moved unplanned is reported."""
    from .draft import sheet_area
    others = {str(v.Name): v for v in items(sh.DrawingViews) if str(v.Name) != str(new.Name)}
    start = {n: _box(v) for n, v in others.items()}
    if place_mm:
        if len(place_mm) != 2:
            raise ValueError("place_mm = [x, y], the view's centre on the sheet in mm.")
        _center_on(new, float(place_mm[0]), float(place_mm[1]))
        return {"moved": _dragged(others, start, [])}
    nb = _box(new)
    size = (nb[2] - nb[0], nb[3] - nb[1])
    lock = None
    if align_to is not None and axis in ("x", "y") and str(align_to.Name) in others:
        ab = start[str(align_to.Name)]
        i = 0 if axis == "x" else 1
        lock = (axis, str(align_to.Name), (nb[i] + nb[i + 2]) / 2 - (ab[i] + ab[i + 2]) / 2)
    area = sheet_area(sh)
    main = [float(v.ScaleFactor) for v in others.values() if rescalable(v)]
    plan = L.plan_room(area, {n: (start[n], rescalable(v)) for n, v in others.items()}, size, near_mm,
                       scale=max(main) if main else None, lock=lock)
    if plan is None:
        raise ValueError(f"No room for a {size[0]:.0f} x {size[1]:.0f} mm view on sheet '{sh.Name}', not even with "
                         "the other views moved and shrunk to half scale. Use another sheet (target_sheet) or a "
                         "smaller scale.")
    undo: list = []
    moved = apply_moves(others, plan["moves"], undo) if plan["moves"] else []
    try:
        _center_on(new, *plan["center"])
    except Exception:
        for u in undo:
            u()
        raise
    expected = {**start, **{n: b for n, (b, _) in plan["moves"].items()}}
    return {"moved": moved + _dragged(others, expected, moved), "shrink": plan["shrink"], "undo": undo,
            **_dims_under(sh, new)}


def _dragged(others: dict[str, Any], expected: dict[str, Box], moved: list[dict]) -> list[dict]:
    """Views that moved although the plan didn't move them there (e.g. dragged by an aligned view): reported."""
    out = []
    for n, v in others.items():
        b = safe(lambda: _box(v))
        e = expected.get(n)
        if b and e and max(abs(p - q) for p, q in zip(b, e)) > 0.5:
            out.append({"view": n, "from_box_mm": [round(x, 1) for x in e], "to_box_mm": [round(x, 1) for x in b],
                        "note": "moved with the new view (aligned to it)"})
    planned = {m["view"] for m in moved}
    return [m for m in out if m["view"] not in planned]


def _dims_under(sh: Any, v: Any) -> dict:
    """Dimensions on the sheet whose box overlaps the view's box (e.g. a view's dimensions after it shrank / moved
    next to the new view): reported, never changed."""
    vb = _box(v)
    dims = safe(lambda: sh.Dimensions)
    hits = []
    for d in items(dims) if dims is not None else []:
        r = safe(lambda: d.Range())
        if r and L.boxes_overlap(vb, tuple(x * 1000 for x in r[:4])):
            hits.append(str(safe(lambda: d.Name) or safe(lambda: d.Value)))
    return {"dimensions_under_new_view": hits} if hits else {}


# ---- results ----------------------------------------------------------------------------------------------------
def _result(doc: Any, sh: Any, v: Any, placed: dict, **extra: Any) -> dict:
    placed = {k: v for k, v in placed.items() if k != "undo"}
    return {"draft": str(doc.Name) if not safe(lambda: doc.Path) else doc.FullName, "sheet": str(sh.Name),
            "view": str(v.Name), "caption": safe(lambda: v.CaptionDisplayedTextPrimary) or None,
            "scale": L.scale_text(safe(lambda: float(v.ScaleFactor))),
            "box_mm": [round(x, 1) for x in _box(v)],
            "outline_mm": [round(x, 1) for x in safe(lambda: outline_size_mm(v), (0.0, 0.0))],
            "moved": placed.get("moved", []), **{k: v for k, v in placed.items() if k == "dimensions_under_new_view"},
            **extra}


def delete_cutting_plane(doc: Any, cp: Any) -> None:
    """A CuttingPlane has no Delete (G58): select it alone and delete the selection (the user's selection is
    cleared)."""
    ss = doc.SelectSet
    ss.RemoveAll()
    empty = int(ss.Count) == 0
    if empty:
        ss.Add(cp)
    if not empty or int(ss.Count) != 1:   # never delete anything else the user had selected
        raise RuntimeError("Could not put the cutting plane alone in the selection; nothing deleted.")
    ss.Delete()


def remove_new_cutting_planes(doc: Any, src: Any, keep: int) -> int:
    """Delete the cutting planes added to `src` after the first `keep` ones (re-read each time: references go
    stale when their section view is deleted). Raises if one can't be removed, so no orphan cut line goes
    unnoticed (G58)."""
    removed = 0
    while int(src.CuttingPlanes.Count) > keep:
        n = int(src.CuttingPlanes.Count)
        delete_cutting_plane(doc, src.CuttingPlanes.Item(n))
        if int(src.CuttingPlanes.Count) >= n:
            raise RuntimeError(f"A cut line on view '{getattr(src, 'Name', '?')}' could not be removed.")
        removed += 1
    return removed


def _check_at(v: Any, at: float | None, axis: int, f: float, units: str, what: str) -> float | None:
    """`at` (user units, from the visible outline's left / bottom) -> model mm; refused outside the outline."""
    if at is None:
        return None
    size = outline_size_mm(v)[axis]
    mm = float(at) * f
    if not 0 < mm < size:
        raise ValueError(f"{what} {at:g} {units} is outside the view's outline (0..{size / f:.1f} {units}, "
                         "measured from its left / bottom).")
    return mm


# ---- add_section_view -------------------------------------------------------------------------------------------
_STANDARD_SECTION = 0   # DraftSectionViewType seDraftSectionViewTypeStandard


def add_section(app: Any, doc: Any, view: str, cut: str = "vertical", at: float | None = None, flip: bool = False,
                target_sheet_name: str | None = None, place_mm: list[float] | None = None,
                scale: str | float | None = None, sheet: str | None = None, units: str = "mm") -> dict:
    """Section view through `view`: a cut line across its visible outline, `at` from the left (vertical cut) /
    bottom (horizontal cut), default the middle; placed beside the source or on `target_sheet_name`."""
    from . import draft
    from ..core.safety import quiet_alerts
    f = unit_factor(units)
    if cut not in ("vertical", "horizontal"):
        raise ValueError(f"cut must be 'vertical' or 'horizontal', got {cut!r}.")
    sh, src = find_view(doc, view, sheet)
    at_mm = _check_at(src, at, 0 if cut == "vertical" else 1, f, units, "Cut position")
    new_scale = L.parse_scale(scale) if scale is not None else None
    outline = visible_outline_mm(src)
    k = float(src.ScaleFactor)
    line = L.cut_line(outline, cut, None if at_mm is None else at_mm * k)
    tgt = target_sheet(doc, target_sheet_name, sh)
    shown = [n for n, m in body_members(src).items() if safe(lambda: bool(m.DisplayPart))]
    keep = int(src.CuttingPlanes.Count)
    placed: dict = {}
    with quiet_alerts(app):
        cp = src.CuttingPlanes.Add()
        sv = None
        try:
            cp.Profile.Lines2d.AddBy2Points(*(c / 1000 for c in line))
            if flip:
                side = safe(lambda: int(cp.ViewSide), 1)
                cp.ViewSide = 2 if side == 1 else 1
            sv = cp.CreateView(_STANDARD_SECTION)
            if new_scale:
                sv.ScaleFactor = new_scale
            if tgt is not sh:
                sv.Sheet = tgt
            sv.Update()
            if set(shown) != set(n for n, m in body_members(sv).items() if safe(lambda: bool(m.DisplayPart))):
                set_bodies(sv, only=shown)
            draft.set_hidden_edges(sv, False)
            sb, ob = _box(sv), _box(src)
            if tgt is not sh:
                a = draft.sheet_area(tgt)
                near = ((a[0] + a[2]) / 2, (a[1] + a[3]) / 2)
            elif cut == "vertical":
                near = (ob[2] + L.GAP + (sb[2] - sb[0]) / 2, (ob[1] + ob[3]) / 2)
            else:
                near = ((ob[0] + ob[2]) / 2, ob[3] + L.GAP + (sb[3] - sb[1]) / 2)
            same = tgt is sh
            placed = place_new_view(tgt, sv, near, place_mm, align_to=src if same else None,
                                    axis=("y" if cut == "vertical" else "x") if same else None)
            return _result(doc, tgt, sv, placed, source_view=str(src.Name), source_sheet=str(sh.Name), cut=cut,
                           cut_line_mm=[round(c, 1) for c in line], looking_side=safe(lambda: int(cp.ViewSide)))
        except Exception as e:
            _undo(placed)
            if sv is not None:
                safe(lambda: sv.Delete())
            try:
                remove_new_cutting_planes(doc, src, keep)
            except Exception as e2:   # say so: an orphan cut line is left on the user's view
                raise RuntimeError(f"{e} (and the new cut line could not be removed: {e2})") from e
            raise


def _undo(placed: dict) -> None:
    """Put back views a placement moved (a failure after place_new_view)."""
    for u in placed.get("undo", []):
        safe(u)


# ---- add_detail_view --------------------------------------------------------------------------------------------
DETAIL_ENLARGE = 4.0   # default detail scale = 4x its source view's (my call, spec 2026-12-09)


def detail_scale(source_scale: float, scale: str | float | None) -> float:
    return L.parse_scale(scale) if scale is not None else L.fit_scale(source_scale * DETAIL_ENLARGE)


def add_detail(app: Any, doc: Any, view: str, at: list[float], radius: float, scale: str | float | None = None,
               target_sheet_name: str | None = None, place_mm: list[float] | None = None, sheet: str | None = None,
               units: str = "mm") -> dict:
    """Detail view of a circle on `view`: centre `at` = [x, y] model units from the left / bottom of the visible
    outline, `radius` model units. Placed in free room near the source (other views slide, then shrink, if
    needed) or on `target_sheet_name`."""
    from . import draft
    from ..core.safety import quiet_alerts
    f = unit_factor(units)
    if not at or len(at) != 2:
        raise ValueError("at = [x, y], the detail circle's centre in model units from the view outline's left / bottom.")
    if not radius or float(radius) <= 0:
        raise ValueError(f"radius must be positive, got {radius!r}.")
    sh, src = find_view(doc, view, sheet)
    x_mm = _check_at(src, at[0], 0, f, units, "Detail centre x")
    y_mm = _check_at(src, at[1], 1, f, units, "Detail centre y")
    k = float(src.ScaleFactor)
    s = detail_scale(k, scale)
    cx, cy = model_to_sheet(src, (x_mm, y_mm))
    r = float(radius) * f * k
    tgt = target_sheet(doc, target_sheet_name, sh)
    placed: dict = {}
    with quiet_alerts(app):
        dv = sh.DrawingViews.AddDetailView(src, cx / 1000, cy / 1000, r / 1000, s, cx / 1000, cy / 1000, False)
        try:
            if tgt is not sh:
                dv.Sheet = tgt
            dv.Update()
            draft.set_hidden_edges(dv, False)
            if tgt is not sh:
                a = draft.sheet_area(tgt)
                near = ((a[0] + a[2]) / 2, (a[1] + a[3]) / 2)
            else:
                near = (cx, cy)
            placed = place_new_view(tgt, dv, near, place_mm)
            if scale is None and placed.get("shrink", 1.0) < 1.0:   # the source shrank: default scale follows it
                c = _box(dv)
                dv.ScaleFactor = detail_scale(float(src.ScaleFactor), None)
                _center_on(dv, (c[0] + c[2]) / 2, (c[1] + c[3]) / 2)
            return _result(doc, tgt, dv, placed, source_view=str(src.Name), source_sheet=str(sh.Name),
                           circle_on_source_mm={"center": [round(cx, 1), round(cy, 1)], "radius": round(r, 2)})
        except Exception:
            _undo(placed)
            safe(lambda: dv.Delete())
            raise


# ---- add_component_views ----------------------------------------------------------------------------------------
def add_component(app: Any, doc: Any, bodies: list[str], views: list[str] | None = None,
                  sheet_name: str | None = None, background: str | None = None, scale: str | float | None = None,
                  model: str | None = None) -> dict:
    """A new working sheet with views of the chosen bodies only, laid out and scaled to fit like add_drawing_views
    (sized to those bodies). Body names are checked before the sheet is added."""
    from . import draft
    if not bodies:
        raise ValueError("bodies = the design bodies to show, e.g. ['STONE TOP'].")
    link = draft.pick_link(doc, model, app)
    size = draft._model_size_mm(app, link, bodies)          # refuses unknown bodies, nothing added yet
    bg = None
    if background:
        bg = next((s for s in items(doc.Sheets) if (safe(lambda: s.Name) or "").lower() == background.lower()
                   and safe(lambda: int(s.SectionType)) == 1), None)
        if bg is None:
            raise ValueError(f"No background sheet named '{background}'.")
    name = (sheet_name or bodies[0]).strip()
    if any((safe(lambda: s.Name) or "").lower() == name.lower() for s in items(doc.Sheets)):
        raise ValueError(f"A sheet named '{name}' already exists: pass another sheet_name.")
    new = target_sheet(doc, name, doc.ActiveSheet)
    if bg is not None:
        new.Background = bg
    try:
        out = draft.add_views(app, doc, views or ["top", "front"], scale, model, None, str(new.Name), False,
                              bodies=bodies, size=size)
    except Exception:
        safe(lambda: new.Delete())
        raise
    out.update(new_sheet=str(new.Name), bodies=list(bodies),
               background=safe(lambda: str(new.Background.Name)),
               note="Component views placed; title / number / size callouts are the user's.")
    return out


# ---- add_drawing_view / edit_drawing_view (round 3) -------------------------------------------------------------
ORIENTATIONS = {"top": 1, "right": 2, "left": 3, "front": 4, "bottom": 5, "back": 6, "iso": 9, "dimetric": 17,
                "trimetric": 25}
_PICTORIAL = ("iso", "dimetric", "trimetric")
SHADING = {"off": (False, False), "color": (True, False), "gray": (True, True)}
VIEW_KINDS = ("part", "auxiliary", "detail_rect")


def orientation_code(word: str | None) -> int:
    code = ORIENTATIONS.get((word or "").strip().lower())
    if code is None:
        raise ValueError(f"orientation {word!r} not known; use one of {', '.join(ORIENTATIONS)}.")
    return code


def shading_flags(word: str) -> tuple[bool, bool]:
    """'off' / 'color' / 'gray' -> (Shading, ShadingGrayscale)."""
    flags = SHADING.get((word or "").strip().lower())
    if flags is None:
        raise ValueError(f"shading {word!r} not known; use {' / '.join(SHADING)}.")
    return flags


def check_add_args(kind: str, view: str | None, orientation: str | None, edge: dict | None,
                   rect: list[float] | None) -> None:
    if kind not in VIEW_KINDS:
        raise ValueError(f"kind {kind!r} not known; use {' / '.join(VIEW_KINDS)}.")
    if kind == "part":
        orientation_code(orientation)
        return
    if not view:
        raise ValueError(f"kind '{kind}' needs view = the source view (its name or 'front' / 'top' ...).")
    if kind == "auxiliary" and not edge:
        raise ValueError("kind 'auxiliary' needs edge = the fold edge: {\"body\": <name>, \"side\": \"top\"} or "
                         "{\"at\": [x, y]} (model units in the source view).")
    if kind == "detail_rect":
        if not rect or len(rect) != 4 or not (float(rect[0]) < float(rect[2]) and float(rect[1]) < float(rect[3])):
            raise ValueError("kind 'detail_rect' needs rect = [x0, y0, x1, y1] with x0 < x1 and y0 < y1 (model units "
                             "from the source view's outline left / bottom).")


def check_edit_args(delete: bool = False, **changes: Any) -> None:
    given = [k for k, v in changes.items() if v is not None]
    if delete and given:
        raise ValueError(f"delete=true removes the view: don't combine it with other changes ({', '.join(given)}).")
    if not delete and not given:
        raise ValueError("nothing to change: give scale, shading, caption, show_caption, lock, hidden_edges, "
                         "to_sheet or delete=true.")


def _area_center(sh: Any) -> tuple[float, float]:
    from .draft import sheet_area
    a = sheet_area(sh)
    return ((a[0] + a[2]) / 2, (a[1] + a[3]) / 2)


def _main_scale(sh: Any) -> float | None:
    s = [float(v.ScaleFactor) for v in items(sh.DrawingViews) if rescalable(v)]
    return max(s) if s else None


def _add_part_view(app: Any, doc: Any, orientation: str, scale: Any, model: str | None, sheet: str | None,
                   place_mm: list[float] | None) -> dict:
    from . import draft
    from ..core.safety import quiet_alerts
    code = orientation_code(orientation)
    sh = draft._sheet(doc, sheet)
    k = L.parse_scale(scale) if scale is not None else _main_scale(sh)
    if k is None:
        raise ValueError(f"Sheet '{sh.Name}' has no views to take a scale from: pass scale (e.g. '1:10').")
    link = draft.pick_link(doc, model, app)
    cx, cy = _area_center(sh)
    placed: dict = {}
    with quiet_alerts(app):
        v = sh.DrawingViews.AddPartView(link, code, k, cx / 1000, cy / 1000, 0)
        try:
            pictorial = orientation.strip().lower() in _PICTORIAL
            if pictorial:
                v.Shading = True
            draft.set_hidden_edges(v, False)
            placed = place_new_view(sh, v, (cx, cy), place_mm)
            return _result(doc, sh, v, placed, kind="part", orientation=orientation.strip().lower(),
                           shaded=pictorial)
        except Exception:
            _undo(placed)
            safe(lambda: v.Delete())
            raise


def _add_auxiliary(app: Any, doc: Any, view: str, edge: dict, sheet: str | None, place_mm: list[float] | None,
                   units: str) -> dict:
    from . import draft
    from .draft_edges import pick_edge, report
    from ..core.safety import quiet_alerts
    sh, src = find_view(doc, view, sheet)
    _, info = pick_edge(src, edge, units)
    if info.get("kind") != "line":
        raise ValueError(f"An auxiliary view folds from a straight edge; the pick found a {info.get('kind')}.")
    (x1, y1), (x2, y2) = info["sheet_start_mm"], info["sheet_end_mm"]
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    b = _box(src)
    nx, ny = -(y2 - y1), x2 - x1                      # normal of the edge, pointing away from the view's centre
    n = (nx * nx + ny * ny) ** 0.5 or 1.0
    nx, ny = nx / n, ny / n
    if nx * ((b[0] + b[2]) / 2 - mx) + ny * ((b[1] + b[3]) / 2 - my) > 0:
        nx, ny = -nx, -ny
    px, py = mx + nx * 3 * L.GAP, my + ny * 3 * L.GAP
    placed: dict = {}
    with quiet_alerts(app):
        v = sh.DrawingViews.AddByAuxiliaryFold(src, x1 / 1000, y1 / 1000, x2 / 1000, y2 / 1000, px / 1000, py / 1000)
        try:
            draft.set_hidden_edges(v, False)
            placed = place_new_view(sh, v, (px, py), place_mm)
            return _result(doc, sh, v, placed, kind="auxiliary", source_view=str(src.Name), fold_edge=report(info))
        except Exception:
            _undo(placed)
            safe(lambda: v.Delete())
            raise


def _add_detail_rect(app: Any, doc: Any, view: str, rect: list[float], scale: Any, sheet: str | None,
                     place_mm: list[float] | None, units: str) -> dict:
    from . import draft
    from ..core.safety import quiet_alerts
    f = unit_factor(units)
    sh, src = find_view(doc, view, sheet)
    x0 = _check_at(src, rect[0], 0, f, units, "rect x0") if float(rect[0]) > 0 else 0.0
    y0 = _check_at(src, rect[1], 1, f, units, "rect y0") if float(rect[1]) > 0 else 0.0
    w, h = outline_size_mm(src)
    x1, y1 = min(float(rect[2]) * f, w), min(float(rect[3]) * f, h)
    p, q = model_to_sheet(src, (x0, y0)), model_to_sheet(src, (x1, y1))
    cx, cy = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
    r = ((q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2) ** 0.5 / 2
    s = detail_scale(float(src.ScaleFactor), scale)
    keep = int(src.DetailEnvelopes.Count)
    placed: dict = {}
    with quiet_alerts(app):
        det = sh.DrawingViews.AddDetailView(src, cx / 1000, cy / 1000, r / 1000, s, cx / 1000, cy / 1000, False)
        try:
            prof = src.DetailEnvelopes.Item(keep + 1).Profile
            prof.BeginEdit()
            prof.Circles2d.Item(1).Delete()
            a, b, c, d = p[0] / 1000, p[1] / 1000, q[0] / 1000, q[1] / 1000
            for seg in ((a, b, c, b), (c, b, c, d), (c, d, a, d), (a, d, a, b)):
                prof.Lines2d.AddBy2Points(*seg)
            prof.Validate()
            prof.EndEdit()
            det.Update()
            draft.set_hidden_edges(det, False)
            placed = place_new_view(sh, det, (cx, cy), place_mm)
            return _result(doc, sh, det, placed, kind="detail_rect", source_view=str(src.Name),
                           rect_on_source_mm=[round(v, 1) for v in (p[0], p[1], q[0], q[1])])
        except Exception:
            _undo(placed)
            safe(lambda: det.Delete())
            raise


def add_view(app: Any, doc: Any, kind: str, view: str | None = None, orientation: str | None = None,
             scale: str | float | None = None, edge: dict | None = None, rect: list[float] | None = None,
             place_mm: list[float] | None = None, sheet: str | None = None, units: str = "mm",
             model: str | None = None) -> dict:
    """One new view: a part view in any orientation, an auxiliary view folded from an edge, or a rectangular
    detail. Placed in free room (other views slide / shrink, reported) or at place_mm."""
    check_add_args(kind, view, orientation, edge, rect)
    unit_factor(units)
    if kind == "part":
        return _add_part_view(app, doc, orientation, scale, model, sheet, place_mm)
    if kind == "auxiliary":
        return _add_auxiliary(app, doc, view, edge, sheet, place_mm, units)
    return _add_detail_rect(app, doc, view, rect, scale, sheet, place_mm, units)


def edit_view(app: Any, doc: Any, view: str, scale: str | float | None = None, shading: str | None = None,
              caption: str | None = None, show_caption: bool | None = None, lock: bool | None = None,
              hidden_edges: bool | None = None, to_sheet: str | None = None, delete: bool = False,
              sheet: str | None = None) -> dict:
    """Change one view's scale / shading / caption / lock / hidden edges, move it to another sheet, or delete it."""
    from . import draft
    from ..core.safety import quiet_alerts
    check_edit_args(delete, scale=scale, shading=shading, caption=caption, show_caption=show_caption, lock=lock,
                    hidden_edges=hidden_edges, to_sheet=to_sheet)
    flags = shading_flags(shading) if shading is not None else None
    k = L.parse_scale(scale) if scale is not None else None
    sh, v = find_view(doc, view, sheet)
    name = str(v.Name)
    if delete:
        before = {str(x.Name) for s in _working(doc) for x in items(s.DrawingViews)}
        with quiet_alerts(app):
            v.Delete()
        after = {str(x.Name) for s in _working(doc) for x in items(s.DrawingViews)}
        gone = sorted(before - after - {name})
        return {"view": name, "sheet": str(sh.Name), "deleted": True,
                **({"also_deleted": gone, "note": "Views made from it (details) went with it."} if gone else {})}
    if k is not None and not rescalable(v):
        raise ValueError(f"View '{name}' takes its scale from its parent (pictorial / detail scale is set on it "
                         "only when it is a principal, auxiliary or section view).")
    changed: dict = {}
    with quiet_alerts(app):
        if k is not None:
            v.ScaleFactor = k
            changed["scale"] = L.scale_text(float(v.ScaleFactor))
        if flags is not None:
            v.Shading = flags[0]
            if flags[0]:
                v.ShadingGrayscale = flags[1]
            changed["shading"] = shading.strip().lower()
        if caption is not None:
            v.CaptionDefinitionTextPrimary = caption
            changed["caption"] = safe(lambda: v.CaptionDisplayedTextPrimary)
        if show_caption is not None:
            v.DisplayCaption = bool(show_caption)
            changed["show_caption"] = bool(show_caption)
        if lock is not None:
            v.LockView = bool(lock)
            changed["lock"] = bool(lock)
        if hidden_edges is not None:
            draft.set_hidden_edges(v, bool(hidden_edges))
            changed["hidden_edges"] = bool(hidden_edges)
        tgt = sh
        if to_sheet is not None:
            existed = any((safe(lambda: s.Name) or "").lower() == to_sheet.strip().lower() for s in items(doc.Sheets))
            origin = v.GetOrigin()
            tgt = target_sheet(doc, to_sheet, sh)
            if tgt is not sh:
                try:
                    v.Sheet = tgt
                    placed = place_new_view(tgt, v, _area_center(tgt))
                except Exception:   # put the view back; a sheet made for it goes again (R4)
                    safe(lambda: setattr(v, "Sheet", sh))
                    safe(lambda: v.SetOrigin(*origin[:2]))
                    if not existed:
                        safe(lambda: tgt.Delete())
                    raise
                changed["to_sheet"] = str(tgt.Name)
                changed["moved"] = placed.get("moved", [])
        if flags is not None or caption is not None:
            safe(lambda: v.Update())
    return {"view": name, "sheet": str(tgt.Name), "changed": changed, "box_mm": [round(x, 1) for x in _box(v)]}
