# Handoff: open a Teamcenter document by item ID - spike done, design + plan written (as of 2026-12-09)

Company names in this file are placeholders (PARTNO, "Company"); the real names are in `dev/local/company.md`
(gitignored).

## 1. The goal
A generic Solid Edge MCP server (tools only; domain rules live in the user's Design Engineer (DE) skills), run from
the chat panel inside Solid Edge. This session: let the server OPEN a Teamcenter document itself by item ID
(user: "just open it and nothing else"): READ-ONLY, LATEST revision by default (other revisions optional), always a
FRESH download (user: "don't use cache, it can be deleted anytime"). Server still under construction: never call it
done.

## 2. Current state
- Server code = **0.18.0, 98 tools** (unchanged this session). Not loaded in any chat (needs /mcp reconnect / new
  panel chat). Installed on this PC: 0.17.0 (exe + panel 0.10.0, GitHub pre-release v0.17.0).
- open_from_teamcenter: **spike WORKS on a part** (`dev/explore/tc_open_probe.py`): opened the test item's .par
  read-only (doc.ReadOnly True), latest revision found, fresh copy confirmed. Drafts / assemblies UNTESTED.
  Design approved; plan written; **no server code yet**.
- Git: all committed and pushed by the post-commit hook (main == origin/main). The earlier "dont push anything
  just yet" rule was broken by this session's commits; user 2026-12-09: "leave the pushes, commits are ok now".
- The user CLEARED their SEEC cache themselves mid-session (confirmed); a Solid Edge crash 21:39 (see 5) lost the
  session's unsaved work; SE was restarted by the user.

## 3. Files involved
- `dev/explore/tc_open_probe.py` - the spike: steps `query` / `latest` / `open <item> <rev> <file>`.
- `dev/docs/specs/2026-12-09-open-from-teamcenter-design.md` - approved design (approach A, allowlist, steps 1-8).
- `dev/docs/plans/2026-12-09-open-from-teamcenter.md` - 5 tasks: (1) ONLINE-only action `open_document` + guard
  test `tests/unit/test_tc_guard.py`, (2) helpers in `se/tc_open.py`, (3) orchestrator, (4) tool in
  `tools/files.py` + docs + 0.19.0 (99 tools), (5) live check `tests/live/live_tc_open.py` (item IDs from argv only).
- `dev/docs/gotchas.md` G63 - every API finding below; line 1033 part number replaced by PARTNO.

## 4. What changed (this session)
- Read the SolidEdgeTCE method list from `framewrk.tlb` (static); spike as above; G63; design; plan.
- Gotchas G60 part number -> PARTNO (history still holds it; user: skip the history scrub).
- Found: the "unit test greps for SolidEdgeTCE" claimed in gotchas G12 / CLAUDE.md DOES NOT EXIST - plan Task 1
  adds it.

## 5. What failed and why (don't retry)
- **`GetAllRevisions(mfk, item_type)` with the tuple from GetMFKAttributesAndItemTypeForGivenFile CRASHED Solid
  Edge** (heap corruption 0xc0000374). Banned. Latest revision = DoesTeamCenterFileExists on 1, 2, ... / A, B, ...
- The download's file list comes back None: take GetPDMCachePath() + file name.
- File mtime is no freshness proof (an up-to-date file is not rewritten); the `<file>.xml` sidecar IS refreshed by
  every download -> use its mtime.
- Download vbReadOnly=True does NOT give a read-only open; Documents.Open has no read-only arg. Use global
  parameter 89 (3D) / 90 (.dft) set True around Open, restored after.
- CheckOutDocumentsFromTeamCenterServer(bOnlyDownload) ruled out (one wrong flag = real check-out).
- IsTeamCenterFileCheckedOut returns 1 - meaning unclear, don't rely on it.
- In-process probes must call `worker.start()` (else they hang silently).

## 6. Next step
1. User: pick the execution method for the plan (Claude recommended: in this session + one final review).
2. Claude: build plan Tasks 1-4 (unit tests first; `.venv\Scripts\python.exe -m pytest tests/unit -q`).
3. User + Claude: Task 5 live check - the user names a part, a drawing and an assembly item; check read-only and
   "not checked out" in Solid Edge together.
4. Still open from 0.18.0: /mcp reconnect to load it; deferred minors list (previous handoff, git 1afe453);
   exe / release only on request.

No extra regression / live test rounds unless the user asks (user 2026-12-09).
