# Solid Edge 2026 COM Object Model (as used by this MCP server)

Source of truth: the type libraries shipped in `C:\Solid Edge 2026\Program\*.tlb`
(Solid Edge 2026, build 226.00.07.004 x64), dumped with `explore/dump_signatures.py`.
Signatures below are copied from that dump. `[out]` / `[in,out]` flags matter for pywin32 (see gotchas.md G4).

## Type libraries

| .tlb | Library | GUID | What's in it |
|---|---|---|---|
| framewrk.tlb | SolidEdgeFramework | {8A7EFA3A-F000-11D1-BDFC-080036B4D502} | Application, Documents, Windows/View, Variables, SolidEdgeDocument, SolidEdgeTCE |
| fwksupp.tlb | SolidEdgeFrameworkSupport | {943AC5C6-F4DB-11D1-BE00-080036B4D502} | 2D geometry (Lines2d, Circles2d…), Dimensions, Relations2d |
| Part.tlb | SolidEdgePart | {8A7EFA42-F000-11D1-BDFC-080036B4D502} | PartDocument, SheetMetalDocument, Models, features, RefPlanes, ProfileSets |
| assembly.tlb | SolidEdgeAssembly | {3E2B3BD4-F0B9-11D1-BDFD-080036B4D502} | AssemblyDocument, Occurrences, Relations3d, PhysicalProperties |
| draft.tlb | SolidEdgeDraft | {3E2B3BDC-F0B9-11D1-BDFD-080036B4D502} | DraftDocument, Sheets, DrawingViews, ModelLinks, PartsLists |
| constant.tlb | SolidEdgeConstants | {C467A6F5-27ED-11D2-BE30-080036B4D502} | ~7,450 enum constants |
| geometry.tlb | SolidEdgeGeometry | {3E2B3BE1-F0B9-11D1-BDFD-080036B4D502} | Body, Face, Edge, Vertex (GetRange etc.) |

ProgID `SolidEdge.Application` → CLSID `{DED89DB0-45B6-11CE-B307-0800363A1E02}`.

## Hierarchy

```
Application                         (GetActiveObject("SolidEdge.Application"))
├─ Version, Visible, Interactive, DelayCompute, ScreenUpdating, DisplayAlerts
├─ ActiveDocument, ActiveDocumentType, ActiveWindow → Window.View
├─ SetOLEServerBusyTimeout(ms), SetOLERequestPendingTimeout(ms)
├─ GetDefaultTemplatePath(DocType)
├─ SolidEdgeTCE                     ⛔ Teamcenter API — never touched (see safety)
└─ Documents
   ├─ Add(ProgID, TemplateDoc) → new doc       ProgIDs: SolidEdge.PartDocument, .AssemblyDocument, .DraftDocument, .SheetMetalDocument
   ├─ Open(Filename, …), Item(i), Count
   ├─ Close()                      ⛔ closes ALL documents
   └─ <SolidEdgeDocument>           (common to every doc type)
      ├─ Name, FullName, Path, Type, ReadOnly, Dirty, Status (DocumentStatus)
      ├─ Save()  ⛔   SaveAs(NewName…) ⚠ re-points doc   SaveCopyAs(Name) ✅ export-safe
      ├─ Close(SaveChanges, Filename)
      ├─ Properties → PropertySets → Properties → Property(Name, Value)    .Save() ⛔ writes file
      ├─ Variables → Item/Query/Add/Edit/GetFormula → variable(Name, Value[SI], Formula, UnitsType)
      ├─ UnitsOfMeasure → ParseUnit / FormatUnit
      └─ Windows → Window.View → SaveAsImage / Fit / GetCamera / SetCamera
```

### Part (`PartDocument`, Type=1; sync variant igSyncPartDocument=8)

```
PartDocument
├─ ModelingMode (seModelingModeSynchronous=1, seModelingModeOrdered=2)
├─ RefPlanes → Item(1..3) (default planes), AddParallelByDistance(Parent, Distance_m, NormalSide)
├─ ProfileSets.Add() → ProfileSet.Profiles.Add(RefPlane) → Profile
│   ├─ Lines2d.AddBy2Points(x1,y1,x2,y2)   Circles2d / Arcs2d / Points2d
│   ├─ Relations2d.AddKeypoint(obj1, idx1, obj2, idx2)  AddHorizontal/AddVertical
│   ├─ Dimensions
│   └─ End(ProfileValidationType) → INT status (0 = OK)   igProfileClosed=1
├─ Models
│   ├─ AddFiniteExtrudedProtrusion(n, [Profiles], PlaneSide, Depth_m)  ← BASE feature, once per part
│   └─ Item(1) → Model
│       ├─ ExtrudedProtrusions.AddFinite(Profile, ProfileSide, PlaneSide, Depth_m)
│       ├─ ExtrudedCutouts.AddFinite / AddThroughAll / AddFromTo
│       ├─ Rounds.Add(nEdgeSets, EdgeSetArray, RadiusArray, …)   Chamfers, Holes
│       ├─ Features   (ordered features, tree order)
│       ├─ Body → Faces(QueryType)/Edges(QueryType)/GetRange(min,max)/Volume
│       ├─ GetPhysicalProperties(...)                    (stored values, may be stale)
│       └─ ComputePhysicalPropertiesWithSpecifiedDensity(...)
├─ DesignEdgebarFeatures → Item(i)   (PathFinder tree, incl. synchronous features)
├─ PhysicalPropertiesStatus
└─ Recompute()
Feature (e.g. ExtrudedProtrusion): Name, DisplayName, EdgebarName, SystemName, Type,
  Status([out] Description) → igFeatureOK / Failed / Warned / Suppressed / RolledBack, Suppress
```

### Assembly (`AssemblyDocument`, Type=3)

```
AssemblyDocument
├─ Occurrences → Occurrence
│   ├─ Name, OccurrenceFileName, OccurrenceDocument, Quantity, Subassembly
│   ├─ IncludeInBom, DisplayInDrawings, IncludeInPhysicalProperties, ReferenceOnly, Visible, Status
│   ├─ GetTransform([out] x,y,z,ax,ay,az)  GetMatrix  GetRangeBox(min,max)
│   ├─ SubOccurrences (nested tree)
│   └─ AddByFilename / AddWithTransform / AddWithMatrix  (write — Phase 4+)
├─ Relations3d   (Ground/Axial/Planar/... relations)
├─ AssemblyPatterns, Configurations, AssemblyBodies
└─ PhysicalProperties.GetAssemblyPhysicalProperties(...)  / Update() ⚠
```

### Draft (`DraftDocument`, Type=2)

```
DraftDocument
├─ ModelLinks → ModelLink (link to .par/.asm)
├─ Sheets → Sheet (Name, SectionType, SheetSetup, Activate)
│   └─ DrawingViews
│       ├─ AddPartView(ModelLink, ViewOrientation, Scale, x, y, ViewType)
│       ├─ AddAssemblyView(...)  AddByFold(View, FoldType, x, y)  AddDetailView ...
│       └─ DrawingView: Name, ScaleFactor, IsUpToDate, ModelLink, Update() ⚠, ForceUpdate() ⚠
├─ PartsLists → PartsList: Rows, Columns, Cell(row, col).value, Update() ⚠
├─ UpdateAll(bForce) ⚠
└─ SaveAs(…, FileFormat) / SaveCopyAs → PDF / DXF / DWG export
```

### Geometry (`SolidEdgeGeometry`)

Body / Face / Edge / Vertex: `GetRange([in,out] min[3], [in,out] max[3])`, `Face.Area`, `Face.GetNormal`,
`Edge.GetEndPoints`, `Face.Edges`, `Body.FacesByRay(...)`. Used for edge selection (rounds) and bounding boxes.

## Key enums (from constant.tlb)

| Enum | Values |
|---|---|
| DocumentTypeConstants | igPartDocument=1, igDraftDocument=2, igAssemblyDocument=3, igSheetMetalDocument=4, igWeldmentDocument=6, igSyncPartDocument=8, igSyncSheetMetalDocument=9, igSyncAssemblyDocument=10 |
| ModelingModeConstants | seModelingModeSynchronous=1, seModelingModeOrdered=2 |
| FeaturePropertyConstants | igLeft=1, igRight=2, igSymmetric=3, igFinite=13, igThroughAll=16, igNormal=20, igReverseNormal=192 |
| ReferenceElementConstants | igReverseNormalSide=1, igNormalSide=2 |
| ProfileValidationType | igProfileClosed=1, igProfileNoSelfIntersect=8, igProfileAllowNested=8192 |
| FeatureStatusConstants | igFeatureOK=1216476310, Failed=…311, Warned=…312, Suppressed=…313, RolledBack=…314 |
| FeatureTopologyQueryTypeConstants | igQueryAll=1, igQueryRoundable=2, igQueryStraight=3, igQueryPlane=6, igQueryCylinder=10 |
| UnitTypeConstants | igUnitDistance=1, igUnitAngle=2, igUnitMass=3, igUnitArea=13, igUnitDensity=16, igUnitVolume=56 |
| ViewOrientationConstants | igTopView=1, igRightView=2, igFrontView=4, igTopFrontRightView=9 (iso), … |
| DocumentStatus | igStatusAvailable=0, InWork=1, InReview=2, Released=3, Baselined=4, Obsolete=5 |
| PhysicalPropertiesStatusConstants | None=0, Model=1, User=2 |
| SeImageQualityType | Low=1, Medium=2, High=3 |

## What's on this machine

- Solid Edge 2026 at `C:\Solid Edge 2026\`, running, two Teamcenter docs open (`PARTNO.par`, `.dft`).
- Templates root `C:\Solid Edge 2026\Template`; default standard `ANSI Inch`.
  Company templates in `Template\Company\`: `CompanyPart.par`, `CompanyAssembly.asm`, `CompanyDraft.dft`, `DStyle_*.dft`.
- SEEC cache: `%APPDATA%\Siemens\Solid Edge\SEEC` (from HKCU `SEEC cache`), active project `tc_server\tadoan\Default`.
- No local SDK help: `SDK\Readme.txt` says `SESDK.chm` is a separate download (Support Center → SDK_2026_English.exe).
- Python 3.11.4 (`py -3.11`), pywin32 312, comtypes 1.4.16. `mcp` not installed yet. `uv` not installed.
