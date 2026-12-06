# Handoff: demo preparation (6 Dec 2026)

For the next chat that picks up the demo work. Company policy: never name test pieces, part numbers, company
names or template names in these files or in commits (every commit on main auto-pushes to GitHub).

## Where things stand

| File | What it is | State |
|---|---|---|
| `dev/scripts/demo_deck.py` | Generator for the deck (python-pptx) | 13 slides, every slide has speaker notes |
| `dev/docs/SE MCP Demo.pptx` | The deck it writes | Rebuilt and checked visually; no company data |
| `dev/docs/demo_speech.md` | Word-for-word script, timings, cues, quick answers | Done, about 25 min with the live demos |
| `dev/docs/demo_runbook.md` | Setup and dry-run checklist | Generic, matches the deck |

Slides: 1 title · 2 problem · 3 what an MCP server is · 4 how it connects · 5 what 0.10.0 can do · 6 live demo 1
(build) · 7 results from many test cases · 8 live demo 2 (change) · 9 how to get good results · 10 teach it your way
(rules and skills) · 11 safety · 12 limits · 13 the ask.

## How to rebuild the deck

- Node is not installed. python-pptx lives in a scratch venv (gone after a reboot). To recreate it:
  `python -m venv <scratch>\deckenv` and then
  `<scratch>\deckenv\Scripts\pip install python-pptx --cert "dev\certs\windows-ca-bundle.pem"`.
- Run `<deckenv python> dev\scripts\demo_deck.py`. It fails with PermissionError while the deck is open in
  PowerPoint (the `~$SE MCP Demo.pptx` file means it is open). A rebuild overwrites any edits made by hand in
  PowerPoint, so make changes in the generator.
- Visual check: export the slides through PowerPoint COM with a visible window, on a copy of the deck, inside a
  job with a 90 s timeout (a hidden instance hung once).
- Palette: dark 1E2B33, amber D9822B, slate 5E7A87, tint EEF2F4. Cambria headings, Calibri body, 13.333 x 7.5 in.

## Open items for the user

- Slide 13: the three asks (time, pilot, policy check) are a draft. Confirm or change them.
- Slide 1: confirm the name and team line. Speech opens with "Good morning", so change it for an afternoon slot.
- Slide 8 / speech: "make the whole piece 64 inches wide" assumes the Demo 1 piece is wider than 64". For a
  24"-wide nightstand use 28".
- Dry run: test the two live demos end to end on the day's Solid Edge session.

## Offered, not yet accepted

- Copy the speech into the deck's speaker notes (for Presenter View).
- Trim to a strict 20 minutes (cut slide 7 or shorten slide 12).
- Add screenshots from the dry run to slides 6 and 8.
- Seating: decide which body is built first and where Z = 0 sits, then write it into the seating skill.

## Related changes this session (outside this repo)

- Design Engineer workspace: the "Origin + symmetry, every design" rule was added to its CLAUDE.md and the
  seating skill (committed there). Other uncommitted changes in that repo are the user's own.
