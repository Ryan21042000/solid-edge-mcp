# Handoff: drawing (draft) tools 0.13-0.14, history scrub (as of 2026-12-08)

Company names in this file are placeholders (CompanyDraft, CompanyDimStyle, PARTNO); the real names are in
`dev/local/company.md` (gitignored).

## 1. The goal
Build the server's drafting tools, step by step with the user ("let's build the draft tool together"): from the
open part, a drawing with neat, fit-to-page standard views and overall dimensions in the user's standard. The
server stays GENERIC (tools only); company defaults and the drawing workflow live in the user's Design Engineer
(DE) workspace. The server is still under construction: never call it done.

## 2. Current state
- **Server 0.14.0, 79 tools** (code on disk, pushed). Drawing tools: `new_drawing`, `add_drawing_views`,
  `add_drawing_dimensions` (+ read-only `get_draft_info`). NOT YET LOADED: needs `/mcp` reconnect or a new panel
  chat.
- Tested ONLINE on a tall multi-body mirror panel (PARTNO): `tests/live/live_drawing.py` 14/14 (create, existing
  found, 4 views, fit 1:11, inside free area, dimetric shaded, refusal when views are in the way, 3 overall dims
  = model size, style + text scale applied, no duplicates). Unit 124 pass; stdio 79 tools.
- UNTESTED: a saved checked-out Teamcenter drawing (allow_editing grant path); offline (scratch) drawings; other
  part shapes (wide cabinets, doors / drawers); outermost edge being an arc / spline (dims use lines only).
- DE workspace: CLAUDE.md rule "Default drawing template = CompanyDraft" + dimension standard CompanyDimStyle,
  text_scale 1.5, round_off 1/64 (uncommitted there; DE has other uncommitted user changes).
- Add-in: repo title now "Solid Edge Helper Agent"; the INSTALLED panel still shows the old title until rebuilt.
- **Git: history scrubbed + force-pushed** (main + tags v0.11.1 / v0.12.0). Last commit a1bf06e, main in sync
  with origin. Backup of the old history: `c:\RYAN\SE MCP backup 2026-12-08 pre-scrub\` (bundle, step_sections,
  demo deck) - never push it.
- Open on the user's side: the part and its saved drawing (the user saved the last test draft).

## 3. Files involved
- `solid-edge-mcp/src/solid_edge_mcp/se/draft_layout.py` - pure layout maths: fit_scale, free_area, avoid
  (tables / notes), plan_views (corner vs column dimetric, `_spread` even spacing, DIMETRIC_NUDGE 0.5).
- `se/draft.py` - COM: existing_drawing, new_drawing, add_views, set_hidden_edges (G56), table boxes.
- `se/draft_dims.py` - overall dimensions: round_off_code, outer_edges, level_picks, value check + axis flip (G57).
- `tools/drawings.py` - the three MCP tools.
- `tests/unit/test_draft_layout.py`, `test_drawing_tools.py`, `test_draft_dims.py`; `tests/live/live_drawing.py
  <part> <template> [--close-draft N] [--dim-style S --text-scale 1.5 --round-off 1/64]`.
- `tests/live/_templates.py` + `local_templates.json` (gitignored): part templates for all live tests.
- `dev/docs/gotchas.md` G55-G57; `dev/docs/specs/2026-12-08-drawing-tools-design.md`; `dev/local/company.md`.
- Spikes: `dev/explore/draft_*probe*.py`, `draft_hidden_*.py`, `draft_overall_dims_spike.py`.

## 4. What changed (this session)
- 0.13.0: new_drawing + add_drawing_views (fit to page, no standard scales, clear of title block and tables).
- 0.13.1: neat layout - spare room spread evenly (margins = gaps, min 25 mm), rows / columns aligned.
- 0.14.0: dimetric nudged halfway to the top-right corner; hidden edges off by default (`hidden_edges`);
  new `add_drawing_dimensions` (W / H on front, D on right or top; style, text_scale, round_off per call).
- History scrub (user request): git-filter-repo replaced company / template names, part numbers, seating codes,
  the TC server name in all commits + messages; removed designer seating data (`dev/explore/step_sections`, now
  gitignored on disk) and old versions of the tool guide / demo deck; live tests read templates locally; add-in
  title generic.

## 5. What failed and why (don't retry)
- Hidden edges: changing `FilePreferences.DVShowHiddenEdgesInOrthographicViews` doesn't reach API-made views;
  setting `ShowHiddenEdges` once (it reads a stale False) does nothing; `DisplayType = 0` works but shows hidden
  construction bodies. Working recipe: read DVLines2d, toggle ShowHiddenEdges AND ShowEdgesHiddenByOtherParts,
  Update, twice (G56).
- Dimensions: AddDistanceBetweenObjects measures along the larger pick-point offset (a depth came out vertical,
  85.75 instead of 34.9 mm); setting MeasurementAxisDirection blindly made width 0. Fix = level picks + value
  check + flip (G57).
- `Dimension.Constraint = True` (driving) is ignored on model-view dimensions: they stay driven. Not settable.
- Round-off on `Dimension.Style` changes only that dimension (checked), so the user's style is safe.

## 6. Next step
1. User: `/mcp` reconnect (or a new panel chat) to load 0.14.0; rebuild + reinstall the add-in when convenient
   (only changes the panel title).
2. User: optionally delete the old installer .exe files on the GitHub Releases page (built from pre-scrub code);
   GitHub Support can purge unreferenced old commits if needed.
3. User: pick which drawing ideas to build (proposed: tools + a DE `drawings` skill for the workflow):
   check_drawing (read-only checklist), views with bodies hidden (doors / drawers removed, back / left),
   add_section_view, title-block fill (needs a rule: may the server write properties on drafts it created?),
   stone page, relayout_views. Recommended first: check_drawing + views with hidden bodies.
4. Claude: then brainstorm -> spec -> plan -> build, live-test on a real part, and test the untested paths
   (saved Teamcenter drawing under the grant, offline scratch drawing).
