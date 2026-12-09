# Drawing views, round 2: sections, details, component pages (design, 2026-12-09)

Company names are placeholders (PARTNO, CompanyDraft); real names in `dev/local/company.md`.

## Intent
Placing views is the user's biggest time sink when making a drawing set: the 3 standard views (done in 0.13 /
0.14), then SECTION and DETAIL views, then a page for each component that ships separately. These tools place
those views "by numbers" so the user's Design Engineer `drawings` skill (written later, sub-project 3) can lay out
a set like the user's own. WHERE to cut and WHAT to detail has no fixed rule: the tools take explicit positions;
the skill learns the choices through projects.

Reference set (user's, structure only): sheet 1 MAIN VIEWS = top / front / right + dims, shaded views, a detail
view, the section cut line A-A; sheet 2 = Section A-A + a detail of it; component page = one body only
(top + front + Section C-C). Components (e.g. the stone top) are BODIES of the same multi-body part.

## Goals
- `add_section_view`: a section through an existing view, at a given position, looking a given way, on the same
  sheet or another sheet.
- `add_detail_view`: an enlarged detail of an area of an existing view; finds room for it on the sheet, moving
  the existing views if it must (user 2026-12-09: slide views over first, shrink them only if it still doesn't fit).
- `add_component_views`: a new sheet with views of chosen bodies only.
- `set_view_bodies`: show / hide bodies in one existing view (the part is not touched).

## Non-goals / anti-goals
- No title-block properties, callouts, notes, tables (sub-project 2, "information").
- No check_drawing (later, with a check-drawing skill); no mirrored right-unit view (user: "not now").
- No hand dimensions / labels on sections, no edge legend.
- No rule for where to cut or what to detail in the server (generic server; that lives in the DE skill).
- Never save, check in / out or revise a draft. Never change the part (body hiding is per view; option A, a
  display configuration written into the part, was NOT needed - spike G58).
- Anti-goal: rearranging the user's views when there was room. Views move only when the new detail cannot fit,
  and every move is reported.

## Approaches (user picked A, 2026-12-09)
- **A (picked): one tool per job** (the four above). Same shape as new_drawing / add_drawing_views /
  add_drawing_dimensions; one clear job per call, easy for the skill to chain.
- B: one `add_drawing_view(kind=...)` tool: fewer tools, but many arguments only valid for some kinds.
- C: one "build the drawing set" call from a steps file: fastest once the skill has rules, but premature (where
  to cut is learned per project). Could sit on top of A later.

## Safety
Same rules as add_drawing_views: writes go to drafts new_drawing made, never-saved drafts, offline scratch drafts,
and ONLINE a saved checked-out Teamcenter draft under the allow_editing grant. View `Update()` / `Delete()` /
`SetOrigin` / scale changes are writes and run only on those drafts. Each tool is a new POLICY action (online +
offline) and logs to actions.log. The linked part is only read.

## Common arguments and conventions
- `draft`: the drawing (name or path), required, like the other drawing tools.
- `view`: an existing view on the sheet, by NAME (as get_draft_info lists it, e.g. "DrawingView 19573") or by
  ORIENTATION word "front" / "top" / "right" / "back" / "left" / "bottom" when exactly one view on the sheet has
  it (ambiguous -> error listing the candidates). Section / detail views can be the `view` too (a detail of a
  section, as on the user's sheet 2). `sheet`: where to look for `view` (default: the active sheet; else the
  sheet holding a view of that name).
- Positions are MODEL millimetres as seen in the view, measured from the left / bottom of the outline of the
  VISIBLE bodies in that view (my call: on a component page that is the component itself, which is what the skill
  measures). `units` "mm" / "in" like the part tools.
- `target_sheet` (sections and details): an existing working sheet by name (the user's template already has an
  empty "SECTION VIEWS" sheet); a name that doesn't exist yet -> a new working sheet is added after the last one,
  with the source sheet's background (my call: no separate add_sheet tool).
- Every result: the new view's name, caption (e.g. "SECTION A-A", "DETAIL B"), sheet, scale text ("1:10"), box on
  the sheet (mm), plus `moved` (views moved / rescaled, with old and new box / scale) where relevant.

## add_section_view(draft, view, cut="vertical", at=None, flip=False, target_sheet=None, place_mm=None, scale=None, units="mm")
- Cut line: `cut` = "vertical" or "horizontal" across the source view's outline (with a few mm overhang); `at` =
  position from the left (vertical) / bottom (horizontal) of the part's outline in that view; default = the middle.
- API (G58): `view.CuttingPlanes.Add()` -> `Profile.Lines2d.AddBy2Points` (sheet metres) -> `CreateView(0)` ->
  `SetOrigin` + `Update`. Caption letters are automatic.
- `flip=True` reverses the looking direction (`CuttingPlane.ViewSide`; values to confirm live).
- Placement: same sheet by default, beside the source on the side it looks from (third-angle sense: a vertical
  cut looking left sits to the right of the source), at the source's scale, in free space (same room-finding as
  details, below; my call: ONE shared room-finding + slide + shrink step for both tools). `target_sheet` (see
  conventions): placed in that sheet's free area (title block / tables / views avoided, like add_drawing_views). `place_mm=[x, y]` = centre on the
  sheet, overrides. `scale` overrides the scale ("1:8" / 0.125).
- UNKNOWN, verify first: getting the section view onto ANOTHER sheet. Try in order: a sheet argument/property on
  the view, `Cut` + `Paste` into the target sheet (clipboard: allowed only if it leaves the user's clipboard as it
  was - else not used), any `MoveToSheet`-style method in the type library. If none works: section on the source
  sheet and the tool says so (`target_sheet` refused with the reason) - bring back to the user.
- Hatch / edges: as the template sets them, except hidden edges off (same `set_hidden_edges` as 0.14). Bodies
  hidden in the source view are hidden in the section too (verify; set them if not inherited).

## add_detail_view(draft, view, at, radius, scale=None, target_sheet=None, place_mm=None, sheet=None, units="mm")
- `at` = [x, y] centre of the detail circle (model mm in the view, as above); `radius` = circle radius in model
  mm. `scale` = the detail's scale ("1:2"); default (my call) = 4x the source view's scale, rounded like
  add_drawing_views' scales.
- API (G58): `DrawingViews.AddDetailView(From, x1, y1, Radius, Scale, x2, y2, False)` (sheet metres, the radius
  on the SOURCE view = model radius x source scale), then `Update` (it reads 0 edges before one).
- Placement (`place_mm` overrides): the free area of the sheet (as add_drawing_views computes it) minus every
  view box, table and text box. Pick the free spot nearest the source view that holds the detail's box.
- Making room (user 2026-12-09: "2 first, then shrink if it still doesn't fit"):
  1. SLIDE: move the existing views (keeping their relative layout, fold alignment and gaps >= 25 mm) toward the
     side of the area away from the largest free strip, so free strips merge into one; retry the placement.
  2. SHRINK: if it still doesn't fit, reduce the scale of the sheet's main model views (part views and the views
     folded from them; the shaded views their own way, as add_drawing_views) one rounded step at a time
     (`fit_scale` steps) and re-lay them out, until the detail fits or the views would drop below half their
     scale -> error naming the space needed (the skill can then pass `target_sheet`).
  - PLAN FIRST (my call): the whole slide / shrink plan is worked out before any view is touched. If it can't make
    room, NOTHING on the sheet changes. If a live step fails partway, the views already moved are put back to
    their old origin / scale before the error is returned.
  - What moves together (my call): the main model views and the sections of them on that sheet slide AND rescale
    as one group (sections keep their source's scale); details and shaded views only slide (their scale is their
    own). The new detail's default scale is computed from the source's scale AFTER any shrink.
  - Moved views carry their dimensions / annotations along (verify live: dimensions attached to view edges should
    follow `SetOrigin`; on a scale change check their values are still correct and report any whose text overlaps
    a view).
  - The result lists every move / rescale.

## add_component_views(draft, bodies, views=["top", "front"], sheet_name=None, background=None, scale=None, model=None)
- Adds a NEW working sheet (`sheet_name`, default = the first body's name) after the last working sheet, with the
  background sheet `background` (default: the active sheet's background).
- Places the views like add_drawing_views (same layout, fit-to-page scale) but sized to the CHOSEN bodies' box,
  then hides every other design body in each view (`DisplayPart = False`, G58). Views from "top", "front",
  "right", "dimetric".
- Callouts / typed number, size and description on that page = sub-project 2. A section of the component =
  add_section_view on that page's view afterwards.
- `bodies` must name design bodies of the linked part (error lists the names).

## set_view_bodies(draft, view, show=None, hide=None, only=None, sheet=None)
- Per-view body visibility on an existing view (`only` = show these, hide the rest). Construction bodies /
  reference planes untouched. Returns the shown / hidden body list and the view's new box. Hidden edges stay as set.

## Shared code
- `se/draft.py`: view lookup by name / orientation, model-mm <-> sheet-mm mapping of a view (outline from the
  view's 2D edges, not `Range()` with its ~6.35 mm border), body members of a view.
- `se/draft_layout.py`: free-spot search, slide and shrink planning (pure maths, unit tested).
- New `se/draft_views.py` for the four operations if draft.py grows past ~450 lines (builder's call).
- get_draft_info: add each view's cutting planes / detail envelopes (caption, source view) so the skill can read
  back what exists. Read-only, no Update.

## Testing
- Unit (no Solid Edge): cut-position mapping, free-spot search, slide plan, shrink steps, argument errors, the
  generic-text guard.
- Live (user 2026-12-09: test on the OPEN document): `tests/live/live_drawing_views.py` on the open saved,
  checked-out draft of PARTNO: every view / sheet it adds is deleted at the end (like the spike); views it moved
  are put back to their old origin / scale. Never saved. A run reports the draft still dirty (G58). The
  make-room path runs on a throwaway sheet the test adds (a copy of the main views), never by moving the user's
  real views.

## Left to the builder
- Exact `ViewSide` values, a section / detail on another sheet (see UNKNOWN), detail envelope style (circle), whether body
  hiding and hidden-edge settings carry to section / detail views, dimension behaviour when views move / rescale.
- Tool descriptions: generic (no Company names, no layout rules), each naming the next tool to call.
