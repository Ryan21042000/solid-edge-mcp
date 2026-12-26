# Handoff: exact copies and seating are built, tested offline; the Teamcenter round and the merge are left (as of 2026-12-26, 10:55)

Skills work: own workspace `C:\RYAN\kh-design-engineer`. Company names here are placeholders (real ones: `dev/local/company.md`). Never
commit drawings, CAD files or part numbers. The repo is public and every commit is pushed by a hook.

## 1. The goal
A generic Solid Edge MCP server (tools only), the chat panel and an installer. This update: re-create any existing shape as real, editable
geometry (3D file, body, mesh) and design seating inside Solid Edge instead of Blender. Every practice piece in two versions: built from the
drawing, and read-shape. Never call the server done / ready.

## 2. Current state
- **Branch `seating` (contains `shape-copy` and `panel-lessons`), last commit 2029d28 + this file, pushed. 140 tools.** Not merged into `main`, not
  released; version still 1.0.5 (goes up only when the user says so).
- **Unit tests:** all green (about 1,250 in three groups, `OPENBLAS_NUM_THREADS=4`).
- **Live offline, 12/26:** every offline live test passes (45 files). Practice: 15 casegoods + 12 seats + 2 chairs build completely from their
  plans; fast and plain mode give the same bodies. A sink and a faucet were built natively from vendor .obj files (median 0.005 - 0.007 in off).
- **Not tested: anything with Teamcenter ON.** The user allowed Claude to switch it on / off and to log in with the account in `TC account` (repo
  root, excluded in `.git/info/exclude`; never commit or print it) on their dev server. Blocked by an open document, see 5.
- **Running (background):** `kh/final31.py` builds and saves every piece as `C:\SE_MCP_Scratch\*_FINAL_built_*.par`, then `kh/rs.py` makes the
  8 missing read-shape versions. Stop politely: `touch <scratchpad>/kh/STOP`.
- **KH skills:** branch `ryan/seating` (5548ddf, local only): new `seating` skill with `from-a-mesh.md`. Merge next week (user).
- **Installed on this PC:** 1.0.5 of 12/22, without any of this. VS Code chats use the dev venv after a /mcp reconnect.
- **Not ours, uncommitted:** six files in `skills/` (panel lessons), the SOW .docx, `OPPOSITE HANDED UNIT.mp4`.

## 3. Files involved (`solid-edge-mcp/src/solid_edge_mcp/`)
- `se/shape_*.py`, `nurbs.py`, `import3d.py`, `shape_copy.py`, `tools/shape3d.py`: read_shape, open_3d_file, recreate_shape, compare_shapes.
- `se/mesh_faces.py`, `mesh_grid.py`, `mesh_copy.py`: triangle meshes to real geometry. `se/section.py`: section_outlines.
- `se/bars.py`, `spine.py`, `skin.py`, `crown.py`, `dome.py`, `pads.py`: add_bar, section_body, soft_block, dome_face, pad_face.
- `trace/measure.py`: measure_drawing. `se/extent.py`: true boxes of crowned bodies.
- `app.py`: `DELAYED` = tools that run with DelayCompute; INSTRUCTIONS (below 4,096 characters).
- `dev/docs/gotchas.md` G87 - G99; `CHANGELOG.md` "Not released yet"; `dev/scripts/tool_guide.py`.
- Local helpers: `<scratchpad>/kh/` (plans in `../case`, `../seat`, `faucet_plan.py`, `sink_plan.py`), notes in `<scratchpad>/RESUME.md`.

## 4. What changed (12/26)
- Builds about a third faster, twice as fast on parts with many bodies (`part.only_new`, DelayCompute).
- `section_outlines` (new): cuts through meshes and bodies as lines, arcs, circles or even points.
- Fixed: cuts fail when only used-up bodies are "active" (also when the active body was deleted; both are in the released 1.0.5); names blocked
  after union / intersect (also in 1.0.5); boxes too small on crowned bodies; false MISMATCH on curved bodies; bends that touch; holes on
  stepped bodies; a missing item can no longer hang a tool.
- `tests/unit/test_names_defined.py` finds forgotten imports.

## 5. What failed and why (ruled out)
- **DelayCompute with add_chamfer, sweep, loft, skins:** fail. A tool goes on the `DELAYED` list only after its live test ran with it.
- **recreate_shape on vendor .obj files (trimmed CAD tessellation):** not made, by design; section_outlines + native tools instead.
- **Kohler's site** refuses automated downloads; the user puts the files into `_Training Material\Sink & Faucets`.
- **Teamcenter on by API:** `SetTeamCenterMode(True)` returns at once and changes nothing while a document is open (assumed cause);
  `ValidateLogin(user, password, "", "", url)` = invalid argument, so group / role may be needed. Two calls made, no more guessing with the password.
  Script: `<scratchpad>/tc/tc.py`. These calls never go into the server (`test_tc_guard.py`).
- Live tests close scratch parts: save practice parts first.

## 6. Next step
1. **User:** close the training part that is open and marked changed (theirs, not saved by Claude).
2. **Claude:** when no document is open: `tc.py on`; if a login window appears, the user logs in. Then live_online, live_soft_shapes, live_subdivision,
   live_surfacing, live_union, live_drawing*, live_mirror_part (these need a Teamcenter part as argument), live_tc_open. Then `tc.py off`.
3. **Claude:** all good = merge `seating` into `main` (`--no-ff`), unit tests, push main by hand (`GCM_INTERACTIVE=auto`). Authorized by the user on 12/26.
   No release, no version bump.
4. **Claude:** report: two versions per piece, slips found in the user's models, the 1.0.5 bugs; delete the hourly timer.
5. **User, later:** say when to release (a new exe also fixes the 1.0.5 bugs); merge the seating skill next week.
