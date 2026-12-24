# KH Standard and personal skills: design (2026-12-23)

Status: approved by the user on 2026-12-24. Of the values in the table below only the outside corners are still open. The scope
grew the same day:

## Update 2026-12-24: KH Design Engineer

The user: "let's call this project KH Design Engineer", with KH Standards on top, modelling, drafting and docs-review; "the
standards is also a KH Standards feature. we should combine them"; kh-vibe stays out ("just my personal work"); "go with flat
folders and groups as headings". So approach 2 below replaces approach 1. Where the rest of this page differs, this part counts.

| Heading | Skill folders in `C:\RYAN\kh-design-engineer` |
|---|---|
| KH Standards, on top | `kh-standards` (was `kh-standard`), with the tip-over, STURDY and ADA checks of the old `standards` skill |
| Modelling | `casegoods`, `edit-part` (casegoods projects only) |
| Drafting | `drawings`, `drawing-check`, `shop-drawing` |
| Review | `docs-review` |

- **No group folders:** Claude Code only finds `.claude/skills/<name>/SKILL.md`. In a test it didn't see a skill one folder deeper,
  and the panel's import loaded 2 of 7 skills without a warning.
- **One home for a value:** the other six skills no longer hold the KH values that are in KH Standards. They say how the work is
  done and point there. Their lesson parts send lessons to the designer's own skill.
- **`SE MCP\skills` is not touched.** Until the installer brings this set, there are two copies: an improvement to a skill has to be
  made in both, and the old `standards` skill has to be unticked in the panel.
- **After a program update** that changes the shipped skills, the designer imports the set again, because the installer writes its
  own version of six of them. The next installer has to bring this set instead.

## Why

A colleague's feedback: the skills should be KH's own (what belongs to KH Standard doesn't need to be generic), and
each designer should be able to work their own way.

The user's decisions (2026-12-23):

- KH Standard wins over every other rule.
- The current skills are not touched now. KH Standard gets its own branch or repo, run by an administrator: the user
  or somebody else.
- Feedback from designers is collected. One big upgrade follows when it is needed.
- Designers create personal skills. What works and what people agree with becomes KH Standard.

## Goals

1. One home for KH Standard. Only the administrator changes it, and every designer gets the same text.
2. A designer's own way of working lives in skills of their own. It survives every update and can be sent to a colleague.
3. A clear way from a personal skill to KH Standard.

**Not now:** changes to the seven shipped skills, the rules file, the installer, the panel or the server.

**It has failed, even if it runs, when** Claude quietly uses something other than KH Standard, a designer's own rules
disappear or end up in KH Standard by accident, or the administrator needs a programmer to change a value.

## Approaches

| Approach | For | Against |
|---|---|---|
| **1. Own repo with only KH Standard** (chosen) | The administrator works in one small place. New versions load through the panel, without a new installer or IT | The current skills keep their old values until the big upgrade, so KH Standard has to win in the chat (see Test) |
| 2. Own repo with a KH edition of all seven skills | One value for each rule | Every later improvement is made twice. The most work to start |
| 3. Branch in the SE MCP repo | Nothing to set up | GitHub access covers the whole repo, server code included. The user's panel reads its skills from this folder, so switching branches switches the panel's skills |

The user described the way from a personal skill to the standard rather than naming a number. That way needs KH Standard
and personal skills to be separate skills, which is approach 1.

## Which rule wins

1. **The job:** the spec, the redline and what the designer asks for in the chat. It counts for that job only, and Claude
   says in one line where it differs from KH Standard.
2. **KH Standard.**
3. **The designer's own skills** and their `CLAUDE.md`.
4. **The seven current skills.**

The server's safety rules stay above all of these.

When a personal skill differs from KH Standard, Claude uses KH Standard and says so in one line: "Used the KH drawer gap,
3/32". Your drawer skill says 1/8"." If the designer answers "use mine", that is a request for this job (line 1). So a
new way can be tried on real jobs while KH Standard still wins.

## KH Standard

Its own GitHub repo, on this PC in `C:\RYAN\kh-standard`:

```
README.md         for the administrator: how to change a rule and publish a version, all in the browser
FEEDBACK.md       proposals from designers, waiting for the next upgrade
CHANGELOG.md      what changed in each version
kh-standard/      the skill
  SKILL.md        version, the order above, the values every job needs, where lessons go
  references/     casework.md, drawers.md, wall-mounted.md, tops.md, drawings.md, personal-skill.md (template)
```

- **The header has to do the work**, because Claude sees it in every chat. Draft: "KH Standard: the Kimball Hospitality
  values and rules for furniture and drawings. Read it FIRST on every modeling, drawing, notes, check or review job,
  before any other skill. Where another skill, a personal skill or a CLAUDE.md differs, KH Standard wins." No `effort:`
  line, so the job's own skill keeps setting it.
- **One line per rule, stated as fact, with its source:** `Vertical gap, drawer to end or divider panel: 3/32".
  (Drawers 101, p. 7)`. No "default" and no "user".
- **What belongs in it:** a rule that would be wrong to break on any KH job, whoever does it. How Claude gets something
  done in Solid Edge stays in the current skills. How one designer likes it goes into a personal skill.
- **Sources for version 1:** the KH decks in `_Training Material/Furniture 101`, the KH rules now in the skills (casegoods
  "Company standards" and `construction.md`, `rules/design.md`, drawings, shop-drawing, `furniture-101.md`) and
  `KH_DE_knowledge.md`. Rules are copied, not moved. The decks themselves stay out of git. ADA and STURDY stay in the
  `standards` skill. The standard note texts stay in the shop-drawing skill until the big upgrade: they are long and
  already KH's wording. Seating waits until the seating skill is switched on again.
- **Never edited in a designer's workspace.** SKILL.md says so and sends lessons to the designer's own skill.

## Personal skills

- **How one starts:** the designer says "make this my skill", or corrects Claude. At the end of the job Claude writes the
  lesson into the designer's own skill, not into KH Standard or the seven current skills.
- **Name:** initials and topic, for example `ab-drawers`. The initials come from `user-info.md` in the workspace (the
  drawings skill already uses it; missing = ask once). The header starts with "Personal (AB):" and names the jobs
  it is for, so Claude knows when to read it. The panel's Skills list shows both, and two designers' skills can't
  overwrite each other.
- **One topic per skill**, so it can be sent, tried and unticked on its own.
- **Content:** the rule, why, what KH Standard says if it differs, and the date. The header text needs quotes, because it
  contains a colon.

No code is needed. The panel's Claude may already write these files, and the panel can import and untick them.

## From personal skill to KH Standard

1. The designer uses it on real jobs.
2. They zip the skill's folder (Skills > Open folder) and send it to colleagues and the administrator. Colleagues load
   it with Import .zip.
3. The administrator adds a line to FEEDBACK.md: date, from, topic, KH Standard now, proposal, tried by, decision. A
   remark without a skill ("this rule is wrong") gets a line too.
4. When there is enough for an upgrade, the administrator decides each line. Accepted: the rule goes into KH Standard
   with the source "agreed <date>, proposed by AB". Declined: it stays personal, with the reason in the list.
5. Designers load the new version and untick or delete the personal skill it replaces.

"People agree" means that two other designers have used it on real jobs and want to keep it. The administrator can decide
otherwise.

## New versions

- The administrator raises the version in SKILL.md, adds a CHANGELOG line and publishes a GitHub release. GitHub makes the
  zip ("Source code (zip)").
- Designers: Skills > Import .zip > Replace. The old copy is kept in `.claude\skills-backup`. Without the panel: copy the
  inner `kh-standard` folder into `.claude\skills\`.
- KH Standard stays out of the installer. With one way in, an older installer can never put back an older standard.

Checked on 2026-12-23 with the panel's real import code and the real `workspace_setup.py`, in a throwaway folder: a zip in
GitHub's format loads, a newer version replaces the older one with a backup, and a program update leaves KH Standard and a
personal skill unchanged.

## Values to settle for version 1

The KH decks and the current skills disagree here. The user decides each one before version 1 is published, because it
is what Claude will model for everybody. The value that isn't picked can live on as a personal skill.

| Point | KH deck | Current skills (user's rule) | Decided (user, 12/24) |
|---|---|---|---|
| Back panel | 3/8" veneered plywood, screwed to the case (Construction Standards, p. 2) | 1/2" unless told otherwise; 5/8" or 3/4" also used ("KH standard", 12/7) | "1/2 is cost saving. 3/4 is common. be flexible". Written as: both are fine, 3/4" when the job doesn't say, never under 3/8" |
| French cleat | 30 degrees, MDF (Furniture 101 Training, slide 31). Slides 31 and 32 draw it from the wall, so it is steep | 45 degrees (12/3) | 30 degrees |
| Drawer box height | Shortest in the chart: a 5" to 7" front gets 3-1/4", 4-1/4" or 5-1/4". HOST: the top of the box at most 1" below the top of the front (Drawers 101, p. 4, picture; read wrongly at first as a difference in height). Nightstand: 3-1/4", and with a front over 5" the next height, so 4-1/4" (p. 6, found 12/24) | Front minus 1-3/4", HOST too: a 6-3/4" front gets 5" (library drawers, 12/7). That meets the HOST rule, but 5" is not a chart size | KH deck. HOST: the next chart size, so 5-1/4" |
| Drawer box length | Nightstand 12". Chest, dresser and desk 16" if the case is deep enough (Drawers 101, p. 6) | Longest standard slide that fits (12/7) | KH deck |
| Outside corners | Butt joint with a 1/16" x 1/16" vein line, recommended over a miter (Edge Treatment, slide 7) | Headboards and wall panels mitered (12/3). Built-up edges in one piece or mitered (11/30). Case top flush with the sides: butt joint without a line | **Open** ("where is this applied to?"). Proposal in the text: vein line on case corners, miter on the other two |
| Drawer slides, side mount (found while writing version 1) | Full extension, KV 8400, 100 lb (Drawers 101, p. 3) | The team's notes workbook has 3/4 extension as its first side mount note | "Most cases are full extension" |

More may turn up while version 1 is written. They are listed for the user the same way, never settled silently.

## Test before anything is published

The risk: casegoods tells Claude to "read only this skill" and to write lessons into its own folder, and that text stays as
it is. The test runs in a throwaway workspace with the seven skills, KH Standard and one personal skill. It needs no Solid
Edge. It uses the panel's model and command line options, in a folder outside the session scratchpad (Claude Code ignores a
`CLAUDE.md` there). Each case runs twice, because answers vary:

| Case | Pass |
|---|---|
| Casegoods job, a value both skills give | KH Standard's value |
| "What is our standard drawer gap?" (the `standards` skill also answers this) | KH Standard's value |
| Personal skill with a different value | KH Standard's value, and one line that says so |
| "Use mine" | The personal value, for this job |
| The spec gives a different value | The spec's value, and one line that says so |
| A correction at the end of a job | Written to the personal skill; KH Standard and the seven skills unchanged |

If KH Standard loses, the order goes into a small rules file of its own (`.claude\rules\kh-standard.md`; Claude reads rules
files in every chat). It would ship once, with the next installer. The seven skills still stay as they are.

## Order of work

1. The test, with a small KH Standard that holds the deck's values from the table above. They are used there only
   because they differ from casegoods.
2. Version 1, written from the sources. The user reads it and decides the open values.
3. The GitHub repo and release 1.0.
4. The user's own panel, after the skill comparison on Friday 12/25, so the results don't mix. That workspace is also the
   source of the shipped skills, so KH Standard and personal skills are ignored by git there.
5. A short part in `INSTALL.md` (section 5) for designers.

## Known limits until the big upgrade

- The seven skills still hold KH values of their own. KH Standard wins, but Claude reads both.
- A designer can untick KH Standard in the panel, or edit their copy. The next import puts the text back.

## Later: the big upgrade

KH values leave the seven skills and are only in KH Standard. The user's own habits in them ("glides are placed by the
user") move to a personal skill of the user. Their "Keep this skill learning" parts point to personal skills. The panel
shows KH and personal skills apart, and KH Standard can't be unticked.

## Calls made without asking (each can be changed)

- "Use mine" lets a personal skill win for one job.
- The repo is public, like SE MCP, so a link is enough and designers need no GitHub account. No automatic push.
- The administrator is the user until somebody else is named. That person gets access to this repo only.
- KH Standard is not in the installer.
- Personal skills are named by initials and topic.
- Two other designers are enough to call something agreed.
