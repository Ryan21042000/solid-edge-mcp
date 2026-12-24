---
name: drawing-check
effort: medium
description: Quality-check a finished or UPDATED shop drawing package like a senior drawing reviewer - overall dimensions vs every view, model number vs the components / model chart, content (views, callouts, notes, BOM, materials, finishes, hardware), spelling, stone page, the company drawing checklist, and (when the customer redline is attached) every redline comment checked as Completed / Partially / Not completed with evidence. Reports in the chat. Use it when the user attaches a drawing and asks to check, QC, verify or review it before release, or "did I do all the redlines". Analyzing a NEW spec or redline before drawing = docs-review; changing the .dft = drawings.
---

# Drawing check: QC of a drawing package

Senior reviewer's check of a drawing package before it goes out. **Never assume compliance:** every "OK" needs
evidence you SAW (sheet, view, the text or number). What the PDF can't show = "Not verified", never "OK".
The documents come attached in the chat.

**Inputs:** the updated drawing package (required); the customer redline (optional -> redline comparison); the
spec (optional -> spec items checked too). Name what was given in the first line.

## Keep this skill learning (once, at the END of the job, without asking)
Note lessons as they come; write them when the job is done, never in the middle of it.
When the user corrects a finding, a severity or the report format, or states a rule: one short rule in the right
section, ending "(user YYYY-MM-DD)", replacing any older rule it contradicts. No task stories or part numbers.
Then one line: "Skill updated: drawing-check - <rule>". File = this skill's Base directory.

## 1. Reading

- Pages as IMAGES, every sheet, zoomed into title block, charts, notes and small dimensions. Never only text.
- Redline attached: `read_pdf(<its path>, pictures=false)` lists the typed comments with ids: every id gets a verdict.
  Drawn / handwritten marks and stamped-in (flattened) comments are only in the pictures.
- Redline comments = yellow boxes, red text / clouds / arrows, handwriting; green ticks = the user's "done" marks
  (a tick is not proof - check the drawing itself).
- Numbers: zero tolerance, keep the unit, inch format `3-1/2"`, add up every dimension chain and show the sum.
  Unreadable = say so, never guess.

## 2. The check (in this order)

1. **Overall dimensions** - title block W x D x H (and thickness where given) against EVERY view that shows it;
   chains add up to the overall. Missing, conflicting or mismatched = an issue.
2. **Model number** - title block model # = the file name, and = the Components / Model Chart at the top of the
   drawing. The Components chart is valid ONLY for a K/D product: a one-piece unit has none (one moved off the
   sheet is fine, N/A) (user 2026-12-23). Missing / mismatch / wrong reference.
3. **Content** - views, callouts, balloons, notes, labels, BOM / chart entries, component descriptions: part
   names, item numbers, materials, finishes, hardware the same everywhere; nothing missing, duplicated or
   contradicting a view. Hardware quantities in NOTES match the views ("2 PER DOOR, TOTAL 8").
4. **Spelling** - every word on every sheet (title block, charts, notes, labels): spelling, terms, grammar,
   format (UPPER CASE notes, `3-1/2"`). Each with wrong text -> correct text.
5. **Redline comparison** (redline attached) - EVERY comment on its own: number, the request (quoted), status
   **Completed / Partially Completed / Not Completed / Not verified**, evidence (sheet / view / note + what it
   shows now), remarks. Then the reverse check: changes on the drawing that NO comment asked for (unintended),
   and a missing revision line / rev number / date.
6. **Stone page** (if there is one) - only stone: stone parts, views, edge details. Any wood, metal, hardware or
   other subpart on it = an issue. Plus the checklist's stone items.
7. **Company checklist** - every item below: OK / Issue / N/A / Not verified.
8. **General quality** - missing views, callouts or balloons, wrong BOM references, dimensions overlapping,
   unreadable text, annotation / layer inconsistencies, revision inconsistencies, and anything the shop could
   build wrong (ambiguity = manufacturing risk).

### Company drawing checklist
- **General:** K/D Elevator Fit · Section Views / Draw in View · Dimensions · Grain Direction · Spelling ·
  ADA Dimensions
- **Construction:** Tipping (quick check: top overhang past the glide > 7" can fail, <= 7" passes) · Span Support
  · CPSC
- **Title Block:** Model # · Description (product name only: CREDENZA, not "@ SUITE") · Size (= drawn overall) ·
  Customer # · Project Name
- **Revision Chart** (new rev line, date, description) · **Finish Chart** · **Model Chart**
- **Stone Page:** Edge Detail Marked · Size · Description · Model # · Cutout samples listed in notes
- **Notes:** Drawer Slides · Drawer Construction · Drawer Finish · Pulls · Hinges · Hardware · Lighting ·
  Wire Management · Catches · Power Strips · Grommets · Sink · Faucet · Minibar · Microwave · Safe ·
  Moisture Resistant Core
- **Glass:** Thickness · Edge Detail

Things a PDF can't prove (K/D elevator fit without a shipping size, hidden layers) = Not verified + what to check.

## 3. Severity

- **High** - wrong / conflicting overall size or model #, a redline Not Completed or done wrong, a manufacturing
  risk (the shop would build it wrong), stone page with non-stone parts.
- **Medium** - Partially Completed redline, notes vs views mismatch, missing callout / balloon / chart entry,
  missing revision line, unintended change.
- **Low** - spelling, formatting, readability, overlapping dimensions that are still readable.

## 4. Report (in the chat only - no file, user 2026-12-11)

1. First line: what was checked (drawing model / rev, redline yes / no, spec yes / no).
2. Counts: issues High / Medium / Low; redlines Completed / Partial / Not / Not verified.
3. **Issues**, numbered, grouped by severity (High first): `sheet / view - issue - expected vs actual`
   (spelling: wrong -> right).
4. **Redline tracking** (redline given): one line per comment - `#n "comment" - status - evidence`.
5. **Checklist:** the Issue and Not verified items in full; OK and N/A items as one line per group, so nothing is
   skipped silently.

**Fixing** (only when the user asks, e.g. "fix 3, 5 and 7"): if the drawing is open in Solid Edge, the `drawings`
skill makes the changes; never fix on your own initiative. Then re-check.
"Update where needed" after a check = the DRAWING only; never change the 3D model unless the user names a model
change (user 2026-12-21).

**User decisions:** a spec deviation the user already decided in the chat (e.g. a base position) is not
reported again as an issue, at most one line "per your decision" (user 2026-12-17).

**Re-check** (the user fixed things, attaches the new drawing): check again; list only what changed - fixed
(with the new evidence), still open, new issues.
