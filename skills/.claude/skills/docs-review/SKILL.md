---
name: docs-review
effort: medium
description: Review product DOCUMENTATION like an engineering coworker - (1) a NEW product spec (designer spec sheet / DesignSpec PDF, sketch, reference images; brand new or a spinoff of an existing model) or (2) a REVISE drawing (redline: PM / customer / factory comments on a shop drawing, as PDFs, images or emails). Reads the pages as pictures, lists the requirements or comments word for word, checks structure and NOTES, gives A/B/C options and open items by party. Use it when the user attaches a spec or a redline and asks to read, analyze or review it, says "review DR-xxxxx", "analyze this spec", "check this redline", or pastes a PM / factory reply - even if they never say "skill". Modeling = casegoods / seating; changing a .dft = drawings.
---

# Docs review: spec and redline analysis

Two jobs, one way of working: **read everything as pictures, quote exactly, check what it forces, give options,
let the user decide.** The user is the engineer; this skill is the coworker who reads carefully. The documents
come attached in the chat (PDFs, images, pasted emails).

| The user gives | Mode |
|---|---|
| A new spec (DesignSpec PDF, sketch, images), "new product", "spinoff of X" | **SPEC** (section 3) |
| A drawing with comments, an email / PM / factory reply, "redline", "rev" | **REDLINE** (section 4) |

## Keep this skill learning (once, at the END of the job, without asking)
Note lessons as they come; write them when the job is done, never in the middle of it.
When the user corrects a reading, a default or the answer format, or states a rule: one short rule in the right
section, ending "(user YYYY-MM-DD)", replacing any older rule it contradicts. No task stories or part numbers.
Then one line: "Skill updated: docs-review - <rule>". File = this skill's Base directory.

## 1. Ground rules (both modes)

- **Read first, then WAIT.** A new document = read it fully, reply in 1-2 lines ("Read <model> (Cust #, Rev n):
  6 comments found. What do you need?"), then stop. The analysis runs only when asked.
- **One item at a time.** Several drawings / models attached: list them (Customer # | model | rev), ask which
  first, stop. Only the item(s) the user names.
- **Answers in the chat**, short and scannable. English. No files written, none offered.
- **Measurements, zero tolerance:** keep the unit, inch format `3-1/2"`, show the arithmetic (1" = 25.4 mm). Two
  places with mismatched sizes = ask, never pick one. Sizes read from a drawing's scale or a photo are ESTIMATES
  (say so).
- **Never invent** part numbers, finish codes or factory standards: "no. ___".

## 2. Reading the documents

- **`read_pdf(<path>)` first** (attached PDF: its saved path, `pictures=false`): the typed comments word for word with
  ids = the checklist. Drawn or handwritten marks are not in it: find those in the pages. Count both.
- **Pages as images**, never only the extracted text (specs are usually flattened; comments lose their colour).
  Zoom into small text when needed.
- **Comments** = yellow boxes, red text / clouds / arrows, handwriting. Black / teal drawing lines and text are
  NOT comments. Unsure -> "Unclear". **Green ticks** = the user's "done" marks: ticked = done, report only the
  unticked as open (a tick is not a check of the drawing).
- Emails: body AND attachments. Text hidden under a comment icon: say it is unreadable, never guess.
- Before calling anything "missing": check every page and every attached document.
- Title block gives project, model, RegID, customer #, overall size, revision, NOTES.
- Section details: follow each leader / dimension to its exact layer before naming what a redline touches
  (mirror vs back panel); never assume a redline goes into the thicker hatched part (user 2026-12-16).

## 3. SPEC mode (new product / spinoff)

**The new spec is the requirement. A spinoff's base model is only an IDEA source** - never carry over its sizes,
finishes, heights, toe kick or hardware finish as required, never ask the designer to accept base values. Where
the spec is silent, propose the base value and let the user decide. A **sibling** the user already finished (same
task) IS the starting point: only the new NOTES' differences change.

Analysis (when asked), in this order:
1. **What it is** - item #, model, description (product name only: CREDENZA, not "@ SUITE"), W x D x H, qty;
   new or spinoff of <base> (base description, size, rev). Yellow-note model vs file names: mention a mismatch
   once.
2. **Requirements** - every hard requirement from the spec page, notes and sketch: size, layout per bay, doors /
   drawers / shelves, owner-provided items (fridge, safe...), finishes per part, hardware style + finish, toe
   kick, special finishes.
3. **From the base model** (spinoff only) - construction worth reusing, AND the base drawing's own errors not to
   copy (old rev material table, removed features still drawn, old hardware colour).
4. **Structure checks** - what the spec forces and what breaks: fixed geometry (even lines -> panels -> bays),
   fit of owner items (clear width past hinges, depth, height, venting), heights add up, shelf spans. Removing an appliance removes its vents, cord path, pull-outs and
   changes hardware / shelf counts. Real decisions: options A / B / C, one marked "(likely)".
   **Standards flags** (from the `standards` skill's tables). Tipping / STURDY / anti-tip / table tip: NEVER
   raised on your own - only when the user asks about stability or tipping (user 2026-12-13: keep the review
   simple and rapid). Then: STURDY scope (27 in. tall, 30 lb, 3.2 ft3 enclosed - all three) -> tip tests, anti-tip
   device, warning label; tables 125 lb at 1 in. from the edge.
   ADA - only when the spec / room says "ADA" or "accessible":
   - "ADA" / accessible room / desk / vanity / closet / wardrobe / safe / bed / bench: heights, knee and toe space,
     reach (34 in. max top - design under it for floor tolerance; knee 30 W x 27 H x 19 D; reach 15-48 in.;
     mattress 20-23 in.). Canada = CSA B651; California = 29 in. knee at the vanity front.
   Each flag = one line in ⚙️ open items with the number that matters ("spec top 34" = ADA max, design
   33-1/2""). For the values or a tip calculation: the `standards` skill.
5. **Materials, finish, hardware** - table part | material | finish (standard panels first: MDF / plywood; solid
   wood only where needed; veneer by default), then hardware that follows from the construction, with counts.
6. **Open items** - ❓ designer (real gaps only, ready-to-paste wording with the numbers that matter) and
   ⚙️ engineer / factory (numbers, finish matches).

Not in SPEC mode unless asked: joinery details, a drawing checklist, a NOTES draft.

## 4. REDLINE mode (revise drawing)

Full review (when asked), in this order:
1. **Scope** - Customer # | model | rev now | new rev | description; RegID. Missing sheets, drawings named in
   comments but not attached.
2. **Comments** - numbered, quoted WORD FOR WORD, with where (sheet / view / email). Each **Clear** or
   **Unclear** (unclear: every reasonable reading). The same comment on several drawings = ONE change; check the
   existing details agree across them and list differences.
3. **Options (most important)** - every request that needs a design decision: **A / B / C, never only one**,
   what changes on the drawing + pros / cons (look, structure, cost, redrawing). Mark one "(likely)"; PMs
   usually pick the simplest.
4. **Construction check** - knock-on effects the comment doesn't mention: openings, radii, overall height
   (glides -> levelers), joints, grain, door gaps / hinges, cord paths, parts no longer needed. Add up the chains.
   A change to height, depth, drawers / travel, top material (stone!), base or knee space re-opens the
   ADA flag of SPEC mode step 4 (ADA jobs only; tipping only if the user asks) - say which, with the new number.
5. **NOTES check** - which notes change and how; hardware quantities match the views ("2 PER DOOR, TOTAL 8").
6. **Open items by party** - ❓ PM / customer (design intent, approvals) and ⚙️ factory (part numbers, profiles,
   what they can build); numbered, each with a ready-to-paste email line.
7. **Changes + rev description** (once decided) - a tick list of drawing changes per sheet / view / note, then a
   paste-ready rev block, UPPER CASE, each change with "(WAS ...)":
   ```
   REV 13 – 11/12/26 – PER PM REDLINE 11/06/26
   1. SHELF REVISED TO BUILT-UP CONSTRUCTION ... (WAS 3/4" SHELF W/ DROP EDGE).
   ```

**Quick view** ("quick view", "spinoff of X"): read only the new item, compare with sibling X: "same as X" list,
change table (bay by bay), max 5 things to watch, "not checked". No full review.

**Follow-up rounds** (PM / factory answer, the user's decision): update only what changed - the decision + why,
rejected options in one line, refreshed changes / rev text / open items. Never repeat the whole review.
