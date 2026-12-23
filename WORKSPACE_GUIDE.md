# Organizing your design workspace

How to set up the folder you design in with Claude, so that every chat knows your rules, finds the right recipe
for the job, and stays fast. The workspace is read by **Claude Code** (the chat panel inside Solid Edge, VS Code,
the CLI); the normal chat of the Claude desktop app uses the same Solid Edge tools but not these files (its Code tab does). Everything here is plain text files that you write and own. The Solid Edge server
itself stays generic: it brings the tools, and your workspace brings your knowledge.

---

## 1. The layout

```
<your design workspace>\
  CLAUDE.md                      rules for EVERY chat (short)
  .mcp.json                      made by the installer (connects the Solid Edge server)
  .claude\
    rules\design.md              the company rules, from the installer (don't edit: updates replace it)
    skills\
      <job-name>\                one folder per kind of job
        SKILL.md                 the recipe (what every run of this job needs)
        references\*.md          details, opened only when the situation needs them
        scripts\*.py             small helpers the recipe runs (optional)
    commands\<name>.md           one-line shortcuts you type as /name (optional)
  connectors\<server>.md         one note per connected server or app (optional)
  standards\<topic>.md           your company standards, if several skills share them (optional)
  history\design_log.md          lessons and decisions; NOT read while working (optional)
```

| Piece | Holds | Read |
|---|---|---|
| `CLAUDE.md` | A few "always / never" lines that apply to every job: default template, units, body naming, where the origin goes | At the start of every chat |
| `rules\` | The company rules every job follows (KH templates, how to read PDFs). Your own rules go in `CLAUDE.md` | At the start of every chat |
| A skill | The recipe for ONE kind of job: steps, defaults, which tools, how to check the result | When your request matches its description, or when you type `/job-name` |
| `references\` | Long details of a skill: tables, special cases, troubleshooting | Only when the skill says "open X when ..." |
| `scripts\` | Repeated calculations or file reading (e.g. reading a PDF drawing) | Run by the skill, not read |
| `commands\` | A short fixed request ("/measure" = report the overall size) | When you type it |
| `connectors\` | What a server / app is for, its rules, what to do when a call is refused | Only when a call fails or a tool is missing |
| `history\` | Your notes on how the skills grew | Never during work (keeps chats cheap) |

---

## 2. One skill per job

Split skills by **the job you ask for**, not by the tool or the product line. Good splits:

- **Build** jobs: `cabinets`, `chairs`, `tables`: make a new part from a description or a drawing.
- **Edit** jobs: `edit-part`: move, resize, extend, place or remove things in a part that already exists.
- **Drawing** jobs: `drawings`: views, dimensions, notes, title block.
- **Check** jobs: `check-part`: what to look at before a part goes out.

Why: a chat loads only the skills it needs. One big "everything" skill is loaded whole for every small question, and
that costs time and money. Small, focused skills also trigger more reliably.

Shared knowledge (a company standard used by several skills) goes in ONE place. Put it in `standards\` or in the
skill that owns it, and let the others point to it. Never keep two copies that can drift apart.

---

## 3. Writing a SKILL.md

```markdown
---
name: edit-part
description: Change an EXISTING Solid Edge part - move, resize ("make it 64 wide"), extend a body to another
  face, place a standard part, remove a piece. Use it whenever the user asks to change or fix something in a
  model that already exists, even if they never say "skill". Building a new piece = <build skill>.
---

# Edit an existing part

One line: the main rule of this job.

## Keep this skill learning
When the user corrects a result or states a rule: add one short dated line to the right section here.

## Steps
1. ...

## Which tool
| You want | Tool | Notes |

## Check the result
...

## References (open only when ...)
- `references/special-cases.md` - when ...
```

- **The description decides when the skill loads.** Name the job, the words people really use ("make it wider",
  "drawing", "sofa"), and say what it is NOT for (which other skill does that).
- **SKILL.md = what every run needs.** Keep it short (a few pages). Anything only some runs need goes into
  `references\`, with a line in SKILL.md saying when to open it.
- **Rules, not stories.** "Back panels are 1/4 in unless the drawing says otherwise (2026-03-02)", not the story of
  the project where you learned it. No part numbers or project names in a skill.
- **Date every rule.** When a new rule contradicts an old one, replace the old one. Never keep both.
- **Say how to check.** The last step of every recipe is a check, e.g. the overall size against the order, overlaps
  between bodies, one picture.
- **Default, don't stop.** Tell the skill which defaults to use when something is missing, and to list them
  afterwards. A recipe that keeps asking questions makes the work slow.

---

## 4. CLAUDE.md: only what every chat needs

Good lines: the default part / drawing template, your units and number format, how bodies are named, where the
origin goes, "build in my open unsaved part when there is one".

Keep out: recipes (put them in a skill), long tables (put them in a reference file), anything only one job needs.
Every line of CLAUDE.md is read in every chat, so each one should earn its place.

---

## 5. Let the skills learn

The most useful skills grow from your corrections. Put this in each skill:

> When the user corrects a default or a result, or states a rule ("always...", "from now on..."), add one short
> dated rule to this skill in the same chat, then say "Skill updated: <file> - <rule>".

Then, every few weeks:
- read the skill through: merge duplicates, delete rules that are no longer true, move long sections to
  `references\`;
- check the size: if SKILL.md keeps growing, split off a new job skill or a reference file.

---

## 6. Keep company data private

Your skills will hold company standards, template names and part numbers. Keep them in the workspace only.
- Version the workspace with git if you like, but keep it **local** or on your company's own server. Never put it
  in a public repository.
- Drawings, PDFs and CAD files don't belong in the skills. Point to them; don't copy them in.
- To share skills with a colleague, zip the skill folder. The chat panel's Skills list imports a folder or a `.zip`.

---

## 7. Checklist for a new skill

- [ ] One job, named the way you ask for it.
- [ ] The description says what it is for, the words that trigger it, and what it is not for.
- [ ] SKILL.md is short; details live in `references\` with "open when ..." lines.
- [ ] Defaults for missing information, listed after the work.
- [ ] A check at the end (size, overlaps, one picture).
- [ ] A "keep learning" section.
- [ ] No part numbers, project names or copies of standards that live elsewhere.
- [ ] Tried once in a new chat: does it load when you ask in your own words?
