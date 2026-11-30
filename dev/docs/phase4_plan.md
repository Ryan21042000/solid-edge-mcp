# Phase 4 plan: Draft and furniture workflows

> **Outcome (2026-11-23):** `get_draft_info` (read-only) is kept. `create_drawing` and `update_views` were built and
> tested, then **dropped at the user's request**: drawings are made manually to ensure accuracy. Their code was
> removed; the API findings stay in `docs/gotchas.md` G18 and `explore/draft_spike*.py`. The rest of this file is the
> original proposal, kept for reference.

Signatures are from the 2026 type libraries (`explore/dump_signatures.py`). Items marked **[verify]** need a
scratch spike during the build, the way Phase 3 had one.

## Priority: multi-body parts (the user's main way of working)

The user mostly models **multi-body parts**, rarely assemblies. A read-only probe of a Teamcenter multi-body part
(`explore/multibody_probe.py`, `Dirty` unchanged) showed:
- each body is a `Model` in `PartDocument.Models` (all named "Design Model"); the real name is `Model.BodyName`
  (STONE TOP, METAL FRAME, WOOD SUBTOP…). Names can repeat.
- bodies with geometry give exact `Body.Volume` and `Body.GetRange` (e.g. WOOD SUBTOP 800.45 × 539.93 × 12.7 mm).
- **Resolved with the user's PathFinder screenshots (2026-11-23), matched 1:1 in order:**
  - `PartDocument.Models` **with** a `Body` = PathFinder **Design Bodies** (17 in PARTNO.par).
  - `PartDocument.Constructions` **with** a `Body` = PathFinder **Construction Bodies → Solid Bodies** (16: METAL FRAME,
    SHELF, SUB-TOP, sink, p-trap, LEGS, hardware…; all hidden).
  - Entries **without** a `Body` (23 in Models, 28 in Constructions) are not shown anywhere: ignore them, but report the count.
- no stored mass per body (status 2, empty arrays), and the API has no per-body material.
So assembly-specific features drop in priority, and a body-level read tool comes first.

## Ground rules carried over

- **Reading** a drawing (sheets, views, parts list) is allowed on any open document, Teamcenter included.
- **Anything that updates or creates** is scratch-only: `DrawingView.Update/ForceUpdate`, `DraftDocument.UpdateAll`,
  `ModelLink.UpdateViews`, `PartsList.Update`, adding views or sheets. On your real drawings the tools *report*
  out-of-date views; they never fix them.
- Exports go only to `C:\SE_MCP_Scratch\exports\...`, never overwriting, never next to the source file.
- Write tools stay disabled in Teamcenter mode (unchanged).

## Proposed tools

### 0. `list_bodies(document?, group_duplicates=true)`: read, any part (Teamcenter included)

One row per **design body** (Models with geometry): name, volume (mm³), bounding box, and **size sorted L ≥ W ≥ T**
(so a panel reads like a cut list). `include_construction=true` adds construction bodies (Constructions with geometry:
hardware, sink, faucet…), marked `construction: true`. Entries without geometry are skipped and counted. With `group_duplicates`, rows with the same name and size
collapse into one with a quantity. `get_mass_properties` gets a multi-body fallback: when per-body mass isn't stored, it returns
the part-level stored values (Mass / Volume / CoM variables) and the per-body volumes.
Caveat: the box is aligned to the model axes, so it only equals the true panel size for panels that aren't rotated.

### 1. `get_draft_info(document?)`: read, any draft

Returns:
- sheets: name, size in mm (`SheetSetup.SheetWidth/Height`), working or background.
- per sheet, its drawing views: name, type (principal / iso / section / detail…), orientation, scale (`ScaleFactor` → "1:10"),
  origin mm (`GetOrigin`), extent (`Range`), `IsUpToDate`, linked model file.
- model links: file, and whether each is Teamcenter-managed.
- parts lists: name, `IsUpToDate`, rows × columns.
- `out_of_date_views`: a list, so Claude can tell you which views need updating before you print.

### 2. `read_parts_list(document?, index=1, format="rows"|"csv")`: read, any draft

- Columns from `TableColumns` (`HeaderRowValue`, `PropertyText` such as `%{Document Number}`); cells from `Cell(r, c).value`.
- Returns `{columns, rows:[{header: value}], is_up_to_date}`, or CSV text you can paste into Excel.
- If the list is out of date it still returns the stored values and flags it (no `Update` call).

### 3. `create_drawing(model, template, views, scale="auto", sheet_size?, parts_list?)`: write (new scratch draft)

Primary use: a **multi-body part** (whole part). **[verify]** whether a draft parts list can list bodies of a multi-body part,
and whether a view can show selected bodies only (e.g. a detail drawing of one panel).


1. `Documents.Add("SolidEdge.DraftDocument", template)`, then Save As straight into the scratch folder (like `new_part`).
   **You choose the template each time** (e.g. `Company\CompanyDraft.dft`), the same rule as parts.
2. `ModelLinks.Add(model)`, where the model must be an **open or local, non-Teamcenter** .par/.asm (Teamcenter models later, if approved).
3. Views: the primary with `AddPartView` / `AddAssemblyView(ModelLink, igFrontView, scale, x, y, …)`.
   Projected views with `AddByFold(primary, igFoldUp/Down/Left/Right, x, y)`, so they stay aligned.
   Iso with `AddPartView(…, igTopFrontRightView, …)`.
   Default set: `["front", "top", "right", "iso"]`, in the projection angle the template uses **[verify: read from template]**.
4. Scale "auto": from the model bounding box (we already have it) and the sheet size, rounded to a furniture scale
   (1:1, 1:2, 1:4, 1:5, 1:8, 1:10, 1:16, 1:20…).
5. Layout: place views, read `Range`, then `SetOrigin` to space them evenly with a margin **[verify: Range units/behaviour]**.
6. Optional `parts_list={"style": "<saved settings name>", "balloons": true}` for assemblies, via
   `PartsLists.Add(view, SavedSettings, AutoBalloon, CreatePartsList)`.
7. Returns the draft path and a `capture_view` image so Claude (and you) can check the layout.

### 4. `update_views(document)`: write, scratch drafts only

`UpdateAll(False)`. Returns which views were out of date before and whether they are up to date after.

### 5. `batch_export(folder, formats=["pdf"], recursive=false, pattern="*.dft", dry_run=true)`: writes copies only

- **Dry run (default)** lists the matching drafts, which ones are already open, and which are skipped (and why).
- For each file:
  1. open it with the read-only open option (`seApplicationGlobalOpenAsReadOnlyDftFile`), saving and restoring that setting.
  2. `SaveCopyAs` → `scratch\exports\<batch timestamp>\<name>.pdf/.dxf`.
  3. close without saving.
  Files you already have open are exported in place and **left open**.
- Folders under the SEEC cache (Teamcenter) are refused.
- One worker job per file, so other tools aren't blocked during a long batch. Each file is logged, and a summary returns
  exported, skipped, failed, plus `had_out_of_date_views` per file (exported as-is; not updated).
- PDF options (all colors black, sheet range, DPI) are global settings (`seApplicationGlobalDraftSaveAsPDF*`),
  saved and restored around the batch.
- **[verify]** whether DXF of a multi-sheet draft gives one file or one per sheet; whether opening triggers
  link/update prompts with `DisplayAlerts=False`.

## Decisions (user, 2026-11-23)

- Drawing views: **front, top, right** (ANSI). Projection: **third angle** (ANSI / ASME Y14.3). No iso by default.
- Balloons: **yes**, they use balloons on drawings. Parts-list saved-settings name: still to find (see question 3).
- **batch_export: ON HOLD.** They don't usually export drawings to a local drive.
- **list_bodies: DROPPED** ("doesn't help much"). **Parts lists: never used**, so `read_parts_list` and the
  `parts_list` option of create_drawing are DROPPED. Auto-balloons in the API come only with `PartsLists.Add`, so
  balloons stay manual.
- **Dimetric view: optional** (`include_dimetric=false` by default; their drawings use DimetricTopFrontRight at ~1:10).
- **Scale: fit to page.** Compute the largest scale at which the views (plus margins and gaps) fit the sheet, then round
  DOWN to 2 significant figures (e.g. 0.1537 → 0.15, like their 1:6.667). `scale=` overrides it.
- **get_draft_info: done** (tested on Teamcenter drawing PARTNO.dft: 4 working sheets, 18 internal sections counted).
- **Final Phase 4 scope:** `get_draft_info` (read), `create_drawing` (front/top/right, third angle, scratch),
  `update_views` (scratch).
- The dirty flag isn't a reliable signal: SE marks a file changed on any view rotation, so the earlier change on
  PARTNO.par is expected, and "dirty unchanged" is only weak evidence of read-only behaviour (gotchas G17).

## Questions for you (answers change the build)

0. ~~Why some bodies return no geometry~~: resolved (design vs construction vs empty entries). Still open: would a body
   cut list (name, qty, L × W × T) be useful?
1. **Standard views** for your drawings: front / top / right / iso? Anything else typical (e.g. section through a case)?
2. **Projection:** third angle (US)? I'll read it from the template, but tell me if Company drawings differ.
3. **Parts lists:** the name of your saved parts-list style (the "Saved settings" in the Parts List command), and
   whether you auto-balloon.
4. **Batch export:** which folders (local project folders; Teamcenter drafts are out of scope for now)?
   PDF only, or PDF + DXF? Any file-naming rule (e.g. `<Document Number>_<Revision>.pdf`)?
5. **Teamcenter later:** exporting PDFs of Teamcenter drawings is likely the most useful batch job for you. It needs
   the read-only Teamcenter step from the original plan, so it's a separate decision.

## Build order (once approved)

0. `list_bodies` + multi-body mass fallback: read-only; test on `PARTNO.par`.
1. `get_draft_info` + `read_parts_list`: read-only; test on one of your drawings.
2. ~~`batch_export`~~: on hold (user decision).
3. `create_drawing` (front/top/right, third angle, parts list + balloons) + `update_views`: spike first
   (layout, fold, scale), then the tool.
