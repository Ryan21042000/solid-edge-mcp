# Gotchas and how we handle them

Source key:
- **[TLB]**: verified from the Solid Edge 2026 type libraries on this machine (`explore/dump_signatures.py`)
- **[LIVE]**: observed on this machine (`explore/probe_attach.py`, registry, gencache output)
- **[SDK]**: Siemens Solid Edge SDK online help (ST6/ST7 pages, links inline)
- **[PYW]**: pywin32 behavior / python-win32 mailing list
- **[INF]**: my inference, not yet verified. Phase 1/3 must confirm.

The SolidEdgeCommunity GitHub samples (C#) mainly wrap the same patterns documented in the SDK
(`OleMessageFilter.Register()`, `SolidEdgeUtils.Connect`). Where I cite [SDK], the community samples do the same thing.

---

## G1. Internal units are meters, radians, kilograms

All API values are SI "database units": distance m, angle rad, mass kg, so volume is m³ and density is kg/m³.
**[SDK]** [Units of Measure](https://support.industrysoftware.automation.siemens.com/trainings/se/107/api/UnitsOfMeasure.html). The SDK example
`AddFiniteExtrudedProtrusion(..., 0.1)` = 100 mm. **[SDK]** [Models.AddFiniteExtrudedProtrusion](https://support.industrysoftware.automation.siemens.com/trainings/se/107/api/SolidEdgePart~Models~AddFiniteExtrudedProtrusion.html)

**Handling:** `se/units.py` is the only place conversions happen. MCP tools take and return **mm / deg / kg / mm³ / kg/m³**.
Variables: `variable.Value` is SI. For strings with units (e.g. `"3/4 in"`), use `doc.UnitsOfMeasure.ParseUnit(igUnitDistance, s)`.
Every return payload names its units explicitly (`"length_mm"`, not `"length"`).

## G2. COM threading: Solid Edge is an out-of-proc STA server; FastMCP is async

Siemens requires the client thread to be STA for their busy-handling to work. **[SDK]** [OleMessageFilter usage](https://support.industrysoftware.automation.siemens.com/trainings/se/106/api/OleMessageFilterUsage.html).
COM interface pointers are apartment-bound, so a pointer created on one thread must not be used on another. **[PYW]**

**Handling (`se/com_worker.py`):**
- One dedicated `threading.Thread` calls `pythoncom.CoInitialize()` (STA by default) and owns the `Application` object.
- `submit(fn, *args) -> concurrent.futures.Future`; async tools do `await asyncio.wrap_future(worker.submit(...))`.
- The worker loop uses `queue.get(timeout=0.05)` and calls `pythoncom.PumpWaitingMessages()` between jobs (an STA thread must pump).
- **COM objects never leave the worker thread.** Jobs return plain dicts, lists, floats and strs. Documents are re-resolved
  inside each job by `FullName`, never cached across jobs.
- One job runs at a time. No parallel COM.

## G3. "Application is busy" / "Call was rejected by callee"

HRESULTs `RPC_E_CALL_REJECTED 0x80010001` and `RPC_E_SERVERCALL_RETRYLATER 0x8001010A` are thrown when SE is busy
(computing, or a **modal dialog is open**, which is common since you're using the same session). **[SDK]** same page.
Siemens' fix is an `IMessageFilter`. **pywin32 312 does not expose `CoRegisterMessageFilter`** **[LIVE]**.

**Handling:** in the worker, wrap each job in a retry loop on those two HRESULTs (back off 0.25 s up to 1 s,
give up after ~30 s). The tool then returns: *"Solid Edge is busy. Is a dialog open?"* along with the raw HRESULT.
Fallback if needed: register a real `IMessageFilter` via `comtypes` + `ctypes.oledll.ole32.CoRegisterMessageFilter`.
Also available: `app.SetOLEServerBusyTimeout(ms)`. **[TLB]** But that changes app-global state, so I'd avoid it.

## G4. Out-params and SAFEARRAYs from pywin32

makepy shows two different patterns: **[TLB][LIVE]**
- Pure `[out]` scalars (`VT_BYREF|VT_R8` = 16389, flag 2) default to `pythoncom.Missing`. Call with no args and get a tuple:
  `x, y, z, ax, ay, az = occ.GetTransform()`.
- `[in,out] SAFEARRAY(R8)*` (`VT_BYREF|VT_ARRAY|VT_R8` = 24581, flag 3) are **required** (`defaultNamedNotOptArg`).
  You must pass a seed array. pywin32 returns the out values in the result tuple:
  `mn, mx = body.GetRange([0.0]*3, [0.0]*3)`.
  **Verified 2026-11-22 [LIVE]:** plain Python lists work as seeds. `Body.GetRange` and `Occurrence.GetRangeBox` return `(min, max)` tuples.
  `Occurrence.GetTransform()` with no args returns a 6-tuple. No `VARIANT` wrapping needed so far.
- `Model.GetPhysicalProperties` mixes both patterns: 7 `[out]` scalars plus 6 `[in,out]` arrays. Seed the arrays (CoG 3, CoV 3,
  global moments 6, principal moments 3, principal axes 9, radii 3). **[TLB]** Sizes **verified [LIVE]**: the call returns a 13-tuple
  in signature order (status, density, accuracy, volume, area, mass, then the 6 arrays, then relative accuracy). It's read-only: the part's `Dirty` stayed False.
  A 2008 python-win32 thread shows SE out-param calls failing with "server threw an exception" when args were wrong. **[PYW]**
  ([thread](https://mail.python.org/pipermail/python-win32/2008-January/006840.html))
- Wrappers return early-bound typed classes: `Documents.Item()` gave `PartDocument` / `DraftDocument` objects directly. **[LIVE]**
  For a generic `DISPATCH` return (e.g. `ActiveDocument`, `EdgebarFeatures.Item`), use `win32com.client.CastTo(obj, "PartDocument")`
  or fall back to late-bound `getattr`.
- Fallbacks if pywin32 can't marshal a call: `comtypes` (installed), then `pythonnet` + `interop.SolidEdge*.dll` (ships in `Program\`).

## G5. Physical properties may be stale. Computing them is a write.

`GetPhysicalProperties` returns the **stored** values, which may be "not computed, out of date, or up to date".
Status 0 = out of date, 1 = up to date. Use `ComputePhysicalProperties*` to refresh. **[SDK]**
[Model.GetPhysicalProperties](https://support.industrysoftware.automation.siemens.com/trainings/se/107/api/SolidEdgePart~Model~GetPhysicalProperties.html)

**Handling:** `get_mass_properties` reads stored values and returns `status: "up_to_date" | "out_of_date"`.
It never computes on a non-scratch doc, because computing updates stored props and can set `Dirty`. **[INF]**
`ComputePhysicalPropertiesWithSpecifiedDensity` returns values without storing them **[INF]**. That could be a safe
read path, and I'll test it on a scratch doc first. Bounding box comes from `Body.GetRange` (pure geometry query).

## G6. Synchronous vs. ordered modeling

Your session runs **synchronous** parts (window title "Synchronous Part"). **[LIVE]** `PartDocument.ModelingMode` is
get/set (`Synchronous=1`, `Ordered=2`). **[TLB]** The `ProfileSets → Profile → ExtrudedProtrusions.AddFinite` workflow is the
classic **ordered** API. The SDK examples assume it. **[SDK]**

**Handling:** `new_part` sets `ModelingMode = seModelingModeOrdered` right after creating the scratch doc, before any feature.
`list_features` reads **both** `Model.Features` (ordered) and `DesignEdgebarFeatures` (PathFinder, includes synchronous features).

## G7. Base feature vs. later features

`Models.AddFiniteExtrudedProtrusion` creates the **base** feature and fails if called twice. Later protrusions go through
`Models.Item(1).ExtrudedProtrusions`. **[SDK]** (same page as G1)
**Handling:** `extrude()` checks `Models.Count`. If it's 0, use the base-feature path, otherwise `Model.ExtrudedProtrusions/ExtrudedCutouts`.

## G8. Profiles: `End()` returns a status instead of raising

`Profile.End(igProfileClosed)` returns an INT. A non-zero value means an invalid profile. **[TLB][SDK]**
**Handling:** check the return value and raise a clear error (`"profile not closed: status=N"`). Then delete the profile.
Hide profiles after use (`Profile.Visible = False`), as the SDK sample does.

## G9. Performance flags must always be restored

`DelayCompute`, `ScreenUpdating`, `DisplayAlerts` and `Interactive` are app-global. **[TLB]** Current values are all at defaults
(`False/True/True/True`). **[LIVE]** `Interactive=False` **locks you out of the UI**, so if we crash before restoring it, SE is frozen.
**Handling:** a context manager `perf_mode()` that saves the four values, sets them, and restores them in `finally`.
It runs only around write batches on scratch docs. `Interactive` is never touched by read tools. `DisplayAlerts=False` is only used
for a known prompt (e.g. "save changes?" when closing a scratch doc).

## G10. Attaching vs. starting

`win32com.client.GetActiveObject("SolidEdge.Application")` attaches to the running instance and already returns the
makepy-typed `Application`. **[LIVE]** If SE isn't running it raises `MK_E_UNAVAILABLE 0x800401E3`.
**[INF]** (standard ROT behavior; the SDK "Connecting" page shows the same pattern with `Marshal.GetActiveObject`.)
`Dispatch` / `EnsureDispatch("SolidEdge.Application")` **may start a second instance**, which is why Phase 0 generated wrappers
from the `.tlb` files instead.
**Handling:** the server **only attaches**. If SE isn't running, the tool returns "Solid Edge is not running. Start it and log in to Teamcenter."
We never auto-start SE: a background instance would trigger a SEEC/Teamcenter login and use a license.
If SE is closed mid-session, a call fails with `RPC_S_SERVER_UNAVAILABLE 0x800706BA` or `RPC_E_DISCONNECTED 0x80010108`.
The worker then drops its `Application` and re-attaches on the next call.

## G11. Templates

`app.GetDefaultTemplatePath(DocType)` and `Documents.TemplatePath` exist. **[TLB]** The root is `C:\Solid Edge 2026\Template`, and the
default standard is **ANSI Inch**. **[LIVE]** Your company templates are in `Template\Company\` (`CompanyPart.par`, `CompanyAssembly.asm`, `CompanyDraft.dft`).
New doc: `Documents.Add("SolidEdge.PartDocument", template_path)`. **[TLB]**
**Handling (decided):** no default template. The user picks per call. `new_part` without `template` returns the template list.

## G12. Teamcenter / SEEC: where the danger is

- `app.SolidEdgeTCE` exposes `CheckInDocumentsToTeamCenterServer`, `CheckOut…`, `SaveAsToTeamCenter`, `ReviseToTeamCenter`,
  `ExecuteWorkflow`, `DeleteProject`, `DeleteFilesFromCache`, `OnUndoCheckOutDocuments`… **[TLB]**
  **Handling:** `SolidEdgeTCE` is touched only in `se/tc_open.py`, with a 5-member allowlist (0.19.0, G63); `SEECEvents` and the `*BIDM` methods nowhere. `tests/unit/test_tc_guard.py` greps the code to enforce that.
- Teamcenter docs open as **`ReadOnly=False`** (checked out / in work), **[LIVE]** so `doc.Save()` would write into the SEEC cache
  and get uploaded on the next sync. `ReadOnly` is **not** a safety signal.
- **TC detection:** the doc's `FullName` is under the SEEC cache `%APPDATA%\Siemens\Solid Edge\SEEC` (from HKCU `SEEC cache`). **[LIVE]**
  Secondary hint: the window caption contains "Teamcenter". **[LIVE]**
- Silent writers to block on non-scratch docs **[TLB]**: `Save`, `SaveAs` (re-points the doc), `Close(SaveChanges=True)`,
  `Documents.Close()` (closes **all** docs), `PropertySets.Save` / `Properties.Save`, `Variables.Add/Edit`, `variable.Value/Formula` put,
  `SeekWriteAccess`, `Dirty` put, `Status` put, `Recompute`, `PhysicalProperties.Update`, `ComputePhysicalProperties`,
  `DrawingView.Update/ForceUpdate`, `DraftDocument.UpdateAll`, `PartsList.Update`.
- **Safe export path:** `SaveCopyAs(path)` writes a copy without changing the open doc's identity. **[TLB description]**
  Always use it for STEP/X_T/STL/PDF/DXF exports, and only to the scratch folder.

## G13. You're working in the same session

The user (you) keeps clicking around while Claude works. `ActiveDocument` can change between two tool calls. **[INF]**
**Handling:** tools take an optional `document` (full path or name). Write tools **require** an explicit scratch document handle
returned by `new_part`, never "whatever is active". Each job re-resolves the document by `FullName`.

## G14. makepy cache lives in %TEMP%

gencache wrote to `%TEMP%\gen_py\3.11`. **[LIVE]** Temp cleanup can delete it, and a half-written cache causes confusing errors.
**Handling:** at startup, `gencache.EnsureModule(guid, 0, 1, 0)` for each of the 7 libraries. That's cheap when the cache is present
and regenerates it otherwise. The cache could also be moved under the project via `win32com.__gen_path__`. Pick one in Phase 1.

## G16. Phase 3 findings (all [LIVE], 2026-11-22)

- **CompanyPart.par opens in synchronous mode.** `new_part` sets `ModelingMode = 2` (ordered) before any feature. This works on an empty doc.
- **`RefPlane.Name` returns system names** (`RefPlane_1`). "Top (xy)" is the PathFinder `EdgebarName`. Base planes are resolved by **normal vector** instead.
- **Sketch → model axes:** top: x→+X, y→+Y, normal +Z. **front: x→+X, y→+Z, normal −Y.** right: x→+Y, y→+Z, normal +X.
  `igRight` (2) = extrude toward the plane normal, `igLeft` (1) = reverse. Cutouts with `ProfileSide=igLeft` remove the inside of a closed profile.
- **`Models.AddFiniteExtrudedProtrusion` returns the `Model`**, not the feature. The feature is `Model.ExtrudedProtrusions.Item(1)`.
- **A Python list of Profiles works for `SAFEARRAY(DISPATCH)`** (`[prof]`). No VARIANT wrapping needed.
- **`Rounds.Add`: one edge per set.** `Rounds.Add(n, [e1..en], [r]*n)` works. `Rounds.Add(1, [[e1..en]], [r])` **succeeds silently but rounds only the first edge**.
  Caught only by volume check (17.4 mm³ vs 139.1 expected). Lesson: verify every geometry change numerically.
- **`Variables.Add(name, formula, unit)` reads numbers in the formula in DOCUMENT display units** (inches in CompanyPart): `"0.018"` → 0.4572 mm.
  Create at `"0"`, then set `.Value` (SI). `variable.Value` put is SI (verified 18 → 19.05 mm).
- **New part: `GetPhysicalProperties` returns `None` for the arrays** until mass props are computed once. Reported as `status: not_computed`.
- **`SaveCopyAs` to `.stp` works with `DisplayAlerts=False`**. It produces valid ISO-10303-21, and the open doc's FullName/Dirty are unchanged.
- **`PropertySets.Save()` after `Properties.Add`** commits a custom property (read back OK) on a scratch doc.

## G17. The dirty flag is not proof of read-only

The user reports SE marks a document changed after **any** interaction, even a view rotation. **[user]** So:
- "`Dirty` unchanged" is only weak evidence that a call didn't modify data. Prefer volume/geometry/property read-backs.
- `capture_view` moves the camera (then restores it), so it **may set Dirty on the user's document**. That's harmless for
  model data, but tell the user if it happens. **[INF: verify on a clean doc]**
- A document going dirty between calls is normal if the user is working in it. Check `logs/actions.log` before worrying.

## G18. Draft findings (all [LIVE], 2026-11-22/23)

- **Sheets:** `DraftDocument.Sheets` includes background sheets, a 2D-model sheet and one internal `DrawingViewSection`
  sheet per view (18 of 22 on a real Company drawing). Filter on `SectionType == igWorkingSection` for real sheets.
- **CompanyDraft.dft:** 3 working sheets (SECTION VIEWS, STONE, MAIN VIEWS; active = MAIN VIEWS), ANSI B 431.8 × 279.4 mm.
  The title block is a ~72 mm strip on the right, plus material/components tables top-left. Usable area ≈ x 8–352, y 8–232 mm.
- **`DrawingViews.AddPartView(link, orient, scale, x, y, type)`:** (x, y) = center of the view's box on the sheet.
- **`AddByFold(front, igFoldUp)` = TopView placed above; `igFoldRight` = RightView to the right** (third angle). Folded
  views follow the parent's position in their aligned axis and the parent's `ScaleFactor`. The dimetric is independent.
- **`DrawingView.Range()` = box on the sheet, including a constant 6.35 mm border each side** (12.7 mm total) at any scale.
- **`DrawingView.GetOrigin()` is a reference point, not the box center** (it can lie outside the view on real drawings).
  Move views relatively: `SetOrigin(origin + (target_center − current_center))`.
- Front view of the Company template looks along +Y (view vector (0,−1,0) reported), showing model X–Z.
- **Edge display (2026-11-28, GR-100 drawing, `explore/make_draft.py`):** `DrawingView.Defaults_ShowHiddenEdges /
  Defaults_ShowTangentEdges` change NOTHING on existing views. What works: `view.ModelMembers.Item(i).ShowHiddenEdges
  / ShowTangentEdges` and, for MULTI-BODY parts (each design body counts as another part),
  `view.ShowEdgesHiddenByOtherParts = False` - then `view.Update()` (scratch draft only). `DraftDocument` has no
  `DraftFilePreferences` property. Subdivision cushions leave short stub lines near their corners (patch seams drawn
  as visible edges). **User 2026-11-28: don't polish hidden / tangent lines - they do that hand work.**
- CompanyDraft usable area check: front + top stacked limit the scale (sofa 54 x 37 x 33 -> 1:11.6 fit-to-page).

## G19. Creating multi-body parts ([LIVE], 2026-11-23, explore/multibody_spike2.py)

- `Models.AddBody(igPartType=1, "NAME")` does **not** create a Model immediately (`Models.Count` unchanged, no body
  with that name yet). The **next base-feature call** creates the new design body with that name and makes it active:
  - ordered: `Models.AddFiniteExtrudedProtrusion(...)` after AddBody gives a separate body (verified volumes exact).
  - synchronous: `Models.AddBoxByTwoPoints(x1,y1,z1, x2,y2,z2, angle, depth, plane, igRight, False, None, 0)`
    after AddBody gives a separate body (verified).
- Calling `Models.AddFiniteExtrudedProtrusion` again **without** AddBody merges into the active body (one body).
- `Model.BodyName` is settable (rename "Design Body_1" → "SIDE PANEL" works). `Model.IsBodyActive` shows the active body;
  `Model.ActivateBody()` exists (switching back to an existing body: not yet tested).
- Body booleans exist: `Model.Unions / Subtracts / Intersects`. Sketch curves exist: `Circles2d.AddByCenterRadius`,
  `Arcs2d.AddByCenterStartEnd`, `Arcs2d.AddAsFillet`.

**Synchronous multi-body, verified end-to-end (explore/sync_spike*.py, tests/live_phase5.py 18/18):**
- `AddBoxByTwoPoints` **ignores the z of its points**: it places the box on the plane it's given. Use an offset
  plane at the base height (`RefPlanes.AddParallelByDistance(top, z)`).
- `ProfileSets.Add().Profiles.Add(plane)` sketches work in synchronous mode (no need for `Sketches`).
- New body from a sketch: `AddBody(name)` then `Models.AddFiniteExtrudedProtrusion(1, [prof], side, depth)`.
- **Add to an existing body:** `model.ActivateBody()` then `Models.AddFiniteExtrudedProtrusion` merges into it.
- **Targeted cuts:** `model.ExtrudedCutouts.AddFiniteMultiBody(1, [prof], igLeft, side, depth, n, [bodies])` and
  `AddThroughAllMultiBody(1, [prof], igLeft, side, n, [bodies])`. The array must hold **`Model.Body` objects**
  (not Models). Only the listed bodies change; verified with a body directly underneath staying untouched.
- `Rounds.Add(n, edges, radii)` on the body's own Model works in sync (same one-edge-per-set rule).
- `Arcs2d.AddByCenterStartEnd(center, start, end)` goes **counter-clockwise**: a rounded rectangle drawn CCW with
  keypoint relations (line end ↔ arc start=1, arc end=2 ↔ next line start) gives the exact area w·h − (4−π)r².
- Sync box primitives automatically get **live 3D dimensions** (shown in the document's units).

## G20. Editing bodies in place, view orbit, live dimensions ([LIVE], 2026-11-23)

- **`Model.SyncLinearMove(n, faces, 0 /*ExtendTrim*/, 1 /*SelectSetPrecedence*/, None, 0,0,0, dx,dy,dz, None,
  dist_m, False, False)`** moves exactly the faces passed. One face = resize that side; all of the body's faces
  (`Body.Faces(igQueryAll=1)`) = move the body. Touching and coplanar faces of OTHER bodies do **not** follow
  (explore/edit_spike3.py, tests/live_design_tools.py). Identify a side's faces by `Face.GetRange` being flat on the
  axis at the body's min/max (several faces when a cut splits the side).
- Live 3D dimensions (`doc.PMI.Dimensions`, 3 per box): **setting `Dimension.Value` silently does nothing**
  (no error, no geometry change; the dims are driven, `Constraint=False`). `GetRelated(i)` gives the two faces, but
  in a local frame. Use SyncLinearMove instead. `SetPMIEditDirection` enum: 1 origin, 2 measured, 3 symmetric.
- SyncLinearMove **refuses to GROW a round body's flat end face** (hollow cylinder 0.75..19.25 -> 20): E_FAIL
  0x80004005 for every MoveConnectedFace (0/1/2) x Precedence (1/2) combination, and Solid Edge pops a modal
  "Direct Modify: The attempted modification cannot be made. Change the Design Intent settings..." dialog that
  blocks the session until the user clicks OK. Shrinking the same faces worked. Now wrapped in quiet_alerts.
  Workaround: extrude(mode="add", body=...) + re-cut.
  **UPDATE 2026-11-24 (explore/lengthen_spike.py, tests/live_length.py): growing round AND hollow end faces now
  works** (solid D4 cylinder and D4/D3 tube 50 -> 55 -> 50, exact volumes; hollow post with caps inside both ends
  20 -> 22, caps unchanged), with live rules suspended + ExtendTrim + SelectSet precedence. The 2026-11-23 failure
  was most likely Design Intent (live rules) still active at the time. `set_length` tool builds on this.
- PMI route for lengthening: `doc.PMI.Dimensions.AddDistanceBetweenObjects(face1, pt, False, face2, pt, False)`
  between the two end faces returned **None** (no error, no dimension). Not needed: face moves cover the user's 3
  buttons (one end / other end / symmetric).
- **A synchronous part became unusable** (every new extrude, with or without AddBody: E_FAIL 0x80004005) after
  (a) refused SyncLinearMove attempts on its round body and (b) deleting its LAST body. Which one caused it is
  unknown. delete_body now refuses to delete the only body: create the replacement first, then delete + rename.
- `delete_body`: a Model's feature collections (e.g. `BoxFeatures`) also list OTHER bodies' features. Decide
  ownership per feature via `feature.Faces(igQueryAll)` -> `face.Body` fingerprint (volume + range); refuse when
  a feature's faces span several bodies (shared multi-body cut).
- **`doc.PMI.ShowDimensions = False`** hides them all (document-wide, like PathFinder's PMI toggle); marks dirty.
- `View.RotateCamera(angle, cx,cy,cz, ax,ay,az)` takes **degrees**; the eye orbits the given center; doesn't set Dirty.
- Two captures in the same second overwrote each other; capture names now include milliseconds.

## G21. Mirror in a synchronous multi-body part ([LIVE], 2026-11-24, explore/mirror_spike.py)

- `Model.MirrorCopies.AddSync(n, [features], plane, False)` works: mirrors exactly (incl. cuts) but the copy is
  **merged into the SOURCE body** (one design body, two lumps). AddBody first, or a seeded + ActivateBody'd target
  body, does not change that.
- `AddSync(..., True)` (detach) = separate copy, correct geometry, but as a **construction body**
  (`doc.Constructions`). Same for `Model.Detach(faces)` and for `ConstructionModel.SaveBody(x_t)` +
  `Models.AddBodyFeature(x_t)` (BodyFeature lands in Constructions even with a pending/active design body).
- `Models.AddByConstruction(body | constructionModel)`: E_NOINTERFACE 0x80004002. `Models.AddBodyByTag(tag)` returned
  the FIRST model (renaming it renamed LEFT SIDE!) and added a construction. ConstructionModel has no Delete;
  deleting the MirrorCopy feature removes its construction body.
- `MirrorParts.AddByBodies(plane, 1, [body], False)` returns a MirrorPart but changes nothing.
- `MirrorCopies.AddSyncEx(..., [in,out] SAFEARRAY)` crashed the Python process (exit 5, no traceback) through
  the makepy wrapper. **Works through raw `_oleobj_.InvokeTypes`** with explicit arg types and the out array
  seeded `[None] * 16` (design._mirror_sync_ex). Passing `[model.Body]` (the body itself) works.
- **SOLVED = the user's workflow:** Mirror with Detach Faces ON + Persist Mirror Associativity OFF
  (`AddSyncEx` option 2) -> copy is a construction body -> **Toggle Design/Construction** =
  `doc.Models.ToggleToDesigns.Add(1, [construction.Body])` -> new design body "Design Body_N" -> rename.
  No construction body left behind. `mirror_body` tool, tests/live_mirror.py 12/12.

## G22. Hole command ([LIVE], 2026-11-24, explore/hole_spike.py, tests/live_hole_feature.py)

- `doc.HoleDataCollection.Add(type, diameter_m, CounterboreDiameter=, CounterboreDepth=, CountersinkDiameter=,
  CountersinkAngle=, BottomAngle=)`: types 33 simple, 34 counterbore, 35 countersink (36 counterdrill, 37 tapped,
  38 tapered). Lengths in METERS, **angles in DEGREES** (default CountersinkAngle 82; radians give a nearly
  straight sink, no error). BottomAngle 0 = flat; 118 = drill point, depth measured to the flat shoulder.
- Hole positions: profile on the face plane with `Profile.Holes2d.Add(x, y)`, then `End(1)` = 0.
  **Several Holes2d points in ONE profile cut only the first hole** -> one profile per hole, all passed to
  `Model.Holes.AddSyncMultiBody(n, profiles, side, igFinite 13 | igThroughAll 16, depth_m, data, 1, [body])`,
  which cuts ONLY the listed bodies. `side` = igRight along the plane normal, igLeft against it.
- Volumes match hand calculations exactly for simple / V-bottom / counterbore / countersink.

## G23. Angled / tilted reference planes ([LIVE], 2026-11-24, explore/plane_frame_probe.py, tests/live_angled_plane.py)

- `RefPlanes.AddAngularByAngle` via part.sketch_plane (tries sign/side/pivot variants, keeps the one whose normal
  matches). Tilt sign is the right-hand rule about +axis: a front-plane panel hinged at its bottom edge LEANS BACK
  (+Y) with tilt_deg = -10 about x.
- A plane's sketch frame differs from its base plane (tilted front plane: sketch x = -X, while the plain front
  plane has +X). Read it with `Profile.Convert2DCoordinate(x2d, y2d)` -> 3D (meters, out-params as a tuple).
- **Deleting the helper profile, or its ProfileSet, also deletes the reference plane it sits on**; later calls on
  the plane fail with 0x80010108 "object invoked has disconnected from its clients". Keep the helper, hidden.
- Keep the frame directions at full precision: rounding them to 1e-6 put 700 mm corners ~0.0007 mm off
  (volume off by ~3 mm3).

## G24. Thin Wall ([LIVE], 2026-11-24, explore/thinwall_spike*.py) - CRASH HAZARD

- **`Model.Thinwalls.Add(side, t, OpenFaces)` with open faces CRASHED SOLID EDGE.** Every way of passing the open
  faces (list, VT_ARRAY|VT_DISPATCH, with or without the optional unique-thickness args) gave 0x80010105
  "The server threw an exception"; after ~10 of those, Edge.exe died (APPCRASH, c0000374 heap corruption,
  8:28 PM). **Do not call Thinwalls.Add with OpenFaces again** (spike4 was never run against a live session).
- The body must be ACTIVE (`Model.ActivateBody()`) - user rule, confirmed: not active = call "succeeds", no change.
  Active + NO open faces = works (closed hollow shell, exact volume). Deleting that ThinWall feature did not undo it.
- Thin Wall with NO open faces works on any body (box or extruded, last built or not) when activated
  (explore/thinwall_probe.py: 4 layouts, exact closed-shell volumes).
- **A cut through a wall of a thin-walled body is absorbed into the Thinwall feature as an open face (geometry
  correct, no ExtrudedCutout in the tree) but throws 0x80010105 every time.** Don't rely on it.
- `thin_wall` tool therefore: no open faces -> Thinwalls.Add (closed shell); with open faces -> ONE pocket cut
  of the inside region into the solid body from an open face (through when both ends of that axis are open).
  Same shape as Thin Wall with those faces open, zero exceptions. tests/live_thin_wall.py 6/6.
- When the user is in a command (e.g. demoing Thin Wall in their own part), API calls can fail too: ask them to
  finish/close it first.
- **Extrude with thin wall works and is exact:** `Models.AddExtrudedProtrusionWithThinWall(1, [profile], igRight,
  igFinite 13, igRight, depth, None, 1, None, 44, 0.0, 44, 44, 0.0, 0, 44, 44, 0.0, 0.0, igNone 44, 44, 0.0, None,
  1, None, 44, 0.0, 44, 44, 0.0, 0, 44, 44, 0.0, 0.0, True, False, True, thickness, side)` after AddBody ->
  new named body. side igInside 4 = wall inside the sketch (OD = circle), igOutside 5 = wall outside.
  D4 x 20 in, 1/4 wall: 965277.748 / 1093981.447 mm3 = hand calc exactly.

## G25. Revolve / loft / sweep + exact ranges ([LIVE], 2026-11-24)

- **Revolve** (explore/revolve_spike.py): one profile = closed outline + axis line (an outline edge or a separate line)
  via `Profile.SetAxisOfRevolution(line)` -> RefAxis; `Models.AddFiniteRevolvedProtrusionSync(1, [prof], axis,
  igRight, angle)` after AddBody. **Angle in RADIANS** (360 -> E_FAIL). Cut: `RevolvedCutouts.AddFiniteMultiBodySync(
  1, [prof], axis, igLeft, igRight, angle, n, bodies)`. Pappus check exact.
- **Loft** (explore/loft_spike.py): `Models.AddLoftedProtrusion` works in sync parts ONLY with explicitly typed
  arrays (plain lists -> E_FAIL): VT_ARRAY|VT_DISPATCH sections, VT_ARRAY|VT_I4 [48]*n, VT_ARRAY|VT_VARIANT of
  VT_ARRAY|VT_R8 origins (one vertex per section, own 2D coords), empty VT_ARRAY|VT_VARIANT segment maps, tangents 44.
- **Sweep** (explore/sweep_spike.py): OPEN path profile = lines + arcs joined by keypoints, `End(0)`; section square
  to the path start; `Models.AddSweptProtrusion(1, [path], [48], 1, [section], [48], [origin], [], igRight, 44, 0,
  None, 44, 0, None)` typed like loft. Volume = area x path length exactly.
- **`Body.GetRange` is LOOSE on spline (B-surface) faces**: lofted D100 vase read D124.9; `Body.GetExactRange` gave
  D100.27. Same for planar / cylindrical bodies. All body boxes now go through part.body_range (exact first).

## G26. Chamfer ([LIVE], 2026-11-24, explore/chamfer_spike.py, tests/live_chamfer.py)

- `Model.Chamfers.AddEqualSetback(n, [e1..en], d)`: **one edge per set**. As ONE set (`1, [[e1..en]]`) only one edge
  is chamfered and no error is raised (same trap as Rounds.Add, G16). The volume check caught it (1875 vs 8583).
- `AddUnequalSetback(refFace, n, edges, d1, d2)`: d1 lies on the reference face. Every edge must be on that face.
- `AddSetbackAngle(refFace, n, edges, d, angle)`: angle in RADIANS; depth on the other face = d * tan(angle).
- Exact checks: straight outer edge d1 d2 L / 2, minus d1^2 d2 / 3 per corner where two chosen edges meet;
  circle rim (Pappus) pi d1 d2 (r - d1/3) for a post top, pi d1 d2 (r + d1/3) for a hole rim. 3 edges per corner:
  not predicted (tool says so).

## G27. Patterns ([LIVE], 2026-11-24, explore/pattern_spike.py, explore/pattern_body_spike.py, tests/live_pattern.py)

- `Model.Patterns.AddByRectangular(n, feats, plane, nx, ny, sx_m, sy_m, angle, 2 = sePatternFixedOffset, 1)` and
  `AddByCircular(n, feats, plane, count, angle_RAD, [x, y, z]_m, 2, 1 = left side, False)` work in sync parts on
  cut / Hole features (exact volumes). Pattern X / Y follow the plane's sketch axes: top (X, Y), front (X, Z),
  right (Y, Z); positive spacing goes toward +axis.
- Patterning a body's OWN features (its Box_n etc.) merges the copies INTO that body. To get separate bodies:
  `Model.Detach(faces of one copy)` -> construction body -> `Models.ToggleToDesigns.Add(1, [construction.Body])` ->
  rename; repeat per copy; the source returns to its own size and no construction bodies remain.
- Copies that touch or overlap fuse into one lump and can't be detached: pattern_body requires spacing > size.

## G28. Tapped (threaded) holes - NOT solved; DROPPED by the user 2026-11-24 ([LIVE], explore/tapped_*.py)

- Thread tables: `C:\Solid Edge 2026\Preferences\HOLES.TXT` (nominal; internal minor; external minor; designation;
  family; inch section in inches). A threaded hole is MODELED at the internal minor diameter (M6 -> 4.917,
  1/4-20 UNC -> 0.1959 in); the thread itself is cosmetic.
- `HoleDataCollection.Add(type, ...)` loads the user's SAVED last-used Hole settings unless
  `IgnoreSavedDefaultValues=True` (first try read HoleType 36, diameter 0).
- `HoleType = 37 (igTappedHole)` / 38 are never accepted: they read back as 36 (counterdrill), and a hole made
  with it is a counterdrill (removed 1925 mm3 for "M6").
- Simple (33) + thread fields: `ThreadNominalDiameter` set AFTER creation switches ThreadDepthMethod 44 -> 13
  (finite, default 0.0508). But the hole made with it was D10.0 and the feature's thread data read back as
  minor = nominal = -0.0254, description "" (lost). Without nominal: a plain D6 hole (thread data ignored).
- `ThreadDataByDescription = "M6"` fills nothing. `AddEx(37, Standard="ISO Metric", Size="M6")` gives a D6.4
  CLEARANCE hole (useful for bolt holes) but still type 36.
- `Model.Threads.Add / AddEx(data, 1, [wall], [top face or edge])` (Thread command) -> E_INVALIDARG with plain
  lists and with typed arrays.
- Next step: read the HoleData of a threaded hole the USER makes in the UI (read-only) and copy it.
- 2026-11-24: Thread plan CANCELLED by the user (with the Extrude thin-wall option and Box at an angle).

## G29. Surfacing ([LIVE], 2026-11-24, explore/surf_spike1..5.py, explore/surf_probe.py) - STARTED

- **NEVER call `PartDocument.Recompute()`, not even on scratch parts: it WIPES synchronous geometry.** Spike 4: after
  Recompute every design body and surface read "no body"; the next Save made it permanent (empty part).
- **Some results are DEFERRED until `doc.Save()`**: a thickened body (`Models.AddThickenFeature`) and a Replace Face
  volume change are not readable in the same job (sleep 4 s, `Application.DoIdle()`, Recompute: no); right after
  `doc.Save()` (scratch) they read exactly. Extruded / revolved / bounded / lofted / offset / stitched surfaces are
  readable at once.
- Typed arrays: params declared `ARRAY(DISPATCH)&` (24585: profiles, faces, edges, surfaces) take a PLAIN Python list;
  a `VARIANT(VT_ARRAY|VT_DISPATCH)` wrapper is rejected in Python ("Objects for SAFEARRAYS must be sequences").
  VARIANT wrappers only for params declared VARIANT (LoftedSurfaces.Add, like AddLoftedProtrusion).
- Surfaces live in `doc.Constructions` ("Surface Body_n", `Body.IsSolid` False); measure with `Face.Area` (m2).
- **Extruded surface**: `Constructions.ExtrudedSurfaces.AddFinite(1, [open profile End(0)], side, depth_m, False)`.
  Synchronous (ModelingModeType 1), area exact. igSymmetric works (depth = total? spans +-0.5 m for 1.0).
- **Revolved surface**: `RevolvedSurfaces.AddFinite(1, [prof], axis, igRight, angle_RAD, False)` with the axis from
  `Profile.SetAxisOfRevolution(line)` and `End(16)` (igProfileRefAxisRequired). Synchronous, area exact.
  `AddFiniteSync` -> E_NOINTERFACE (0x80004002) with the returned axis and with the Line2d: don't use it.
- **Thicken -> NEW body**: `Models.AddBody(1, name)` then `Models.AddThickenFeature(side, t_m, n, [faces])`
  (result after Save). **side igRight = along the face normal** (`Face.GetNormal`), igLeft = opposite. Arc front
  R925 x 400, t 19: both sides exact (4691675.747 / 4596285.871); lamp shade cone t 3: exact (Pappus). The same
  surface can be thickened again (it is not consumed). Feature "Thicken_n" is synchronous.
- **Bounded surface** (Surface Patch): `SurfaceByBoundaries.Add(n, [edges])` RETURNS A TUPLE (edge array is
  [in,out]): take `[0]`. Capping a circle edge: flat disc, area exact, synchronous.
- **Stitch**: `StitchSurfaces.Add(n, [construction .Body objects])` (features -> "can not be converted to a COM
  object"). Shade + cap = 2 faces, area exact, synchronous; the inputs' construction bodies become empty.
- **Offset surface**: `OffsetSurfaces.Add(side, d_m, face)` area exact, but ModelingModeType 2 at creation.
- **Lofted surface**: `LoftedSurfaces.Add(2, VARIANT(dispatch profiles), VARIANT(I4 [48,48]), VARIANT(origins),
  44, 44, 44, 0.0, 44, 0.0, 0, VARIANT([]), False)` - area = numeric ruled blend (0.0007 %). Mode 2 at creation.
- **Replace Face**: `Model.ReplaceFaces.Add(face, surface_face)` -> block top replaced by an arc surface, volume
  exact after Save. ModelingModeType stays 2 (= seModelingModeOrdered?) - check PathFinder for an Ordered group.
  Base RefPlanes also report 2 in pure synchronous parts, so 2 alone does not prove a hybrid part.
- **BlueSurf WORKS** (explore/surf_spike6..10.py; recipe from the SE 107 API example SolidEdgePart~BlueSurfs~Add):
  cross sections = `Profile.CurveBody.Curves` (NOT the profile: profiles / 2D arcs -> E_INVALIDARG 0x80070057),
  origins = `Profile.CurveBody.CurveVertices.Item(1)` (Item(1) = the arc END vertex, Item(2) = start; same index on
  every section), all four tangent types igNatural (113), magnitudes 0.0,
  `BlueSurfs.Add(n, curves, origins, 113, 0.0, 113, 0.0, n_guides, guides_or_[None]*n, 113, 0.0, 113, 0.0, False,
  False)` (may return a tuple: take [0]). Profiles from doc.Sketches.Add() AND from doc.ProfileSets.Add() both work.
  Synchronous (ModelingModeType 1). Two arcs: area = ruled blend exactly (251261.433, same as the lofted surface).
  **Guides**: `guides = [guide_profile.CurveBody.Curves]`, NumGuideCurves = len; a 3-point arc
  (`Arcs2d.AddByStartAlongEnd`, in the 2D typelib) on the Right plane through both section middles -> surface bulges
  exactly to the guide (range y -4120); two side guides on planes x = +-300 through the section ends -> middle
  reaches exactly y0 - 130. Map model points to sketch coords with `part.plane_frame` (no axis guessing).
  Thicken into a body works (chair back 15 mm: volume = 0.98 x area x t, concave side).
- **BlueSurf with 3+ sections FAILS** in 12 variants: E_NOINTERFACE (guides [None]*3, natural) or E_FAIL (matched
  origins either end, origins None, guides [] / None / [None]*1-3 / dummy curves, igNone tangents, straight-line
  sections, ProfileSets). Adding the middle section afterwards: `SetCrossSections` ok but `SetOrigins` ->
  E_NOINTERFACE, surface unchanged. Failed attempts leave NO feature behind. Workarounds that work: Lofted surface
  through 3+ sections (passes exactly through the middle one), or BlueSurf 2 sections + guide curves. Next idea if
  needed: read GetCrossSections / origins of a 3-section BlueSurf the USER makes in the UI (read-only).
- ModelingModeType constants: seModelingModeSynchronous = 1, seModelingModeOrdered = 2.
- **Split body by a surface WORKS** (explore/surf_spike11.py, SE 107 example): `model.Splits.Add(1, [model.Body], 1,
  [surface ConstructionModel.Body], 0, 0)` (0 = igCreateMultipleDesignBodiesOnNonManifoldOption; 2 = single design
  body, 1 = fail). Block 600x400x300 split by an arc surface: BLOCK keeps the bottom (45773149.2) and a NEW body
  "Design Body_2" gets the top (26226850.8): both exact, readable immediately (no Save needed). Rename the new body.
- **Intersection curve WORKS**: `Constructions.IntersectionCurves.Add(face1, face2)` with single Face objects ->
  arc surface x plane at z 200 = exactly the arc at z 200. Synchronous.
- **Project curve WORKS** (spike 12): `Constructions.ProjectCurves.Add(sketch_profile.CurveBody.Curves.Item(1), face,
  sketch_plane, 6 igBoth, 82 igProjectOptionProject)` -> D100 circle on the Front plane projected onto the arc
  surface: range exactly x -50..50, y -1050..-1048.65, z 150..250. The Curves COLLECTION / Circle2d / profile as
  the curve -> E_NOINTERFACE; igRight/igLeft untested once igBoth worked.
- **Keypoint curve WORKS**: `KeyPointCurves.AddEx(n, [0]*n (igSpacePoint), [None]*n, [0]*n, [x,y,z,... m], 1, 1)`
  (natural ends) passes through the free points. EdgeSet `[]` -> E_INVALIDARG.
- **Trim surface WORKS the user's way** (2026-11-24, user's UI demo: target surface, TOOL = another SURFACE crossing
  it, then pick the REGION; explore/surf_spike14.py, SE 107 example SolidEdgePart~TrimSurfaces~AddByPointOnFace):
  `target_feature.Parent.TrimSurfaces.AddByPointOnFace(3, [x, y, z] (m, a point ON the region), 3, [dx, dy, dz],
  1, [target_feature.Faces(1)], 1, [tool_feature.Faces(1)])` - target/tool elements are FACES COLLECTIONS.
  **The picked region is REMOVED** (arc 400 high cut by a flat surface at z 300: point above -> 183315.032 left =
  R*theta*300 exact; point below -> 61105.011 = R*theta*100 exact). Result immediate (no Save). The tool surface
  stays. The direction must HIT the target face at the point (use the face normal): (0, 0, 1) on a vertical surface
  -> E_FAIL; (0, 1, 0) works. The returned object has no Name/ModelingModeType (read areas from the target faces).
- **Curve-based Trim / Extend surface FAIL** (spikes 11-13): `ConstructionModel.TrimSurfaces.Add` with sketch curves,
  Circle2d, an open line, or edges of a curve PROJECTED onto the surface -> E_NOINTERFACE (Circle2d: E_FAIL);
  `ConstructionModel.ExtendSurfaces.Add(face, edges, d, igESNatural)` / `AddEx(edges, d, 3)` with feature or body
  edges -> E_NOINTERFACE / E_FAIL. Spikes 15-16 (user: Extend = pick ONE edge, drag outward, never shorten): on a
  FRESH surface every first call -> E_NOINTERFACE: Add(face, natural) / AddEx(linear, tangent) / Add1(.., target
  surface body = "extend up to"), edges from the FACE's own `face.Edges` (as the SE 107 Add1 example) or from the
  feature/body, owner feature.Parent or Constructions.Item(1), cylinder and BlueSurf alike. A failed try spoils the
  surface: later calls on it give E_FAIL / E_INVALIDARG.
- **Extend = API LIMITATION in synchronous parts (confirmed 2026-11-24 with the USER's UI demo)**: the UI Extend
  (Select Edges: Chain -> Extent: Extend To / Finite Extent + Distance, Extent Type) made "Extend Surface_1",
  synchronous (mode 1), status OK, in `doc.Constructions.Item(1).ExtendSurfaces` - the same collection the API
  uses (top 400 -> 458.09, area exact for a straight natural extension). But on that UI-made feature EVERY API read
  fails with the same E_NOINTERFACE (0x80004002): Distance, ExtensionType, Target, ShowDimensions, GetDimensions
  (Suppress: 0x80004021). The ExtendSurface API interface is not implemented by synchronous extends, so it can
  neither create nor read/edit them. Workarounds: create surfaces at the final size (bigger extent / angle /
  longer sections), or make them oversized and Trim (AddByPointOnFace works). explore/extend_probe.py reads it. The ConstructionModel IS the right interface (checked). Likely ordered-only;
  not pursued (synchronous rule). Workarounds: draw the wanted boundary directly (bounded surface from sketch
  curves works), or Split + delete the unwanted piece.
- Projecting onto a surface makes that surface's `ConstructionModel.Body` unreadable afterwards (E_NOINTERFACE);
  a lofted surface's ConstructionModel.Body is unreadable until Save (E_FAIL) - read areas from the FEATURE's Faces.
- Spike harness lesson: return only plain data from the COM job; a COM object in the result made json's
  default=str call it on another thread -> 0x8001010E "interface marshalled for a different thread".

## G30. Smooth spline-section lofts for upholstery ([LIVE], 2026-11-27/28, MODEL, explore/spline_loft_spike*.py)

- **Spline sections**: `BSplineCurves2d.AddByPointsWithCloseOption(4, n, flat_m, True)` = one closed C2 curve
  (no facets). A B-spline's keypoints are its FIT points: its end keypoint is n-1 (index 1 -> Profile.End -103).
- **Matching points without creases (spike 16)**: deep U sections (shell with arms) fold as single closed splines;
  OPEN pieces joined by keypoints loft but leave a CREASE line at every joint (spike 14, seat front / lip centre).
  Fix: ONE closed spline, then `BSplineCurve2d.SplitAtPoints(x1, y1, x2, y2)` -> 2 pieces of the same curve; the
  loft merges them into ONE smooth face. Further cuts: `piece.SplitAtPoint(x, y)` on the piece that holds the point
  (E_INVALIDARG on the others; on the still-closed curve too). `GetClosestPoint` raises E_UNEXPECTED on spline
  pieces. Tangent relations between open pieces: `AddTangent` E_FAIL; `AddEqualDirection` /
  `AddTangentEqualCurvature` solve (End 0) but the loft then makes NOTHING (spike 15). Server: sketch_from_points
  split_at does the split; falls back to open pieces and says "corner joints" if a split call fails.
- **Lofts fail SILENTLY** (no error, no body): the server checks the volume. A failed loft SPENDS the pending
  AddBody: even a known-good loft into it fails afterwards (spike 20) -> call add_body again (same name OK, spike 21).
  A loft that RAISES (0x80004005) spends it too: the server now clears the pending body on both paths.
- **One-loft closure limit (v12)**: a cushion pillow side lofts in one go only to f ~0.993 (k ~0.12); thinner
  sections fail the multi-section loft although every pair lofts, and lofting those tip sections INTO the body
  fails as well. Hide the cap instead (skill seating: pillow_end toward / corner_mm).
- **Tiny end sections**: pairs loft, but the 2-3 smallest sections at a tip break multi-section lofts when the
  shape changes faster than the spacing (offset domes: a thin tail vanishes -> back end jumps 52 mm). What lofts in
  ONE go: copies scaled about the section's own MID-LINE (thickness x k, k = sqrt(1-f^2), length nearly kept) -
  shell nose v4 to f 0.999, seat pillow sides to k 0.1. A section with a deep notch (back cushion tuft seam)
  pinches: stop at k ~0.24.
- **Hide end caps by orientation**: cushions lofted SIDE TO SIDE (x = const side profiles) carry the rounded front /
  top in every section; the remaining caps are at the sides (pillow sides).
- Rounds on loft caps: OK on clear-angle 2-piece cap edges (seat R15 mm, 2026-11-27) but the result was a flat
  panel; on a thin lens cap R2 mm "worked" with a -1,019,077 mm3 (4 %) volume change and no visible change
  (v10, 2026-11-28) - UNTRUSTED, not used.
- **delete_body on a multi-feature LOFT body (v9)**: 5 lofted features listed; afterwards 2 still existed, 3 became
  "Face Set" features and the body kept its full volume (check MISMATCH). delete_body is only verified on extruded
  bodies; for loft bodies rebuild in a new part (or close without saving) until fixed.

## G31. Subdivision modeling ([LIVE], 2026-11-28, explore/subd_spike1..5.py, subd_probe.py) - STARTED

User: "approach an advanced surfacing method: Subdivision Modeling in the Surfacing tab"; "the most important thing
is the designing logic, quite similar to Blender subdivision". SE's subdivision is based on OpenSubdiv (Siemens
blog). API = makepy Part typelib:
- `PartDocument.Constructions.SubdivisionFeatures.AddBox(center[3], dirX[3], dirY[3], dirZ[3], L, W, H, sx, sy,
  sz)` (m) -> "Subdivision Feature_1", ModelingModeType 1 (SYNCHRONOUS). Also AddCylinder / AddSphere / AddTorus.
  Creates 2 ConstructionModels: "Subdivision Body_1 Cage" (= feature.Parent) and "Subdivision Body_1".
  `feature.GetSubdivisionBodies()` -> (n, cage bodies, subdivision bodies). Cage faces planar; the subdivision
  body's faces are B-spline.
- DRAG works: `cage_cm.SyncLinearMove(1, [face], 2, 0, None, 0,0,0, dx,dy,dz, None, dist_m, False, False)` with
  faces from the FEATURE (`feature.Faces(1)`), connected type 2, precedence 0. Cage-body faces / vertices / edges,
  or precedence 1 (the design-body pattern): E_INVALIDARG. `SetSubdivisionLiftSegmentCount(1, 1)` + move did NOT
  extrude (face count unchanged) - lift mode not found yet.
- `cage_cm.CageScale(n, faces, centre, 3 directions, 3 scales)` works (top faces x1.5); `cage_cm.CageOffset(1,
  [face], 0.03, 0, 1)` works (push along the normal); `feature.SplitFacesWithOffset(1, [face], 30.0)` = inset
  works (+faces).
- `Models.ToggleToDesigns.Add(1, [subdivision body])` -> a DESIGN body copy ("Design Body_1"); the feature stays.
- EDGE BLEND (`feature.SetBlendValue(edge, v)` / GetBlendValue): **3.0 = SMOOTH, 0.0 = SHARP crease** (codes;
  non-integers -> 3, >= 4 -> 2; 1 / 2 = in between). Spike 6: a SPHERE / TORUS primitive has every edge AND vertex
  at 3.0 and its body lies INSIDE the cage (Catmull-Clark). The BOX primitive is SHARP BY DESIGN (Siemens fact
  sheet: "box and cylinder shapes allow sharp edges with smooth flowing surfaces"): its cage edges 0, vertices
  refuse blends; setting its edges to 1-3 gives wavy fins OUTSIDE the cage -> don't smooth a box primitive.
  **Start organic shapes from AddSphere(..., level 1) = a smooth CUBE cage (6 faces)**; level 2 / 3 = the same limit
  surface with a pre-subdivided cage (96 / 384 faces). A feature's Edges / Faces = cage + body (cage faces planar
  geom type -1909484335, body faces B-spline). Every blend change rebuilds the cage: re-fetch edges after each one.
  Crease the 4 top edges of a cube cage -> flat, sharp-edged top on a soft body (spike 8).
- LIFT = extrude: `cage_cm.SetSubdivisionLiftSegmentCount(1, 1)` then SyncLinearMove(..., bCopy=False) on a feature
  face of a SMOOTH cage -> +4 cage faces (side walls), e.g. a dimple pushed into a cushion (spike 7). bCopy True ->
  E_INVALIDARG. (On the sharp box in spike 4 the same move added no faces.)
- Edge loops: `feature.SplitFacesUniform(n_splits, n_faces, faces, start_ref_edges, end_ref_edges)` works (refs =
  each face's opposite edges); spike 8 gave 6 -> 8 faces with an uneven result - refine the reference edges.
- SYMMETRY: `feature.StartSymmetry(RefPlane, 0)` (part.resolve_plane(doc, "right")) -> moving the +X face moves
  the -X side too; `StopSymmetry()` produces the full cage (22 faces in spike 8).
- Inset (SplitFacesWithOffset) added faces on the box (spike 4), not visibly on the level-2 sphere (spike 7).
- **2026-11-28 spikes 9-12 (after the user's webinars, `../_reference/vid1|vid2`) - CORRECTIONS:**
  - `SyncLinearMove` arg 3 = **MoveConnectedFaceTypes: 0 ExtendTrim, 1 TIP (plain move), 2 LIFT (extrude)**
    (`seMoveConnectedFaceType*` in the typelib). Type 2 = what every earlier spike used, so EVERY move extruded
    (+4 faces per face; spike 9's lumpy blob). `SetSubdivisionLiftSegmentCount(t, 0)` is E_INVALIDARG (min 1): it
    sets the wall segments, not on/off. Lift on SEVERAL faces in one call = one REGION extrude (7 cells -> +16
    walls). CageOffset type: 1 tip, 2 lift.
  - TIP works on feature EDGES too (`feature.Edges(1)` filtered by range): vertical corner edges moved diagonally
    -> rounded plan (spike 12).
  - `SplitFacesWithOffset` on a smooth cube's face = a POKE (4 triangles + centre pole) whatever the percent.
  - `SplitFacesUniform(n_cuts, nf, faces, starts, ends)`: n_cuts lines from start edge to end edge -> n_cuts + 1
    equal strips. `SplitFacesNonUniform(nf, faces, starts, ends, n_cuts, xyz_on_first_start, xyz_on_first_end)`
    cuts EXACTLY (xyz points flattened; parameters 0-1 -> E_INVALIDARG). On ONE face both leave n-gons on the
    neighbours -> pass the whole CHAIN around the body (each face with its entering / leaving edge): clean quad
    loops (chains of 4 / 8 / 12 faces verified). Helper: `.claude/skills/seating/scripts/subd_kit.py loop_cut`.
  - Typelib also has `SubdivisionFeature.AddBox/AddSphere/AddCylinder/AddTorus` (more bodies in one feature),
    `CreateBridge`, `DeleteCageElements`, `FillCage`, `AlignCageVerticesToCurve` - not tried yet.
  - First real piece: TUB CHAIR SHELL (spike 12 = `subd_kit.py tub`, reproduced exactly: 276 L, 58 quads).
- **2026-11-30 server tools (0.5.0, se/subdivision.py + tools/subdivision.py):** subd_start / subd_loop_cut /
  subd_move / subd_crease / subd_finish / soft_block. Found while porting: after TIP moves some cage quads are
  TWISTED (non-planar geometry type), so "planar feature faces" misses them (soft block: 34 of 54 found) ->
  cage faces = planar OR 4 straight edges; cage face count from the cage BODY (cages[0].Faces(1).Count).
  live_subdivision 15/15 online; the tub from generic region selections = 276.0 L exactly.

- **2026-11-28 GR-100 sofa (first real subdivision CUSHIONS, `.claude/skills/seating/scripts/subd_kit.py
  build_cushion` + `example_gr100_cushions.py`):** soft box cushion = smooth cube cage + support loops ~1" from every
  edge (0.6" at the base) + the crown face's perimeter RING of edges tipped down (domed top) + the side faces'
  CENTRE cells tipped out 0.2-0.25" (soft boxing, no flat side) + per-row edge moves for a taper (back cushion
  following the arm flare). Tilted cages work: AddSphere takes the frame axes; loops in any frame use the edges'
  TRUE end points (`Edge.GetEndPoints([0.0]*3, [0.0]*3)`), not range boxes. The body lies ON the cage plane where a
  face's 3 x 3 grid is flat, so the cage box = the target box. `ToggleToDesigns.Add(1, [subd body])` MOVES the
  subdivision body into the design bodies (rename via BodyName); the cage stays as a construction body that is
  already hidden (Body.Visible False). Design body boxes match the STEP within 0.1".

## G32. Cut material side follows the profile WINDING ([LIVE], 2026-11-28, tests/live_cut_winding.py 3/3)

- `ExtrudedCutouts.AddFiniteMultiBody / AddThroughAllMultiBody(1, [prof], igLeft, ...)` and
  `RevolvedCutouts.AddFiniteMultiBodySync(..., igLeft, ...)`: igLeft (material side) is the INSIDE only for a
  COUNTER-CLOCKWISE outline. A clockwise polygon cut removed the RING between the body's outline and the profile and
  kept the core (GR-100 frame cavity, twice: 58.6M / 71.7M mm3 removed instead of ~279M). Rectangles were always CCW,
  so earlier tests never saw it. FIX (se/part.py): profiles record their winding (`_PROFILE_CW`, signed area of the
  points) and cuts pass igRight for clockwise ones; revolve cuts likewise. Point order is untouched (lofts unaffected).
  The running Claude Code MCP server needs a /mcp reconnect to load it; until then draw cut outlines CCW.
- An extrude cut can raise RPC_E_SERVERFAULT (0x80010105, "The server threw an exception") and STILL be applied
  (GR-100 bottom opening: volume dropped by exactly the expected 12.53M mm3). After a fault, list_bodies before retrying.
- A cut whose profile only partly crosses the body made the same wrong-region choice; keep cut outlines fully
  inside the body (closed cavity first, then a separate opening cut) - clean regardless of winding.

## G33. Rounds on smooth-spline extrusions: volumes lie; capture_view left/back/bottom fail ([LIVE], 2026-11-28, MODEL)

- `Body.Volume` after a Round on the side edges of a smooth closed-spline profile extrusion is NOT trustworthy:
  the same r 0.5" round on the two sides of one symmetric extrusion reported +702,684 / -120,624 mm3 (expected
  ~-80k each); splitting the spline (split_at) changed the extrusion's own volume by +0.7% and still gave
  inconsistent deltas. The geometry looked right in captures (same family as G30's 4 % jump on loft caps).
  Consequences: mirror_body's volume check says MISMATCH on such bodies (false alarm - the mirrored MODEL panel was
  fine); judge these bodies by captures / sections, not volumes. Likely cause there: outline corners with r 0.5
  = the round's r 0.5 (the round's inner offset degenerates to a point). Keep every convex outline corner radius
  > ~1.5 x the edge round (MODEL rebuild: corners 1.5-2.4 with r 1.0 rounds -> no errors).
- add_round's dry run on a face that is ALREADY rounded lists the round's tangent edges (they lie on that face);
  rounding them again fails with 0x80004005. A listed edge count is not proof that the face is sharp.
- capture_view / rotate_view start_view "left", "back", "bottom" -> 0x80070057 (the Company template's named views are
  Iso / Front / Top / Right / Dimetric / Trimetric). Workaround: rotate_view(start_view="right", angle_deg=180,
  axis="z"). TODO server: map left/back/bottom to right/front/top + a 180 deg camera turn.

## G34. delete_body on subdivision-made bodies ([LIVE], 2026-11-28, MODEL)

- A design body toggled out of a Subdivision feature (subd_kit.build_cushion) is still built by that feature, whose
  other faces belong to its hidden CAGE (a construction body -> owner "?"). delete_body refused ("features also
  shape other bodies: ['?', 'SEAT CUSHION']"). FIX (se/design.py delete_body): owners == {body, "?"} AND the
  feature answers GetSubdivisionBodies() -> delete the feature (body + cage go together); other_bodies_changed
  still verifies nothing else moved. Verified on both MODEL cushions. MCP server: /mcp reconnect to load.

## G35. BlueSurf skin from a 3D curve network ([LIVE], 2026-11-28, explore/surf_skin_spike1..2.py, MODEL)

- **Sections must be SKETCH profiles** (open `BSplineCurves2d.AddByPoints(4, n, uv)` on a plane through the
  section, `prof.End(0) == 0`, `prof.CurveBody.Curves`, origin `CurveVertices.Item(1)`). KeyPointCurves as sections
  fail (feature: E_FAIL even with 0 guides; Edges: E_NOINTERFACE).
- **Guides CAN be 3D keypoint curves**: `KeyPointCurves.AddEx(n, [0]*n, [None]*n, [0]*n, xyz_m, 1, 1)` returns the
  KeyPointCurve (it has NO Body and is not a top-level Constructions item; use the RETURN value), pass
  `kpc.Edges(1)` (the Edges collection) as the guide. The feature itself -> E_INVALIDARG; Edges(1).Item(1) untested
  after the collection worked. 2 sections + 5 interior guides (centre, seams, crests) -> 1 smooth face.
- **Guides ON the section END points fail** (E_NOINTERFACE): the skin's side boundaries can't be steered. Make the
  skin WIDER than the part and trim it with the solid (split body by surface) or another surface.
- **Every BlueSurf needs FRESH section profiles**: re-using sections already consumed by an earlier BlueSurf makes
  the next call fail (E_FAIL) - this looked like "guides don't work" until the sections were rebuilt per call.
- A planar sketch guide on the right plane through both section middles failed here (E_FAIL) while the same points
  as a keypoint curve worked - prefer keypoint curves for guides.
- **ORDER: guides FIRST, then the section sketches, then BlueSurf with nothing in between** - keypoint curves (or
  even reading `Constructions.Count`) after the sections make the sections' Curves handles stale: RPC disconnect
  (0x80010108) or E_INVALIDARG. Grab `CurveBody.Curves` / `CurveVertices.Item(1)` right after `End(0)`.
- **SPLIT each section curve at the guide ends** (`BSplineCurve2d.SplitAtPoint(u, v)` on the piece holding the
  point): guide ends that only lie ON the spline fail intermittently (only the symmetric centre guide always
  worked); at vertices 5 guides work. A seat -> back skin (front-plane section + top-plane section, guides turning
  90 deg up the back) = 1 smooth face.
- A part with a long failed-attempt history refused the same BlueSurf that worked first time in a FRESH part ->
  build the skin first, then the solids.
- **Split body by the skin WORKS on a lofted blank** (`Splits.Add(1, [m.Body], 1, [cm.Body], 0, 0)`, cm = newest
  Constructions item): 2 design bodies, volumes immediate. The split-off piece can't be removed: delete_body
  refuses (shared Protrusion / Split features), `Model.Delete` doesn't exist -> hide it: `model.Body.Visible =
  False` (Model.Visible / ConstructionModel.Visible don't exist; KeyPointCurve / BlueSurf `.Visible` work).
- After the split the kept body had only 2 faces (skin + the whole merged loft) -> ONE closed edge between them;
  `Rounds.Add` on it: 4 mm OK, 8 / 15 mm E_FAIL (one tight spot anywhere along the loop fails the whole round).
- (V15, 2026-11-28) **Split the section curves IN ORDER along the curve** and **snap** each split point onto the
  nearest fitted point (< 0.01 mm): in arbitrary order one split failed on EVERY piece although it was exactly a
  fitted point; guide ends 0.001 mm off (separate rounding) failed too. Write guide ends = the exact section points.
- **Guides that twist apart fail in PAIRS**: every single guide worked, pairs of neighbouring guides failed
  (E_NOINTERFACE) where the profile changed drastically (seam diving behind a crease while the crest climbed).
  Freeze the cross-section outside the region that matters (the surface only has to cross the box there).
  Guides closer than ~0.3" also failed. Several BlueSurfs in ONE part work (a failed one leaves nothing behind).
- KeyPointCurves DO show as construction bodies "Curve Body_n" in list_bodies (Item(Count) after a BlueSurf is the
  surface). `ConstructionModel.Name` reads None - address constructions by INDEX.

## G36. Boolean features in synchronous parts ([LIVE], 2026-11-28, explore/bool_spike*.py, MODEL V15)

- `Model.Subtracts.Add(nTargets, [target.Body], nTools, [tool.Body], [dir], TargetDesignBodyOption, 0)`,
  `Model.Intersects.Add(..., opt, 0)`, `Model.Unions.Add(..., opt, 0)` (not BooleanFeatures - that is ordered).
- **SURFACE tool** (construction `.Body`), option 0: removes ONE side - `dir 1` = the side the face normal points to
  (`Face.GetNormal` at the mid param), `dir 2` = the other side. Exact volumes, immediate. = split + discard in one
  step, nothing left to hide. Surfaces must cross the target completely.
- **BODY tool**: option 0 -> E_NOINTERFACE; **option 1 works** (box minus box exact); the tool body stays (hide it).
  Unions option 1 left the target's Body unreadable (not pursued). Intersects untested with option 1.
- Construction handles held across other operations go STALE (the same subtract failed in the build, worked with
  `Constructions.Item(i)` re-fetched) - fetch surfaces by index right before each boolean.
- Rounds on a boolean shell: one edge set at a time picked by location (indices change after every round); the
  order matters (nose 7.2 mm worked before the rim round, only 6 mm after it).

## G37. Surface NETWORK -> solid, the user's SolidWorks workflow ([LIVE], 2026-11-29, explore/surf_net_spike.py)

All synchronous (ModelingModeType 1), fresh scratch part, results immediate.
- **Cross curve** (3D curve from 2 view sketches = SW projected curve): `Constructions.CrossCurves.Add(1, [profile1],
  1, [profile2])` with PROFILE objects (top-view spline x right-view spline) -> "CrossCurve_1", 1 edge = the plan curve
  lifted to the side curve's z(y), exact. Profiles must overlap in the shared axis (else no curve).
- **Bounded surface** from 3D curves: `SurfaceByBoundaries.Add(4, [kpcurve.Edges(1).Item(1), ...])` (corners shared
  exactly) = minimal patch, 1 face. **With a guide wire**: `Add3(4, edges, 0, [], [], 0, [], 1, [guide_edge], False,
  0)` (plain EMPTY lists work) -> crown reaches the guide exactly (80.35 for 80); the guide ends SPLIT the boundary
  edges (the patch then has 6 edges - pick neighbours' edges by END POINTS, all halves). The guided patch overshot the
  boundary 9 mm in plan near the guide ends (pillow roll) - watch at seams.
- **Tangency to a neighbour face**: `Add3(n, edges, nb, [shared face edges], [50]*nb, nb, [neighbour face]*nb, 0,
  [None], False, 0)` - 50 tangent / 171 curvature -> exactly 0.0 deg across the join (natural 113: 80 deg crease).
  BUT a tangent / curvature fill is a 4-FACE N-sided patch around a centre vertex (FaceMerge 0 and 1 the same, 2 ->
  E_NOINTERFACE); natural = 1 face. Smooth single-face joins: one surface split by a curve, or BlueSurf.
- **Stitch -> solid**: `StitchSurfaces.Add(6, [construction .Body x6], True, 1e-5)` of a CLOSED set (crowned top +
  4 walls + bottom, all bounded from shared keypoint curves) -> a SOLID construction (`Body.IsSolid`) ->
  `Models.ToggleToDesigns.Add(1, [body])` -> design body (rename it), 6 faces, volume readable at once.
- **Intersect (auto trim)** = SW trim-mutual + knit + solid in one: the collection is on a CONSTRUCTION MODEL, not on
  `doc.Constructions` (AttributeError there): `cm.IntersectSurfaces.AddByAutoTrim(3, [surface .Body x3], False,
  True, True, 1e-5)` with OVERSIZED crossing surfaces (extruded wall tube + crowned top + flat bottom) -> "Intersect_1"
  -> one solid construction (16,712,504 mm3 = box + crown) -> ToggleToDesigns. No exact boundaries needed.
- Measuring joins: `Face.GetParamAtPoint(1, p_m, guess[2], [0.0], [0.0]*2, [0])` -> out tuple, params = `[3]`;
  `[2]` (MaxDeviations) is a tolerance echo (1e-5), NOT the distance. From a bad guess it converges to a WRONG point
  (64 mm off) - try a 5 x 5 grid of guesses, keep the one whose `GetPointAtParam` is nearest. `GetNormal` = the
  finite-difference normal (sign = face orientation). `GetRange` of edges / faces is loose: use `GetEndPoints`.
- explore/surf_show.py shows only named construction features (+ their vertices); surf_net_probe.py measures joins.

- **2026-11-30 server tools (0.6.0, se/surfacing.py + tools/surfacing.py):** curve_3d, cross_curve,
  surface_patch (refuses a loop whose curve ends don't meet), extrude_surface, skin_surface, surfaces_to_solid,
  cut_with_surface, list_surfaces. live_surfacing 8/8 online: intersect 16,712,507 (spike 16,712,504), stitch 6
  faces, skin middle point on the guide crest (89.85 for 90). Surface construction models are re-fetched by
  INDEX for every boolean (G36). The tools hide the part's curves once a solid / cut is made.

## G38. Pattern / mirror copies and deleting bodies ([LIVE], 2026-11-29, credenza doors)

- pattern_body copies stay tied to their source through the "Pattern n" feature (and mirror copies through
  "Mirror n"): deleting the SOURCE (or a mirror source) also removes its pattern copies; delete_body on a copy is
  refused ("feature also shapes other bodies"). NEVER send deletes of linked bodies in parallel.
- After that mess the source body (DOOR 1) kept its geometry although delete_body deleted all its features
  (body_removed false); cuts on it then fail E_FAIL; Model.Detach(all faces) and Model.DeleteFaces.Add(body faces)
  both E_FAIL. Model has no Delete. Only the UI delete removes such a body.
- Breaking a pattern: PartDocument.Break(n, [features]) -> E_INVALIDARG in 6 variants (makepy wrapper / raw
  InvokeTypes / VARIANT arrays; edge-bar feature, Model.Patterns item, its Faces) on a fresh pattern too
  (explore/break_spike.py). The UI Break turned it into "Face Set 1" that still spans both copies. Break has NO id in
  constant.tlb PartCommandConstants (only PartPatternPattern 45010 / MirrorCopy 40243 / 45050) - StartCommand is
  banned anyway. Deleting the Pattern feature deletes ALL its copies (break_spike2).
- **FIX (2026-11-29): pattern_body now makes ONE pattern feature per copy** (count 2 at spacing x k): each copy
  owns its own feature, so delete_body works on any single copy (break_spike3/4; tests/live_pattern.py 11/11).
  Mirror copies were already one feature each. Deleting a SOURCE still takes the copies made from it.

## G39. A long-running Solid Edge session can break lofts ([LIVE], 2026-11-30)

- tests/live/live_shape_tools.py failed 3x with "the loft made no solid" (25-section smooth loft): with the
  current code, the previous commit AND the pre-restructure code from the backup zip - identical sections
  (within 0.009 mm). After the user restarted Solid Edge, the same test passed 8/8 at once.
- So: when a loft that worked before suddenly makes no solid, and the sections are unchanged, ask the user to
  restart Solid Edge before debugging the code (the server never starts SE itself).
- 2026-12-25: after 45 minutes of test runs with about 370 documents opened and closed, Solid Edge crashed (access violation in
  `jutil.dll`; the call came back as 0x80010105, RPC_E_SERVERFAULT). Test in small portions; the server now says that Solid Edge
  crashed instead of blaming the file it was opening.

## G15. No local SDK help

`C:\Solid Edge 2026\SDK` only contains a readme pointing to Support Center (`SDK_2026_English.exe`). **[LIVE]**
The new docs site (`docs.sws.siemens.com`) requires login. The old ST6/ST7 pages are public and still accurate for these core interfaces.
Optional: if you download `SESDK.chm`, I'll index it for later phases.

## G40. Status bar text from the API ([LIVE], 2026-11-30)
`Application.StatusBar` reads and writes the status bar text (UI only, no document touched; spikes
`dev/explore/statusbar_spike.py`, `statusbar_after_build.py`). Solid Edge overwrites it with its own prompt after
some commands (after add_body: "Click 'Draw' commands and create a closed sketch ..."), and closing a document
clears it. So build_steps sets the text BEFORE every step and once at the end ("done, N/N steps"); the end text
stays until Solid Edge writes its own. During a long step the user may see Solid Edge's prompt instead.

## G41. delete_body can leave the geometry of a profile_body body ([LIVE], 2026-11-30, PARTNO)
The 4th `only=[BASE X, BASE Y]` rebuild in the same part: delete_body deleted BASE X's features, but a 0.4" sliver
stayed as "Round 13" + "Face Set 1" (body_removed false); a second delete_body deleted "both" again and changed
nothing (same as G38: only the user's UI delete removes it). BASE Y (same build) was deleted fine. build_steps
now checks body_removed and stops before running anything, asking for the UI delete. Root cause open (rounds of
profile_body on a body that touches others? repeated delete/rebuild in one part?).

## G42. sketch_profile spline overshoot depends on point spacing ([LIVE], 2026-11-30, PARTNO X-base)
One closed interpolating B-spline through the outline points overshoots where the spacing JUMPS (25.4 mm on
straights -> 7.6 mm on arcs) and at r = 0 corners. 30" x 1.5" bar outline, box of the extruded body:
| spacing (straight / arc) | r = 0 bottom corners | r = 0.15" bottom corners |
| 25.4 / 7.6 (old) | 30.053 long, 0.120 below | 30.022, 0.038 below |
| 3 / 3 | 30.027, 0.009 below | 30.004, 0.0025 below |
| 2 / 2 (NEW default) | 30.015, 0.006 below | 30.0014, 0.0011 below |
sketch_profile / profile_body now use even 2 mm spacing (tools/builders.py STEP_MM). profile_loft keeps 25.4 / 7.6
(loft sections need equal point counts; not re-tested).
G41 follow-up: after the user's UI delete of the leftover, the next delete/rebuild in that part deleted both bars
fine, but the new extrude then failed E_FAIL (0x80004005) right after its sketch; the identical steps built cleanly
in a fresh part. A part that went through G38/G41 stays damaged: rebuild in a NEW part (build_steps makes that a
few seconds).

## G43. thin_wall thickness guard + missing "Bottom" named view ([LIVE], 2026-11-30, PARTNO)
- thin_wall refused a 3/4 wall on a 1-1/2 top with the bottom OPEN ("2 x t < every size" ignored open sides). Now:
  too thick only when no inside is left (per axis, walls only on closed sides; round: 2 t < diameter). Fixed,
  live_hollow 13/13; A07G one-piece top 72 x 36 x 1-1/2 hollowed from below = hand volume exactly.
- View.ApplyNamedView("Bottom") -> E_INVALIDARG (0x80070057) on a Company template part. capture_view / rotate_view
  now fall back to the opposite named view + RotateCamera 180 deg (bottom: about screen_right; back / left: about
  screen up). All 9 views capture on that part.

## G44. Busy handling: OLE message filter ([LIVE], 2026-11-30)
- core/message_filter.py = IMessageFilter built with ctypes (pywin32 has no CoRegisterMessageFilter), registered
  on the COM worker thread: RetryRejectedCall resends a call SE rejects with SERVERCALL_RETRYLATER every 100 ms up
  to 30 s (safe for writes: a rejected call never ran); results get `busy_waited_s` when it waited. Unit-tested
  through the vtable + register/revoke on a real STA thread.
- Live, SE did NOT reject calls in these cases (filter never triggered): Options dialog open, File Open dialog
  open (calls ran normally), and SE busy serving another process (large captures back to back): calls QUEUED and
  waited up to 7.3 s, then succeeded. So most "busy" states just slow a call down (see elapsed_s); rejections
  (G3) were not reproduced: a UI command waiting for input (user test) also left calls running normally.
  The filter stays as a safety net; no further busy work planned unless a rejection shows up in calls.log.

## G45. OPEN, PARKED: surfacing failures in the MODEL V16 test ([LIVE], 2026-12-01, not yet reproduced)
Design session in Design Engineer (shell from three-view tubes + guided skin). All raw errors were 0x80004005 with
no detail. Args are in actions.log 2026-12-01 12:31-12:36; `dev/explore/v16_replay.py <experiment>` replays them
on a new scratch part (not run yet: the user parked seating on 2026-12-01, "seatings/sofas are complicated").
1. surfaces_to_solid intersect, 3 closed extruded tubes (plan / side / front outlines) + 1 skin -> 50 s, then
   E_FAIL. The 3 tubes alone worked in 3 s, but the designer reported a box-like result (unverified).
2. skin_surface E_FAIL once a design body exists in the part (same args succeeded in an empty part).
3. cut_with_surface with a closed front-outline tube E_FAIL twice (plan and side tubes cut fine). Suspect: the
   remove side was the opposite of the normal (Subtracts side 2) on a closed tube.
4. extrude(mode=cut, through_all) of a smooth closed profile (1384 points) on the front plane offset 330.2 mm
   (outside the body) -> E_FAIL in both directions.
5. build_steps step summaries drop surface_id (only list_surfaces shows it). Also the build_steps log line counts
   attempted steps ("8/8" though step 8 failed).

## G46. Real overlaps per piece: Body.Shells + Shell.IsPointInside ([LIVE], 2026-12-01)
`explore/shell_overlap_spike.py`: Body.Shells has one Shell per disjoint piece (a 2-piece body = 2 shells);
Shell.IsVoid, IsClosed, Volume, GetExactRange(lo, hi) (seeded arrays, meters), IsPointInside([x, y, z] m) -> bool
(center of a box shell True, outside point False). check_design uses them: candidate pairs by piece boxes, then a
6x6x6 grid of cell centres in the shared box, a point counts when inside both bodies (inside a solid shell, not
inside a void shell). 25 bodies: 0.47 s. Sampling can miss an overlap thinner than 1/6 of the shared box inside
non-box shapes (boxes: the shared box IS the overlap).
Also: in-process scripts must call `server.worker.start()` (the live tests do) - without it the first tool call
waits forever (v16_replay / spike hung 2026-12-01 for that reason).

## G47. Body.Volume is not exact on mitered sweeps - use the shell sum ([LIVE], 2026-12-01)
`explore/volume_truth_probe.py`: a circle swept along a mitered U path (bend 0) read Body.Volume +0.52 % against
the exact pi r^2 L (790,767.7 -> 794,851.8 mm3); the sum of Body.Shells(k).Volume was exact (790,767.71). Box and
revolve: both exact. `explore/tambour_mirror_probe.py` (PARTNO tambour rings, 9 overlapping swept rings, back
halves cut): the mirrored copy had the SAME single closed shell (2,596,679.8) and same faces / edges, but a different
Body.Volume (2,601,418.6 vs 2,607,960.3) -> mirror_body raised a false MISMATCH. Shell.Volume is SLOW on lofts: 20 s per read, not cached (explore/volume_speed_probe.py; ms on boxes / sweeps;
Body.Volume ~ms but -0.22 % on that loft). Fix (0.6.2): volumes stay Body.Volume; `part.body_volume(exact=True)`
(solid minus void shells) only settles a copy-vs-source mismatch in mirror_body / pattern_body. The short light dashes seen on the
rings in captures are display seams where overlapping rings meet, present in source and copy - not a defect.

## G48. Steering Wheel = Model.SyncLinearMove / SyncPlanarMove / SyncRotate ([LIVE], 2026-12-01)
`explore/steering_wheel_probe.py` (CompanyPart, live rules suspended, quiet_alerts): all six cases exact.
- Arrow = `SyncLinearMove(n, faces, 0 extend/trim, 1 select-set precedence, None, 0,0,0, dx,dy,dz, None, dist_m,
  bCopy, bDetach)`. One face = resize (top face +12 mm: 18 -> 30); ALL faces = move the body; any unit direction
  works (1,1,0 diagonal 100 mm exact).
- Plane tool = `SyncPlanarMove(n, faces, 0, 1, nx,ny,nz, None, 0,0,0, dx,dy,dz, None, dist_m, bCopy, bDetach)`.
- Ring = `SyncRotate(n, faces, 0, 1, None, ax0,ay0,az0, None, ax1,ay1,az1, angle_RAD, bCopy, bDetach)`, axis by
  two points (m). All faces = rotate the body (200x100 box 30 deg about its centre: extents 223.2 x 186.6 exact);
  one face = tilt it (end face 10 deg about its bottom edge: taper, volume +31,740 mm3 exact).
- bCopy=True (Ctrl-drag) makes a NEW design body named "Design Body_N" (rename it); the source stays.
- Wheel reorientation in the UI (Shift/Ctrl + origin / bearing, align to edge) needs no API: we pass the
  direction / axis directly.
- Probe 2 (`explore/steering_wheel_probe2.py`, offline scratch):
  * Connected-face modes extend/trim (0), tip (1), lift (2): identical on a step face meeting square neighbours
    (riser +30 mm: +240,000 mm3 each); they differ only at angled neighbours (not tested).
  * Moving ONE hole cylinder face moves the hole (d35 at 0,0 -> 100,0), panel volume and box unchanged. Pick the
    cylinder by its range (x AND y extent > 0), not "spans the thickness" (that also catches end faces).
  * **bDetach=True: COM error -2147467259 and afterwards doc.Models.Count = 0 (the part's bodies unreadable).
    NEVER use detach.**
  * ExtentKeyPtObj (move up to a vertex, distance 0, with or without StartKeyPtObj): the face went 1000 mm
    (= 1 m, looks like a default) instead of to the vertex. Don't use keypoint extents: compute the distance
    from coordinates (we always know them).

## G49. Replace Face = Model.ReplaceFaces.Add(face, target) ([LIVE], 2026-12-03, online unsaved parts)
`explore/replace_face_probe*.py`, `tests/live/live_replace_face.py` (12/12).
- Add(face, target): both single dispatch; target = a face of ANY body (or the same) or a RefPlane. The target's
  surface counts (a 50 mm post face extends a 300 deep panel fully); an angled target gives a slanted end
  (volume exact); a plane behind the face trims.
- **DEFERRED**: nothing changes until the next synchronous edit (or Save; G29). DoIdle / a new job: no. A
  zero-distance SyncLinearMove of a face of ANOTHER body applies every pending replace at once. A zero move on the
  same body applied some but not others (second replace on the opposite face of a body: silently nothing, the
  next one COM error -2147467259 although it applied).
- **The face's body must be ACTIVE** (user tip 2026-12-03, `Model.ActivateBody()`).
- The FIRST replace in a new part is consumed with no change even with both of the above; doing it again works.
- After it applies, Model.ReplaceFaces.Count = 0 (feature dissolved into synchronous geometry, ModelingModeType 2 at
  creation): NO link to the target - moving the target later leaves the face. In probe 1 the faces seemed to
  "follow" only because they were applied after the target had moved.
- An impossible target (end face -> a perpendicular plane): COM error -2147220995 "Object is not connected", body
  unchanged.
- **With a face of a construction SURFACE as target it can lose every body of the part: see G92.** Flat targets never did.

## G50. One SyncLinearMove moves faces of SEVERAL design bodies ([LIVE], 2026-12-04, online unsaved parts)
`explore/stretch_probe.py`, `tests/live/live_stretch.py` (10/10). The user's whole-part resize (video 2026-12-04):
box-select one end in a side view (15 faces of all bodies), Steering Wheel, drag the axis arrow, type the distance;
then the other end.
- `Model.SyncLinearMove(n, faces, ...)` accepts faces of OTHER design bodies too, called on ANY of their models
  (FRONT's or CLEAT's: same result). One call per end: separate pieces whose faces all moved slide whole (volume
  exact, one piece of a two-piece body too), a body with faces across the cut stretches (a 45 deg miter face past
  the cut keeps its angle, the long faces trim), 0.7 s for 3 bodies.
- Moving the faces of a piece ONE BY ONE instead (panel chat 2026-12-04, before stretch existed): a miter face moved
  first makes the piece grow along the miter's other directions (2" -> 8" deep, 31" -> 43" tall) until its inner
  and outer faces follow; correct at the end but alarming to watch. Move all faces past the cut together.
- profile_body turns a straight-sided outline into ONE spline side face (1937 points for a 4-corner miter
  outline): no separate end faces to pick. Use sketch_from_points (polygon) + extrude for flat faces.

## G51. Part Copy = Models.AddCopiedPart(file) - Teamcenter files only from the SEEC cache ([LIVE], 2026-12-04, online)
`explore/part_copy_probe.py`, `explore/part_copy_place.py`. The user's standard parts live in the Teamcenter
library and go into a part with Home > Clipboard > Part Copy.
- API: `doc.Models.AddCopiedPart(FileName, [XScale, YScale, ZScale, MirrorOrFlattenPlane, Flatten,
  FamilyOfPartsMember, CoordinateSystem])` returns a NEW design body Model ("Design Body_1") holding a
  `CopiedPart` feature ("Part Copy 2", igCopiedPartFeatureObject, IsUpToDate=True, linked). Also `AddCopiedPartEx`
  (+ MergeIntoSingleBody, ConfigName, DeleteVoids), `AddCopiedPartWithMatchedCoordinateSystems`, and
  `doc.Constructions.CopyConstructions.AddEx(...)` for a construction-body copy. `Model.CopiedParts` has no Add.
- ONLINE, a file from the SEEC cache works (3164004.par, never opened in this SE session: 5.7 s, the body lands
  at the source part's own coordinates, volume = source). A LOCAL non-Teamcenter file (scratch .par) is refused:
  com_error -2147352567 / scode -2147467259 (E_FAIL), no message.
- `CopiedPart.FileName` reads "" for the Teamcenter copy (the link is not readable that way).
- The copied body is ordinary synchronous geometry for the server: rename_body, edit_body move, move_faces
  whole_body move and a 90 deg turn about z all OK (check ok, volume unchanged, 0.8 s each).
- The cache holds only files SE downloaded (opened / templates): 33 part files on 2026-12-04, no library. Finding or
  downloading a library item needs `app.SolidEdgeTCE` (hard ban) - so the user opens the item from Teamcenter
  (or it is already cached) and the server copies it by its cache path / open document name.
- `explore/part_copy_open_probe.py`: a source that is OPEN in Solid Edge works too (PARTNO.par, 1.1 s). A
  25-body source arrives as ONE design body named after the source's first body ("STONE TOP", 2 shells), same
  envelope and volume as the source = it lands at the source's own coordinates. SyncRotate of that body about an
  axis through the origin = right-hand rule (+90 about +z: x' = -y, y' = x).
- DECISION (user 2026-12-04): no part_copy tool and no Teamcenter library access. The user pulls standard parts into
  the model with Solid Edge's Part Copy; the server only places the new body (move_faces whole_body / edit_body,
  both verified on a Part Copy body above). The recipe lives in the user's casegoods skill.

## G79. Mirrored Part Copy with separate bodies = CopyConstructions.AddEx + ToggleToDesigns ([LIVE], 2026-12-22, online)
User's sequence for an opposite-handed unit (video): new part -> Ordered -> Part Copy with a mirror plane -> save -> new sheet.
- `Models.AddCopiedPart / AddCopiedPartEx` take MirrorOrFlattenPlane, but every form gave ONE merged body
  (MergeIntoSingleBody False / True / missing, ordered and synchronous). The dialog's copy keeps the bodies apart.
- `Constructions.CopyConstructions.AddEx(file, 1.0, 1.0, 1.0, mirror plane)` = one construction body per design body, then
  `Models.ToggleToDesigns.Add(n, bodies)`: 18 of 18 bodies matched the user's own part, ordered and synchronous, ~1 s.
  Named bodies keep their names, unnamed ones are renumbered.
- A second part goes into a drawing with `ModelLinks.Add`; a label block placed INSIDE a view but outside its geometry
  is not drawn (the view's box doesn't grow, Update doesn't help): place it on the sheet.
- **Solid Edge CRASHED (Edge.exe, mshtml.dll 0xc0000005) about 2 s into a repeat run of live_mirror_part.py**, after some 15
  test documents opened / closed in that session; the user's unsaved drawing changes were lost. Cause OPEN. Live tests that create or
  close documents run only when no open document has unsaved changes (the test checks it now).
- After the crash (same day, new Solid Edge session): 4 full runs of the live test, no crash (3 all pass; the first had a
  blank picture + the user's drawing marked as changed). The dump: null read in mshtml.dll (embedded web page control) under
  window handling (user32 / mfc140u / ToolkitPro); no part-copy module seen on that stack. Probable trigger = many
  documents opened / closed quickly; NOT proven. Keep: live tests only with the user's work saved.
- A saved document can turn Dirty without an edit (probably on activation, or when a linked drawing closes).
- A sheet picture taken right after the sheet is activated can be all white: capture_drawing retries, then warns.

## G52. Drawing dimensions on views = sheet.Dimensions.AddDistanceBetweenObjects on DVLine2d.Reference ([LIVE], 2026-12-04, unsaved draft)
`explore/draft_dims_probe.py` (read pass + add), `draft_dims_axis.py`, `draft_dims_place.py`. User: "I have an
unsaved draft opened. give it some overall dimensions" (Draft9: front / top / right views of PARTNO at 1:7).
- View edges: `DrawingView.DVLines2d` (also DVArcs2d, DVCircles2d, DVBSplineCurves2d, DVEllipses2d ...).
  `DVLine2d.GetStartPoint()` / `GetEndPoint()` = VIEW coordinates; `DrawingView.ViewToSheet(x, y)` -> sheet metres.
  Extremes over the line end points / ScaleFactor matched the model exactly (20.125 x 20 x 24 in). A view's extreme
  may be an arc or spline (right view: a drawer pull), not a line: then use another view (the top view had a line).
- `sheet.Dimensions.AddDistanceBetweenObjects(l1.Reference, x1, y1, 0, False, l2.Reference, x2, y2, 0, False)`
  (x, y = pick points in sheet metres on each line; the line OBJECT itself fails, use `.Reference`). It measures
  HORIZONTALLY by default - also between two horizontal lines (gave the x offset of the pick points: 1.06 in for a
  24 in height). `Dimension.MeasurementAxisDirection = True` = vertical (24.0 in); MeasurementAxis and
  MeasurementAxisEx (1/2/3) change nothing.
- Placement: `Dimension.TrackDistance` (metres) moves the dimension line; key points with type 1
  (`GetKeyPoint(i)` -> x, y, z, ?, type) are the dimension-line ends. Sign: -1 for all three here (more track = line
  moves toward -y for a horizontal dimension picked at the top ends, toward -x for a vertical one picked at the left
  ends); solve it with one test step. Default track is small (2 mm, inside the view) or odd (43 mm).
- Value = model size (scale applied), metres. Text format comes from the draft's dimension style (fractions:
  "20 1/8"). No Update / UpdateAll needed; the views stayed up to date.

## G53. Union = Model.Unions.Add on the TARGET's model, option 2 ([LIVE], 2026-12-07, online unsaved parts)

- `target.Unions.Add(1, [target.Body], n, [tool.Body, ...], 2, 0)`: TargetDesignBodyOption 2
  (igCreateSingleDesignBodyOnNonManifoldOption) = ONE design body in every case tried: overlapping (volume counted
  once, exact), touching (shared face), apart (one body, 2 shells), 3 bodies in one call, a hollow tube + cap. The
  target keeps its BodyName; tool bodies leave the design bodies (their empty Models stay, skipped as no geometry);
  no construction body; the returned feature has no readable Name. Option 0 = multiple design bodies on
  non-manifold, 1 = fail on non-manifold (G36: left the target unreadable). Later writes on the result work.
- Spike: dev/explore/union_spike.py (remember `worker.start()` in in-process scripts: without it every call hangs
  silently - lost 10 min on 2026-12-07). Tool: `union` (se/design.py), live_union 13/13.

## G54. Panels = sketch + extrude, never the Box command ([LIVE], 2026-12-08, offline scratch)
User decision 2026-12-08 (a colleague considers the Box command risky): the server never calls
`Models.AddBox*`. `se/part.add_panel` (also add_panels / build_steps) now draws a closed 4-line profile on the top
plane at z (`resolve_plane(doc, "top", z)`) and runs `Models.AddFiniteExtrudedProtrusion(1, [prof], side, h)` into
the pending body (G19).
- Sketch coordinates come from the SAME profile's `Convert2DCoordinate(0,0) / (1,0) / (0,1)` (model metres): no
  assumption about the top plane's sketch axes. Corners must be in order around the rectangle.
- Extrude side: `igRight` when `rp.GetNormal()[2] > 0` (along the normal), else `igLeft` -> always toward +Z.
- Verified: 5 tool cases (z negative, fractional inch sizes, offsets) and 3 turned cases through the internal
  angle_deg (30 / -45 / 90; the tool doesn't expose it): placement_check ok, boxes and volumes exact.
- Features now read `Protrusion N` (ExtrudedProtrusion) instead of a box feature.
- Subdivision `SubdivisionFeatures.AddBox` (subd_start / soft_block) is a different command (subdivision cage) and
  stays.

## G55. Drawing tools: new draft online, views, shading, free area ([LIVE], 2026-12-08, ONLINE, PARTNO)
`explore/draft_views_spike.py`; tools `new_drawing` / `add_drawing_views` (se/draft.py, se/draft_layout.py);
`tests/live/live_drawing.py` 8/8.
- ONLINE `Documents.Add("SolidEdge.DraftDocument", <Teamcenter-stored .dft>)` = unsaved "DraftN"; `ModelLinks.Add`
  on the SEEC-cache part path works (part only read). A link needs a FILE: an unsaved part can't be drawn.
- `DrawingView.Shading` (bool) = True shades a view with visible edges (`ShadingShowVisibleEdges` True by default).
  Hidden edges were already off in the template's views (ModelMembers ShowHiddenEdges False).
- `Sheet.SectionType` of working sheets reads 0 here (use enum_name "WorkingSection", not a hard number).
- Title block = the BACKGROUND sheet's TextBoxes (`sheet.Background.TextBoxes`; one sits off-sheet at x < 0:
  filter to the sheet). Background Lines2d include the border frame, so they're useless for the free area.
- Tables are in `DraftDocument.Tables`, but `Table` has no Range / Sheet. On a sheet, `sheet.DrawingObjects`
  items that are table pages fail every attribute through the default wrapper; `win32com.client.CastTo(o,
  "TablePage")` works: `GetOrigin()` (m), `Width`, `Height`; the anchor corner = `tp.Parent.AnchorPoint`
  (0 = top-left, 1 = top-right seen). Company-style MAIN VIEWS: tables at x 6-79 / 99-199 near the top.
- Folded views (`AddByFold`) follow the front's scale; `SetOrigin` moves by box centre (G18). A tall thin part
  (762 x 35 x 1676) fits best with the dimetric in its own column right of the right view (1:11 vs 1:18).
- Not yet live-tested: add_drawing_views on a SAVED checked-out Teamcenter drawing (grant path), offline scratch.

## G56. Hidden edges on API drawing views: toggle BOTH member flags, TWICE ([LIVE], 2026-12-08, ONLINE, tall multi-body panel)
`explore/draft_hidden_probe.py`, `draft_prefs_probe.py`, `draft_hidden_debug.py`, `draft_hidden_twojobs.py`.
- The company draft template's `FilePreferences.DVShowHiddenEdgesInOrthographicViews` = True: views made with AddPartView /
  AddByFold draw hidden edges dashed, yet every `ModelMember.ShowHiddenEdges` (and `ShowEdgesHiddenByOtherParts`)
  READS False (DisplayType 3 = undefined). Changing the preference does not reach existing views (also not with
  Update); restoring it afterwards does not bring the edges back either.
- In a multi-body part most dashes are edges hidden by OTHER BODIES: `ShowEdgesHiddenByOtherParts` matters too.
- What works (`se/draft.py set_hidden_edges`): read `DVLines2d.Count` (computes the view), then for every member
  set each flag to the opposite and back, `Update()`, and do the whole round TWICE - one round in the job that
  made the views leaves them unchanged (a second round, or a later job, works). Front view 69 -> 40 lines.
- `DisplayType = 0` (show) also removes them but shows the part's hidden construction bodies: don't.
- The Update also makes the dimetric's `Shading = True` show (it looked unshaded before an Update).

## G57. Overall drawing dimensions: level picks, check the value, per-dimension round-off ([LIVE], 2026-12-08)
`explore/draft_overall_dims_spike.py`, `draft_style_probe.py`; tool add_drawing_dimensions (se/draft_dims.py).
- `AddDistanceBetweenObjects` between two parallel view lines measures along the LARGER offset between the two
  pick points (a short clip line lower down -> a vertical 85.75 mm instead of 34.9 mm) and a new dimension may
  keep the previous one's `MeasurementAxisDirection`. Fix: pick both points level (`level_picks`), compare
  `Value` with the line distance / view scale, flip `MeasurementAxisDirection` when it differs.
- Style: `DraftDocument.DimensionStyles.Active` (string) = the style new dimensions take; put the user's back.
  `Dimension.TextScale` (1.5) per dimension. Round-off via `Dimension.Style.RoundOffType` (2 = fraction) +
  `PrimaryFractionRoundOff` (7 = 1/64; 1/2..1/64 = 2..7) changes THAT dimension only (ANSImm style unchanged).
- `Dimension.Constraint = True` (driving) is ignored on dimensions to model-view edges: they stay driven.
- Text: `GetDisplayData()` -> `GetTextCount` / `GetTextAtIndex` ("30", "1 3/8").

## G58. Section / detail views and per-view body hide ([LIVE], 2026-12-09, ONLINE, tall multi-body panel, spike `explore/views_spike_run.py`)
- PER-VIEW BODY HIDE EXISTS: `view.ModelMembers.Item(1)` (the part, ComponentType 1) has its own `ModelMembers`, one
  per design body (ComponentType 7, `ComponentName` = body name; construction bodies / planes = Type 2). Set
  `child.DisplayPart = False` + `view.Update()` -> the body is gone from THAT view only (69 -> 65 edges hiding one
  body; "only BACK PNL" = 4 edges, box shrank to the body). The part is not touched. Restore = True + Update.
- SECTION: `cp = view.CuttingPlanes.Add()`; `cp.Profile.Lines2d.AddBy2Points(x1, y1, x2, y2)` in SHEET metres
  (a line across the view's sheet box worked); `Profile.Validate()` = 0; `cp.CreateView(0)` (0 = standard) returns
  an empty out-of-date view (type 4) -> `SetOrigin` + `Update` -> drawn, same scale, caption "SECTION A-A" (letters
  are automatic). `cp.ViewSide` = looking direction (1 seen). Not yet tried: placing it on another sheet, flipping
  ViewSide, hatch settings.
- DETAIL: `DrawingViews.AddDetailView(From, x1, y1, Radius, Scale, x2, y2, Independent=False)` (sheet metres;
  Scale = absolute view scale) -> type 5 view, caption "DETAIL B", box right; read back 0 edges before an Update.
- Cleanup: `view.Delete()` (detail, section, source) removed them and their internal sheets; the draft is left
  DIRTY even though its content is back to the same.
- ANOTHER SHEET (user: View Properties > General > Sheet): `view.Sheet = <working sheet>` moves a section view
  there (target DrawingViews 0 -> 1, source loses it; cutting plane stays on the source view; then SetOrigin +
  Update in the target's coordinates). Reading `view.Sheet` back gives the view's INTERNAL sheet (a number name),
  not the working sheet: count the working sheets' DrawingViews instead. A detail of that section via
  `target.DrawingViews.AddDetailView(section, ...)` lands on the target sheet. Spike `explore/views_sheet_spike.py`.
- BUILD FINDINGS 0.15.0 (live_drawing_views 19/19, 2026-12-09):
  * `CuttingPlane` has NO Delete: select it alone and `doc.SelectSet.Delete()` (clears the user's selection).
    Spike cleanups that called `cp.Delete()` in a try/except left 3 orphan cut lines on the user's front view
    (`cp.SectionView is None`), removed the same way.
  * Deleting a section view also deletes the detail views taken from it; deleting a view / sheet deletes its
    internal sheets: re-read `doc.Sheets` / `DrawingViews` after every delete (else "object invoked has
    disconnected from its clients").
  * `Sheets.AddSheet(name, 0, None, after)` makes a sheet at a DEFAULT size (594 x 420, option 33) even with
    `Background` set: copy `SheetSetup.SheetSizeOption / SheetWidth / SheetHeight` from the source sheet.
  * `ModelMember.GetRange2d()` = (x0, y0, x1, y1) of that body in the view's own 2D space, metres, FULL size;
    `view.ViewToSheet(x, y)` / `SheetToView` convert. A detail view gives no body ranges: use its Range minus
    the 6.35 mm border through SheetToView.
  * A detail of the front view has the front orientation too ("front" would be ambiguous): prefer type 1.
  * `view.ScaleFactor = s` rescales a view in place; folded views can then be moved one by one (two rounds of
    SetOrigin keep them where planned).
  * A section on its SOURCE's sheet is ALIGNED to it (vertical cut: same height): moving the section across that
    line drags the source (1.6 mm seen). Placement keeps the alignment line (`lock`); any unplanned move is
    reported. A section moved to another sheet (`view.Sheet = ...`) has no such link (live: the user's views
    stayed put to 0.1 mm).

## G59. Draft command families: catalogue in `docs/draft_commands.md` ([LIVE], 2026-12-09, ONLINE, new unsaved draft)
Every command family a drawing set uses (views, dimensions, annotations, blocks, 2D, sheets, tables, title block),
with the API and what worked. Traps found:
- A FAILED creation call can leave a broken object (a failed coordinate dimension left two, one 3 m off the
  sheet): tools must delete what they created when a later step fails.
- `dimension.Style = <style>` fails (0x80020009): set `doc.DimensionStyles.Active` before creating.
- Dependent detail views have no edges (`DVLines2d.Count` 0): to dimension a detail, create it independent.
- Callout: `Move` does not move it; `Leader = True` + `AddVertex(x, y, 0)` places the text at the last vertex.
- `BlockOccurrences.Add` with scale / rotation needs the block view name ("View1"); `BlockOccurrence.Scale` is a
  method. Library blocks: `Blocks.AddBlockByFile(dft)` imports a wrapper block + all blocks (delete the wrapper).
- `Boundaries2d.AddByObjects(n, objs, x_flood, y_flood)`: the flood point is not optional.
- Picture of a sheet: window `View.Fit()` + `SaveAsImage`; `Sheet.CopyEMFToClipboard` omits the drawing views.
- Title block = background callouts with `%{property}` text: setting the DRAFT's property shows at once.

## G60. FIXED 0.17.0: delete_body leaves the body behind; extrude cut 0x80004003 after user edits ([LIVE], 2026-12-09, ONLINE, saved checked-out part + allow_editing)
Reported from a casegoods chat (oval 2-tier side table, PARTNO.par, synchronous, bodies built with
sketch_rectangle + 2 sketch_circle + extrude add/cut per oval; the user had also edited bodies by hand).
1. delete_body(dry_run=false) on a multi-feature body: reports `deleted_features` but `body_removed: false`,
   `check: MISMATCH`, body still listed. Repeat calls delete fewer features each time and stall: the FIRST
   protrusions (the ones that created the body, e.g. "Protrusion 39/40/41") are "deleted" on every call but stay;
   the body shrinks to the remnant of those features (METAL FRAME NEW: 18 features -> 14 -> 10 -> 3 "deleted",
   remnant box Z -37.0..-2.3 mm). Same on SUB PANEL earlier (6 features, half of the body stayed). Earlier the
   same session a delete of a body made of 2 protrusions + 8 protrusion/cutout pairs worked (before the user's
   hand edits). Suspect: deleting the base feature of a body in synchronous needs a different call, or feature
   order / dependencies after the user's Face Set edits.
   Workaround used: hide the body, the user deletes it in PathFinder.
2. delete_body refusal is fine and clear: "features also shape other bodies: Face Set 3 (METAL FRAME, STONE TOP,
   SUB PANEL)" - the user's multi-body face move. Maybe suggest the workaround in the message.
3. extrude(mode="cut", cut_bodies=["METAL FRAME"]) -> 0x80004003 (E_POINTER), no detail. Profile = rectangle on
   the top plane offset -0.1875 in, distance 0.1875 in, after the user had hand-edited METAL FRAME. Same cut on a
   freshly built body worked. Possibly the cut region held no material of that body (the user had moved the
   ledge) - if so, catch it and say "the cut touches no material of <body>".

FIX (2026-12-09, spikes `explore/delete_body_spike2..9.py`, `explore/cut_miss_spike.py`, ONLINE new parts):
- Cause 1 is NOT the user's edits: any body made of several protrusions merged into one (rectangle + 2 circles
  added with body=) fails. After the merge the circle protrusions own ONE face (their arc side); the top / bottom
  belong to the first protrusion. `feature.Delete()` on them returns without error and does nothing (feature stays
  in the tree); only the cut deletes -> the body GROWS. Same with: activated body, forward order, all features in
  the SelectSet + `SelectSet.Delete` (no effect on 3D), `DeleteFaces.Add/AddNoHeal` (E_FAIL), a cut bigger than
  the body (0x80004005), SelectSet with all faces (no effect). No Delete on Model / Body / ConstructionModel.
- WORKS: `PartDocument.DeleteEntities([in,out] SAFEARRAY dispatch, [out] not deleted)` via raw InvokeTypes with
  `[Body]`: the whole body + its own features go in ONE undo step; features shared with another body (cut through
  two panels) stay for it, that body unchanged; part usable after. With `[Model]` -> E_NOINTERFACE 0x80004002.
  `doc.UndoTransactionCount()` / `doc.Undo(n)` work (used to roll back a delete that is not clean).
- Cause 3: an extruded cut whose region removes no material of `cut_bodies` raises E_POINTER (beside the body,
  over another body only, or ending exactly at a face: the report's -3/16" plane cutting 3/16" up = stops at the
  bottom face). The profile stays usable for a corrected cut.

## G61. 3D display mode for captures ([LIVE], 2026-12-09, ONLINE, spike `explore/render_mode_spike.py`)
- `Window.View.RenderModeType` (SeRenderModeType) is read / write: 1 wireframe, 6 visible + hidden lines (VHL),
  8 smooth shaded set, read back and render in `View.SaveAsImage`. 11 (smooth boundary) reads back as 8: not
  offered. The user's own setting seen: 3 (outline) and 10 (smooth VHL). Restore the old value after the shot.
- Body.Visible is stored in the part, so temporary hiding for a capture goes through the write gate.
- Sketch profiles left by add_panels stay visible in wireframe (blue outlines), also for a hidden body: capture_view
  hides the visible Profile objects (ProfileSets -> Profiles, Visible) for wireframe / hidden_lines shots and shows
  the same ones again (user 2026-12-09); only on a part the write tools may change.

## G62. Drawing editing tools ([LIVE], 2026-12-09, ONLINE, new unsaved test draft of a saved multi-body part; server 0.18.0, `tests/live/live_drawing_edit.py` 49/49)
- Radius / diameter on VIEW arcs work: `AddRadius(dvArc.Reference)`, `AddRadialDiameter(arc)` /
  `AddCircularDiameter(circle)` - values exact (3.023 / 6.045 mm). `DVArcs2d` items read `GetCenterPoint()` /
  `Radius` (view space, metres).
- `Dimension.Move(...)` fails with E_NOINTERFACE (0x80004002): dimensions move across their line with
  `TrackDistance` (G52 sign rule; `move_drawing_items` reports the along-line part as not applied). A dimension's
  `Range()` spans its extension lines, so after a move the box GROWS on one side instead of shifting: check the
  dimension line's key points instead. `Key` / `Name` stay the same after TrackDistance and edits.
- Object keys are NOT increasing (a new dimension got 20025, the next ones 19984, 19983 ...): never infer "newest"
  from a key; ids = kind + key, matched by Name.
- Deleting a fill's boundary lines first takes the fill (`Boundaries2d`) with them; a later `fill.Delete()` raises
  RPC_E_DISCONNECTED (0x80010108). delete_drawing_items deletes fills first and skips items already gone
  (`deleted_with_other_items`).
- CORE BUG FOUND + FIXED: the COM worker re-attached and RE-RAN the whole job on 0x80010108 even for writes, so a
  write that touched a stale object ran twice (the delete above deleted everything, then failed on the second run
  with "no such id"). Writes are never re-run now (`com_worker._execute`); reads re-attach once.
- `Sheets.AddSheet(name, 0, None, after)`: "after" = the last sheet in COLLECTION order, which is not the sheet
  order (`Sheet.Number`) when a sheet was moved: add after the highest Number and set `Number` = count.
- Sheet window (`doc.Windows.Item(1)`): `Zoom` + `GetOrigin`/`SetOrigin` restore after `Fit` + `SaveAsImage`
  (capture_drawing, `restored` all true); switching the active sheet back left the other open drawings unchanged.
- Items placed inside a view live on `view.Sheet` (view space from the visible outline's lower-left): their ids
  are addressed with view= in move / delete.

## G63. Open a Teamcenter file by item / revision ([LIVE], 2026-12-09, ONLINE, spike `explore/tc_open_probe.py`)
User OK'd approach A ("just open it and nothing else"; latest revision by default, other revisions optional; never
rely on an existing cache copy). SolidEdgeTCE methods that ran SAFELY: GetTeamCenterMode, GetPDMCachePath,
DoesTeamCenterFileExists(item, rev) (0.3 s), GetListOfFilesFromTeamcenterServer(item, rev) -> (names, n),
GetMFKAttributesAndItemTypeForGivenFile(path) -> ('Item', (('item_id', X),)),
DownladDocumentsFromServerWithOptions(item, rev, file, "Latest Working", "", True, False, 2, []) (3-6 s; activity log
= download only, One Level).
- **GetAllRevisions(mfk, item_type) with the tuple above CRASHED Solid Edge** (heap corruption 0xc0000374, the
  user's session lost). Never call it blind. Latest revision instead = DoesTeamCenterFileExists on 1, 2, ... / A, B,
  ... until two misses (the test item had rev "1" only).
- The download returns NO file list (pvarListOfFiles -> None). It writes into GetPDMCachePath(); an up-to-date file
  is NOT rewritten, but its sidecar `<file>.xml` / `.props` IS refreshed: freshness proof = sidecar mtime >=
  download start.
- vbReadOnly=True does not make the open read-only, and Documents.Open has no read-only arg. Read-only = global
  parameter 89 seApplicationGlobalOpenAsReadOnly3DFile (90 = .dft) set True around Documents.Open and restored:
  doc.ReadOnly True (14 s open after an SE restart). Without it the doc opened ReadOnly=False.
- IsTeamCenterFileCheckedOut(path) returns 1 (meaning unclear).
- **0.19.0 tool, live 2026-12-11 (ONLINE, a saved part item, live_tc_open 5/5):** latest revision by probing,
  fresh sidecar, opened ReadOnly=True (global 89), second call = already_open, no download. 28.6 s first open
  (probing + download + open of a 30-body part), 2.5 s for the already-open reply. Drafts (levels 1, keys 90 / 95)
  and assemblies (level 0) still untried.

## G64. Draft table cells need Table.Update() to show ([LIVE], 2026-12-11, ONLINE, unsaved draft)
- `Table.Cell(r, c).value = text` stores the text (read back fine) but the sheet keeps drawing the old table until
  `Table.Update()`. Update redraws at once; long text wraps and the row grows taller.
- A template can hold tables OUTSIDE the sheet border (an "Additional Resources" box beside the sheet) with the
  same header as the real one: get_draft_info lists both with no position, so Claude may pick the wrong one.
  Position: `Table.Pages.Item(1)` = TablePage with `GetOrigin()` (m, pure out-params, no args), `Width`, `Height`,
  `Sheet` (comes back as the sheet NAME string). The origin corner follows `Table.AnchorPoint` (0 = top left; the
  revision table had 1 = top center, yet its origin sat near its right edge - not worked out). Origin outside
  0..sheet size = beside the paper: get_draft_info reports `on_sheet: false` (0.19.1).
- Line break inside a cell: `"A\r\nB"` = two lines in one cell (like Alt+Enter in Solid Edge); a bare `"\n"` is
  dropped ("AB"). set_table_cells converts `\n` to `\r\n` (0.19.1).
- Callout text in place: `Balloon.BalloonText = "..."` (the "Callout text" box) - same spot / style / leader,
  shows at once (0.20.0 edit_callout_text). The read-back BalloonText keeps property codes
  (`%{Document Number}-B`); BalloonDisplayedText is what shows ("--B" with an empty number).
- `TextBox.Text = "..."` works (lines = "\r") but wipes the box's per-paragraph formatting: numbered list,
  bold, color all go to the first character's format. `TextBox.Edit` (TextEdit: SetSelect(start, end, 0),
  GetNumberList() -> (on, type, format, align), SetNumberList, Bold, Color, TextSize) could restore it - not
  built (user: leave NOTES alone).

## G65. Drawing window fit + block scale ([LIVE], 2026-12-13, ONLINE, unsaved draft from the company template, `explore/capture_stone_crop.py`, `capture_zoomarea.py`, `verify_capture_blocks.py`)
- `SheetWindow.Fit()` zooms to EVERY item, including template boxes placed beside the paper; on the STONE sheet
  (tall checklist on the right) `SaveAsImage` then cut the paper's left and top. `FitEx(4)` (igFitSheet) shows
  the whole paper (+ the side boxes) on every sheet. Other options: 0 working graphics, 1 all, 2 working +
  background, 3 background only.
- `SheetWindow.ZoomArea` takes WINDOW PIXELS (VT_I4; sheet meters -> 0x80070057 invalid argument);
  `ZoomAreaEx` takes sheet coordinates (m). SaveAsImage renders what the window shows, so a picture whose
  aspect differs from the window (1174 x 622 here) gets extra margin, never a crop, once the paper fits.
- `BlockOccurrence.Scale(Factor)` is a METHOD that RESIZES the occurrence (a write). Read `ScaleFactor`.


## G66. Subtract / Intersect / Split with BODY tools ([LIVE], 2026-12-13, OFFLINE scratch, `explore/bool2_spike.py`, `bool3_spike.py`)
- `Subtracts.Add(1, [T.Body], 1, [K.Body], [0], 1, 0)` on the TARGET model: exact; the tool body STAYS. Direction
  [1] / [2] (the surface-tool sides, G36) -> E_FAIL with a body tool; option 2 -> E_INVALIDARG. A tool that does
  not reach the target -> E_FAIL (0x80004005), nothing changed.
- `Intersects.Add(1, [T.Body], 1, [K.Body], 1, 0)`: target = common volume (exact); the TOOL is CONSUMED. Option 2
  -> E_INVALIDARG.
- `Splits.Add(1, [B.Body], 1, [RefPlane], 0, 0)`: the body keeps one piece, the other piece = a NEW design body
  "Design Body_n"; exact volumes; later writes on both pieces work.

## G67. Synchronous face features: deferred, active body, face sets ([LIVE], 2026-12-13, OFFLINE, `explore/faces_spike*.py`, `settle_spike.py`, `draft_out.py`)
- Resize Rounds, Delete Faces, Delete Rounds (DeleteBlends) and Draft are DEFERRED like Replace Face (G49): the body
  changes only at the next synchronous edit -> activate the body first (`Model.ActivateBody()`), add the feature,
  then a zero-distance `SyncLinearMove` of a face of another body applies it. Pumping messages / re-reading the
  document / DoIdle do NOT apply it. A second feature added while one is pending fails (E_FAIL).
- `Body.CreateCollection(1, n, [faces])` = the face SET DeleteFaces / DeleteBlends / Drafts take (a list -> "can't
  convert"). DeleteFaces.Add / DeleteBlends.Add then raise E_NOINTERFACE (0x80004002) although they WORK: judge by
  the volume.
- `Drafts.Add(plane, 1, [set], [rad], side)` leans faces INTO the body only (side 1 / 2 the same; a negative angle
  changes nothing): outward drafts = SyncRotate about the face's line on the hinge plane.
- `ResizeHoles.Add` -> 0x80010105 (server threw); holes / round bars resize with `SyncRadiate(n, faces, d_radius,
  False, 0, [], [], [])` (+ = radius grows; immediate). `FaceOffsets.Add / AddEx` -> E_INVALIDARG with every
  argument tried: flat faces are offset with SyncLinearMove along the normal.
- `Thickens.Add(side, d, n, faces)`: material goes to the ACTIVE body -> `Models.AddBody` first gives a new body;
  side 1 = INTO the source body, 2 = outward.

## G68. Material, face styles, Face Relate ([LIVE], 2026-12-13, OFFLINE, `explore/style_spike.py`, `tests/live/live_relate.py`)
- `app.GetMaterialTable()`: `GetMaterialLibraryList()` -> ((names), n); `GetMaterialListFromLibrary(lib)` -> (n,
  names); `ApplyMaterialToDoc(doc, name, lib)` sets the part's material; `GetCurrentMaterialName(doc)` ('' = none).
  Never call the table's Add / Delete / Set* / Rename methods: they write the user's material LIBRARY.
- `doc.FaceStyles.Add(name, "")` + `DiffuseRed/Green/Blue` (0..1) = a style in the part; `Body.Style = st` and
  `Face.Style = st` color a body / a face (read back by `.Style.StyleName`).
- Persistent Face Relate relationships (coplanar, concentric ...) have NO add method in any typelib: align_faces
  does the same move once with SyncLinearMove / SyncRotate. A moved hole keeps box and volume: compare face prints.
- Toggle: `doc.Constructions.ToggleToConstructions.Add(1, [Body])` / `doc.Models.ToggleToDesigns.Add(1, [Body])`
  (the name comes back as-is or is reset when toggled back to design: rename if needed).

## G69. Measure ([LIVE], 2026-12-13, read-only, `explore/measure_spike.py`)
- `PartDocument.MinimumDistance(e1, e2, Point1=[0]*3, Point2=[0]*3)` -> (m, p1, p2) for bodies or faces; the
  out-params must be passed by KEYWORD (positional lists -> TypeError). `MeasureDistance` -> E_INVALIDARG.
- `Face.Area` (m2); `Edge.GetParamExtents()` + `Edge.GetLengthAtParam(t0, t1)` = edge length (m).

## G70. Coordinate systems, attributes ([LIVE], 2026-12-13, OFFLINE, `explore/csys_attr_spike.py`)
- `doc.CoordinateSystems.Add(x, y, z, rx, ry, rz, False)` (m, rad) -> "CoordinateSystem_n" (item 1 = base).
- `Model.AttributeSets.Add(set).Add(name, type)` then `.Value`: type 64 unicode string, 5 double, 3 long,
  11 boolean; 12 (variant) -> "Type mismatch".

## G71. Ellipse profile ([LIVE], 2026-12-13, OFFLINE, `explore/shape_check.py`)
- `Profile.Ellipses2d.AddByCenter(xc, yc, xMajor, yMajor, ratio, 1)`: (xMajor, yMajor) = the half major axis as a
  vector from the centre (m), ratio = minor / major. Extruded boxes exact (rotated too); Body.Volume reads ~0.26 %
  high on the ellipse (approximate on curved bodies, G47).

## G72. Slot, groove, variable round; Rib not working ([LIVE], 2026-12-13, OFFLINE, `explore/feat_spike.py`, `slot_probe.py`)
- `Slots.AddSync(1, [one-line open profile on the face's plane], 235, 0, w, 0, 0, 13, 1, depth, 0, None, None, 0, 0,
  None, 0, 0)` = square-ended slot, exact; the end-condition value changes nothing; multi-line paths cut NOTHING
  (E_NOINTERFACE) -> one slot per segment. Deferred (G67).
- `Lips.Add(n, [cap face edges], side face, cap face, w, h, 2)` = groove around the cap face; type 1 (lip) ->
  E_NOINTERFACE, nothing.
- `Blends.AddVariable(1, [edge], 2, [StartVertex, EndVertex], [r1, r2], False, False, False, False)` works.
- `Ribs.Add(open line profile, ext 5/6, thickness type 1/3, side 1/2, 3, t, 0)` -> E_FAIL every time (not offered).

## G73. Revolved / copied surfaces; offset surface not working ([LIVE], 2026-12-13, OFFLINE, `explore/surf2_spike.py`)
- `Constructions.RevolvedSurfaces.AddFinite(1, [open line profile with SetAxisOfRevolution], axis, 2, rad, False)`
  works (cone area exact); `AddFiniteSync` -> E_NOINTERFACE.
- `Constructions.CopySurfaces.Add(n, faces, False, False)` = a construction copy of faces (area exact).
- `OffsetSurfaces.Add*` -> E_INVALIDARG in every form tried (not offered).
- Split with a surface: pieces' Body.Volume differs ~0.01 % from the body (curved faces, G47): check allows 0.1 %.
  The surface must pass right through the body, or Split makes nothing.

## G74. Scale body: RefKeyPoint must be passed ([LIVE], 2026-12-13, OFFLINE, `explore/scale2_spike.py`)
- `Model.ScaleBodyFeatures.Add(1, [Body], sx, sy, sz)` -> 0x80020005 Type mismatch (the optional IDispatch
  RefKeyPoint goes out as VT_EMPTY / Missing). Pass `None`: works, scales about the MODEL ORIGIN; scale_body then
  moves the body so the caller's fixed point stays put. Construction bodies: toggle to design first.

## G75. Dimension look: arrows, text position, extension lines ([PANEL], 2026-12-17, ONLINE, unsaved drafts; server check NOT YET LIVE)
- Found by a panel chat on Draft1 / Draft2 (its own COM scripts, user-checked in the capture), now options on
  add_dimension / edit_dimension / add_drawing_dimensions (`se/draft_dims.py` `_look`):
  - `Dimension.TerminatorPosition` False = arrows inside, True = outside.
  - `Dimension.BreakPosition` 2 = text centered (with `BreakDistance = 0.5`), 3 = past the top / right end,
    1 = past the other end (`BreakDistance` in METERS, 0.006 used).
  - `Dimension.Style.ProjectionOffsetGapAlignment = True`: both extension lines stop the same gap from the model.
  - `Dimension.Style.ProjectionOffsetGap`: that gap in text heights (default 0.5; 9.5 = ~23 mm at 1:13).
  - `d.Style` changes only that dimension (as the round-off, G57).
- Vertical dimensions from AddDistanceBetweenObjects come with the text at the END: pass text_position.

## G76. Title block property text refresh ([LIVE], 2026-12-17, ONLINE, unsaved test draft)
- Properties set through PropertySets show in the title block only after Update Views (panel report, user-confirmed).
  `DraftDocument.UpdatePropertyTextCacheAndDisplay()` (fallback `UpdatePropertyTextDisplay()`) refreshes it;
  set_drawing_properties calls it and reports `title_block_refreshed`. Call runs without error on a test draft;
  the visible refresh on the company title block is not yet seen by eye.

## G77. Exact line + arc profiles; cut side on face-tangent outlines ([LIVE], 2026-12-17, ONLINE, unsaved test parts, `explore/exact_cut_side.py`, `explore/exact_tangent_cut.py`)
- sketch_profile exact=true: Lines2d.AddBy2Points + Arcs2d.AddByCenterStartEnd (counter-clockwise start -> end;
  a concave corner's arc is drawn reversed and joined end-to-start) + Relations2d.AddKeypoint; outline turned CCW.
  Cuts of polygon / convex-arc / concave-arc L profiles inside a block remove exactly area x depth.
- An outline whose ends sit EXACTLY on the body's faces (R20 corner arc tangent to both faces) cuts the WRONG side:
  through-all igLeft keeps the profile's material (240000 -> 3433.6 mm3); igRight / direct calls raise 0x80004005 /
  0x80004003 (the panel's failed corner cut). The same outline pushed 0.5 mm past the faces cuts right (-2917.8).
- `ExtrudedCutout.Delete()` on a synchronous part does NOT bring the material back (3433.6 before and after):
  no automatic redo. extrude reports `warning: WRONG SIDE ...` when a known-area profile removes more than
  area x depth (polygons + exact profiles keep their area in part._PROFILE_AREA).

## G78 Block libraries and blocks inside views (2026-12-22, 1.0.4)
- `Blocks.AddBlockByFile(path)`: FULL path (relative = 0x80030003); 5 - 7 s per company library; brings in the wrapper
  + EVERY block, and **writes `<name>.dxf` beside the file** -> import from a temp copy. Unused blocks delete cleanly
  afterwards (60 in 0.1 s), the kept one unchanged. A block name the draft already has is not listed as new; the full
  library list = the blocks nested in the wrapper. Names are cached in `<data>\block_libraries.json` (mtime + size).
- "Draw in View" needs no command: `DrawingView.Sheet.BlockOccurrences.Add`. The user's own notes there have scale 1.
- A block's origin is near, not at, its middle: `Range()` + `SetOrigin` centres it to 0.01 mm.
- `ModelMember.GetRange2d()` of a body hidden behind others = (0, 0, 0, 0), not an error: treat as "not visible".
- An in-process live test must call `worker.start()` first; without it `call_tool` waits forever.

## G80. Moving a sheet does not redraw the tab strip (2026-12-22)

- `Sheet.Number = n` changes the order (title block "2 / 6" too) but the tabs on screen keep the old order. Activating
  the sheet, renumbering again and `DisplaySheetTabs` off / on do not help. `SheetWindow.DisplayBackgroundSheetTabs`
  toggled and put back rebuilds the strip (`draft_sheets.refresh_tabs`, used by edit_sheets add / move).
- `capture_drawing` shows the sheet, not the tabs: check the order on a picture of the window.

## G81. Reading PDFs with PDFium (2026-12-22)

- PDFium is NOT thread-safe and parallel tool calls run in threads: every use holds `solid_edge_mcp.pdf.LOCK`.
- Typed comments are annotations, not page text: `get_textpage` never returns them, `render` draws them. 14 of 16 PDFs of a
  real job had some; the designer drawing pages were 150 dpi scans without any text.
- `FPDF_PageToDevice` / `FPDF_DeviceToPage` handle rotation and crop boxes; use a large virtual page (whole pixels).
- Windows' built-in OCR on such a scan: notes good, dimensions unreliable (1 1/2 read as 1/2): not used.

## G82. Reading exact faces and edges (2026-12-24, read_shape / compare_shapes)

- `Face.Tag` / `Edge.Tag`: a shared edge has the same number from both faces -> pieces, holes and outlines can be chained.
- `Face.GetNormal` points OUT of the material (bore = normal toward the axis). `GetPlaneData`'s normal does not: don't use it.
- `Face.GetRange` / `Edge.GetRange` are ~0.008 mm loose: exact positions come from `GetPointAtParam` and `Get*Data`.
- `GetPointAtParam` / `GetNormal` take many points per call and return (params, flat list). A full part of 31 bodies: 14 s.
- The panel's copy of a library part by eye was wrong in three sizes while its volume differed by only 2 mm3: compare
  surfaces, never volume alone.
- A box with full edge rounds: corners are not in the volume formula, so such readings count as complete within 1 %;
  compare_shapes decides.
- Build round trip (`tests/live/live_read_shape.py`): NOT run yet, needs a session without unsaved user work.

## G83. Show Only, and switching many bodies in one redraw ([LIVE], 2026-12-24, ONLINE, own unsaved parts)

- `Body.Visible` body by body = one redraw each (about 43 ms per body; 17 bodies 740 ms): around every picture the user saw
  the bodies vanish and come back one by one.
- `PartDocument.ShowOnly / Show / Hide (NumObjects, Objects)`: with `Model` or `Body` objects, in every kind of array, there is
  NO error and nothing useful: Show and Hide do nothing, **ShowOnly hides everything**. A single object instead of an array:
  E_INVALIDARG.
- They DO take FEATURES: one feature of a body shows / hides the whole body (2 ms for 17 bodies). Not used: `Model.Features`
  is no filter (item 1 is the same feature for every body), so each feature has to be matched through its faces (19 bodies: 414 ms),
  a cut through two bodies belongs to both, and ShowOnly also hides planes, coordinate systems and construction bodies.
- USED: `Application.ScreenUpdating = False`, switch body by body, then True (`safety.screen_paused`): 17 bodies in 50 ms,
  the window keeps the old picture and repaints ONCE (about 55 ms) by itself; no View.Update needed.
- Never take the picture while paused: shaded ones are the same, wireframe / hidden-line ones differ (2,600 / 15,137 pixels).
- The screen must come back on: `screen_paused` always ends with True and tries again when Solid Edge is busy. Should a killed
  process leave it off, the next capture with bodies or show_bodies turns it on.
- Spikes: `explore/show_only_forms.py`, `show_only_features.py`, `screen_pause.py`, `capture_paused.py`.
  `live_capture_display.py` 17/17 (also: same picture with and without the pause).

## G84. Claude Code passes on only the first 4,096 characters of the server instructions (2026-12-24)

- Seen in a VS Code chat: ours (11,767) stop at "add_dimension (edges =": the environments and the drawing part arrive,
  everything from "Parts are SYNCHRONOUS and MULTI-BODY" on never does. Tool descriptions arrive whole (longest 2,300).
- So a rule that matters belongs in the tool's description or a skill. DONE
  2026-12-24 (branch panel-lessons): 3,399 characters, modeling before drawings; a unit test keeps them below 4,096.

## G85. Modeling works only in the ACTIVE document ([LIVE], 2026-12-24, ONLINE)

- extrude into a part that is open but not the active one: E_FAIL 0x80004005 right after a sketch that worked; add_panels
  fails the same way. Clean new part, so not the damage of G38 / G41. After `doc.Activate()` the same steps build.
- Reading (read_shape, compare_shapes) worked on the part that was not active.
- **Solved 2026-12-26 (`core/front.py`; the user: "I was opening the draft file while you were editing the 3D part, and errors happened"):**
  a permitted write into a part that is not in front activates it (`_scratch_doc` -> `front.bring`) and gives the user's window back at the
  end of the tool, or of the whole build_steps list (`front.give_back`; not when the user went elsewhere meanwhile). The answer says so
  (`window`). [LIVE] with the linked drawing in front: edit_body, move_faces, stretch, add_panels, add_round, subd_*, delete_body, build_steps
  11/11. Going back costs about 1.7 s (Solid Edge redraws the drawing), so several changes belong in one build_steps. Drawing tools
  work while the part is in front, no switch needed. Can't be activated: the old message (`app._not_active_note`).
- `add_body` before the failed extrude stays pending: the next add_body / add_panels in that part is refused.

## G86. Break line of callouts, and an edit_body refusal that lost the body (2026-12-24, panel reports)

- Read from the user's own callouts: `Balloon.BreakLine` True, `BreakLineDirection` False; text RIGHT of the arrow:
  `CalloutBalloonBreaklineDirection` 0 (West) + `CalloutLeaderTextConnectionPoint` 0; text LEFT of it: 2 (East) + 4.
  `BreakLineDistance` comes with the style and text scale (1.5 -> 3.57 mm, 1.0 -> 2.38 mm). add_annotation sets this by
  default (break_line=true). [LIVE] 2026-12-26: right for text on both sides of the arrow; `edit_callout_text(break_line=...)` puts it
  on or takes it off an existing callout (side from the text box against `GetTerminator`), `text_scale` too.
- edit_body on a pasted Part Copy body (block + turned foot): the move was refused (E_FAIL) and the body was gone from the
  part. Cause unknown, not reproduced. edit_body now compares the bodies after a refusal and undoes only the steps the call
  itself added; when that is not possible the error names the lost bodies. move_faces whole_body worked on such a body.

## G87. Opening a 3D file as a part ([LIVE], 2026-12-25, OFFLINE; open_3d_file)

- `Documents.OpenWithTemplate(file, part template)` opens STEP and .sldprt as a new, unsaved synchronous part with real solid
  bodies in 1-4 s (35-44 MB files: 20 s). Body names are lost ("Design Body_1" ...); the file's axes stay (SolidWorks: Y up).
- A STEP assembly comes as ONE body with several loose pieces. 2 of 45 real .sldprt files are refused by Solid Edge (E_FAIL).
- Parasolid (.x_t, 0.4 s), ACIS (.sat, 2 s) and IGES (8 s): exact, 0.0 difference to the original. A .jt written by Solid Edge comes
  in as a mesh: `Model.IsFacetBody` True, one face of type igMesh without a parameter range, no edges.
- Untried: all of it ONLINE. Mesh files (.stl, .obj ...) are refused by the tool: no exact faces.
- The file is copied into the scratch folder first (`imports`), the original is never opened.

## G88. An exact free-form surface from its numbers ([LIVE], 2026-12-25; spline_surface)

- `Constructions.BSplineSurfaces.Add(poles m, weights, knots u, knots v, nu, nv, order u, order v, False, False, 1)`: the
  same surface back within 1e-9 mm.
- E_FAIL when the part has no solid feature yet, or after another surface: a tiny block made and deleted again frees it.
- A closed surface (tapered leg, tube) comes out of `GetBSplineData` with knots running PAST the seam: `Add` refuses those with
  E_FAIL, periodic flags or not. With the knots brought to `order` equal ones at each end (`nurbs.clamp`) it works.
- `cut_with_surface` needs a surface that leaves the body on all sides: run it on first (`nurbs.extend`, only along the open
  directions). A leg = a block cut once by its closed side surface.
- `sketch_from_points(splines=...)`: `BSplineCurves2d.Add` takes poles + knots exactly as well.

## G89. Copying and preparing a body ([LIVE], 2026-12-25; recreate_shape)

- **`Models.AddBodyByTag(tag)` works only in a part without any body.** With one there it adds nothing, raises nothing and
  RETURNS THE FIRST BODY: renaming "the copy" renamed somebody else's body. `CopyConstructions.AddBodyByTag` gives a
  construction.
- What works every time: `add_body`, a 1 mm block, then **`Model.ReplaceBodyByTag(tag)`** on that model: the block becomes the
  exact body (tag of a body in ANOTHER open part). Moves, cuts and save + reopen are fine. Check faces, box and volume after.
- An added body without geometry blocks the next one with 0x807B003F: give it a block (`shape_copy.close_pending`).
- Delete Rounds: `Model.DeleteBlends.Add(Body.CreateCollection(1, n, faces))` raises E_NOINTERFACE although it works (G67);
  one round it can't take off stops the whole set with E_FAIL, so then group by group. Face tags change with every edit.
- Arcs made by Delete Rounds: `Edge.Geometry.GetCircleData` = E_FAIL; the circle through three of its points instead. Ring faces
  made by it: `GetTorusData` = E_FAIL; axis and radii from the sample points (`shape_read._torus`).
- `Body.Volume` was up to 11 % off on thin bodies with free-form sides (area x length was right): never a proof.

## G90. Directions ([LIVE], 2026-12-25)

- A partial `revolve` starts ON the sketch plane and turns toward the plane's NORMAL, whichever way the axis is drawn.
- A plane anywhere: `CoordinateSystems.AddByMatrix([*x,0, *y,0, *n,0, *origin m,1])` (axes as rows), then
  `RefPlanes.AddParallelByDistance(cs.Plane(4), 0.0, 2, cs.Plane(6), 4)` (add_plane with point / normal / x_dir).

## G91. Areas and facets of free-form faces ([LIVE], 2026-12-25)

- `Face.Area` integrates a free-form face numerically: 15 s for ONE large skin. Its facets give the same area within 0.01 % in
  0.1 s (`shape_read._area`).
- makepy's own `Face.GetFacetData` fails with E_INVALIDARG (the first argument out of place). What works:
  `f._oleobj_.InvokeTypes(f._oleobj_.GetIDsOfNames("GetFacetData"), 0, 1, (24, 0), ((5, 1), (16387, 2), (24581, 3)), 5e-5,
  pythoncom.Missing, [0.0])` -> (count, points): 9 numbers per triangle, metres.

## G92. A crowned face: cut with the surface, don't replace the face ([LIVE], 2026-12-25; se/dome.py)

- Replace Face (G49) with a face of a construction surface as target gives the right shape (the side walls follow, exact), but it is
  applied later, and in two of six trials EVERY body of the part was gone afterwards (`Model.Body` = E_FAIL on all of them, for good).
- Safe and immediate: the surface run on past the body, `Model.Subtracts.Add(1, [body], 1, [construction.Body], [side], 0, 0)`, then
  the surface feature deleted. The body keeps the exact face.
- Face objects die with the next modeling step (GetRange = E_FAIL): find faces again by place, never keep them.
- `BSplineSurfaces.Add` takes a pole where one side shrinks to a point, but refuses a surface that folds over itself (E_FAIL).
- `Rounds.Add(n, edges, radii)`: one radius per EDGE. Twelve edges of a block with six crowned sides with ONE radius: fine. Five
  different radii in one call: "Exception occurred". So the large radii first, one call each, then the rest.

## G93. Soft and curved bodies from exact surfaces ([LIVE], 2026-12-25; se/dome.py, pads.py, bars.py, skin.py)

- **More than about 255 poles in one direction: `BSplineSurfaces.Add` = E_FAIL (252 fine, 256 refused), and after a few of these
  tries Solid Edge crashed (heap corruption c0000374).** `spline_surface.MOST` = 250 is checked before the call. 90 x 94 poles: fine.
- The next surface is refused until something is extruded (G88). A 0.2 mm pin INSIDE a body that is there already frees it, changes
  nothing, stays out of PathFinder and takes 0.1 s (`spline_surface._unlock`); it fits into the 1 mm helper block too.
- Solid from surfaces: `Constructions.StitchSurfaces.Add(n, bodies, True, 1e-5)`, then `Models.ToggleToDesigns.Add(1, [solid body])` = a
  design body with exactly these faces. This replaces the loft with 3+ sections that the API doesn't offer.
- Flat ends: `Constructions.SurfaceByBoundaries.Add(n, edges)` makes a real plane from 1 closed edge or from 4 edges of 4 surfaces and
  stitches without a gap. More than 4 edges: untried.
- One surface closed both ways (a ring) makes no solid: cut it into two halves (`skin.halves`).
- `AddSweptProtrusion` with a closed path: the path starts inside a straight run and ends with `Profile.End(1)`; round, rectangular and
  mitred rings, about 1 s. Planar open sweeps come out with exact faces.
- An even layer on a face: `Models.AddBody`, then `Model.Thickens.Add(2, thickness, 1, [face])` on the model that owns the face: its sides
  stand square on the face, free-form faces included (0.1 s).
- Rounds: the largest radius first, one call for each radius. A call can leave some of its edges out WITHOUT an error: look at every
  edge again. Beside a crowned face a round goes up to about 0.35 x the crown's own radius of curvature.
- `Model.Blends.AddVariable` around all edges of a face with one radius for each vertex works even where the corners' own radius is smaller
  than the rim's (rounds of their own leave sharp mitres there).
- `Face.GetParamAtPoint`: E_FAIL on faces made by a round between two crowned faces; on faces that close in a ring it can answer with
  the opposite side. Check the point, else search (`dome._param`).
- `Body.GetRange` is up to 25 mm too large on free-form bodies, `Body.GetExactRange` is right and takes 1 ms. `Body.Volume` is up to 1 %
  off there, the sum over the shells is exact (`part.body_volume`).
- Mesh files from a mesh modeller arrive as "Solid Mesh Body_n" (construction) or "Design Mesh Body_n" (design body, `IsFacetBody`); each has one
  face whose `GetFacetData` gives all triangles at once.
- Inset of a pad (2026-12-25): `FaceOffsets` and `OffsetSurfaces` refuse every call. What works, 0.1 s in all: `CopySurfaces` of the face,
  `Thickens.Add(3 = both sides, total thickness)` in a new body = a layer taller than the pad; its side faces copied, thickened the same way by
  2 x the inset = a ring; `Subtracts` ring from pad; delete both helpers and both copies.
- A model object fetched BEFORE the last `add_body` gives E_NOINTERFACE on `Thickens.Add` although the body is made: fetch it fresh each time.
- Rounds at the top and bottom edge that are together higher than the side: Solid Edge makes them and eats into the side without an error
  (`pad_face` refuses it now).

## G94. Many bodies, and meshes that become real geometry ([LIVE], 2026-12-26; se/booleans.py, part.py, mesh_copy.py)

- `Subtracts.Add(1, [target], n, [tools], [0]*n, 1, 0)` takes several tools in one call; the flags array needs n entries, else
  E_INVALIDARG. 8 tools 0.27 s instead of 0.8 s each. `DeleteEntities` takes several bodies at once as well.
- Asking every body for its name / box after each new body makes a build quadratic: 72 boxes 133 s. With a running list of the bodies
  already known a box takes 0.25 s, the first as the last (`add_body(known=)`, `add_panel(known=)`).
- Bodies of a Blender import can sit in the part as CONSTRUCTION bodies instead of design bodies: look at both lists.
- Sculpted mesh to solid: smooth patches through all corners (`mesh_grid.skin_of`), `BSplineSurfaces.Add` each, flat ends by
  `SurfaceByBoundaries`, `StitchSurfaces`, `ToggleToDesigns`. 118 patches stitched without a gap.
- A place that a neighbour hides in the mesh model (the back of a cushion inside its shell) has no data: it is filled, reported in
  `filled`, and exact only after the neighbour's body is subtracted.

## G95. A part without an active body; mesh files ([LIVE], 2026-12-26; se/part.py `keep_a_body_active`, import3d.py)

- `DeleteEntities([Body])` on the ACTIVE body (the last one made is active) leaves no active body: `Model.IsBodyActive` is False for all.
  From then on every `ExtrudedCutouts.Add...MultiBody` in the part fails with 0x80004005 "Exception occurred", on whatever body. The
  first failure can still cut the body, rename it "Design Body_n" and leave its `Model` object dead.
- Cure: `Model.ActivateBody()` on any body, before or after the delete. Every modeling tool checks it first (`_require_sync`); that also
  helps when the user deleted a body by hand. Not done while a new body waits for its first shape.
- A body that a union used up has no geometry left, yet its `Model.IsBodyActive` can stay True: count a body as active only when `Model.Body`
  also works. (A cut failed again after 6 unions + cut_boxes because of it.)
- `Documents.OpenWithTemplate` opens .stl and .obj (part template): one mesh body per separate piece, `Model.IsFacetBody` True. No unit in the
  file: with an inch template .stl was read as inches, .obj as mm. Measure after opening, scale a copy when it is off.

## G96. Names of used-up bodies stay blocked ([LIVE], 2026-12-26; se/part.py `used_up`, `give_name`)

- `Unions.Add` and `Intersects.Add` use the tool bodies up, but the part keeps their names: `Models.AddBody` and `Model.BodyName = ...` with such
  a name fail with scode 0x807B003F (-2139422657, "Exception occurred"). `Subtracts` (tool deleted afterwards), `Splits` and
  `DeleteEntities` leave the name free.
- The used-up model stays in `doc.Models` without a Body, and its BodyName then reads (and SETS) the name of the body it was merged into: never
  rename it.
- Cure: rename the tool bodies to throwaway names right before the call. Upper / lower case makes another name for Solid Edge.

## G97. Ranges and volumes of crowned bodies ([LIVE], 2026-12-26; se/extent.py, part.volume_fits)

- `Body.GetExactRange` / `Shell.GetExactRange` miss the highest place INSIDE a crowned face: 54.03 in instead of 54.10. `GetRange` is too large
  (it takes in the surface past the face). Where the two differ, extent.py looks at points of those faces (0.05 s once, then remembered).
- `Body.Volume` is off by up to 1.5 % on crowned pads, 6-8 % on a thin curved shell or a wound ring; after a cut it can read MORE. It is the
  same (to 1e-15) for a body that didn't change: compare for "changed", never for "less". The sum over the shells is right and takes
  0.1 to 11 s per body: only to settle a doubt.

## G98. `Application.DelayCompute` ([LIVE], 2026-12-26; core/safety.py `compute_delayed`, app.DELAYED)

- True while one tool works: the same bodies (volume, box, faces, edges) in about half the time; ScreenUpdating alone saves a quarter.
- Surfaces that build on each other need it off: `SurfaceByBoundaries` + `StitchSurfaces` fail with E_POINTER (`bars.close_up` turns it off).
  Chamfers (0x80010105), sweeps and lofts fail too. A tool goes on the list only after its live test ran with it.
- It belongs to the application, not to the document: every tool ends with it OFF.
- Among many bodies most of the time went into reading them all again at every inner step: `part.only_new`.

## G99. Meshes from CAD exports (.obj of sinks, faucets); outlines of cuts ([LIVE], 2026-12-26; se/section.py, mesh_copy.py `capped`)

- Vendor .obj files are tessellated CAD faces: four-sided cells with strips of triangles where faces were trimmed, no grid that runs through.
  `recreate_shape` can't turn those into surfaces (it can with Blender's grids). The way that works: `section_outlines` as the measure, then native tools.
  A faucet took 26 steps (median 0.006 in off the mesh), a sink 19.
- Open shells come in as "Surface Mesh Body_n" construction bodies; `capped` closes rims that lie in one plane.
- `Face.GetFacetData` cuts every face of an exact body into facets for itself: along a curved edge two neighbours don't share the corners. An outline
  put together from facets has to join ends by distance (`section.joined`).
- A sketch path whose bends touch (arc into arc) fails on the last decimal of the points: `spine.touching` moves the points up to 0.05 mm.

## G100. Subdivision mastered ([LIVE], 2026-12-26; se/subdivision.py, se/cage_math.py)

- The smooth body is the exact Catmull-Clark surface of the cage: `cage_math` computes it to 0.000 mm (facets aside). Edge value 0 = sharp
  forever, 1 = two steps sharp, 2 = one, 3 = smooth. Open borders are sharp; a corner with one face stays where it is.
- Points, edges, faces: from `GetSubdivisionBodies()[1][i].Vertices / Edges(1) / Faces(1)`, ten times faster than from the feature. Handles die
  with every operation; the order of the points survives moves, not loops / lifts / deletes.
- **Any point to any place, exactly, 0.2 - 0.4 s each: `AlignCageVerticesToCurve(1, [vertex], direction, plane point, plane normal, 1, [edge])`**: the
  vertex slides along the direction until, seen along the normal (square to it), it meets the curve. Edge = `KeyPointCurve.Edges(1).Item(1)`
  of a straight helper curve (Line3D: E_NOINTERFACE). A line along the direction itself, or a way that passes the common point of all
  lines, has no clear crossing (the point flew 9 m off): five lines found by a search (`SLANTS`) serve every way. Many vertices in one call cost
  0.05 s each, but all go the same direction: no gain.
- `SyncLinearMove` on vertices (type 1) 0.65 s whatever their number: for groups of 4 and more that go the same way. `CageScale` ignores its centre
  (always the middle of the picked points): turning and scaling are done by numbers + placing.
- Bridge between two faces of ONE cage = a hole through it; between two cages = one body. FillCage wants all edges of the rim. Lifting rim
  EDGES grows faces; inner edges E_FAIL. A symmetry plane that doesn't cut the cage loses the feature: not used, mirror by numbers.
- An open sheet can't be toggled to a design body: `Thickens.Add` hung on any other body of the part (helper body if there is none).
- AddTorus: the first count is round the RING, the second round the tube. A cage of n corners gives radius * (2 + cos(360 / n)) / 3.
- `ToggleToDesigns` E_FAIL = the smooth body crosses itself (a point row beyond the next one).
- **Wrapping (`cage_math.wrap`)**: the start cage must have the shape's own layout. Box-like pieces: a cube cage. Everything that runs along a
  line or wraps round: `shape="bar"` with rows along the path, leaning where the piece leans (`along`). Practice on the sculpted pieces of two chairs, meshes of
  5,700 - 26,600 triangles: 138 - 182 points, 0.3 - 0.4 mm typical, 82 - 94 % within 1 mm, volume within 0.5 %. With a box as the start the
  same U-shapes were 25 - 50 mm off. Sharp steps stay rounded (crease them, or cut them afterwards).
- **Placing by numbers: all points in ONE call.** A second subd_place beside the first moves the surface the first one had set (a pillow placed in two halves
  folded at the seam and came out 0.35 in too thick each way; in one call with mirror {"x": 0, "y": 0} exact). Between the points the surface can swell: a 0.24 in thin rim bulged
  0.59 in at the corners, 0.18 in with its edges creased (arithmetic). subd_place reports `smooth_box`.
- **The nearest place must be the exact one** (2026-12-26, sofa). Solid Edge's own triangles are slivers right across a face: looking only at triangles whose middle
  is near was up to 20 mm wrong for every sixth point, and meshes over 24,000 triangles had been thinned out. `mesh_copy.closest` is exact and quick, because each
  round starts from the triangles of the round before (4,000 points on 47,000 triangles: 0.15 s). Seat: 0.27 -> 0.17 mm typical, 32 -> 12 s.
- L-shapes (seat with a notch, back with an arm): cube, loops, lift the faces of the wing, loops in the wing, `subd_fit`. 240 - 252 points for a sofa's seat and
  back. Two loops close to each side of the INSIDE corner, or the surface cuts it off (9 mm; with them 4). Seam grooves of 1 - 2 mm are not in such a light cage.
- Placing takes 0.2 s per point (0.3 on the sofa), three quarters of it Solid Edge's own call. Screen off saves a quarter (left on: the user watches),
  DelayCompute nothing. One helper curve for all points in one call: a KeyPointCurve through many points is ONE smooth curve, no polyline; the call fails.

## G101. The caption can hide that Teamcenter is on ([LIVE], 2026-12-26)

- Teamcenter mode switched on by a program while no document is open: the caption stays "Solid Edge 2026" until the first document opens, although
  `SolidEdgeTCE.GetTeamCenterMode()` is True. The server took that for OFFLINE and would have saved a new part. `environment.current` now takes either
  sign for ONLINE (caption, or `tc_open.mode_is_on`); nothing else may read the caption (unit test).

## G102. A Blender file becomes native bodies: import_mesh ([LIVE offline], 2026-12-26; se/obj_file.py, se/mesh_import.py, tools/mesh_file.py)

- Solid Edge's own .obj import keeps only triangles. `se/obj_file.py` reads the file itself: four-sided cells, object names, open edges survive.
- **Halves.** Open at x = 0 and crossed squarely = mirrored without asking. Closed with a wall at x = 0, or standing beside it: only when the user
  names the plane (`mirror=["x"]`); the wall goes, a leg gets a copy, a twin already in the file is not doubled.
- **Quarter with a rounded middle corner:** Blender rounds the corner of an open quarter when the subdivision is applied before the mirror. It is pulled
  straight (reported), but the shape is not exact (about 2 % more volume). Better: export with the mirror on.
- **Cage or finished mesh?** A coarse cage gets its Catmull-Clark surface first (`smoothed`), only when that is certain. A turned bar with 12 sides
  looks like a cage too: `machined()` (all faces fit planes, cylinders, cones) keeps it from being smoothed.
- An open sheet never becomes a solid on a guess: question. Blender's Solidify modifier gives it a thickness.
- **Speed.** Making B-spline surfaces is 5 times as fast with DelayCompute AND a paused screen (80 surfaces: 20.7 s plain, 10.1 s delayed, 3.9 s both).
- Results on self-made Blender models: chair of 8 pieces, soft ones 6 surfaces each; sculpted frame grown together = one solid of 316 surfaces.
  Largest distance 0.014 mm.
- Triangles and many-sided faces in a CAGE are no problem: the first smoothing step turns every face into four-sided cells (6 test pads, no gap, no fold).
- Not solved: finished meshes with real triangles between the cells, never smoothed (3ds Max exports of taps: the main bodies fail). `skin_of` takes a
  single triangle for damage.
- The proof step (`mesh_copy.distances`) passes only near triangles on to ever smaller groups of points: same numbers, 7 times as fast. Whole frame: 236 s -> 63 s.
- **Far too fine meshes** (render models, 88,000 - 940,000 cells): every smoothing step only halves the cells, so the modelled grid is still inside.
  `obj_file.coarser` takes the last step back, exactly, also several times; above 20,000 cells import_mesh builds from that grid (finer ones when surfaces
  fold) and proves the result with the whole mesh. A cushion of 88,064 cells = 6 surfaces from 5,504 cells, volume 100.01 % (calculated).
- Typical render models leave hidden sides open (sofa base, feet): question, or build those plain parts natively. Wrinkles (Displace modifier) give
  folded surfaces: switch that modifier off before the export.

## G103. Filling a hole in a smooth skin ([LIVE], 2026-12-26; se/mend.py, mesh_copy.sew)

- `BSplineSurfaces.Add` refuses a patch that folds over itself (E_FAIL, also after the unlock of G88). It is left out, the others go on.
- The hole: `SurfaceByBoundaries.Add(n, edges)` with the neighbours' edges. A sliver is refused with E_NOINTERFACE: one or two neighbours give way and the
  larger opening (6 edges) is filled. Edges must make closed loops.
- **With DelayCompute on, every filling fails (E_FAIL) and leaves an empty item in Constructions.** Paused screen is no problem.
- **Deleting:** `Constructions.Item(i)` is a ConstructionModel without a Delete. Only the feature that Add returned can be deleted.
- Mending the MESH instead (smoothing it near the fold) made more folds: ruled out.
- 1,864 patches: about 14 min to make, 18 s to stitch. A new FaceStyle has Ambient 1, 1, 1: colors look washed out until Ambient follows the color.

## G104. Fewer faces on a smooth skin: borders may end on another border ([LIVE], 2026-12-26; se/mesh_grid.py)
- Solid Edge's stitch accepts T-junctions: one long edge of a face against the edges of two neighbours sews to a clean solid (1 shell).
  Slopes and twists are solved along whole grid lines, so the faces still meet exactly (gap about 1e-12 mm).
- So a border runs only until it meets the first other border, instead of right round the piece: 398 -> 51 and 605 -> 86 faces on a sofa.
- Extra borders round folded corners are kept only when they don't give more folds than without.
- `Body.Tag` is cheap and the same from `Model.Body` and `Face.Body`; good as a key while nothing changes. `delete_body` measured a body
  again for every face (minutes with 1,000 faces), now once per body.
- Plastic look of a color = `FaceStyle.Specular*` (1.0) and `Shininess` (0.9). Matte fabric: 0.06 and 0.05.

## G105. Eased edges that Solid Edge can't take off ([LIVE], 2026-12-26; se/shape_sharp.py)
- `DeleteBlends.Add` takes a chain of rounds as a whole or not at all. On a wood frame with every edge eased the two single rounds came off, the chain of 36 faces with
  its corner blends never did, in whatever selection: `recreate_shape` could only copy the body.
- So the sharp body is worked out: a round between two flat faces = the line where they meet; a corner blend, whatever faces it is made of = the
  point where all flat faces round it meet (least squares, 0.02 mm); area and volume from the new outlines. Any curved neighbour: not tried.
- 50 faces -> 12, read as two leg lofts + rail + union, then the rounds, biggest first: 14 steps, 28 s, largest difference 0.007 mm.
- `_taper` must refuse an outline whose corners fall together at one end: a loft can't start from it. The next reading (leg + rail) is the right one.
- Two trims lying in ONE plane (the slanted backs of two legs) = one cut: the first one cuts both, the second then "removes no material" (`shape_cuts._once`).
- A chain that came off only in part is worse than none: sizes are then read from a half-sharp body. `plan_without_rounds` treats it as torn and works every
  round out by arithmetic.
- A bigger round takes away the point on an outline arc where a smaller round should start: `_new_arc` gives the points on the arcs that are left at its ends.

## G106. Bodies from a cage: Solid Edge refuses nearly everything else on them ([LIVE], 2026-12-26; se/cage_bodies.py)
- A body from `subd_finish` still follows its cage: every later cage edit reshapes it at once. As long as it does, subtract, union, cut_boxes, intersect,
  split_body, add_holes, mirror_body, scale_body, thin_wall, replace_face and copies end in a bare E_FAIL (0x80004005). Moving it whole, renaming, coloring,
  measuring, `mirror_part`, `recreate_shape` and a Part Copy work.
- As the TOOL of a cut it works and stays as it is. So: block A - body = a mould; block B (inside A) - mould = the body again, exactly, with all its faces, as a
  normal body. About 2 s. The original waits as a hidden construction with its cage: the cage can be reshaped and `subd_finish`ed under a new name.
- `app._write` does that before every tool of the table `cage_bodies.TOOLS`; the result says so in `cage`. **A new tool that cuts, joins or copies = add it to the table.**
- Which body belongs to which cage: `Body.Tag` against `feature.GetSubdivisionBodies()[2]`. Model references go stale after a delete or a switch to construction.
- A body that was cut away whole keeps its name blocked: helper bodies get a name with a random part.
- **Copies:** `Patterns.AddByRectangular` refuses former cage bodies too; `SyncLinearMove(copy=True)` makes them. While ANOTHER body in the part still follows its cage
  the copy arrives among the constructions ("Solid Body_n") instead of the design bodies: switch it over (`steering.move_faces`).
- Volumes: `Body.Volume` is about 0.2 % off on free-form bodies, so split_body gets 1 % and holes 3 % room there (`part.is_soft`). A blind hole from a curved face
  removes less than its cylinder: measured with IsPointInside like the through holes.

## G107. Seams along any line ([LIVE], 2026-12-26; se/seams.py, tool add_seam)
- A groove = a thin bar along the line, taken off the body: works over any number of faces and all the way round (5.6 m over 40 faces: 0.6 s for the cut, 10 - 20 s
  with reading the body, laying the line and making the bar).
- The line runs over the body's own facets (`Body.GetFacetData`, 0.05 mm). Take only the facet crossings as points for the curve: points in between put small kinks
  into it, and at tight corners the bar then folds over itself.
- A line across an earlier seam must bridge its groove, or the bar dips in and folds: heights above the line are closed over 5 places (max, then min).
- Solid Edge's facets look outwards; a mesh that looks inwards gives seams on the wrong side.
- A cord (piping) = the same bar as its own body, half sunk in.
