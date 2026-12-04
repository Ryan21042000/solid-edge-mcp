# Changelog

The server is under construction; versions are internal milestones, not releases.

## 0.9.1 - 2026-12-04
- `allow_editing` asks ONCE per Solid Edge session (user 2026-12-04: "only ask once for the current session"):
  one yes covers every checked-out saved / Teamcenter part until Solid Edge closes, in every chat (each chat runs
  its own server process). The grant lives in `<data>\edit_grant.json`, tied to the Solid Edge process (id + start
  time), so a new Solid Edge run asks again. New call: `allow_editing(confirm="EDIT SAVED PARTS", document=...)`
  (document optional, only checked and reported); `allow=false` withdraws it. Each write still refuses read-only
  (not checked out) parts and non-part documents; still "modify" only, never save / check in / check out.
- `get_session_info` (online) reports `saved_part_editing` ("allowed until Solid Edge closes" / "not allowed yet"),
  so a new chat knows not to ask again.
- Add-in 0.8.2 (built, install when Solid Edge is closed): the Allow / Deny card is the one question (no extra
  question in the chat) and its text says "until Solid Edge closes".

## 0.9.0 - 2026-12-03
74 tools.
- New `replace_face` (Solid Edge Replace Face): extend or trim a face of a body UP TO a face of another body (an
  angled one too: the face takes its slope; a smaller one too: its surface counts) or a plane (`to_plane` +
  `to_offset`) - no distance to compute. Face by side or `at`, target by `to_side` / `to_at`. The face's body is
  activated for it (Replace Face works only on the active body) and the user's active body is given back. The
  result is deferred in Solid Edge until the next synchronous edit: a zero-distance move of another body's face
  applies it at once (nothing is saved); the first replace in a new part is consumed without effect, so it is
  tried once more (`retried`). No link stays to the target. live_replace_face 12/12 online.
- `move_faces` docstring / instructions point to `replace_face` for "up to another face".

## 0.8.1 - 2026-12-02
- `move_faces`: new `at=[x, y, z]` - picks the face at that point by itself (a hole = any point on its axis inside
  the body; an inner / angled / curved face = a point on it), so a hole no longer needs the user's selection
  (panel test 2026-12-02: side="hole" was refused). The smallest face whose box holds the point wins (a hole's two
  half faces come as a pair). The side error now points to `at`. live_move_faces 12/12 offline.

## 0.8.0 - 2026-12-02
73 tools.
- New tool `allow_editing` (user decision 2026-12-02): in Teamcenter mode (ONLINE) the write tools may change a
  SAVED part - a Teamcenter file the user opened and checked out - after the user says yes. The model asks first
  and calls `allow_editing(document, confirm="EDIT <name>")`; the grant is per open document (COM identity), in
  memory, "modify" only (save / close / file properties / export stay refused online), and ends when the part
  closes, the server restarts or `allow=false`. Read-only (not checked out) parts are refused. The server still
  never saves, checks in / out or revises. The chat panel (add-in 0.8.0) always shows Allow / Deny for it.
- The refusal on a saved part online now says how to ask for permission.

## 0.7.1 - 2026-12-01
- `extrude` cuts: when Solid Edge raises RPC_E_SERVERFAULT (0x80010105) but the named bodies DID lose material
  (gotchas G32, seen again in the chat panel on a plinth cut), the result is returned with a `note` instead of an
  error; no material removed = still an error.

## 0.7.0 - 2026-12-01
72 tools.
- New tool `move_faces` = the Steering Wheel (se/steering.py; API = Model.SyncLinearMove / SyncRotate, gotchas G48):
  move faces / a hole / a whole body in any direction, tilt or turn them about an axis (two points or x/y/z through
  the centre), copy a whole body (`copy_name`, renamed from "Design Body_N"); faces from the user's selection
  (`use_selection`) or body + side / whole_body; connected faces extend_trim / tip / lift. Detach and keypoint
  extents are deliberately not offered (detach broke the part; keypoint extents moved 1 m). The check compares face
  ranges too, so a moved hole (same box + volume) counts as changed. live_move_faces 10/10 (offline).

## 0.6.4 - 2026-12-01
- Write rule relaxed (user decision for the Solid Edge chat panel: "any unsaved part"): the write tools may change
  ANY part that has never been saved (no file: not on disk, not in Teamcenter) - new_part's or one the user opened
  as new - online and offline (`safety.is_unsaved_part`). Saved files, Teamcenter files and (online) save / close /
  export stay refused. live_online's foreign-part check now expects "allowed".

## 0.6.3 - 2026-12-01
71 tools.
- `get_selection` (read): what the user selected in Solid Edge (faces, bodies, PathFinder bodies / features;
  edges and curves placed by position), each with its design body name, box, and for faces area + middle point +
  normal (se/selection.py; SelectSet probe explore/selection_probe.py).
- Change detection (se/watch.py): after every server write the part's bodies are remembered (volume + box, ~5 ms
  per body); the next write returns `changed_outside_server` when the user edited the part; `check_changes` (read)
  reports it on request (`accept=true` = new baseline). build_steps compares once before and remembers once after
  the batch (not per step).
- live_selection 9/9 (online); unit tests test_watch.py (51 total).

## 0.6.2 - 2026-12-01
- `sketch_rectangle`, `sketch_circle`, `sketch_from_points`, `extrude`, `add_round` take `units` ("mm" / "in"),
  with plain argument names (x, y, width, height, offset, corner_radius, cx, cy, diameter, points, distance,
  radius, within_bbox_min / max) like sweep / revolve / add_panels. One `build_steps(units="in")` now covers a
  whole inch build - no hand conversion (a 0.02 mm slip cost a rebuild in the PARTNO run). The old *_mm names
  are rejected (build_steps validation names them). Live tests + seating scripts updated; live_units 3/3.
- `mirror_body` / `pattern_body`: when a copy's Body.Volume differs from its source, the EXACT shell sums settle it
  (`part.body_volume(exact=True)`; result field `volume_check`). Body.Volume is approximate on sweeps / lofts
  (+0.52 % on a mitered swept ring, -0.22 % on a loft; gotchas G47) and gave a false MISMATCH on the PARTNO
  tambour rings (identical geometry read +0.25 %). Everywhere else volumes stay Body.Volume: the shell sum takes
  20 s per read on a loft (ms on boxes / sweeps).

## 0.6.1 - 2026-12-01
- `check_design` (and `add_panels`' overlap list): overlaps are checked on the SOLIDS, per separate piece
  (Body.Shells), confirmed by point sampling (Shell.IsPointInside), with the shared size + sampled volume.
  Bodies that only touch, mitered joints and multi-piece bodies (4 legs in one body) are no longer reported;
  `box_only_pairs` counts them. Unreadable shells fall back to the bounding box (`checked: "bounding box"`).
  25-body part: 0.47 s; filtered 4 false alarms and kept 1 real overlap.
- `build_steps`: step summaries keep `surface_id`, `curve_id`, `design_body`, `removed_side`, `pending_body`;
  the log line says ran / ok / failed / STOPPED instead of "n/N steps".
- Unit tests: test_overlap.py (47 total). live_online 30/30.

## 0.6.0 - 2026-11-30
Surfacing tools (69 tools): `curve_3d`, `cross_curve`, `surface_patch` (checks the loop closes), `extrude_surface`,
`skin_surface`, `surfaces_to_solid` (intersect / stitch -> named design body), `cut_with_surface`, `list_surfaces`
(read). From the proven spikes (gotchas G35-G37). live_surfacing 8/8 (online): intersect = spike volume
16,712,507 (spike 16,712,504), stitched crowned box 6 faces, skin through the guide crest.

## 0.5.0 - 2026-11-30
Subdivision tools (61 tools): `subd_start`, `subd_loop_cut`, `subd_move` (region selection, tip / lift, dry_run),
`subd_crease`, `subd_finish`, builder `soft_block`. Generic versions of the user workspace's raw-COM subdivision
script (now data only: it writes build_steps files). Cage faces after moves can be twisted (non-planar): they are
found by their straight edges. live_subdivision 15/15 (online): tub recipe from the generic tools = 276.0 L, as
the old script.

## 0.4.0 - 2026-11-30
- OLE message filter (core/message_filter.py): calls Solid Edge rejects as busy are resent for up to 30 s, writes included; `busy_waited_s` in results.
- New tool `show_bodies` (show / hide / isolate design bodies of a scratch part; 55 tools).

New tool `build_steps` (optimization plan step 4, 53 tools): runs a list of this server's tool calls on one part
in one call. Validates every step before anything runs, fills in `document` / `units`, MCP progress per step,
stop-on-error with `not_run`, `only=[bodies]` rebuild (multi-panel steps rebuild just the named panels),
check_design at the end, per-step `elapsed_s`. Not allowed inside: build_steps, new_part, close_scratch,
capture_view. Live test `tests/live/live_build_steps.py` 8/8 (6-step build 2.8 s).
- build_steps shows progress on Solid Edge's status bar ("SE MCP build: step 3/12: add_panels ... (5 s)", then
  "done, N/N steps" or "STOPPED at step n"); UI only (plan step 2, gotchas G40).
- `tests/live/live_shape_tools.py` runs on build_steps with its own fixed fixture (no skill dependency), 9/9.
- build_steps: step references "$n.field" (sketch -> extrude / loft), `steps_file` (big generated lists stay off
  the chat), `"optional": true` steps (failure reported, build goes on), `only` follows add_body groups and
  references. New tool `show_sketches` (54 tools). live_build_steps 10/10.

## 0.3.0 - 2026-11-30

Runtime measuring (optimization plan step 3).

- Every dict result carries `elapsed_s` (time the call spent in Solid Edge); the instructions tell the model to
  use it for time estimates.
- New `logs\calls.log`: one line per tool call, read AND write (ts, tool, kind, ms, ok).
- `logs\actions.log`: timestamps now in milliseconds, plus `duration_ms` on every write.
- Dev: `dev/scripts/runtime_stats.py` summarises calls.log per session (SE time vs gaps between calls).

## 0.2.0 - 2026-11-30

The server is now fully generic: no domain rules, company names or trade standards in what it tells the model.
Domain knowledge (what to model, standard sizes, conventions, recipes) belongs in the client's skills.

- Server instructions rewritten: tool usage only. Removed furniture rules (fronts / reveals, standard walls,
  one part per drawing, centring convention) and the `/measure` answer format; they live in the skills / commands.
- `cushion_loft` replaced by the generic **`profile_loft`**: loft through scaled copies of one traced profile
  (stations = offset, scale toward an anchor line, stretch). The tight-cushion recipe moved to the seating skill
  (`cushion_stations.py` computes the stations; reproduces the old sections within 0.01 mm).
- `add_hollow_profile`: kinds renamed `metal` -> `tube`, `wood` -> `boards`; wall-standard flagging removed
  (`standard_wall`, `wall_note` no longer returned).
- `measure_bodies`: default units mm (was in); answer-format instructions removed from the description.
- Tool descriptions: furniture / company examples replaced by neutral ones (no tool, argument or result changes
  besides the three above).
- New unit tests: scaled loft sections, and a guard that fails if domain wording appears in the instructions or
  any tool description.

## 0.1.0 - 2026-11-30

Restructured into an installable package (no tool changes: the 52 tools, their arguments and descriptions are
identical to the previous `server.py`).

- `src/solid_edge_mcp/` package: `server.py` (entry point), `app.py` (shared objects), `tools/` (tools split by
  area), `core/` (COM worker, safety, environments, units, paths), `se/` (Solid Edge operations).
- Start with `python -m solid_edge_mcp` or the `solid-edge-mcp` command (`pip install -e .`).
- Runtime data moved out of the code folder to `%LOCALAPPDATA%\SolidEdgeMCP\` (env `SE_MCP_DATA`): logs and our own
  hole settings.
- Tests: `tests/unit/` (pytest, no Solid Edge) and `tests/live/` (running Solid Edge).
- Development material (exploration spikes, API notes, history, helper scripts) moved to `../dev/`, outside the
  server.

Earlier work (phases 0-5: read tools, scratch writes, ONLINE/OFFLINE environments, synchronous multi-body modeling,
holes, planes, mirror, pattern, revolve / loft / sweep, shape builders) is logged in `dev/docs/history.md`.
