# Drawing tools: new_drawing + add_drawing_views (design, 2026-12-08)

## Intent
The user works on a part (usually a saved Teamcenter part). If that part has no drawing yet, the server creates
one and places the standard views, so the user starts the hand work (dimensions, sections, notes) from a laid-out
sheet instead of an empty template. Reference layout: the user's Company drawing PARTNO sheet 1 (MAIN VIEWS).

## Goals
- `new_drawing`: create a draft for the part if it has none; link the part.
- `add_drawing_views`: place TOP, FRONT, RIGHT (third angle) and a shaded DIMETRIC on a draft's active sheet, at a
  fitting standard scale; also on an existing saved (checked-out) Teamcenter draft.

## Non-goals / anti-goals
- No dimensions, sections, details, notes, parts lists, title-block text (the user's hand work; G52 stays a spike).
- No polishing of hidden / tangent edges (user rule 2026-11-28).
- Never save, check in / out or revise a draft. Online the user saves it into Teamcenter.
- Server stays generic: no Company template name or Company layout coordinates in the server (default template = the user's
  workspace rule, like CompanyPart).

## Approaches (user picked B)
- A: one tool doing create + views. One call; can't add views to an existing draft.
- **B (picked): two tools** `new_drawing` (create + link) and `add_drawing_views` (views on any allowed draft).
  Two calls, but views can go on an existing draft.
- A workspace recipe driving COM step by step: ruled out (no generic COM tool, by rule).

## Safety (user decision 2026-12-08: "I grant you the permission to execute on TC saved files")
- New environment action `new_drawing`: allowed online and offline.
  - ONLINE: draft from a Teamcenter-stored template, kept UNSAVED in memory, registered like new_part's parts.
  - OFFLINE: saved at once into the scratch folder (new name, never over a file).
- Linking only reads the part. The part must be SAVED (a link needs a file); an unsaved part is refused with
  "save the part first".
- `add_drawing_views` writes ("modify") to: drafts new_drawing created; never-saved drafts; offline scratch drafts;
  ONLINE a saved, checked-out (not read-only) Teamcenter draft under the existing per-Solid-Edge-session edit grant
  (`allow_editing` now covers parts AND drafts). View `Update()` counts as a write and runs only on these drafts.
- Both tools log to actions.log (rule 4).

## new_drawing(document=None, template=None)
1. Resolve the part (default: active document). Must be a part/sheet-metal doc and saved.
2. Existing-drawing check (my call): (a) an OPEN draft whose ModelLinks include the part's FullName; (b) a .dft
   with the part's stem next to the part file (Teamcenter cache names drafts by item number, e.g.
   PARTNO.dft). Found -> return `{"existing_drawing": ..., "created": false}`, create nothing. A Teamcenter
   query for drawings not downloaded = later (Teamcenter phase).
3. `template` missing -> return the draft template list (like new_part). Resolve via `se.templates` (draft kind).
4. `Documents.Add("SolidEdge.DraftDocument", template)`; `ModelLinks.Add(part FullName)`.
5. Return draft name / path, sheets (working sheet names, active sheet), linked model, environment.

## add_drawing_views(draft, views=["top","front","right","dimetric"], scale=None, model=None, area_mm=None, sheet=None)
- Model link: the draft's only link, or `model` when it has several; none -> error naming new_drawing.
- Sheet: the active sheet, or `sheet` by name.
- Free area (my call): auto = the sheet minus a 10 mm margin minus the title block, found as the box of the
  BACKGROUND sheet's text boxes, cut off on the side that leaves the larger area (CompanyDraft: strip x 355-425 ->
  usable x 10-345). Existing drawing views on the sheet are avoided by refusing if the new views would overlap them
  (report their boxes). `area_mm=[x0,y0,x1,y1]` overrides.
- Layout (from the reference): FRONT bottom-left; TOP folded up above it; RIGHT folded right of it (third angle,
  `AddByFold`); DIMETRIC (TopFrontRight) in the free top-right corner, `Shading=True`. 25 mm gaps for dimensions.
- Scale (my call): fit the orthographic block into the area, round DOWN to the next standard scale
  (1:1, 1:2, 1:2.5, 1:3, 1:4, 1:5, 1:6, 1:8, 1:10, 1:12, 1:15, 1:16, 1:20, 1:24, 1:25, 1:30, 1:40, 1:48, 1:50,
  1:100; larger parts fall back to 2 significant figures). `scale` overrides ("1:8" or 0.125). The dimetric gets
  its own standard scale that fits its corner.
- Subsets work: e.g. views=["front","dimetric"]; top / right need front (folded from it).
- Hidden / tangent edges: left as the template sets them.
- Return: sheet, scale text, each view's box on the sheet (mm), views outside the area (should be none).

## Left to the builder
- Template list for drafts (`list_templates(kind="draft")` exists); positions solved with `Range()` + `SetOrigin`
  (G18). Unit tests for area detection, scale rounding, layout maths (no Solid Edge); a live test online
  (`tests/live/live_drawing.py`) on an open saved part, plus offline on a scratch part.

## Spike result (dev/explore/draft_views_spike.py, 2026-12-08, ONLINE, PARTNO)
Teamcenter CompanyDraft -> unsaved Draft2; ModelLinks.Add on the SEEC cache part OK; AddPartView + AddByFold OK;
`DrawingView.Shading` (bool) = True shades the dimetric with visible edges; hidden edges already off; the title
block = background text boxes at x 355-425 mm (sheet 431.8 x 279.4).
