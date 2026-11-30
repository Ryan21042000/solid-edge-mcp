# Project: Solid Edge MCP Server (Python)

You are helping me build a local MCP server that lets Claude drive **Siemens Solid Edge** on my Windows laptop through its **COM automation API**, similar to how Blender MCP works with Blender's Python API.

Work through the phases below **in order**. At the end of each phase, stop, summarize what you learned or built, and wait for my OK before continuing.

---

## Context about me and my machine

- I'm a furniture design engineer (casegoods: dressers, vanities, nightstands, millwork). I use Solid Edge daily, with **Teamcenter** (PLM) managing files through SEEC.
- I write Python and have built internal automation tools before (Excel COM, Teamcenter auto-login).
- Windows corporate laptop. **SSL inspection through a corporate proxy**, so `pip install` may fail with certificate errors. If that happens, use `pip install truststore` / `pip-system-certs`, or `--trusted-host`. Don't disable SSL globally.
- Target client: the **Claude desktop app** (stdio MCP server registered in `%APPDATA%\Claude\claude_desktop_config.json`).

## Stack

- Python 3.11+
- `pywin32` (`win32com.client`, `pythoncom`) for COM. Fall back to `comtypes` or `pythonnet` + `Interop.SolidEdge.dll` only for calls pywin32 can't handle.
- Official MCP Python SDK (`mcp`, `FastMCP`), stdio transport
- `uv` or `venv`, whichever works behind the proxy

---

## SAFETY RULES (non-negotiable)

1. **Never** call Teamcenter/SEEC write operations: check-in, check-out, revise, save to Teamcenter, delete. Read-only Teamcenter queries come later and only with my approval.
2. **Never save over an existing file.** Any write tool saves to a scratch folder (`C:\SE_MCP_Scratch\` by default, configurable) or uses Save As with a new name.
3. Modeling tools run only on documents the server created itself, or on documents I explicitly mark as scratch.
4. Every tool that changes geometry or properties must log what it did (tool name, args, document path, timestamp) to `logs/actions.log`.
5. If you're unsure whether a call modifies data, treat it as a write and ask me.

---

## Phase 0: Study (no code beyond small exploration scripts)

Goal: understand the Solid Edge COM object model well enough to design the tools.

1. Generate the type library wrappers with `win32com.client.gencache.EnsureDispatch("SolidEdge.Application")` (makepy). Find where the generated module lives and skim its classes and constants.
2. Map the core object hierarchy and write it up in `docs/object_model.md`:
   - `Application` → `Documents` → `PartDocument` / `SheetMetalDocument` / `AssemblyDocument` / `DraftDocument`
   - Part: `RefPlanes`, `ProfileSets` → `Profiles` → `Lines2d`/`Circles2d`/`Relations2d`, `Models` → `Protrusions`/`Cutouts`/`Rounds`/`Holes`, `Variables`, `Properties` (file properties / custom properties), physical properties
   - Assembly: `Occurrences`, `Relations3d`, `AssemblyPatterns`
   - Draft: `Sheets`, `DrawingViews`, `PartsLists`, dimensions
3. Note the gotchas and how to handle each:
   - **Internal units are meters and radians.** The API boundary must accept mm/degrees and convert.
   - **COM threading:** Solid Edge is STA. `FastMCP` is async. Design a single dedicated COM worker thread (with `pythoncom.CoInitialize()`) and a queue, so every COM call runs on that thread.
   - `SAFEARRAY` / `ByRef` out-parameters (e.g. physical properties, range/box queries): how to call them from pywin32 (`VARIANT(pythoncom.VT_BYREF | ...)`) or a fallback.
   - Performance: `app.DelayCompute`, `app.ScreenUpdating`, `app.DisplayAlerts`, `app.Interactive`, and always restoring them in `finally`.
   - Attaching to a running session (`GetActiveObject`) vs. starting one, and what happens if Solid Edge isn't open.
   - Template paths for new Part / Assembly / Draft documents.
4. Sources to use: the Solid Edge SDK / API docs installed with Solid Edge (look under the install folder for `SDK` / `.chm` help), the **SolidEdgeCommunity** GitHub samples (C#, translate the patterns to Python), and Siemens community forum posts. Cite which source each gotcha came from.

**Deliverable:** `docs/object_model.md` + `docs/gotchas.md` + a proposed tool list (names, args, return shape, read vs. write). Stop and wait for review.

---

## Phase 1: Connection spike

- `se_connect.py`: attach to running Solid Edge, print version, list open documents with their type and full path, and tell me whether each looks Teamcenter-managed (path or property hints).
- Prove the COM worker-thread + queue pattern works from an async context.

---

## Phase 2: Read-only MCP tools

Build the server skeleton (`server.py`, FastMCP, stdio) with read-only tools first:

- `get_session_info`: SE version, open documents
- `get_active_document`: name, path, type, units, modified flag
- `list_variables` / `get_variable`: name, value (mm/deg), formula
- `get_file_properties`: summary + custom properties
- `get_mass_properties`: volume, mass, density, center of mass, bounding box (mm)
- `list_features`: feature tree in order, with type, name, status (OK/failed/suppressed)
- `list_occurrences` (assembly): component tree, file paths, quantities, suppressed state
- `capture_view`: save the active window view as a PNG to scratch and return the path, so Claude can *see* the model

Register the server in the Claude desktop app and test each tool against a real part and assembly of mine.

---

## Phase 3: Safe write tools (scratch documents only)

- `new_part(template?)` → creates in scratch
- `set_variable(name, value_mm_or_formula)`
- `set_file_property(name, value)`
- `sketch_rectangle(plane, x, y, w, h)`, `sketch_from_points(plane, points)`
- `extrude(profile, distance_mm, direction, mode=add|cut)`
- `add_round(edges_selector, radius_mm)` (edge selection is hard, so propose a strategy: by face normal, by bounding box, by feature)
- `export(format=step|x_t|stl|pdf|dxf, path)` → scratch folder only

Test case: build a simple carcass panel (e.g. 600 × 450 × 18 mm with a 6 mm back rabbet), then export STEP.

---

## Phase 4: Draft and furniture workflows (plan only, then ask)

Propose tools for: creating a drawing from a part/assembly with standard views, updating views, reading the parts list as a table, and batch-exporting PDFs/DXFs from a folder. Propose; don't build until I approve.

---

## Project layout

```
solid-edge-mcp/
  server.py            # FastMCP entry, tool definitions
  se/
    com_worker.py      # dedicated STA thread + queue
    units.py           # mm/deg <-> m/rad
    session.py         # connect, documents
    part.py            # sketch/feature helpers
    assembly.py
    draft.py
    safety.py          # scratch-path enforcement, action logging
  docs/
  logs/
  tests/               # scripts that run against a live SE session
  README.md            # install, proxy notes, Claude desktop config snippet
```

## Working style

- Small, verifiable steps. Run things against my live Solid Edge session and show me the output.
- If an API call fails, show the raw COM error (HRESULT + message) before trying a fix.
- Prefer clear, boring code over clever code. Type hints, docstrings on every MCP tool (Claude reads those).