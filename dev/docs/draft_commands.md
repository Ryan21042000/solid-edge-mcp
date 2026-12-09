# Draft command catalogue (learned live 2026-12-09)

What each Draft command family does through the API, tried on a NEW UNSAVED drawing (company draft template,
linked to a saved multi-body table part, ONLINE). Spike: `dev/explore/draft_cmd_spike.py` (stages setup /
inventory / views / views2 / dims / annots / blocks / rest / shot / cleanup). API surface dumps (not in git):
type libraries draft.tlb (197 interfaces), fwksupp.tlb (228), constant.tlb (745 enums).
Status: OK = verified live, FAIL = tried and failed (cause noted), "-" = not tried yet.
Units: the API takes METRES (sheet coordinates from the sheet's lower-left corner); values below in mm.

## 0. Basics
- Sheets of a draft: `SectionType` 0 = working, 1 = background, 2 = a drawing view's own sheet (one per view:
  Draw in View graphics), 3 = 2D model, 4 = block view. Working sheets reference a background (`Sheet.Background`).
- Every sheet carries its own collections: DrawingViews, Dimensions, TextBoxes, Balloons (also callouts),
  Leaders, CenterLines, CenterMarks, BlockOccurrences, Lines2d / Circles2d / Arcs2d / ..., Boundaries2d (fills),
  Symbols, Images2d, Groups. Every annotation has Move / Delete / Range / Duplicate / Mirror / Rotate / Scale /
  GetKeyPoint / SetKeyPoint.
- A FAILED creation call can leave a broken object behind (a failed coordinate dimension left two dimensions,
  one 3 m long, off the sheet): every tool must delete what it created when a later step fails.
- Picture of a sheet: the draft's window `doc.Windows.Item(1)` (a SheetWindow: NO `.View`): `Fit()` then
  `SaveAsImage(file, w, h)` (OK; shows the views). Zoom save / restore (round 3): `Zoom` (get / set) +
  `GetOrigin()` / `SetOrigin(x, y)` - restored within 0.02 mm. `Sheet.CopyEMFToClipboard` shows the background and tables but NOT the drawing views.
- Stable ids (round 3): Dimension / Balloon / TextBox / BlockOccurrence / Line2d carry `Key` ("20640") and
  `Name` ("Dimension 20640", kind + key); keys can be reused after a delete, so match the full Name + kind.
- Template content lives in the draft: dimension / text / table / line / fill styles, blocks, tables, background
  sheets (the inventory stage lists them).

## 1. Views (DrawingViews on a sheet; DrawingView properties)
| Command | API | Status / notes |
|---|---|---|
| Part view, any orientation | `AddPartView(link, orient, scale, x, y, 0)` | OK. ViewOrientationConstants: top 1, right 2, left 3, front 4, bottom 5, back 6, iso TFR 9 (type 2 = isometric), dimetric TFR 17, trimetric TFR 25 |
| Folded view | `AddByFold(view, dir, x, y)` | OK (server). Changing the parent's `ScaleFactor` rescales the folded views too; they stay aligned |
| Auxiliary view | `AddByAuxiliaryFold(view, x1,y1, x2,y2, x3,y3)` | OK (type 3) - fold line = two points on the source, third = placement; needs a real edge to fold from |
| Section | `view.CuttingPlanes.Add()` -> `cp.Profile.Lines2d.AddBy2Points` (sheet m) -> `cp.CreateView(0)` | OK (server, G58). New view lands ON the source: move it. `SectionOnly = True` keeps only the cut faces. Caption def `SECTION%AS` -> "SECTION B-B" (letter = next free) |
| Detail, circle | `AddDetailView(src, cx, cy, r, scale, x, y, independent)` | OK. Envelope = `src.DetailEnvelopes.Item(i)`; caption def `DETAIL%AS` |
| Detail, rectangle | envelope `Profile`: `BeginEdit` -> delete `Circles2d.Item(1)` -> 4 x `Lines2d.AddBy2Points` (sheet m) -> `Validate` -> `EndEdit` -> `detail.Update()` | OK (rendered with content). `DisplayAsCircle` False |
| Detail captions | envelope `CaptionDefinitionText` ("A1") and view `CaptionDefinitionTextPrimary` are SEPARATE | set both ("A1" / "DETAIL A1") |
| Detail edges | dependent detail: `DVLines2d.Count` = 0, no members (draws the parent's geometry) | to DIMENSION a detail, create it with `independent=True`: type 1 view with its own edges (10 lines, bodies known) |
| Broken-out section, break lines | `BrokenOutSectionProfiles.Add(target, profile)`, `BreakLinePairs.Add(...)` | - (exists) |
| Empty / draft view (2D only) | `AddDraftView(scale, x, y)` | - |
| Scale | `view.ScaleFactor = 0.1` | OK |
| Shading | `Shading` (bool), `ShadingGrayscale = True` | OK (grayscale render verified) |
| Caption | `DisplayCaption`, `CaptionDefinitionTextPrimary` ("%VS%VR" codes), `CaptionDisplayedTextPrimary` | OK |
| Hidden / tangent edges | member flags (G56) | OK (server) |
| Bodies shown | body member `DisplayPart` (G58) | OK (server) |
| Move | `SetOrigin` (box centre math, G18) | OK (server) |
| Lock | `LockView = True/False` | OK |
| Move to another sheet | `view.Sheet = other` | OK (server, G58) |
| Delete | `view.Delete()` (a section also deletes its details) | OK |
| Draw in View | `view.Sheet` (section 2) -> its Lines2d / BlockOccurrences / ... in VIEW coordinates (origin = view centre, model size; drawn at view scale) | OK for lines and blocks |

## 2. Dimensions (sheet.Dimensions) on view edges
- View edges: `view.DVLines2d` (also DVArcs2d / DVCircles2d ...). `edge.ModelMember.ComponentName` = the BODY name
  (multi-body part: STONE / LEG / APRON ... each edge knows its body); `EdgeType` 1 / 2; end points via
  `GetStartPoint` / `GetEndPoint` (view coords) -> `view.ViewToSheet` (sheet m). Section and auxiliary views have
  edges; dependent details none (see 1).
- Members: `view.ModelMembers` -> part member (ComponentType 1) -> `.ModelMembers` = bodies (ComponentType 7 design,
  2 construction, 8 planes, 11 base).

| Command | API | Status / notes |
|---|---|---|
| Distance between edges | `AddDistanceBetweenObjects(e1.Reference, x1, y1, 0, False, e2.Reference, x2, y2, 0, False)` | OK: clearance between leg faces 50.0" exact. Horizontal by default; `MeasurementAxisDirection = True` = vertical (floor to apron 30.25" exact); flip when the value disagrees (G57) |
| Length of one edge | `AddLength(edge.Reference)` | OK (54.0") |
| Style | set `doc.DimensionStyles.Active = name` BEFORE creating (server); `d.Style = <object>` FAILS (0x80020009) | OK via Active |
| Text scale / round-off | `TextScale`; `d.Style.RoundOffType / PrimaryFractionRoundOff` (per dimension, G57) | OK (server) |
| Prefix / suffix / override | `PrefixString` "(2X) ", `SuffixString`, `OverrideString` ("50 TYP."; "" to clear) | OK |
| Placement | `TrackDistance` (G52 sign rule) | OK (server); new dims sit inside the view until moved |
| Coordinate (ordinate) | `AddCoordinateOrigin` + `AddCoordinate` | FAIL with these args (0x80020009) and left broken dims: needs a closer look |
| Angle | `AddAngleBetweenObjects(e1.Reference, x1, y1, 0, False, e2.Reference, x2, y2, 0, False)` (sheet m) | OK 2026-12-09 (round 3 spike): Value in RADIANS; the side follows the pick points (got 270 deg for a 90 deg corner): report / flip to the inner angle |
| Radius / diameter | `AddRadius(arc or circle)`, `AddRadialDiameter(arc)`, `AddCircularDiameter(circle)` | OK on SHEET arcs / circles (values exact: 15 / 10 / 30 / 20 mm); on VIEW arcs (DVArcs2d / DVCircles2d `.Reference`) not tried yet - the spike part has no arcs |
| Chamfer | `AddChamfer` | - |
| Arrange / stack | `Sheet.ArrangeDimensionsInSelectSet(pitch, assoc)` + `view.AddConnectedDimensionsToSelectSet` | - |

## 3. Annotations
| Command | API | Status / notes |
|---|---|---|
| Text box | `TextBoxes.Add(x, y, 0)`; `.Text` ("\r\n" = new line); `TextScale`; new text takes the ACTIVE text style (`doc.TextStyles.Active`) | OK |
| Callout (text + leader to an edge) | `Balloons.AddByTerminator(edge.Reference, x, y, 0, False)` -> `Callout = True`, `BalloonText`, `Leader = True`, `AddVertex(x, y, 0)` = leader elbow, text follows the last vertex | OK. `Move` did not move it; `SetKeyPoint(0, ...)` moves only along x |
| Balloon | same, `Callout` False, `BalloonType = 1` (circle; DimBalloonTypeConstants), `BalloonText` | OK |
| Leader alone | `Leaders.AddByTerminator(edge.Reference, x1, y1, 0, False, x2, y2, 0)` | OK (arrow on the edge) |
| Center line | `CenterLines.AddBetweenTwoLines(e1.Reference, e2.Reference)` | OK (leg centre line) |
| Center mark | `CenterMarks.Add(x, y, 0)`; `AddByCenter(circle, ...)` | OK (free point) |
| Property text | `%{Name}` codes in text / callouts, resolved from the drawing's own properties | OK (title block, see 6) |
| Weld / surface finish / GD&T / datums | exist | out of scope (B) |

## 4. Blocks
| Command | API | Status / notes |
|---|---|---|
| Blocks in the draft | `doc.Blocks` (template blocks) | OK (26 in the template) |
| Library blocks (a .dft block library; Teamcenter caches it as a local .dft in the SEEC cache) | `doc.Blocks.AddBlockByFile(path)` | OK: imports a WRAPPER block named after the file plus every block inside it; the library file is only read (mtime unchanged). Delete the wrapper afterwards: its blocks stay |
| Place on a sheet | `sheet.BlockOccurrences.Add(name, x, y, "View1", scale, rotation_rad)` | OK. Block view name must be given ("View1" = `block.DefaultView`) when passing scale / rotation; at scale 1 a label block can be 75 mm wide - choose the scale |
| Place inside a view | `view.Sheet.BlockOccurrences.Add(name, x, y, "View1", scale, 0)` (view coords) | OK - moves / scales with the view |
| Move / delete / explode | `Move`, `Delete`, `Unblock` | - (methods exist) |

## 5. 2D geometry and fills
| Command | API | Status / notes |
|---|---|---|
| Line / rectangle / polyline | `Lines2d.AddBy2Points`; `LineStrings2d.AddByPoints` | OK (lines) |
| Circle / arc | `Circles2d.AddByCenterRadius`, `Arcs2d.AddByCenterStartEnd` | OK |
| Line style | `obj.Style.LinearName` ("Phantom", "Hidden", ...), `Style.Width` (m), `LinearColor` | OK |
| Fill / hatch | `Boundaries2d.AddByObjects(n, [lines], x_flood, y_flood)` -> `Style.FillName` (a fill style of the draft) | OK (area 1000 mm2 exact) |
| In a view | same collections on `view.Sheet` (view coords) | OK (lines) |

## 6. Sheets, tables, title block
| Command | API | Status / notes |
|---|---|---|
| Add sheet | `Sheets.AddSheet(name, 0)` + copy `SheetSetup.SheetWidth/Height` (new sheets come out A2) + `Background = <bg sheet>` | OK |
| Rename / delete / activate | `sheet.Name = ...`, `Delete()`, `Activate()` | OK |
| Reorder | `sheet.Number = n` (1-based among working sheets; the others renumber) | OK 2026-12-09 |
| Background sheets | `doc.Sections.BackgroundSection.Sheets` | OK (5 in the template) |
| Tables in the draft | `doc.Tables`: `Rows.Count`, `Columns.Item(c).HeaderRowValue`, `Cell(r, c).value` | OK: revision table, two components tables, a material table (6 x 2) |
| Write a table cell | `Cell(r, c).value = "..."` | OK (read back) |
| Add a row / column | `Rows.Add(index, after)`, `Columns.Add(index, after)` (both args required; `Add()` = 0x8002000f) | OK 2026-12-09: `Add(1, True)` adds after row 1; `Rows.Item(n).Delete()` removes it |
| Title block | background CALLOUTS with property text (`%{Project}`, `%{Document Number}`, `%{Revision number}`, `%{Sheet number} / %{Number of Sheets}`, custom properties); labels are text boxes | read OK |
| Fill the title block | set the DRAFT's property: `doc.Properties.Item("Custom")` / `"ProjectInformation"` -> `.Item(...).Value = ...` | OK: the title block shows it at once (no update call). Document Number stays "-" on an unsaved Teamcenter draft (Teamcenter fills it) |
