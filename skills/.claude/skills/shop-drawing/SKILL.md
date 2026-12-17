---
name: shop-drawing
description: Generate the NOTES for a shop drawing in the company's standard wording - the NOTES section (construction, drawer box, slides, hinges, catches, pulls, glass, grommets, hardware, levelers / glides, metal, minibar / microwave / safe, mirrors, seating, stone, TV, wall attachment, wire management, POWER STRIPS) and the notes on the drawing views (material / finish callouts, hardware labels, "VIEW SHOWN WITH DOOR REMOVED", "ATTACH TO WALL", grain arrows) - from the spec, a cut sheet, the redline decisions or the user's words. Also writes a NEW power strip note from a new spec / cut sheet. Use it when the user asks to generate, write, draft, update or fix drawing notes, the NOTES block, view notes, callouts or a power strip note, even if they never say "skill". Reviewing a spec / redline = docs-review; checking a finished drawing = drawing-check.
---

# Shop drawing notes: NOTES section + view notes

The user asks for notes; this skill gives text ready to COPY - the user pastes it into the drawing themselves.
**Standard wording first:** `references/notes.md` (sheet "Notes (New Template)") and
`references/power-strips.md` (sheet "POWER STRIPS (New Template)"). Write new text only when nothing fits, in the
same format as the closest standard note, and say so. Inputs come attached in the chat (spec, cut sheet, redline,
drawing) or in the user's words.

## Keep this skill learning (update it in the same chat, without asking)
When the user corrects a wording, a default or a format, or states a rule: one short rule in the right section,
ending "(user YYYY-MM-DD)", replacing any older rule it contradicts. A corrected / new standard wording goes into
the matching reference file (a new power strip the user accepts -> `references/power-strips.md` under its brand).
No task stories or a piece's part numbers. Then one line: "Skill updated: shop-drawing - <file> - <change>".
File = this skill's Base directory.

## 1. Rules for every note

- **UPPER CASE**, one idea per note, ending with a period.
- **Fractions with a space:** `1 1/2"`, `3/4"`, `17 1/4"W X 17 1/2"D X 8 1/4"H` (never `1-1/2"`).
- **Correct spelling** always - also where the workbook or an old drawing has a typo (drawing-check flags them).
- **Standard note = copy it, fill the `?`** (counts, sizes, finish codes, slide length). Material codes exactly as
  the spec's finish chart (WD-201, MTL-204, ST-202, FB-202); KH finish numbers as `KH-50881-A`.
- **Custom item** (not in the references): same format and order as the closest standard note, data ONLY from the
  spec / cut sheet; unknown = `?`. Never invent part numbers, quantities or factory standards.
- Hardware quantities match the views, per item and total (`( 2 PER DOOR, TOTAL 8 )`).
- Notes never contradict each other or the views (cavity sizes, pull finish, hinge count, slide type). Conflicting
  inputs -> ask, never pick silently.

- **NOTES block = database notes ONLY** (`references/notes.md`, `references/power-strips.md`), never a note
  worded from the spec. Where the spec asks for something no database note covers, PROPOSE a note in the spec's
  wording in a SEPARATE block after the main one, as an extra choice the user may add (user 2026-12-17).

## 2. The NOTES section

Group the notes reasonably (order inside the block doesn't matter): attachment / K/D / anti-tip, construction /
finish, drawers, doors, hardware and equipment, electrical, glass / mirror / stone / metal, base (levelers /
glides). Keep related notes together (drawer box + slides; hinges + catches).

**Output:** ONE code block ready to copy (the panel's Copy button takes it whole): one note per line, NO numbers,
no bullets, related notes next to each other (user 2026-12-11 - the drawing's NOTES box numbers them). Then, outside
the block, a short list of the notes that are NOT standard wording, had a `?` filled or were a choice ("door pull
- custom from the spec image; hinges - count from the elevation").

**Updating existing NOTES** (redline / revision): only the changed notes - `NOTE 6: <new text>` + `(WAS: <old
text>)` - plus added / deleted notes by number; say when the numbering shifts.

## 3. Power strips

- In `references/power-strips.md`: copy that note (model, outlets, ports, cord, finish as written).
- **NEW power strip** (a spec / cut sheet not in the list): take the closest note of the same brand (else the same
  kind) and rebuild it with the new data, keeping its order:
  `POWER STRIP: <BRAND> #<MODEL>, <n> TR OUTLETS, <USB ports>, <switch>, <protection>, <length> POWER CORD
  [WITH <plug>], <FINISH>[, <listing>].`
  Every value from the cut sheet (outlet count + tamper resistant, USB-A / USB-C count and watts if given,
  switch, surge / breaker, cord length + plug, finish, UL / ETL). Show which note it was based on and what
  changed; unknowns = `?`. Metro: build the code from the module legend (`<n>T-<modules>-<finish>`, cord suffix
  `-8 / -10 / -12`, 6' standard).
- When the user accepts the new note, add it to `references/power-strips.md` under its brand.
- **LED lights** = Metro unless the spec names another: build the note from the Metro pricing workbook in
  `<workspace>\.reference docs` (not shared with the skills: if it is missing, ask the user for the workbook) (LED code `TYPE-VDC-CCT-CRI-LEDS/M-W/M-LENGTH"`, fixture
  `M-LINEAR-...-<length>`, driver, switch / sensor). Never copy its prices (confidential) (user 2026-12-14).
- **LED format:** ONE note `LED LIGHTING:` with lettered lines `A. LIGHT:` / `B. CLIPS:` (or FIXTURE) /
  `C. DRIVER:` / `D. EXTENSION CABLE:` / `E. IR SENSORS:` (or SWITCH) - each `<BRAND> <MODEL>, <data>.` +
  `(QTY n)` when more than 1; example in `references/power-strips.md` "LED LIGHTING" (user 2026-12-14).

## 4. Notes on the views

**Not for now:** don't generate view notes unless the user asks for them by name; give only the NOTES block
(user 2026-12-11).

Short labels with a leader, where the part shows. Usual kinds (wording as on company drawings):
- **Material / finish:** the code (`WD-201`, `HPL TO MATCH WD-203`, `BLACK HPL`, `VENEER SHELF`, `STONE TOP`,
  `COM FABRIC FB-202`, `METAL EDGE KH-00446-1 FINISH`).
- **Grain:** `VENEER GRAIN` / `HPL GRAIN` with an arrow along the grain.
- **Hardware / equipment:** `ROLLER CATCH`, `MAGNETIC CATCH`, `BLACK GROMMET`, `POWER STRIP`, `SENSOR SWITCH`,
  `LED LIGHT`, `RECESSED ADJUSTABLE LEVELERS`, `DOOR HINGES`, `OUTLINE OF COM. MINIBAR`, `OUTLINE OF SAFE`.
- **Install / site:** `ATTACH TO WALL`, `WALL LINE`, `WALL BASE`, `BACK RAIL (LOOSE SHIP)`, `1 3/4" GAP FOR WALL
  OUTLETS`, `SEMI-FINISHED ON LEFT SIDE`.
- **Cutouts / openings:** `VENT CUTOUT IN THE TOP`, `CORD HOLES`, `5 1/2"W CUTOUT IN SUB-TOP FOR FINGER PULL`,
  `OPEN BOTTOM FOR VENT`.
- **View captions:** `VIEW SHOWN WITH DOOR REMOVED`, `ISO VIEW SHOWN WITH DOOR REMOVED`.
- **Repeated features:** `TYP.` (`TYP. R5`, `TYP. R 1/2`).
- **Shop instructions** (only where the spec / redline asks): `REVIEW SEAM LINES WITH FACTORY ...`,
  `ALL NON-DECORATIVE HARDWARE TO BE CONCEALED ...`.

**Output:** a table per sheet: sheet / view | note text | points to. Every hardware item in the NOTES gets a view
note where it shows; every material in the finish chart appears on at least one view.
