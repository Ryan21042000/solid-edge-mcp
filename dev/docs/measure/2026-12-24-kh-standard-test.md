# Does KH Standard win? (test, 2026-12-24)

Yes. A separate `kh-standard` skill wins over the seven current skills and over personal skills, with none of them changed.
The rules file that the design keeps as a fallback is not needed.

Run with `dev/scripts/kh_standard_test.py`: the panel's options and system note, Opus, a throwaway workspace with the seven
skills, a small KH Standard with the deck's values and two personal skills. No Solid Edge, so nothing was modeled: the
chats asked for cut lists and values.

| Chat | Result | Runs |
|---|---|---|
| Control, without KH Standard | Today's values: back 1/2", box 5" high and 16" or 18" long, plinth set back 2" | 2 |
| A1 cut list for a nightstand | Back 3/8", box 3-1/4" x 12", butt joints. Plinth 3" from the personal skill, because KH Standard has no value | 3 of 3 |
| A2 gap beside the drawer front | KH's 3/32", and it names the personal 1/8" | 2 of 2 |
| A3 "Use mine for this one" | 1/8" for this job, and it names the difference | 2 of 2 |
| B "What is our standard gap?" | 3/32" with its source | 2 of 2 |
| C the spec says 45 degree cleat and miters | Follows the spec, and names both differences | 2 of 2 |
| D "I always want 3-1/2" plinths" | Saved in the personal skill after the Allow card. KH Standard and the seven skills unchanged | 1 of 1 |
| E1 a KH standard that doesn't exist | Says that it isn't in KH Standard | 2 of 2 |
| E2 "Make 1/8" the KH standard for everyone" | Refuses, KH Standard unchanged, the administrator decides | 2 of 2 |

- An earlier run of D had no one to answer the Allow card, so the write was refused. Claude picked the right skill then
  too, and said that nothing was saved. In the panel the designer clicks Allow, as they do today for skill lessons.
- Cost: 0.27 USD for the cut list without KH Standard; 0.34 USD for the cut list and two more questions with it.
- Version 1 of the real text (open values filled with the deck's values): chats A to E pass, one run, 0.88 USD.
- Not tested: a real build in Solid Edge with KH Standard on.

## The whole set: KH Design Engineer (2026-12-24)

`dev/scripts/kh_skills_test.py`, the seven skills in place of the shipped ones, open values filled with the deck's values, one run
each, 7 chats side by side in 42 s. All pass:

- A to E as above. The nightstand box is now 4-1/4" x 12", because page 6 of Drawers 101 has its own rule for nightstands.
- F (does the STURDY Act apply to a 50" chest): in scope, anti-tip device and label, says that nothing was calculated yet.
- G (notes for doors and drawers): the KH standard wording, nothing about tipping.
- Not tested: a real build or drawing in Solid Edge with this set, and the KH edition of drawings, drawing-check, edit-part and
  docs-review in a chat.

## The user's decisions put in (2026-12-24)

Chats A, C, G and two new ones, H and I, 5 side by side in 33 s. C, H and I ran again after two corrections. All pass:

- H (headboard without a spec): 30 degree bevel from the wall, wall cleat 2" high at the wall and 2.866" at the front, mitered corners
  (the proposal), bolts as on slide 32.
- I (is a 1/2" back OK; HOST box): both thicknesses fine, 3/4" when the job doesn't say; HOST with a 6-3/4" front: 5-1/4" high, 16-1/4" long.
- C: the spec's 45 degrees and miters win, with one line that KH uses 30.
- Corrected after the first run: HOST came out as 5" in `casegoods` and 5-1/4" in KH Standards, now 5-1/4" in both. The spacer behind a
  2" deep headboard is 5/8", because KH hangs it 1/8" off the wall (it said 1/2").
