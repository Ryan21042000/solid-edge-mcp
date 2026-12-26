# Handoff: subdivision and import_mesh are on their branch; 1.1.0 is released and installed (as of 2026-12-26, evening)

Skills work: own workspace `C:\RYAN\kh-design-engineer`. Company names here are placeholders (real ones: `dev/local/company.md`). Never
commit drawings, CAD files or part numbers. The repo is public and every commit is pushed by a hook.

## 1. The goal
A generic Solid Edge MCP server (tools only), the chat panel and an installer. This update: re-create any existing shape as real, editable
geometry (3D file, body, mesh) and design seating inside Solid Edge instead of Blender. Every practice piece in two versions: built from the
drawing, and read-shape. Never call the server done / ready.

## 2. Current state
- **Branch `subdivision`** (from main, pushed, NOT merged, NOT released: user "we dont release the new version with Subdivision Modelling included
  yet", "dont need to merge by now"; no version bump): 146 tools. **import_mesh (new): a Blender .obj -> native named bodies** (G102; live_import_mesh 5/5
  offline; own Blender 5.1 test models, no real designer's file yet). Subdivision: subd_points, subd_place, subd_edit, subd_fit; subd_start with sheet / cylinder / torus / bar; findings G100. Unit
  1,287 pass; live OFFLINE: live_subd_numbers 14/14, live_subdivision 11/11. Practice: seat, wrapped back, arm rail and arm pad of the two chairs
  from their meshes (volume within 0.5 %), `C:\SE_MCP_Scratch\subd_practice_chairs.par`.
- **Same branch: writes into a part while a drawing is in front** (`core/front.py`, G85, live 11/11) and **break lines** on new and existing
  callouts (G86, live). Not tried: an ONLINE run, the user clicking around during a build.
- **12/26 evening:** soft bodies from an .obj get far fewer faces (G104; practice sofa: seat 398 -> 51, back and arm 605 -> 86, max 0.03 mm off),
  matte / satin finish in set_color, delete_body in seconds on large bodies. Unit 1,387; live_import_mesh 5/5. Pillows of the practice sofa come from
  an own cloth simulation, not from a server tool.
- **12/26 later:** `recreate_shape` rebuilds wood frames with eased edges as real steps (`se/shape_sharp.py`, G105); `subd_fit` finds the exact nearest places
  (`mesh_copy.closest`, G100) and is three times as fast; directions given with a few digits are accepted. The practice sofa stands in two more versions in
  `C:\SE_MCP_Scratch`: `*_sofa_copied.par` (recreate_shape) and `*_sofa_subdivision.par` (cages of 194 - 252 points).
- **12/26 night: `add_seam`** (`se/seams.py`, G107; live_seams 11/11): seams and piping along any line; all three practice sofas are sewn. **Bodies from a cage** are made
  normal before a cut, hole, union or copy (`se/cage_bodies.py`, G106). Unit 1,427; live offline: soft_shapes 12, move_faces 12, read_shape 10.
- **Pillow as a server tool: wanted, but later** (user). The simulation with the accepted settings is in `dev/explore/pillow/`.
- **Website** https://ryan21042000.github.io/solid-edge-mcp/ (branch gh-pages): the front page shows the whole project, `whats-new.html` the 1.1.0 report.
  Say ".obj files", not "Blender import" (user); seating AND drafting are "still under development" (user).
  Section "One sofa, made three ways" (`#ways`): the practice sofa from the .obj file, copied and as subdivision, with measured numbers and the seams. Picture
  scripts (local only): `dev/explore/website/`.
- **Report page** has "Coming soon: subdivision modeling" and an installation section with a prompt for Claude, what to arrange before the .exe
  (administrator, Claude Code) and the skills. **The page is PUBLIC** (the user shared it): nothing internal goes on it.
- **Claude's own effort:** personal skills `~/.claude/skills/effort-low|medium|high|xhigh`, started by Claude itself (user's wish, tested).
- **1.1.0 = Latest on GitHub** (exe 39.4 MB, sha256 bf6fdd84..., built from main ce676f8 in a clean checkout, copy in `dist\`). 140 tools, panel 0.17.2
  unchanged. `seating`, `shape-copy`, `panel-lessons` merged into `main` and deleted. **Seating = new, STILL UNDER DEVELOPMENT** (user): said
  in README, CHANGELOG, release notes and report.
- **Report "what's new" with pictures** for the user's colleagues: https://claude.ai/artifact/Fso63G3fgnsUb7ZPXdvECE (public).
- **Unit tests:** 1,253 pass. **Online rules** (server told it is online, Teamcenter off): live_online 28/28, soft_shapes, subdivision, surfacing,
  union, read_shape and the open_3d_file -> recreate_shape route all pass.
- **Live offline, 12/26:** every offline live test passes (45 files). Practice: 15 casegoods + 12 seats + 2 chairs build completely from their
  plans; fast and plain mode give the same bodies. A sink and a faucet were built natively from vendor .obj files (median 0.005 - 0.007 in off).
- **Teamcenter on:** tested 12/26 (`dev/CLAUDE.md`); not run online: drawing_views, new_drawing, import_mesh.
- **Practice output** in `C:\SE_MCP_Scratch`: `*_FINAL_built_*.par` (27 pieces), chairs `*_chair_*`, `*_sink.par`, `*_faucet.par`, `*_readshape_*.par` (the last 7
  copies are being made in the background, 11:35; log `<scratchpad>/kh/rs32.txt`; stop politely: `touch <scratchpad>/kh/STOP`).
- **KH skills:** branch `ryan/seating` (5548ddf, local only): new `seating` skill with `from-a-mesh.md`. Merge next week (user).
- **Installed on this PC:** 1.1.0 (12/26, per user, panel + desktop app). VS Code chats use the dev venv after a /mcp reconnect.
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
- **Teamcenter on by API:** `SetTeamCenterMode(True)` works when no document is open; the caption follows only with the first document (G101). Before that:
  `ValidateLogin(user, password, "", "", url)` = invalid argument, so group / role may be needed. Two calls made, no more guessing with the password.
  Script: `<scratchpad>/tc/tc.py`. These calls never go into the server (`test_tc_guard.py`).
- Live tests close scratch parts: save practice parts first.

## 6. Next step
1. **User:** a real .obj of a designer into `_Training Material`; **Claude:** run it through `import_mesh`.
2. The .obj import stays as it is (user: no direct link to Blender, no window). Open, only if a real file needs it: finished meshes with
   real triangles between the cells (`skin_of`, `dev/docs/plans/2026-12-26-mesh-file-to-bodies.md`).
3. **User:** OK for merging `subdivision` into main, when wanted (no release yet).
4. **Claude:** a sculpted piece from a drawing alone; the seven disturbed read-shape copies (list in the task log, `<scratchpad>/kh`).
5. **User, next week:** merge the seating skill.
