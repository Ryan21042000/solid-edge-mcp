# Skill upgrade step 1 - step breakdown (2026-12-18)

Source: every panel chat since 2026-12-13 (`%LOCALAPPDATA%\SolidEdgeMCP\claude\projects\*\*.jsonl`), read only.
Script: `dev\scripts\step_breakdown.py <panel projects folder> <since ISO date>` (venv Python); rerun after the test week to compare.

## Totals
- 184 messages, 1,296 steps (7.0 per message), 207 min in all.
- **Claude's own time (thinking + writing) = 139 min (67 %)**; tools = 69 min (33 %).
- Output tokens 630 k (~3.4 k per message; thinking counts as output).
- First Solid Edge call after a median of 11 s.

## Steps by kind
| Kind | Steps | Note |
|---|---|---|
| Solid Edge calls | 796 (61 %) | the real work |
| ToolSearch | 146 | loading tool definitions, ~0.8 per message, often 3-5 in a row |
| Read | 104 | skill references + PDF page pictures |
| Edit / Write | 68 | 59 = Claude writing lessons into the skills mid-job |
| Skill | 54 | casegoods 15, drawings 11, edit-part 8, shop-drawing 7, drawing-check 6 |
| Shell | 49 | the skills' own Python scripts (crops, drawing scripts) |
| Grep / Glob | 50 | searching skill files |

Inside the Solid Edge calls:
- **Pictures: capture_view 82 + capture_drawing 53 = 135.** Each picture is a large input Claude must look at
  before the next step.
- Looking around before acting: get_draft_info 38, list_bodies 30, measure 28, get_file_properties 16.

## Skill files read most (candidates to fold into SKILL.md)
| Reads | File |
|---|---|
| 10 | drawings/references/sheets-text.md |
| 7 | casegoods/references/reading-drawings.md |
| 6 | casegoods/references/construction.md |
| 5 | shop-drawing/references/notes.md |
| 4 | drawings/references/dimensions.md |
| 3 | drawings/references/views.md, casegoods/references/fixes.md |

Skill files edited most by the panel: drawings/sheets-text.md 9, edit-part/SKILL.md 8, drawings/dimensions.md 8,
casegoods/SKILL.md 8.

## Slowest messages
- 1,243 s "create drawing": 67 s of Claude, ~20 min inside tools; 587 s "add mounting panel": one call ~9 min.
  Server / Solid Edge waits, not skills: step 4.
- 442 s "update this to match spec, trace the stone": 48 steps, 300 s of Claude.
- 226 s / 179 s / 169 s edits: 23-43 Solid Edge steps for one change (move / relocate / adjust).

## Proposed rewrite list (for the user's OK)
1. **drawings**: put the request -> tool calls table at the top; fold the parts of sheets-text.md and
   dimensions.md every drawing job uses into SKILL.md.
2. **casegoods**: same table; fold the always-used parts of reading-drawings.md and construction.md.
3. **edit-part**: a table for move / resize / stretch / rotate / relocate that ends in ONE check, so a change
   doesn't take 20-40 steps.
4. **shop-drawing**: fold notes.md (read in 5 of 7 uses).
5. **All skills - tools in one load**: each recipe names its tools, so Claude loads them in one ToolSearch
   (`select:a,b,c`) instead of 3-5 searches.
6. **All skills - fewer pictures**: one capture at the end of a job (or when the user asks), not after each step.
7. **Lessons at the end** (user's call): Claude writes skill lessons once, when the job is done, not in the middle
   (59 edits this week).

## Done 2026-12-18 (user: "do as you find it's appropriate and best for me")
All 7 items, on branch `skill-upgrade`: drawings recipes R1-R5 + always-used rules from sheets-text / dimensions in
SKILL.md; casegoods + edit-part recipe tables (several edits = ONE build_steps); shop-drawing standard notes
folded into SKILL.md (notes.md removed); tools in one ToolSearch, parallel calls, one picture per round and lessons
at the end in every skill + `skills\CLAUDE.md` "Fewer steps". Panel 0.16.0 INSTALLED the same day.

## Baseline for the test week (old skills, 2026-12-13 .. the rewrite 2026-12-18T06:25 UTC, skills workspace chats only)
`step_breakdown.py "%LOCALAPPDATA%\SolidEdgeMCP\claude\projects\C--RYAN-SE-MCP-skills" 2026-12-13 --until 2026-12-18T06:25`
| Measure | Baseline | Goal with the new skills |
|---|---|---|
| Steps per message | 7.2 | fewer |
| Claude's share of the time | 68 % (146 of 215 min) | lower |
| Output tokens | 650 k over 183 messages (3.6 k each) | lower |
| ToolSearch per message | 0.82; 39 messages with 2+ | <= 1 per job |
| Pictures per message | 0.75; 35 messages with 2+ | one per round |
| 4+ single edit calls in one message | 5 messages | 0 (one build_steps) |
| Skill edited mid-job | 6 messages | 0 |
New skills (user 2026-12-18: "let me use the new skill today"): the same command with `2026-12-18T06:25` instead of 2026-12-13
(no --until) = today's chats + the test week.
