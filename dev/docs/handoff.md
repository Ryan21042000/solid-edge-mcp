# Handoff: subdivision is built on its branch; 1.1.0 is released (as of 2026-12-26, 12:55)

Skills work: own workspace `C:\RYAN\kh-design-engineer`. Company names here are placeholders (real ones: `dev/local/company.md`). Never
commit drawings, CAD files or part numbers. The repo is public and every commit is pushed by a hook.

## 1. The goal
A generic Solid Edge MCP server (tools only), the chat panel and an installer. This update: re-create any existing shape as real, editable
geometry (3D file, body, mesh) and design seating inside Solid Edge instead of Blender. Every practice piece in two versions: built from the
drawing, and read-shape. Never call the server done / ready.

## 2. Current state
- **Branch `subdivision`** (from main, pushed, NOT merged, NOT released: user "we dont release the new version with Subdivision Modelling included
  yet"; no version bump): 144 tools. subd_points, subd_place, subd_edit, subd_fit; subd_start with sheet / cylinder / torus / bar; findings G100. Unit
  1,287 pass; live OFFLINE: live_subd_numbers 14/14, live_subdivision 11/11. Practice: seat, wrapped back, arm rail and arm pad of the two chairs
  from their meshes (volume within 0.5 %), `C:\SE_MCP_Scratch\subd_practice_chairs.par`.
- **Same branch: writes into a part while a drawing is in front** (`core/front.py`, G85, live 11/11) and **break lines** on new and existing
  callouts (G86, live). Not tried: an ONLINE run, the user clicking around during a build.
- **Report page** has "Coming soon: subdivision modeling" and an installation section with a prompt for Claude (12/26, private).
- **Claude's own effort:** personal skills `~/.claude/skills/effort-low|medium|high|xhigh`, started by Claude itself (user's wish, tested).
- **1.1.0 = Latest on GitHub** (exe 39.4 MB, sha256 bf6fdd84..., built from main ce676f8 in a clean checkout, copy in `dist\`). 140 tools, panel 0.17.2
  unchanged. `seating`, `shape-copy`, `panel-lessons` merged into `main` and deleted. **Seating = new, STILL UNDER DEVELOPMENT** (user): said
  in README, CHANGELOG, release notes and report.
- **Report "what's new" with pictures** for the user's colleagues: https://claude.ai/artifact/Fso63G3fgnsUb7ZPXdvECE (private until the user shares it).
- **Unit tests:** 1,253 pass. **Online rules** (server told it is online, Teamcenter off): live_online 28/28, soft_shapes, subdivision, surfacing,
  union, read_shape and the open_3d_file -> recreate_shape route all pass.
- **Live offline, 12/26:** every offline live test passes (45 files). Practice: 15 casegoods + 12 seats + 2 chairs build completely from their
  plans; fast and plain mode give the same bodies. A sink and a faucet were built natively from vendor .obj files (median 0.005 - 0.007 in off).
- **Not tested: anything with Teamcenter ON.** The user allowed Claude to switch it on / off and to log in with the account in `TC account` (repo
  root, excluded in `.git/info/exclude`; never commit or print it) on their dev server. Blocked by an open document, see 5.
- **Practice output** in `C:\SE_MCP_Scratch`: `*_FINAL_built_*.par` (27 pieces), chairs `*_chair_*`, `*_sink.par`, `*_faucet.par`, `*_readshape_*.par` (the last 7
  copies are being made in the background, 11:35; log `<scratchpad>/kh/rs32.txt`; stop politely: `touch <scratchpad>/kh/STOP`).
- **KH skills:** branch `ryan/seating` (5548ddf, local only): new `seating` skill with `from-a-mesh.md`. Merge next week (user).
- **Installed on this PC:** 1.0.5 of 12/22, without any of this. VS Code chats use the dev venv after a /mcp reconnect.
- **Not ours, uncommitted:** six files in `skills/` (panel lessons), the SOW .docx, `OPPOSITE HANDED UNIT.mp4`.

## 3. Files involved (`solid-edge-mcp/src/solid_edge_mcp/`)
- `se/shape_*.py`, `nurbs.py`, `import3d.py`, `shape_copy.py`, `tools/shape3d.py`: read_shape, open_3d_file, recreate_shape, compare_shapes.
- `se/mesh_faces.py`, `mesh_grid.py`, `mesh_copy.py`: triangle meshes to real geometry. `se/section.py`: section_outlines.
- `se/bars.py`, `spine.py`, `skin.py`, `crown.py`, `dome.py`, `pads.py`: add_bar, section_body, soft_block, dome_face, pad_face.
- `trace/measure.py`: measure_drawing. `se/extent.py`: true boxes of crowned bodies.
- `app.py`: `DELAYED` = tools that run with DelayCompute; INSTRUCTIONS (below 4,096 characters).
- `dev/docs/gotchas.md` G87 - G99; `CHANGELOG.md` 1.1.0; `dev/scripts/tool_guide.py`.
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
0. **User:** OK for merging `subdivision` into main (no release yet). **Claude:** then a sculpted piece from a DRAWING alone (loose pillow, tub
   chair) with subd_place, compared with the real model; redo the disturbed read-shape copies (7: list in the task log, `<scratchpad>/kh`).
1. **User:** name the Teamcenter TEST server entry (the sign-in window here says "Teamcenter Production": never sign in there), or sign in.
2. **Claude:** then live_online, live_soft_shapes, live_subdivision,
   live_surfacing, live_union, live_drawing*, live_mirror_part (these need a Teamcenter part as argument), live_tc_open. Then `tc.py off`.
3. **User:** install 1.1.0 on this PC (Solid Edge closed); share the report if wanted.
4. **Claude, if wanted:** the two .obj files not rebuilt yet (`Sink & Faucets`: 27398-4, 5400).
5. **User, next week:** merge the seating skill next week.
