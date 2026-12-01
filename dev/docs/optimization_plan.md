# Runtime optimization plan (saved 2026-11-30, do BEFORE releasing the server for real-work tests)

User 2026-11-30: design requests take very long and the user can't tell when a build will finish.
"Save this plan for optimization later, as before we release the server for real work test."

## Measured (actions.log, write calls only, 1 s timestamps)

| Build | Write calls | Wall time | Back-to-back (~SE time) | 15 s-5 min gaps (~Claude thinking) | > 5 min gaps (user review + long turns) |
|---|---|---|---|---|---|
| Credenza PARTNO (2026-11-29) | 159 | 71 min | ~7 min | ~16 min | ~48 min |
| MODEL interactive (2026-11-28) | 532 | 60 min | ~4 min | ~18 min | ~38 min |
| MODEL scripted rebuild | 92-129 | < 1 min | | | |
| MODEL scripted | 37 | 2 min | | | |
| MODEL V15 | 311 | 17 min | ~3 min | ~5 min | ~9 min |

Conclusion: Solid Edge is fast; the time goes into Claude's turns between calls (thinking, reading images, one call
per round trip) and rework (credenza: 27 delete_body). The same piece as one batch = ~1 min. Caveats: read tools
(captures, measures) aren't logged; > 5 min gaps mix user review with long turns; time before the first write
(reading the drawing, design sheet) isn't counted. Script: re-create from the table's method (group actions.log by
document, bucket the gaps).

## Plan (order agreed as a proposal; not started)

Visibility - the user knows what is happening and how long it takes
1. Plan + progress messages (rule, no code): before a build state "N bodies, ~K steps, ~X min"; then one short
   line per finished step ("step 3/6: doors done"). Goes in the user's workspace CLAUDE.md (Design Engineer).
2. Progress on Solid Edge's status bar from long tools ("step 5/12: DOOR 3") - UI only, no model change; verify the
   API on a scratch part first. Later the add-in shows the same in its panel.
3. `elapsed_s` in every tool result + `duration_ms` in actions.log -> measure instead of guess.

Speed
4. BIGGEST WIN: a generic batch tool `build_steps` (list of tool calls for a whole piece, run in one go, progress
   reported, stop-on-error with a clear report). Replaces `seating/scripts/build_piece.py` as a server tool -> also
   closes open item (a) (skill scripts importing server internals).
5. More shape builders instead of point lists (sketch_from_points: 340 calls on MODEL, 292 on MODEL); surfacing
   builders when the surfacing method is accepted.
6. Less rework: check_design + one capture before showing; short design sheet (two-stage rule).
7. Captures only at milestones (each image costs reading time).
8. Optional FAST mode: screen updating off during a batch; default OFF (the user likes watching builds).
9. Restart Solid Edge between long sessions (it slows down and can break lofts, gotchas G39).

Suggested order: 3 + 1 (quick) -> 4 -> 2 -> 5 (with the surfacing tools). Re-measure after 3 so the gain shows.

## Progress
- 2026-11-30 step 3 DONE (server 0.3.0): `elapsed_s` in dict results, `logs\calls.log` (every call, read + write,
  ms), `duration_ms` + ms timestamps in actions.log, `dev/scripts/runtime_stats.py` (per session: SE time vs gap
  buckets, top tools). Unit test `test_timing_in_results_and_logs`. Needs /mcp reconnect.
- 2026-11-30 step 1 DONE: progress-message rule in Design Engineer CLAUDE.md (Process) - plan line before a build,
  one line per step, captures at milestones (also covers 7).
- 2026-11-30 step 4 DONE (server 0.4.0): `build_steps` tool (tools/batch.py), unit tests test_build_steps.py,
  live 8/8. Still to do for open item (a): switch the Design Engineer seating skill from build_piece.py to
  build_steps (the `cushion` recipe step = run cushion_stations.py first, then a profile_loft step), then retire
  build_piece.py; sofa_kit / loft_sections / subd_kit remain.
- 2026-11-30: seating skill switched to build_steps (cushion_stations.py prints a profile_loft step with "name");
  build_piece.py deleted from Design Engineer (git history keeps it); live_shape_tools rewritten on build_steps with
  a fixed fixture, 9/9 (loft 5.0 s of 7.1 s).
- 2026-11-30 step 2 DONE (in 0.4.0): build_steps writes "SE MCP build: step i/N: tool label (t s)" to
  Application.StatusBar before every step and "done" / "STOPPED" at the end. SE overwrites it with its own prompts
  after some commands (G40). Single tool calls don't show status (they are short).
- 2026-11-30 FIRST REAL MEASURE, PARTNO pedestal table (6 bodies, simple): drawing read 18:34:25 -> body list
  -> user "Go" -> one build_steps (10 steps, 3.0 s) -> 2 fix rounds with only=[BASE X, BASE Y] (3.7 s, 4.9 s)
  -> done 18:37:52 = ~3.5 min wall incl. the user's reply; SE time 0.4 min (runtime_stats: 66 calls incl. inner
  steps, gaps 15 s-5 min only 0.3 min). Old way (credenza, 27 bodies): 159 single calls / 71 min. Not like for like
  (the table is far simpler) - measure a casegood of credenza size next for a fair number.
  Correction round: my "fix" changed the X-base shape (user: first version was right) -> restored it, found the
  real cause (sketch_profile spline spacing, G42) and a delete_body leftover (G41) that damaged the part; final
  model in a new part, user OK at ~18:46 (~12 min total incl. the server fix). Rework, not SE, cost the time.
- 2026-11-30 SECOND MEASURE, PARTNO trestle table (17 bodies: built-up top + edge band + cleats, rails, 4
  splayed legs, notched half-round caps, stretchers; mirrors, cuts, step refs): drawing read 18:46 -> body list
  ~18:48 -> user "Go" -> new_part 19:13:14 -> build_steps (stopped at step 6: cuts can't be symmetric) -> fixed
  steps, `only` rebuild of legs/caps/stretchers -> done + checked 19:13:54. Go -> finished model ~1 min; SE time
  0.4 min; 35 calls incl. inner steps, no gap > 15 s. First time right on shape (sizes exact, volumes = hand).
  Old way for comparison: credenza 159 calls / 71 min.
- Next: re-measure the next real build with runtime_stats.py; then step 5 (more shape builders / surfacing)
  together with the surfacing work. Optional 8 (fast mode) only if the user asks.
- 2026-11-30 step 5 part A DONE (server 0.5.0, user "build both subd_kit and the surfacing work now"):
  subdivision tools + soft_block; tub 10 steps 9 s, 4 soft blocks 39 s via build_steps. Part B = surfacing tools
  (G37 method) - after the user's review of part A.
- 2026-11-30 step 5 part B DONE (server 0.6.0, user "you can start"): 8 surfacing tools, live_surfacing 8/8.
  Next: a real shell build with them (design work in Design Engineer).
- 2026-12-01 MODEL V16 shell (surfacing tools): 70 write calls / 8.2 min wall (V15: 311 / 17 min), 12 failed
  calls (gotchas G45). Seating then parked by the user.
- 2026-12-01 FAIR CASEGOODS MEASURE, PARTNO cabinet (11 bodies, 90 x 19 x 32, credenza-sized):
  first message 12:47:29 -> body list 12:53:56 (6.5 min: reading 3 pages + 5 crops with 1-1.5 min thinking each,
  then ~1.5 min composing) -> user "Go" 12:54:10 -> build_steps 20 steps 5.4 s, 0 failures -> checked + capture
  12:55:13 -> done 12:56:28. Total ~9 min, SE time 0.2 min, 22 write calls. Old way (credenza): 159 calls / 71 min.
  NOW THE BOTTLENECK IS READING THE DRAWING (~70% of the time; user: ">5 minutes only for reading is kinda long").
  runtime_stats only counts from the first server call, so reading time is invisible there. Proposed: short body
  list (no build planning before "go"), drawing text first + max 2-3 crops, a ~3 min target for the body list,
  first-message-to-body-list time in the report.
- 2026-12-01 user: "No build planning, just take quick action" + "only read what belongs to the designing skills"
  -> DE casegoods: no approval gate, build at once, read only the skill + drawing; modeling separated from the
  shop-drawing work (skill self-contained). PARTNO table (7 bodies): message 13:01:08 -> built 13:02:17 ->
  report 13:02:36 = 1.5 MIN TOTAL (build_steps 13 steps 4.2 s). Remaining waste: `python`/`py` not on PATH
  (2 failed calls; skill now names the full path), searched for runtime_stats (path now in the skill).
- 2026-12-01 PARTNO (21 bodies, 6 sheets, two-level stone tops, sliding doors, tapered legs; first run of the
  self-contained skill): message 13:06:39 -> reading done 13:08:26 (1.8 min, one 86 s think) -> build_steps 16 s
  -> report 13:10:01 = 3.4 MIN TOTAL, 0 failed server calls, size exact, no overlaps. Waste: 6 Reads of guessed
  page-PNG names (skill now names them), 35 s composing the steps. Old way for comparison: credenza 71 min.
- 2026-12-01 PARTNO again with the TOP-FIRST rule (online, Part8, 25 bodies / 34 steps): 13:22:40 -> report
  13:25:40 = 3.0 MIN, no failed calls; upper stone = first body, underside on Z = 0 (envelope Z -31.25..0.75).
  Reading still the biggest part (1.6 min, one 97 s think). New 0.6.1 check found 1 REAL overlap there (lower
  stone x right back panel, 1/4 x 3/4 x 3/4 in) and dropped 4 false ones.
- 2026-12-01 DRAWING READER (DE casegoods/scripts/drawing_read.py: dimension table per view, ~1 s) + 5 pieces in
  ONE session (14:00:52 -> 14:13:13 = 12.3 min, 131 calls, 0 failed, SE 2.3 min): reading per piece 07C 1.0 min,
  07D 0.6, 07E 0.25, 07F 1.6, credenza 01F (32 bodies, tambours) 3.2 min; credenza total 5.6 min vs 71 min the
  old way. Waste left: an inch->mm slip by Claude (rebuild of 2 bodies) -> server idea: units="in" on sketch /
  extrude tools; mirror_body MISMATCH (+0.25% volume) on swept tambour rings -> server check.
