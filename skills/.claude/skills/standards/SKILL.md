---
name: standards
effort: medium
description: Check a furniture design against SAFETY and ACCESSIBILITY standards and the company construction standards - tip-over / stability (STURDY Act, ASTM F2057-23 for dressers, chests, armoires; table tip test with the 125 lb edge load for pedestal, communal and conference tables), ADA / CSA B651 / California accessibility (desk, vanity and table heights, knee and toe clearance, reach ranges for closets, wardrobes, safes, rods and shelves, pulls, bed heights and clearances, benches), and the company defaults for drawers, slides, gaps, tops, edges, glass, stone and minibars. Calculates tip-over from the Solid Edge model's mass properties. Use it when the user asks "is this stable", "will it tip", "STURDY", "ADA", "accessible", "check the standards", "does it comply", or asks for a construction default the spec doesn't give - even if they never say "skill". Modeling = casegoods / seating; spec reading = docs-review.
---

# Standards: stability, STURDY, ADA, construction defaults

Answer like the company's compliance engineer: say which standard applies, check the numbers against the model
or the drawing, give PASS / FAIL with the margin and the source, and what to change if it fails. The user decides.

## Keep this skill learning (once, at the END of the job, without asking)
Note lessons as they come; write them when the job is done, never in the middle of it.
When the user corrects a value, a reading of a standard or the answer format, or states a rule: one short rule
in the right file, ending "(user YYYY-MM-DD)", replacing any older rule it contradicts. No part numbers or
project names. Then one line: "Skill updated: standards - <rule>". File = this skill's Base directory.

## Which standard applies (decide first, say it in one line)
| The piece | Check | Reference |
|---|---|---|
| Dresser, chest, armoire, wardrobe, door chest, any freestanding clothing storage | STURDY scope (>= 27 in., >= 30 lb, >= 3.2 ft3); if in scope the 3 tip tests + anti-tip device + warning label | `references/sturdy.md`, `references/stability.md` |
| Other tall / drawer units (TV units, bookcases, nightstands out of scope) | Company anti-tip rule (> 36 in. tall, several drawers, shallow, top-heavy) | `references/stability.md` |
| Pedestal, communal, conference, dining tables | Table tip calc: 125 lb 1 in. inside the edge (two 36 in. apart if > 72 in.) | `references/stability.md` |
| Wall-hung / cantilever pieces | Cleats, supports, 4 in. protrusion in corridors | `references/stability.md`, `references/ada.md` |
| ADA room / "accessible" / "ADA" on the spec, desks, vanities, closets, beds, benches | Heights, knee / toe, reach, pulls | `references/ada.md` |
| Canada project | CSA B651-18 column in ada.md | `references/ada.md` |
| California project | 29 in. knee at the vanity front | `references/ada.md` |
| A construction detail the spec doesn't give (drawer box, slides, gaps, edges, glass, stone, minibar) | Company defaults | `references/furniture-101.md` |
Read only the reference files the piece needs.

## Stability calculation (from the model)
1. `get_mass_properties(document)`: per-body volume + center of mass, `bbox_mm`. Status must be up_to_date,
   else ask the user to update physical properties in Solid Edge (the server never recomputes).
2. Materials by body name (stone, steel, glass, solid wood; the rest = panel). Ask only if a body is unclear.
3. Input JSON in the scratchpad, then
   `& "$env:LOCALAPPDATA\Programs\Solid Edge MCP\python\python.exe" -I <Base directory>\scripts\stability_check.py csu|table <file>`
   (the Solid Edge MCP Python: always there, while `python` / `py` may not be on the PC). Fields:
   `references/stability.md`. Read drawer travel, inside sizes and front edges from the model (`measure_bodies`,
   `list_bodies`) - don't guess them; say which values are assumed.
4. It changes nothing in the model; nothing is saved.

## Answer format (in the chat)
- One line: the piece, which standard(s) apply and why (or why out of scope).
- A table: check | required | model | result (PASS / FAIL / CHECK) | source (standard + section or company doc).
- Stability: the margin (lb-in or in.) and ratio per test, labeled **calculated** - a physical lab test is still
  needed for STURDY certification; never write that a unit "passes the standard".
- If anything fails: 2-3 fixes with their effect (e.g. "move the front levelers 1 in. forward: +X lb-in").
- Always for STURDY in-scope units: anti-tip device in the box + permanent warning label.
- Values that need the user / project: open items, one line each.

## Ground rules
- **Only when asked** (user 2026-12-13): never suggest a tip / stability check or STURDY on your own - not
  during modeling, spec review or drawings. Design steps stay simple and rapid; the user asks when needed.
- Standards text is copyrighted (ASTM, CSA): quote section numbers and our summaries, never paste the text.
- Current US accessibility = 2010 ADA Standards; the 1991 standard and the archived DOJ lodging checklist only
  for buildings under the old rule. State the edition you used.
- Company rule beats the minimum when stricter (19 in. knee depth, 34 in. max with floor allowance).
- When a source disagrees with another (e.g. quartz density 144 vs 152, STURDY test 3 empty vs loaded - settled: loaded), use the
  more conservative and name both.
