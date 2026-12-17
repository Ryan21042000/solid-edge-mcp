# open_from_teamcenter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A server tool that opens a Teamcenter document read-only by item ID (latest revision by default), from a
fresh download, using an allowlist of five SolidEdgeTCE methods.

**Architecture:** New module `se/tc_open.py` holds all Teamcenter access (pure helpers + one orchestrator running
on the COM thread); a new tool in `tools/files.py` wraps it with `_write` (logged, never retried); a new ONLINE-only
environment action `open_document`; a code-grep unit test enforces the allowlist.

**Tech Stack:** Python 3.11, pywin32 (typed makepy wrappers via the COM worker), mcp 2.3 MCPServer, pytest.

**Spec:** `dev/docs/specs/2026-12-09-open-from-teamcenter-design.md` (findings: gotchas G63)

## Global Constraints
- Paths below are relative to `solid-edge-mcp/` unless they start with `dev/`.
- `app.SolidEdgeTCE` may be touched ONLY in `src/solid_edge_mcp/se/tc_open.py`, and only these members:
  `GetTeamCenterMode`, `GetPDMCachePath`, `DoesTeamCenterFileExists`, `GetListOfFilesFromTeamcenterServer`,
  `DownladDocumentsFromServerWithOptions` (Siemens' spelling). `GetAllRevisions` crashed SE: never.
- Global parameters set only around `Documents.Open` and always restored in `finally`: 89 (3D read-only),
  90 (.dft read-only), 95 (3D indirect files read-only). Never 96 or any other key.
- Download call: `(item, rev, file, "Latest Working", "", True, all_levels, level, [])`.
- Never open an existing cache copy: open only if `<file>.xml` sidecar mtime >= download start - 2 s.
- ONLINE only. Tool description and INSTRUCTIONS stay generic (no company / part names) -
  `test_instructions_and_tool_descriptions_are_generic` must pass.
- No real item IDs, part numbers or server names in tracked files (public repo). Live test takes the item as an arg.
- Run unit tests: `.venv\Scripts\python.exe -m pytest tests/unit -q` (from `solid-edge-mcp/`).

## Review Focus
1. Item / file given with stray spaces or other letter case (`" x.PAR "`) -> trimmed, matched case-insensitively,
   the list's own spelling used. (Task 2 test `test_choose_file_case_and_spaces`.)
2. pywin32 returns out-params as a bare value OR a 1-tuple (`GetTeamCenterMode`, `GetPDMCachePath`) -> both
   handled. (Task 3 test `test_tuple_out_params`.)
3. The download raises (no access, dataset missing) -> a clear error, no Open, globals untouched.
   (Task 3 test `test_download_error_no_open`.)
4. The same file is already open read-WRITE (user checked it out) -> "already open", `read_only: false` reported
   honestly, nothing downloaded. (Task 3 test `test_already_open_reports_state`.)
5. Open raises after the globals were set -> every global restored, error re-raised.
   (Task 3 test `test_globals_restored_when_open_fails`.)

---

### Task 1: ONLINE-only action + allowlist guard test

**Files:**
- Modify: `src/solid_edge_mcp/core/environment.py` (ACTIONS, POLICY both envs, refusal text)
- Create: `tests/unit/test_tc_guard.py`
- Modify: `tests/unit/test_environment.py`

**Interfaces:**
- Produces: action name `"open_document"`: `allowed("online","open_document") is True`,
  `allowed("offline","open_document") is False`; offline refusal text contains `"needs Teamcenter on"`.
- Produces: `tc_open.ALLOWED_TCE: tuple[str, ...]` is READ by the guard test (module created in Task 2; until then
  the guard test imports it lazily and the allowlist part fails - fine, Task 2 makes it pass).

- [ ] **Step 1: Write the failing tests**

```python
# tests/unit/test_environment.py (add)
def test_open_document_online_only():
    assert environment.allowed("online", "open_document")
    assert not environment.allowed("offline", "open_document")
    assert "needs Teamcenter on" in environment.refusal("offline", "open_document", "open_from_teamcenter")
```

```python
# tests/unit/test_tc_guard.py
SRC = Path(solid_edge_mcp.__file__).parent
BANNED = ("GetAllRevisions", "CheckOut", "CheckIn", "ReviseToTeamCenter", "SaveAsToTeamCenter", "DeleteFiles",
          "DeleteProject", "DeleteAllProjects", "SetTeamCenterMode", "ExecuteWorkflow", "ImportDocumentsToServer",
          "OnUndoCheckOut", "OnSynchronizeFile", "SetSEECOptions", "SEECEvents", "BIDM", "RunMacro", "StartCommand")

def test_solidedgetce_only_in_tc_open():
    users = [p.relative_to(SRC).as_posix() for p in SRC.rglob("*.py") if "SolidEdgeTCE" in p.read_text("utf-8")]
    assert users == ["se/tc_open.py"]

def test_banned_names_nowhere():
    hits = {p.name: [b for b in BANNED if b in p.read_text("utf-8")] for p in SRC.rglob("*.py")}
    assert not {k: v for k, v in hits.items() if v}

def test_tc_open_uses_only_allowlisted_members():
    from solid_edge_mcp.se import tc_open
    used = set(re.findall(r"\btce\.(\w+)", (SRC / "se/tc_open.py").read_text("utf-8")))
    assert used and used <= set(tc_open.ALLOWED_TCE)
    assert set(tc_open.ALLOWED_TCE) == {"GetTeamCenterMode", "GetPDMCachePath", "DoesTeamCenterFileExists",
                                        "GetListOfFilesFromTeamcenterServer", "DownladDocumentsFromServerWithOptions"}
```

- [ ] **Step 2: Run** `pytest tests/unit/test_environment.py tests/unit/test_tc_guard.py -q` - expect the
  environment test and `test_solidedgetce_only_in_tc_open` / allowlist test to FAIL (no action, no module);
  `test_banned_names_nowhere` must already PASS (if it fails, a banned name sits in a comment / string: report it,
  don't weaken the list).
- [ ] **Step 3: Implement** in `environment.py`: add `"open_document"` to ACTIONS and both `allowed` dicts
  (online True, offline False); `refusal(OFFLINE, "open_document", tool)` returns
  `f"{what} needs Teamcenter on: it opens documents stored in Teamcenter."` (other offline refusals unchanged).
- [ ] **Step 4: Run** the environment test - PASS. (Guard tests pass after Task 2.)
- [ ] **Step 5: Commit** `git commit -m "open_from_teamcenter: online-only action, SolidEdgeTCE allowlist guard test"`

### Task 2: Pure helpers - revision, file choice, download plan

**Files:**
- Create: `src/solid_edge_mcp/se/tc_open.py`
- Create: `tests/unit/test_tc_open.py`

**Interfaces:**
- Produces (all in `se/tc_open.py`):
  - `ALLOWED_TCE: tuple[str, ...]` (the five names, Global Constraints order)
  - `latest_revision(exists: Callable[[str], bool]) -> tuple[str, list[str]]` - probes "1","2",... (stop after 2
    misses, max 99) then "A".."Z" (stop after 2 misses); returns (latest, found). Latest = highest numeric hit,
    else last letter hit. Nothing found -> `ValueError("not found in Teamcenter")`.
  - `choose_file(names: list[str], file: str | None) -> str`
  - `download_plan(file_name: str) -> tuple[bool, int, list[int]]` = (all_levels, level, global keys)
  - `_out(v)` -> unwraps a 1-tuple out-param, else returns v.

- [ ] **Step 1: Write the failing tests** (`tests/unit/test_tc_open.py`)

```python
def _exists(revs):
    calls = []
    def f(r):
        calls.append(r); return r in revs
    return f, calls

def test_latest_numeric_stops_after_two_misses():
    f, calls = _exists({"1", "2"})
    assert tc_open.latest_revision(f) == ("2", ["1", "2"])
    assert calls[:4] == ["1", "2", "3", "4"] and "5" not in calls

def test_latest_letters_and_numeric_wins():
    assert tc_open.latest_revision(_exists({"A", "B"})[0])[0] == "B"
    assert tc_open.latest_revision(_exists({"1", "A"})[0])[0] == "1"

def test_latest_none_found():
    with pytest.raises(ValueError, match="not found in Teamcenter"):
        tc_open.latest_revision(_exists(set())[0])

NAMES = ["x_dft.pdf", "x.par", "x.jt", "x.dft"]

def test_choose_file_defaults():
    assert tc_open.choose_file(NAMES, None) == "x.par"
    assert tc_open.choose_file(["x.dft", "x_dft.pdf"], None) == "x.dft"
    assert tc_open.choose_file(["x.asm", "x.dft"], None) == "x.asm"

def test_choose_file_ambiguous_lists_candidates():
    with pytest.raises(ValueError, match=r"a\.par.*b\.par"):
        tc_open.choose_file(["a.par", "b.par"], None)

def test_choose_file_given_and_missing():
    assert tc_open.choose_file(NAMES, "x.dft") == "x.dft"
    with pytest.raises(ValueError, match="x.par, x.jt, x.dft|not in this revision"):
        tc_open.choose_file(NAMES, "y.par")

def test_choose_file_case_and_spaces():
    assert tc_open.choose_file(NAMES, " X.PAR ") == "x.par"

def test_no_solid_edge_document():
    with pytest.raises(ValueError, match="no Solid Edge document"):
        tc_open.choose_file(["x.jt", "x_dft.pdf"], None)

def test_download_plan():
    assert tc_open.download_plan("x.par") == (False, 2, [89])
    assert tc_open.download_plan("x.psm") == (False, 2, [89])
    assert tc_open.download_plan("x.dft") == (False, 1, [90, 95])
    assert tc_open.download_plan("x.asm") == (True, 0, [89, 95])
```

- [ ] **Step 2: Run** `pytest tests/unit/test_tc_open.py -q` - FAIL (module missing).
- [ ] **Step 3: Implement** the four names above in `se/tc_open.py` (module docstring: purpose, the allowlist,
  "GetAllRevisions crashed SE - G63", user rules "open only" / "no cache copies"). 3D extensions = .par .psm .asm
  (in that preference order only when exactly one candidate total; several 3D files -> ambiguous); draft = .dft.
- [ ] **Step 4: Run** `pytest tests/unit/test_tc_open.py tests/unit/test_tc_guard.py -q` - PASS except
  `test_tc_open_uses_only_allowlisted_members` (`used` is empty until Task 3).
- [ ] **Step 5: Commit** `git commit -m "open_from_teamcenter: revision / file / download-plan helpers"`

### Task 3: Orchestrator `open_from_teamcenter(app, ...)`

**Files:**
- Modify: `src/solid_edge_mcp/se/tc_open.py`
- Modify: `tests/unit/test_tc_open.py`

**Interfaces:**
- Consumes: Task 2 helpers; `safety.require_allowed(app, "open_document", "open_from_teamcenter")`.
- Produces: `open_from_teamcenter(app, item_id: str, revision: str | None = None, file: str | None = None,
  now: Callable[[], float] = time.time) -> dict` with keys `document` (doc.Name), `full_path`, `item_id`,
  `revision`, `revisions_found` (list or None when a revision was given), `file`, `read_only` (bool),
  `already_open` (bool), `download_level` ("top" / "first" / "all"), and `warning` only when read_only is False.

Order (spec Design 1-8): require_allowed -> `tce = app.SolidEdgeTCE` -> `_out(tce.GetTeamCenterMode())` must be
truthy (else `ValueError("Teamcenter is not on")`) -> revision (given: `DoesTeamCenterFileExists(item, rev)` must be
true else ValueError naming item/rev) -> `GetListOfFilesFromTeamcenterServer` -> `choose_file` -> path =
`os.path.join(_out(GetPDMCachePath()), file)` -> already open? (case-insensitive FullName over app.Documents) ->
return without download -> `t0 = now()` -> download -> sidecar check (`path + ".xml"` mtime >= t0 - 2, and
`path` exists; else `ValueError("Teamcenter did not confirm a fresh copy ...")`) -> remember each key's old value,
set True, `Documents.Open(path)`, restore all in `finally` -> result.

- [ ] **Step 1: Write the failing tests** with a fake app (`FakeTCE` records calls; its download touches
  `<cache>/<file>` and `<file>.xml` in `tmp_path` unless `fresh=False`; `FakeApp` has `Caption` with
  "Teamcenter", `Documents` (Count / Item / Open), `Get/SetGlobalParameter` dict-backed with a history list).

```python
def test_opens_fresh_copy_read_only(tmp_path):
    app = FakeApp(tmp_path, revs={"1", "2"}, files=["x.par", "x.dft"])
    r = tc_open.open_from_teamcenter(app, "X")
    assert app.opened == [str(tmp_path / "x.par")]
    assert r["revision"] == "2" and r["file"] == "x.par" and r["read_only"] is True and r["already_open"] is False
    assert app.tce.download_args[5:8] == (True, False, 2)  # vbReadOnly, all_levels, level
    assert app.global_history == [(89, True), (89, False)] and app.globals[89] is False

def test_given_revision_skips_probing(tmp_path):
    app = FakeApp(tmp_path, revs={"1", "2"}, files=["x.par"])
    r = tc_open.open_from_teamcenter(app, "X", revision="1")
    assert r["revision"] == "1" and r["revisions_found"] is None
    assert [c for c in app.tce.calls if c[0] == "DoesTeamCenterFileExists"] == [("DoesTeamCenterFileExists", "X", "1")]

def test_stale_copy_refused(tmp_path):
    app = FakeApp(tmp_path, revs={"1"}, files=["x.par"], fresh=False, preexisting_age_s=600)
    with pytest.raises(ValueError, match="fresh copy"):
        tc_open.open_from_teamcenter(app, "X")
    assert app.opened == [] and app.global_history == []

def test_teamcenter_off_refused_first(tmp_path):
    app = FakeApp(tmp_path, revs={"1"}, files=["x.par"], tc_mode=False)
    with pytest.raises(ValueError, match="Teamcenter is not on"):
        tc_open.open_from_teamcenter(app, "X")
    assert [c[0] for c in app.tce.calls] == ["GetTeamCenterMode"]

def test_already_open_reports_state(tmp_path):
    app = FakeApp(tmp_path, revs={"1"}, files=["x.par"], open_docs=[("x.par", False)])  # (name, ReadOnly)
    r = tc_open.open_from_teamcenter(app, "X")
    assert r["already_open"] is True and r["read_only"] is False and "warning" in r
    assert not any(c[0].startswith("Downlad") for c in app.tce.calls) and app.opened == []

def test_globals_restored_when_open_fails(tmp_path):
    app = FakeApp(tmp_path, revs={"1"}, files=["x.asm"], open_raises=True)
    with pytest.raises(RuntimeError):
        tc_open.open_from_teamcenter(app, "X")
    assert app.globals[89] is False and app.globals[95] is False

def test_download_error_no_open(tmp_path):
    app = FakeApp(tmp_path, revs={"1"}, files=["x.par"], download_raises=True)
    with pytest.raises(RuntimeError):
        tc_open.open_from_teamcenter(app, "X")
    assert app.opened == [] and app.global_history == []

def test_not_read_only_warns(tmp_path):
    app = FakeApp(tmp_path, revs={"1"}, files=["x.par"], opens_read_only=False)
    r = tc_open.open_from_teamcenter(app, "X")
    assert r["read_only"] is False and "warning" in r

def test_tuple_out_params(tmp_path):
    app = FakeApp(tmp_path, revs={"1"}, files=["x.par"], tuple_outs=True)
    assert tc_open.open_from_teamcenter(app, "X")["full_path"] == str(tmp_path / "x.par")
```

- [ ] **Step 2: Run** `pytest tests/unit/test_tc_open.py -q` - the new tests FAIL.
- [ ] **Step 3: Implement** `open_from_teamcenter` per the order above. Strip `item_id`, `revision`, `file`.
- [ ] **Step 4: Run** `pytest tests/unit -q` - ALL pass (incl. the three guard tests).
- [ ] **Step 5: Commit** `git commit -m "open_from_teamcenter: orchestrator (fresh download, read-only open, globals restored)"`

### Task 4: Tool, instructions, docs, version 0.19.0

**Files:**
- Modify: `src/solid_edge_mcp/tools/files.py` (new tool), `src/solid_edge_mcp/app.py` (INSTRUCTIONS bullet),
  `tests/unit/test_server.py` (count 98 -> 99), `pyproject.toml` (0.19.0), `CHANGELOG.md`, `README.md` (tool
  list), `dev/CLAUDE.md` (safety rule 1 + hard-ban line name the allowlist; status line), `dev/docs/gotchas.md`
  (G12 "a unit test greps" -> points to `tests/unit/test_tc_guard.py`).

**Interfaces:**
- Consumes: `tc_open.open_from_teamcenter` (Task 3).
- Produces: MCP tool `open_from_teamcenter(item_id: str, revision: str | None = None, file: str | None = None)
  -> dict`, annotations WRITE, body `return await _write(lambda app: tc_open.open_from_teamcenter(app, item_id,
  revision, file), "open_from_teamcenter", args)`.

- [ ] **Step 1:** Change `test_tool_count` to 99 and add `"open_from_teamcenter"` to its subset check; run - FAIL.
- [ ] **Step 2: Implement** the tool. Docstring (generic): opens a Teamcenter document READ-ONLY by item ID;
  revision default = latest; file default = the item's one 3D document, else its drawing; always a fresh
  download; ONLINE only; never checks out / saves; if the document is already open it is not reloaded.
  INSTRUCTIONS bullet (one or two lines, under the environments section): "open_from_teamcenter(item_id,
  revision, file) opens a Teamcenter document read-only (latest revision unless one is given); only when the
  user asks to open one."
- [ ] **Step 3: Run** `pytest tests/unit -q` - ALL pass (generic-words test included).
- [ ] **Step 4:** Version 0.19.0 + CHANGELOG entry (99 tools, G63, spec path) + README + dev/CLAUDE.md +
  gotchas G12; regenerate the tool guide: `python dev\scripts\tool_guide.py` (system Python, openpyxl).
- [ ] **Step 5: Commit** `git commit -m "open_from_teamcenter 0.19.0: tool, instructions, docs"`

### Task 5: Live check (ONLINE, user present)

**Files:**
- Create: `tests/live/live_tc_open.py` - usage: `live_tc_open.py <item> [<draft-only item>] [<assembly item>]`;
  item IDs only from argv (never in the file).

- [ ] **Step 1: Write** the live script: for each given item call the tool in-process
  (`server.mcp.call_tool("open_from_teamcenter", {...})`), print the reply, assert `read_only is True`,
  `revision` = the latest found, file mtime/sidecar fresh; then call it again and assert `already_open is True`.
  It never closes anything (online rule: the user closes Teamcenter documents).
- [ ] **Step 2: Run** with the user's part item (the spike's item, done once already), then - only items the user
  names - a drawing and an assembly. Check in Solid Edge with the user: read-only shown, nothing checked out.
- [ ] **Step 3:** Record results in gotchas G63 (draft / assembly levels, keys 90 / 95 behavior) and the
  CLAUDE.md status line ("0.19.0 ... NOT YET LOADED (/mcp reconnect / new panel chat)").
- [ ] **Step 4: Commit** `git commit -m "open_from_teamcenter: live check"`
