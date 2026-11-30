# Proposed MCP tool list

Conventions:
- Units at the boundary: **mm, deg, kg, mm², mm³, kg/m³**. Field names carry the unit (`x_mm`).
- `document` arg (optional on reads) = full path or file name of an open doc. Default = active doc.
- Errors return `{"error": {"hresult": "0x80010001", "message": "...", "hint": "..."}}`, i.e. the raw COM error first.
- **R** = read-only. **W-scratch** = write, allowed only on server-created or user-marked scratch docs, and logged to `logs/actions.log`.
  **W-file** = writes a new file under the scratch folder only.

## Phase 2: read-only

| Tool | Args | Returns | Class | COM calls |
|---|---|---|---|---|
| `get_session_info` | – | `{version, build, documents:[{name, full_path, type, read_only, dirty, teamcenter_managed, is_scratch}], active}` | R | Application.Version, Documents.Item |
| `get_active_document` | `document?` | `{name, full_path, type, modeling_mode, units:{length, angle}, dirty, read_only, status, teamcenter_managed}` | R | UnitsOfMeasure, ModelingMode, Dirty |
| `list_variables` | `document?, filter?, include_dimensions=false` | `[{name, value, units:"mm"/"deg"/"", formula, exposed}]` | R | Variables.Query / Item |
| `get_variable` | `name, document?` | same shape, single | R | Variables.Translate / GetFormula |
| `get_file_properties` | `document?` | `{summary:{...}, project:{...}, custom:{...}}` | R | Properties (PropertySets) → Item → Value. **Never `.Save()`** |
| `get_mass_properties` | `document?` | `{status:"up_to_date"/"out_of_date", density_kg_m3, volume_mm3, area_mm2, mass_kg, center_of_mass_mm, bbox_mm:{min,max,size}}` | R | Model.GetPhysicalProperties (stored only), Body.GetRange. Assembly: PhysicalProperties.GetAssemblyPhysicalProperties + Occurrence.GetRangeBox |
| `list_features` | `document?` | `[{index, name, display_name, type, status:"ok/failed/warned/suppressed/rolled_back", suppressed, mode:"ordered/sync"}]` | R | DesignEdgebarFeatures, Model.Features, feature.Status |
| `list_occurrences` | `document?, recursive=true, max_depth=5` | tree `[{name, file, quantity, is_subassembly, suppressed/visible, include_in_bom, reference_only, origin_mm, children:[...]}]` + flat BOM rollup `{file: qty}` | R | Occurrences, SubOccurrences, GetTransform |
| `capture_view` | `document?, width=1600, height=1000, view?:"iso/front/top/right/current", fit=true` | `{path, width, height}` (PNG in scratch) | R* | Window.View.SaveAsImage (+ ApplyNamedView / Fit) |

| `list_templates` | `kind?:"part/assembly/draft/sheetmetal"` | `[{path, folder, kind}]` from `C:\Solid Edge 2026\Template\**` | R (filesystem only) |

\* `capture_view` **decided:** save the camera with `GetCamera`, set view/fit, `SaveAsImage`, then restore with `SetCamera` in `finally`.
Your on-screen view ends up exactly as it was.

## Phase 3: safe writes (scratch only)

| Tool | Args | Returns | Class |
|---|---|---|---|
| `new_part` | `name?, template` | **No default template (decided).** If `template` is omitted, returns `list_templates` output and asks the user to choose. Otherwise `{handle, full_path}`. Created from template, immediately `SaveAs` into `C:\SE_MCP_Scratch\<timestamp>_<name>.par`, `ModelingMode=Ordered`, registered as scratch | W-file |
| `mark_scratch` | `document` | Refuses if the path is under the SEEC cache or outside the scratch folder (unless you confirm with an override token) | – |
| `set_variable` | `name, value_mm? \| formula?, create_if_missing=false` | old/new value | W-scratch |
| `set_file_property` | `name, value, set="custom"` | old/new value | W-scratch |
| `sketch_rectangle` | `plane:"top/front/right"\|offset-plane ref, x_mm, y_mm, w_mm, h_mm` | `{profile_id}` | W-scratch |
| `sketch_from_points` | `plane, points_mm:[[x,y],...], closed=true` | `{profile_id}` | W-scratch |
| `extrude` | `profile_id, distance_mm, direction:"normal/reverse/symmetric", mode:"add/cut"` (or `through_all` for cut) | `{feature_name, status}` | W-scratch |
| `add_round` | `radius_mm, selector` (see below) | `{feature_name, edges_rounded}` | W-scratch |
| `export` | `format:"step/x_t/stl/pdf/dxf", file_name?` | `{path}`. `SaveCopyAs` into the scratch folder only | W-file |
| `save_scratch` | `document` | Saves a scratch doc in place (scratch folder only) | W-file |

Internal: `plane:"top/right/front"` maps to `RefPlanes.Item(1/2/3)`. **Verified [LIVE] in a CompanyPart.par-based part:**
RefPlane_1 = "Top (xy)", RefPlane_2 = "Right (yz)", RefPlane_3 = "Front (xz)". Resolve by name rather than index, in case another template differs.
Offset planes via `RefPlanes.AddParallelByDistance`.

### Edge selection strategy for `add_round`

Edges have no stable names, so selection is by geometry and computed in the worker from `Body.Edges(igQueryRoundable)` + `Edge.GetRange` / `GetEndPoints`:

1. **By feature:** `{"feature": "Protrusion 1", "edges": "all" | "outer_profile"}` → `feature.Edges(igQueryRoundable)`.
2. **By face normal:** `{"face_normal": [0,0,1], "edges": "boundary"}` picks planar faces whose normal matches (±tolerance) and takes
   their boundary edges, e.g. "round the front face edges". Uses `Body.Faces(igQueryPlane)` + `Face.GetNormal`.
3. **By bounding box:** `{"bbox_mm": {"min":[...], "max":[...]}}` picks edges whose range lies fully inside the box.
   Precise, and Claude can derive it from `get_mass_properties.bbox_mm`.
4. **By direction:** `{"parallel_to": "x"|"y"|"z"}` picks straight edges along an axis, e.g. "all vertical edges".

Selectors combine (AND). The tool first returns a **dry run** (`dry_run=true` default) with the matched edges' endpoints in mm,
so Claude or you can confirm the count before the round is created.

## Explicitly NOT exposed

- Anything on `app.SolidEdgeTCE`, `SEECEvents`, `*BIDM` methods, `RunMacro`, `StartCommand`, `Documents.Close()`, `Application.Quit`.
- `Save` / `SaveAs` / `Close(SaveChanges=True)` on any non-scratch doc.
- Generic "run arbitrary COM/Python" escape hatch. It would bypass every safety rule.

## Phase 4 (plan only, later)

`create_drawing(model, template, views=[front, top, right, iso], scale)`, `update_views(document)` (W-scratch),
`read_parts_list(document) → table`, `batch_export(folder, formats, recursive)` (opens read-only, exports with `SaveCopyAs`, closes without saving).
Details at Phase 4.
