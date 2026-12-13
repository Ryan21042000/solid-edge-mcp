# Plan: remaining Part-environment commands, then release 1.0.0 (2026-12-13)

User 2026-12-13: "I allow you to learn and develop the rest" (the Part commands with no tool yet, skipping the ones
dropped earlier), then "release the first official version, hide all the pre-release on github". Solid Edge may be
restarted if it lags (Teamcenter off, only my scratch docs open). Work OFFLINE on scratch parts.

Rules: the server stays generic; safety rules of dev/CLAUDE.md unchanged (scratch / unsaved parts only, never
Recompute, never save over a file). Each API is learned on a scratch part first (dev/explore spikes); unit tests
after each change; commit after each step (auto-push). Few tools: related commands share one tool.

## API found in the typelib (Model collections, 2026-12-13)
Subtracts.Add(nT, [T], nTools, [tools], [dirs], designOpt, conOpt) / Intersects.Add / Splits.Add(same, no dirs);
DeleteFaces.Add(faces) / DeleteHoles.AddByFace / DeleteBlends.Add; FaceOffsets.AddEx; Drafts.Add(plane, n, sets,
angles, side); Thickens.AddSync(side, dist, faces, loop); ResizeRounds.Add(n, faces, r); ResizeHoles.Add;
Blends.AddVariable; Ribs.Add / WebNetworks.Add / Lips.Add / Vents / Slots.AddSync; HelixProtrusions.AddFiniteSync;
EmbossFeatures.Add; NormalCutouts; Patterns.AddByFill / AddByCurveSync / AddDuplicate; CoordinateSystems;
Revolved/Swept/Offset/Copy/Trim/IntersectSurfaces; app.GetMaterialTable().ApplyMaterial; FaceStyles;
AttributeSets. NOT in the API: persistent Face Relate relationships (only Live Rules on face moves) -> one-shot
alignment instead.

## Order (casegoods-useful first)
| # | Tool | Commands covered |
|---|---|---|
| 1 | `subtract`, `intersect` | Subtract / Intersect bodies (keep or consume the tools) |
| 2 | `split_body` | Split a body by a plane (or a surface) into named bodies |
| 3 | `offset_faces` | Offset Face (along its normal, curved faces too) |
| 4 | `delete_faces` | Delete Faces / Holes / Rounds (heal the body) |
| 5 | `resize_rounds_holes` -> `resize_faces` | Resize Rounds / Resize Holes |
| 6 | `add_draft` | Draft faces from a plane |
| 7 | `set_material`, `list_materials` | Material table; `set_body_style` = colors |
| 8 | `align_faces` | Face Relate as one-shot moves: coplanar / parallel / perpendicular / concentric / offset |
| 9 | `thicken` | Thicken faces into a body |
| 10 | `toggle_construction` | Design body <-> construction body |
| 11 | `add_round` variable radius, `pattern_features` fill / duplicate | Variable round, Fill / Duplicate pattern |
| 12 | `add_rib`, `add_slot`, `add_lip`, `add_web_network`, `add_helix` | Plastic / mechanical features (one tool, kind=) |
| 13 | `add_coordinate_system`, more `add_plane` options | Reference geometry |
| 14 | `sketch_shape` | Polygon / ellipse / slot / arcs, offset |
| 15 | surfaces: revolved / swept / offset / copy / trim / intersect | Surfacing gaps |
| 16 | `measure` | Distance / angle / area / length (read-only) |
| 17 | `set_attribute` / `get_attributes` | Attributes |
| last | release 1.0.0 | version bump, CHANGELOG, README, exe, gh release (not pre-release), pre-releases -> drafts |

Not built, with reason (reported to the user): Family of Parts and Feature Library (they write member / library
FILES = against "never save"); Simplify / Detach / Attach (only for assemblies-from-parts flows, little value);
3D PMI dims (driving dims need the Live Rules UI); Generative Design, Simulation, Reverse Engineering, Rendering,
3D Print, Sheet Metal (other environments).

## Status (2026-12-13, all OFFLINE on scratch parts; 101 -> 125 tools; unit 299)
- Step 1-2: subtract, intersect, split_body (G66); live_booleans 10/10.
- Step 2b: offset_faces, resize_hole, resize_rounds, delete_faces, add_draft, thicken (G67); live_faces 13/13.
- Step 3: align_faces, toggle_construction, list_materials, set_material, set_color (G68); live_relate 12/12.
- Step 4: measure (G69); live_measure 7/7.  Step 5: add_coordinate_system, set/get_attributes (G70); 4/4.
- Step 6: sketch_shape polygon / ellipse (G71).  Step 7: add_slot, add_groove, add_variable_round (G72); 5/5.
- Step 8: revolve_surface, copy_surface, split by surface (G73); live_surfaces2 3/3.
- NOT built after trying: Rib (E_FAIL every form), Offset surface (E_INVALIDARG), Lip (type 1 E_NOINTERFACE).
- Left for later (not tried this round): fill / duplicate / along-curve patterns, helix, emboss, web network, vent,
  swept / trim / intersect surfaces, more add_plane options.
