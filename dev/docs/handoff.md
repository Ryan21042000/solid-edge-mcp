# Handoff: drafting tools, round 2 (brainstorm in progress, as of 2026-12-08 evening)

Company names in this file are placeholders (CompanyDraft, CompanyDimStyle, PARTNO, "Company"); the real names are
in `dev/local/company.md` (gitignored).

## 1. The goal
Build the rest of the drafting tools with the user, so a drawing set comes out like the user's real ones. The
server stays GENERIC (tools only); the drawing workflow / rules go in a Design Engineer (DE) `drawings` skill.
Server still under construction: never call it done.

## 2. Current state
- Server 0.14.0, 79 tools (code on disk, pushed). Drawing tools: new_drawing, add_drawing_views,
  add_drawing_dimensions, get_draft_info. Details + untested paths: see the 0.13 / 0.14 entries in `dev/CLAUDE.md`.
- This session: BRAINSTORM ONLY (superpowers:brainstorming), no code, no spike run yet. No design doc written yet.
- Open in Solid Edge (ONLINE): PARTNO.par (the tall mirror panel, multi-body) + its saved TC drawing PARTNO.dft,
  active, DIRTY (user's unsaved changes - never save; my test views must be deleted after a spike).
- Git: main clean before this handoff; last commit 16ce9df (this handoff commits on top, auto-pushed).

## 3. Files involved
- Existing drawing code: `solid-edge-mcp/src/solid_edge_mcp/tools/drawings.py`, `se/draft.py`,
  `se/draft_layout.py`, `se/draft_dims.py`; spec `dev/docs/specs/2026-12-08-drawing-tools-design.md`.
- Reference set the user attached (not in git, company data): a 3-sheet nightstand drawing
  (`<model>_Rev_1_Drawing_1.pdf`, uploaded into the chat) - structure summarised in 4. below.
- DE `spec` skill (`C:\RYAN\Design Engineer\.claude\skills\spec\SKILL.md`): its analysis (materials / finish per
  part, hardware, customer #, description, size) = the source for the drawing's information part (user).
- API found (makepy `/tmp/gen_py/3.11`, draft lib 3E2B3BDC...): section = `DrawingView.CuttingPlanes.Add()` ->
  draw the line in `CuttingPlane.Profile` -> `CuttingPlane.CreateView(SectionType)`; detail =
  `DrawingViews.AddDetailView(From, x1, y1, Radius, Scale, x2, y2, Independent)` (also AddByDetailEnvelope);
  part display configs = part `Configurations.Add(name)` + draft `AddPartViewByConfiguration`. NO per-view body
  show/hide method found in the draft type library.

## 4. What was decided (this session, user)
- Drafting = option 2: SAME server, drafting in its own code section + a DE `drawings` skill. Do this
  REORGANIZE LAST, after all planned drawing tools are built.
- Biggest time sink (user): placing views (3 standard, SECTION, DETAIL views); then the information part (look
  up the spec, fill tables).
- Split into 3 sub-projects, one at a time: (1) VIEWS: add_section_view, add_detail_view, component page,
  relayout when a detail must fit on sheet 1; (2) INFORMATION: title-block properties, table rows (material,
  components), notes text, callouts; (3) REORGANIZE + DE drawings skill.
- Positions = approach A "by numbers": tools take explicit positions (section: view, cut position, looking
  direction, target sheet; default through the middle. Detail: model point or body + radius + scale). Where to
  cut / what to detail has no fixed rule - the skill learns it through projects later.
- DROPPED for now: check_drawing (to be built later TOGETHER with a check-drawing skill); the mirrored
  right-unit view ("a different case, not now").
- Test on the OPEN document (user), no scratch drawing.
- The user's drawing set (structure, generic):
  * Sheet 1 MAIN VIEWS: material table (top left, SE table), revision table, NOTES (one text box, numbered),
    top / front / right with dims, shaded views + components tables, detail view, section cut line A-A.
  * Sheet 2: Section A-A + detail of it, hatched, hand dims and labels.
  * Sheet 3 STONE / component page: one body only (top + front + Section C-C), edge legend.
  * Title block on all sheets except the component page reads PROPERTIES: `%{regid}`, `%{UnitSize}`,
    `%{<Company> Project}` (shared by the sheets). On the component page the model number, overall size and
    description are TYPED CALLOUTS (Callout Properties dialog), not properties.
- Components (user): K/D parts ship as separate components with suffix -B (stone), -C, -D... but are BODIES in the
  same multi-body part. So the "stone page" = a generic COMPONENT PAGE: a new sheet with views of chosen bodies +
  callout text for number / size / description.
- The design-helper app has NOTHING to do with the drawing work (user) - don't bring it in.

## 5. What failed and why (don't retry)
- Nothing failed this session. Known from before: G55-G57 (layout, hidden edges, dimension pick points).

## 6. Next step
1. User: answer the pending question - OK to run the throwaway SPIKE on the open PARTNO drawing (add a section
   view + a detail view on sheet 1, read back, delete them; look for a per-view body hide in the live view's
   properties; if none, try a part display configuration). Never save; the draft is dirty with user changes.
2. Claude: decide body-only views: B = per-view hide in the draft (preferred, part untouched) if it exists, else
   A = named display configuration written into the part (saved into TC when the user saves - tell the user).
3. Claude: write the VIEWS design doc (`dev/docs/specs/2026-12-0x-drawing-views-design.md`, placeholders only),
   builder check, user approval -> superpowers:writing-plans -> build -> live test on the open document.
4. Then sub-project 2 (information) brainstorm, then 3 (reorganize + DE drawings skill).
