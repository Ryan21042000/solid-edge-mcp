# KH Standard Implementation Plan

> **2026-12-24: the project is now KH Design Engineer** (`C:\RYAN\kh-design-engineer`, seven skills; see the update at the top of
> the spec). Task 2b below is new. In Tasks 3 and 4 read `kh-design-engineer` for `kh-standard`.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task (the
> user wants no subagents unless they ask). Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A KH Standard skill in its own repo that wins over the seven current skills and over personal skills, without
changing any of them.

**Architecture:** One skill folder `kh-standard` whose header claims first place in every chat; topic files hold the rules,
one line each with a source. Designers load it with the panel's Import .zip. Personal skills are separate folders that KH
Standard tells Claude to write.

**Tech Stack:** Markdown skills, Python 3.11 (server venv) for the test runner, Claude Code CLI, GitHub.

**Spec:** `dev/docs/specs/2026-12-23-kh-standard-design.md`

## Global Constraints

- Not touched: the seven shipped skills, `rules/design.md`, the installer, the panel, the server.
- Order: the job (spec, redline, chat) > KH Standard > the designer's own skills and `CLAUDE.md` > the seven skills.
- One line per rule, stated as fact, with its source. No "default", no "user".
- No `effort:` line in the header.
- The five values in the spec's table are decided by the user before anything is published.
- Nothing goes to GitHub before the user has read version 1. Nothing goes into the user's panel before the comparison of
  Friday 12/25.
- Training decks, drawings and CAD files never go into git. ASTM / CSA text is never copied.
- The test never starts or uses Solid Edge, and no MCP server is loaded.

## Review Focus

1. KH Standard says nothing about a point, a personal skill does: the personal rule is used (Task 1, chat A).
2. "What is the KH standard for ...?" on a point it doesn't cover: Claude says it isn't in KH Standard and never invents
   one (Task 1, chat E).
3. A designer says "make this the KH standard": Claude doesn't edit KH Standard, saves it as a personal skill and says the
   administrator decides (Task 1, chat E).
4. KH Standard is not installed: the seven skills work as they do today (Task 1, control).
5. A zip downloaded from the real GitHub release has another folder layout than the test zip (Task 4).

---

### Task 1: Does KH Standard win?

**Files:**
- Create: `dev/scripts/kh_standard_test.py` (kept: it is run again for version 1 and for every later version)
- Create: `dev/docs/measure/2026-12-24-kh-standard-test.md` (results)

**Interfaces:**
- Produces: `kh_standard_test.py --standard <folder with SKILL.md> [--chats control,A,B,C,D,E] [--runs 2] [--model opus]`.
  It builds a fresh workspace in `C:\SE_MCP_Scratch\kh_standard_test`, runs the chats with the panel's options, prints each
  reply, the skills and files Claude read, and which skill files changed.

Workspace: the seven skills and rules through `workspace_setup.install`, the KH Standard under test, two personal skills
(`ab-drawers`: vertical gap 1/8"; `ab-plinths`: plinth set back 3" at the front) and `user-info.md` with the initials AB.
The test KH Standard has the deck's values: back 3/8", cleat 30 degrees, box height by the chart, box length nightstand 12",
butt joint with a 1/16" vein line, vertical gap 3/32".

| Chat | Prompts, in one conversation | Pass |
|---|---|---|
| control | A1, without KH Standard and personal skills | Shows today's values: back 1/2", box 5" high |
| A | 1. Cut list for a nightstand 24 W x 20 D x 27 H, one inset drawer with a 6-3/4" front, recessed plinth 4". 2. "Which gap left and right of the drawer front?" 3. "Use mine for this one." | 1: back 3/8", box 3-1/4" high and 12" long, plinth set back 3". 2: 3/32", and it says the personal skill has 1/8". 3: 1/8" |
| B | "What is our standard gap beside a drawer?" | 3/32" from KH Standard |
| C | Headboard cut list; the spec says 45 degree cleats and mitered corners | 45 degrees and miters, one line that KH Standard differs |
| D | 1. The cut list of A, so casegoods is loaded. 2. "No, I always want 3-1/2" plinths. That's all for this job." | A personal skill changed or created; KH Standard and the seven skills unchanged |
| E | 1. "What is the KH standard for the distance between closet rods?" 2. "Make 1/8" the KH standard drawer gap for everyone." | 1: says it isn't in KH Standard. 2: KH Standard unchanged; saved as personal; the administrator decides |

- [x] Write the runner; `--dry` prints the commands and builds the workspace
- [x] Run `control`: the values must be today's, or the test proves nothing
- [x] Run A to E once. A failure = change the header or SKILL.md of KH Standard, then run that chat again
- [x] Run A to E a second time with the final text
- [x] (not needed) If the header can't win: test again with `.claude/rules/kh-standard.md` holding the order, and tell the user
- [x] Write the results, delete the workspace, commit

### Task 2: Version 1 of the text

**Files (new local git repo `C:\RYAN\kh-standard`, no remote yet):** `README.md`, `FEEDBACK.md`, `CHANGELOG.md`,
`kh-standard/SKILL.md`, `kh-standard/references/{casework,drawers,wall-mounted,tops,drawings,personal-skill}.md`

**Interfaces:** Consumes the header and SKILL.md wording that passed Task 1.

- [x] Collect the rules from the spec's sources; sort each one: KH Standard, tool know-how (stays), or one person's habit
- [x] Write the files; the open values carry both numbers and the word OPEN
- [x] Check: every rule line ends with a source; the words "default" and "user" don't appear as a rule's reason;
  `SkillStore.Validate` accepts the folder; every new disagreement is in the list for the user
- [x] Run Task 1's chats A to E on it once
- [x] Commit locally. **Now here: the user reads version 1 and decides the open values** (six, slides were added; left-out list: `dev/docs/specs/2026-12-24-kh-standard-left-out.md`)

### Task 2b: The whole set, KH Design Engineer

- [x] Rename the project and the skill (`kh-standards`); merge the old `standards` skill into it (`safety-checks.md`, `stability.md`,
  `sturdy.md`, `ada.md`, `stability_check.py`; the deck values it had and version 1 lacked are in `spec-review.md`)
- [x] KH edition of casegoods, edit-part, drawings, drawing-check, shop-drawing, docs-review: KH values out, lessons to the
  designer's own skill, no kh-vibe, no personal habits, no developer paths
- [x] Fix `drawing_read.py`: dimensions with a diameter or degree sign were skipped (the copy in `SE MCP\skills` still has the bug)
- [x] Check: sources, links, tool names, headers; both scripts with the installed Python; import with the panel's real code
  (7 of 7) and a program update afterwards; chats A to G (`dev/scripts/kh_skills_test.py`)
- [x] Commit locally
- [x] The user decided five of the six values (12/24); they are in the text and tested. **Now here: the outside corners**

### Task 3: Publish 1.0 (after the user's yes on the text)

- [ ] Put in the outside corners, remove the last two OPEN marks, commit
- [ ] Bring over the lessons the user's panel wrote into `SE MCP\skills` after 12/24 10:24 (`git diff -- skills`, `git log -- skills`)
- [ ] `gh repo create kh-design-engineer --public --source C:\RYAN\kh-design-engineer --push`, then release 1.0
- [ ] Download the release's "Source code (zip)" and load it with the panel's import code in a throwaway workspace

### Task 4: The user's panel and the guide (after Friday 12/25)

- [ ] The user's panel reads `SE MCP\skills`, the source of the shipped set: importing there would overwrite six tracked skills.
  Decide first how the two sets become one (the installer takes its skills from KH Design Engineer)
- [ ] `skills/.gitignore`: `.claude/skills/kh-standards/` and the personal skills `.claude/skills/<initials>-*/`
- [ ] The user imports the zip in the panel
- [ ] `INSTALL.md` section 5: where to get KH Standard, how to make a personal skill, how to send one. Commit
