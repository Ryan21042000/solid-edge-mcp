# Building an MCP server for a desktop CAD app (SolidWorks)

Lessons from building a Solid Edge MCP server (Python, about 70 tools, used daily with Claude). Solid Edge and
SolidWorks are both driven over COM, so most of this carries over directly. SolidWorks API names below are from
the public API help (help.solidworks.com > API). Verify each call on a test part before relying on it.

## 1. Architecture that works

```
Claude (Code or Desktop)  --stdio-->  your MCP server (Python, separate process)  --COM-->  running SolidWorks
```

- **Out-of-process server.** If the server crashes, SolidWorks keeps running. An in-process add-in that crashes
  takes SolidWorks, and the user's open work, down with it. Only move work into an add-in if you measure that
  per-call speed is the bottleneck (for us it never was).
- **One COM thread.** One STA worker thread owns every COM object. Tools put a job on its queue and await the
  result. Jobs return plain Python data (dicts, lists, numbers), so COM objects never leave that thread.
- **Attach, never launch.** Use `GetActiveObject("SldWorks.Application")`. `Dispatch(...)` can start a second
  instance, with licence and PDM login side effects.
- **Look documents up by path on every call.** The user keeps working in the same session, so the active document
  changes under you.
- **Python stack:** `mcp` (the Python SDK), `pywin32`, a venv. Run `win32com.client.gencache.EnsureModule` for
  typed wrappers, and fall back to late binding.

Minimal skeleton:

```python
import asyncio, concurrent.futures, queue, threading
import pythoncom, win32com.client
from mcp.server.fastmcp import FastMCP      # mcp 1.x; in mcp 2.x: from mcp.server.mcpserver import MCPServer

class ComWorker:
    def __init__(self):
        self._q = queue.Queue()
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        pythoncom.CoInitialize()                       # STA
        sw = None
        while True:
            try:
                fn, fut = self._q.get(timeout=0.05)
            except queue.Empty:
                pythoncom.PumpWaitingMessages()       # an STA thread must pump
                continue
            try:
                sw = sw or win32com.client.GetActiveObject("SldWorks.Application")
                fut.set_result(fn(sw))
            except Exception as e:                     # report the raw COM error (HRESULT + message)
                sw = None                              # re-attach next time (SolidWorks may have restarted)
                fut.set_exception(e)

    async def run(self, fn):
        fut = concurrent.futures.Future()
        self._q.put((fn, fut))
        return await asyncio.wrap_future(fut)

mcp, worker = FastMCP("solidworks"), ComWorker()

@mcp.tool()
async def get_active_document() -> dict:
    """Title, path and type of the active SolidWorks document (read-only)."""
    def job(sw):
        doc = sw.ActiveDoc
        return {"open": False} if doc is None else \
               {"open": True, "title": doc.GetTitle(), "path": doc.GetPathName(), "type": doc.GetType()}
    return await worker.run(job)

if __name__ == "__main__":
    mcp.run()
```

Register it in Claude Code with a project `.mcp.json`:
`{"mcpServers": {"solidworks": {"command": "C:\\path\\.venv\\Scripts\\python.exe", "args": ["-m", "sw_mcp"]}}}`
Claude Desktop uses the same block in `claude_desktop_config.json`. After every server code change you must
reconnect (`/mcp`), which restarts the server.

### Project layout (the one we use, with SolidWorks names)

```
sw-mcp/                          the repo
  CLAUDE.md                      rules for Claude: safety, architecture, status (points to dev/CLAUDE.md)
  solidworks-mcp/                THE SERVER ONLY (what you would ship)
    pyproject.toml  README.md  CHANGELOG.md  .venv/
    src/sw_mcp/
      server.py                  entry point: python -m sw_mcp
      app.py                     the MCP app, the worker, server INSTRUCTIONS, helpers _run (read) / _write (write)
      core/                      no CAD logic:
        com_worker.py            the one STA thread + OLE message filter
        safety.py                is it a vault file? scratch only? the action log
        environment.py           the environment rules (e.g. vault online / offline) in ONE table
        units.py                 mm / in <-> m, deg <-> rad: the only place that converts
        paths.py                 data folder for logs and settings
      sw/                        the SolidWorks operations (plain functions that get the app object):
        session.py  part.py  design.py (add_panels, edit_body, check_design ...)  drawing.py ...
      tools/                     thin MCP tool wrappers by area, each calls _run / _write:
        info.py  bodies.py  sketches.py  finishing.py  batch.py (build_steps) ...
    tests/unit/                  pytest, no SolidWorks
    tests/live/                  scripts against the running app (scratch parts)
  dev/                           NEVER shipped: CLAUDE.md, docs/ (gotchas.md, plans), explore/ (API spikes), scripts/
```
Rules that keep it clean: a new tool = a thin wrapper in `tools/<area>.py` + the operation in `sw/`; units are
converted only in the wrapper / `core/units.py`; every write goes through `_write` (safety check + log + timing);
`environment.py` is the single place that decides what is allowed where.
The skills live in the USER'S workspace (another folder, e.g. `MyDesignWork/.claude/skills/casegoods/SKILL.md` +
`references/` + `scripts/`), never in the server repo.

## 2. Safety first (do this before any write tool)

- **Never write to the vault.** No PDM check-in, check-out, state change or delete. Treat every document under the
  PDM vault folder as read-only, whatever its `ReadOnly` flag says: a checked-out file reports "not read-only".
- **Never save over a file.** Write tools only touch documents the server created, kept in a scratch folder (or new
  and unsaved). Exports go there too, as copies.
- **Enforce the rules in one place.** A single `require_writable(doc)` check runs before every write job, and its
  refusal message says which environment would allow the action.
- **Log every write:** tool, arguments, document, time, duration.
- **No "run arbitrary code / COM" tool.** It bypasses every rule above.
- **Find the calls that write while sounding like reads.** In Solid Edge, `Recompute` and mass-property updates
  wiped geometry or dirtied documents. Find SolidWorks' equivalents early (rebuilds, `ForceRebuild`, mass property
  updates) and treat them as writes.

## 3. Tool design (what Claude uses well)

- **Generic tools, no domain rules in the server.** Company standards, recipes and "how we build a cabinet" belong
  in Claude **skills** (a `SKILL.md` folder in the user's workspace), not in tool descriptions. The server stays
  reusable.
- **Docstrings are the manual.** Claude reads them, so state axes, units, the sign conventions of each plane, and
  what the result contains.
- **Units in tool arguments.** Lengths in mm or inches with a `units` argument on EVERY length tool. The SolidWorks
  API works in meters and radians, so convert only at the COM boundary. Our worst slips were hand conversions
  (0.02 mm off).
- **Named bodies.** Every body gets a name from the drawing or BOM. Tools take body names, not selection indices.
  SolidWorks is selection-heavy (`Extension.SelectByID2`, marks), so hide selection inside the tools.
- **Return checkable facts:** created bodies, volume change per body, bounding boxes, a "check: ok / MISMATCH"
  field. Claude verifies against hand calculations when the numbers are there.
- **High-level builders beat point lists:** `add_panels` (many named boxes in one call), `edit_body` (move or resize
  in place), `mirror_body`, `pattern_body`, profile-from-corners builders. Plus `check_design`: envelope against
  the expected size, real overlaps between bodies, gaps between named pairs.
- **A batch tool (`build_steps`):** a list of tool calls run in one go, with references to earlier results
  ("$3.profile_id"), stop-on-error, a progress report, and `only=[bodies]` to rebuild a few. This was the
  **biggest speed win**: a 25-body piece builds in about 5 s instead of a 70-minute chat.
- **Read tools never change anything.** Mark them read-only (tool annotations) so clients can auto-approve them.

## 4. Speed: measure before optimizing

- **Log the time of every call.** We found the CAD app took 0.2-2 min of a build, and Claude's turns took the rest.
- **What cut the time, in order:**
  1. The batch tool (one call per piece).
  2. A "no planning, build at once, report after" workflow rule in the skill.
  3. A script that reads the drawing PDF into a dimension table per view (pypdfium2 text with positions,
     dimension direction from the dimension line, chains that add up), so Claude glances at the images instead
     of studying them.
  4. Captures only at milestones.
- **Typical result:** cabinets and tables of 6-30 bodies take 1.5-5 minutes from the request to the checked model.

## 5. API traps worth checking early (Solid Edge findings; test the SolidWorks equivalents)

- **Busy app.** Out-of-process calls can be rejected while the app is busy. Register an OLE message filter
  (`CoRegisterMessageFilter`) on the COM thread that retries for up to about 30 s. Retry only rejected calls, so a
  write never runs twice.
- **Approximate volumes.** The body's quick volume was approximate on swept and lofted bodies (+0.5 %). The exact
  per-shell volume was right but took 20 s on a loft. Use the fast value by default and the exact one only to
  settle a mismatch. In SolidWorks, compare `IBody2` / `IMassProperty` accuracy settings.
- **Loose bounding boxes.** The fast bounding box was loose on spline faces. Use the exact range.
- **Out-parameters.** pywin32 returns `[out]` arguments as a tuple, and `[in,out]` SAFEARRAYs must be seeded.
  One typed wrapper crashed the process on such an argument, and calling through `InvokeTypes` fixed it.
- **Overlap checks.** Bounding-box overlap checks give false alarms (miters, multi-piece bodies). Confirm on the
  solids: per body piece, test sample points inside both.
- **No silent failures.** Lofts and sweeps can "succeed" with no material. Check the volume after every feature
  and raise an error.
- **Stale handles.** Handles held across other operations can go stale. Re-fetch by name or index inside each job.

## 6. Testing

- **Unit tests without CAD:** argument validation, units, the batch planner, overlap maths with fake shells.
  Include a test that bans domain words in tool descriptions, so the server stays generic.
- **Live tests:** scripts that drive the real app through the MCP tools in-process (start the COM worker first!)
  on new scratch parts. Check volumes against hand values, the refusals, and online / offline rules. Run them
  after every change, and close the test parts afterwards (CAD sessions slow down with many open documents).

## 7. Working with Claude on it

- **Work phase by phase:** read-only tools first, then scratch writes, then builders, then the batch tool. Stop
  and review after each phase.
- **Keep a `CLAUDE.md`** in the server repo with the safety rules, architecture and current status, and a
  "gotchas" file with every verified API finding (what was tested, on what, the result). It saves re-discovering
  the same traps every session.
- **Show the raw COM error** (HRESULT + message) before trying a fix. Spike unknown API calls in a small
  throw-away script on a scratch part, then turn them into a tool.
- **Teach Claude with the skill, not the server:** your standards, workflow ("build first, report defaults
  after"), and the lessons from each real piece go into the skill files.
