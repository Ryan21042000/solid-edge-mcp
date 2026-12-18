"""build_steps: run a list of this server's own tool calls in one go (optimization plan step 4).

Each step goes through the normal tool (same safety rules, same actions.log / calls.log lines); this module only
validates the list, fills in `document` / `units`, reports progress and collects a short result per step.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import Context, Image
from mcp.server.mcpserver.exceptions import ToolError

from ..app import IN_BATCH, WRITE, _elapsed, _log_call, _log_problem, _tool_error, log, mcp, worker
from ..se import watch

# Not allowed inside a batch: no nesting, no new / closed documents, no images (a batch returns text only).
NOT_IN_BATCH = {"build_steps", "new_part", "close_scratch", "capture_view"}
STEP_KEYS = {"tool", "label", "optional"}
SUMMARY_KEYS = ("new_body", "added_to_body", "cut_bodies", "changes", "volume_change_mm3", "volume_mm3", "status",
                "check", "problems", "rounds", "round_errors", "edge_count", "mirror", "renamed", "body_removed",
                "profile_id", "plane_id", "features_created", "built", "dry_run", "would_delete_features",
                "deleted_features", "removed_mm3", "expected_removed_mm3", "volume_after_mm3", "expected_mm3",
                "surface_id", "curve_id", "design_body", "removed_side", "pending_body")


def _result_payload(r: Any) -> Any:
    """CallToolResult -> the tool's JSON (or text). Raises ToolError for an error result."""
    content = getattr(r, "content", None)
    if content is None:
        return r
    text = next((c.text for c in content if getattr(c, "type", "") == "text"), None)
    if getattr(r, "is_error", False):
        raise ToolError(text or "tool error")
    if text is None:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def _short(r: Any) -> Any:
    if isinstance(r, dict):
        return {k: r[k] for k in SUMMARY_KEYS if k in r}
    return str(r)[:300] if r is not None else None


def _names(step: dict) -> list[str]:
    out = [step[k] for k in ("name", "new_name", "mirror_name") if isinstance(step.get(k), str)]
    out += [p["name"] for p in step.get("panels", []) if isinstance(p, dict) and p.get("name")]
    return out


async def _status(text: str) -> None:
    """Show `text` on Solid Edge's status bar (Application.StatusBar: UI only, no document touched; spike
    dev/explore/statusbar_spike.py). Best effort: a failure never stops the build."""
    def job(app: Any) -> None:
        app.StatusBar = text
    if not worker.running:  # unit tests: no COM thread
        return
    try:
        await worker.run(job)
    except Exception:  # noqa: BLE001
        pass


def _load_steps(path: str) -> list:
    """Read a steps list from a .json file (a list, or {"steps": [...]}). Only parsed as data."""
    p = Path(path)
    if p.suffix.lower() != ".json":
        raise ToolError("steps_file must be a .json file.")
    if not p.is_file():
        raise ToolError(f"steps_file not found: {p}")
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as e:
        raise ToolError(f"steps_file can't be read as JSON: {e}") from None
    if isinstance(data, dict):
        data = data.get("steps")
    if not isinstance(data, list):
        raise ToolError('steps_file must hold a list of steps or {"steps": [...]}.')
    return data


async def _schemas() -> dict[str, dict]:
    return {t.name: t.input_schema or {} for t in await mcp.list_tools()}


REF = re.compile(r"^\$(\d+)\.([A-Za-z_][\w.]*)$")   # "$3.profile_id" = field of step 3's result


def _refs(v: Any) -> set[int]:
    """Step numbers referenced anywhere inside an argument value."""
    if isinstance(v, str):
        m = REF.match(v)
        return {int(m.group(1))} if m else set()
    if isinstance(v, dict):
        return set().union(*(_refs(x) for x in v.values())) if v else set()
    if isinstance(v, list):
        return set().union(*(_refs(x) for x in v)) if v else set()
    return set()


def _resolve(v: Any, done: dict[int, Any]) -> Any:
    """Replace "$n.key[.sub]" strings by that field of step n's result."""
    if isinstance(v, str):
        m = REF.match(v)
        if not m:
            return v
        n, path = int(m.group(1)), m.group(2).split(".")
        if n not in done:
            raise ValueError(f"{v}: step {n} has no result (failed or not run)")
        cur = done[n]
        for key in path:
            if isinstance(cur, dict) and key in cur:
                cur = cur[key]
            elif isinstance(cur, list) and key.isdigit() and int(key) < len(cur):
                cur = cur[int(key)]
            else:
                raise ValueError(f"{v}: step {n}'s result has no '{'.'.join(path)}'")
        return cur
    if isinstance(v, dict):
        return {k: _resolve(x, done) for k, x in v.items()}
    if isinstance(v, list):
        return [_resolve(x, done) for x in v]
    return v


def _prepare(steps: list[dict], document: str, units: str | None, schemas: dict) -> tuple[list[dict], list[str]]:
    """Validate every step BEFORE anything runs; return (calls, problems)."""
    calls, problems = [], []
    owner = None   # body of the last add_body: later steps without a body name (sketch, extrude ...) belong to it
    for i, step in enumerate(steps, 1):
        if not isinstance(step, dict) or not isinstance(step.get("tool"), str):
            problems.append(f"step {i}: needs {{'tool': '<tool name>', ...args}}")
            continue
        tool = step["tool"]
        if tool in NOT_IN_BATCH:
            problems.append(f"step {i}: {tool} can't run inside build_steps")
            continue
        if tool not in schemas:
            problems.append(f"step {i}: unknown tool '{tool}'")
            continue
        props = schemas[tool].get("properties") or {}
        args = {k: v for k, v in step.items() if k not in STEP_KEYS}
        unknown = sorted(set(args) - set(props))
        if unknown:
            problems.append(f"step {i} ({tool}): unknown argument(s) {unknown}; it takes {sorted(props)}")
        if "document" in props:
            if args.get("document") not in (None, document):
                problems.append(f"step {i} ({tool}): all steps work on `document`; don't pass another one")
            args["document"] = document
        if units and "units" in props and "units" not in args:
            args["units"] = units
        missing = sorted(set(schemas[tool].get("required") or []) - set(args))
        if missing:
            problems.append(f"step {i} ({tool}): missing required argument(s) {missing}")
        refs = _refs(args)
        bad = sorted(n for n in refs if not 1 <= n < i)
        if bad:
            problems.append(f"step {i} ({tool}): references {['$' + str(n) for n in bad]} must point to EARLIER steps")
        names = _names(step)
        if tool == "add_body" and names:
            owner = names[0]
        label = step.get("label") or ", ".join(names) or args.get("body") or ""
        calls.append({"n": i, "tool": tool, "label": label, "args": args, "names": names, "refs": refs,
                      "optional": bool(step.get("optional")),
                      "owner": None if names or args.get("body") else owner})
    return calls, problems


def _select_only(calls: list[dict], wanted: set[str]) -> tuple[list[dict], list[str]]:
    """Steps that (re)build the `wanted` bodies: creating / changing them, the unnamed steps after their add_body,
    and every step those reference. Multi-panel steps keep just the wanted panels."""
    keep = {c["n"] for c in calls
            if set(c["names"]) & wanted or c["args"].get("body") in wanted or c["owner"] in wanted}
    by_n = {c["n"]: c for c in calls}
    direct = set(keep)
    todo = list(keep)
    while todo:
        for n in by_n[todo.pop()]["refs"]:
            if n not in keep:
                keep.add(n)
                todo.append(n)
    problems = []
    out = []
    for c in calls:
        if c["n"] not in keep:
            continue
        if isinstance(c["args"].get("panels"), list):
            c["args"]["panels"] = [p for p in c["args"]["panels"] if p.get("name") in wanted]
            c["names"] = [p["name"] for p in c["args"]["panels"]]
            c["label"] = ", ".join(c["names"])
            if not c["args"]["panels"]:
                continue
        others = [n for n in c["names"] if n not in wanted]
        if others and c["n"] not in direct:
            problems.append(f"step {c['n']} is needed by a rebuilt step but also creates {others}: rebuild those "
                            f"too (add them to `only`)")
        out.append(c)
    return out, problems


async def _preview(calls: list[dict], problems: list[str], units: str | None, t0: float) -> list:
    """build_steps(preview=true): simulate + draw, never touching Solid Edge."""
    from ..preview import popup
    from ..preview import render as preview_render
    from ..preview.simulate import simulate
    render = preview_render.render
    if problems:
        _log_call("build_steps", "read", _elapsed(t0)[0], False)
        return [json.dumps({"preview": True, "problems": problems, "note": "nothing was drawn or built"})]
    try:
        sim = await asyncio.to_thread(simulate, calls)
        title = f"Build sketch - {len(calls)} steps"
        path, summary = await asyncio.to_thread(render, sim, units or "mm", None, title)
        page = await asyncio.to_thread(popup.write_page, sim, units or "mm", title, path.parent)
        shown = await asyncio.to_thread(popup.show, page)
    except Exception as e:  # noqa: BLE001
        _log_call("build_steps", "read", _elapsed(t0)[0], False)
        _log_problem(e, "build_steps", {"preview": True, "steps": len(calls), "units": units})
        raise _tool_error(e, "build_steps") from None
    _log_call("build_steps", "read", _elapsed(t0)[0], True)
    note = ("Nothing was built: this is a sketch of the steps. Steps in not_drawn are left out of the picture. "
            + ("The user sees it drawn step by step in a popup window. " if shown else "")
            + "Build with the same steps (preview=false) after the user's go.")
    return [Image(path=str(path)), json.dumps({"preview": True, "units": units or "mm", **summary,
                                               "animation": str(page), "popup": shown, "note": note})]


@mcp.tool(annotations=WRITE, structured_output=False)
async def build_steps(document: str = "", steps: list[dict] | None = None, steps_file: str | None = None,
                      units: str | None = None, only: list[str] | None = None,
                      stop_on_error: bool = True, check: bool = True, expected_size: list[float] | None = None,
                      validate_only: bool = False, preview: bool = False,
                      ctx: Context | None = None) -> dict | list:
    """Run MANY tool calls of this server on one part in ONE call - the fast way to build a whole model.
    steps = [{"tool": "<tool name>", ...that tool's arguments, optional "label": "text for progress"}, ...]
    e.g. [{"tool": "add_body", "name": "A"}, {"tool": "add_panel", "x_mm": 0, ...},
          {"tool": "add_panels", "panels": [...]}, {"tool": "mirror_body", "body": "A", "new_name": "B", ...}]
    - steps_file (instead of steps): path of a .json file holding the list (or {"steps": [...]}) - for big
      generated lists (many sketch points) that would cost too much to send as arguments. Read only.
    - `document` is filled into every step (create the part with new_part first). `units` is added to every step
      whose tool takes units and doesn't set its own.
    - Every step is VALIDATED before anything runs (tool exists, argument names, required arguments); a bad list
      changes nothing and returns `problems`. validate_only=true = only this check.
    - Each step runs through the normal tool: same safety rules, logged like a single call. Not allowed in a batch:
      build_steps, new_part, close_scratch, capture_view.
    - stop_on_error=true (default): stops at the first failing step and reports it with the steps not run.
      A step with "optional": true never stops the build (e.g. a round that may not fit): its error is reported.
    - Use an earlier step's result: any argument value "$<step number>.<field>" (dotted for nested fields / list
      indexes), e.g. sketch at step 3 then {"tool": "extrude", "profile_id": "$3.profile_id", ...} or
      {"tool": "loft", "profile_ids": ["$3.profile_id", "$4.profile_id"]}; plane ids: "$2.plane_id".
    - only=[body names]: rebuild just the steps that create those bodies (name / new_name / mirror_name / panel
      names, or `body` for steps that change one), the unnamed steps after their add_body (sketches, extrudes)
      and the steps those reference: each such body is deleted first, then its steps run again.
    - check=true: check_design at the end (expected_size optional, in `units`).
    - preview=true: nothing is built and Solid Edge is not touched (no `document` needed) - the steps are drawn as
      a wireframe picture (3D, front and side views, grid, overall size, body names) and returned with each
      body's box and the steps that could not be drawn (rounds, holes, face edits ... are listed; cuts are drawn
      dashed, not subtracted). Show it, and build with the same steps after the user's go.
    Returns per step: n, tool, label, ok, elapsed_s, result summary or error; plus totals. Progress is shown per
    step on Solid Edge's status bar ("SE MCP build: step 3/12: add_panels ...") and sent as MCP progress."""
    t0 = time.perf_counter()
    if (steps is None) == (steps_file is None):
        raise ToolError("Give either `steps` or `steps_file`.")
    if steps_file is not None:
        steps = _load_steps(steps_file)
    if not preview and not document:
        raise ToolError("build_steps needs `document` (the part to build in), or preview=true for a sketch.")
    schemas = await _schemas()
    calls, problems = _prepare(steps, document, units, schemas)
    if not steps:
        problems.append("steps is empty")
    if preview:
        return await _preview(calls, problems, units, t0)
    if problems:
        return {"document": document, "ran": 0, "problems": problems, "note": "nothing was run"}

    if only is not None:
        wanted = set(only)
        calls, problems = _select_only(calls, wanted)
        if problems:
            return {"document": document, "ran": 0, "problems": problems, "note": "nothing was run"}
        if not calls:
            return {"document": document, "ran": 0, "problems": [f"no step creates or changes {sorted(wanted)}"]}
    if validate_only:
        return {"document": document, "valid": True, "steps": len(calls),
                "plan": [f"{c['n']}. {c['tool']} {c['label']}".rstrip() for c in calls]}

    async def _execute() -> dict:
        results: list[dict] = []
        rebuilt: list[str] = []
        total = len(calls)

        async def progress(done: int, msg: str) -> None:
            await _status(f"SE MCP build: {msg} ({time.perf_counter() - t0:.0f} s)")
            if ctx is None:
                return
            try:
                await ctx.report_progress(done, total, msg)
            except Exception:  # noqa: BLE001  (progress is best effort)
                pass

        if only is not None:
            try:
                listing = _result_payload(await mcp.call_tool("list_bodies", {"document": document}))
                existing = {b["name"] for b in (listing or {}).get("design_bodies", [])}
                for name in [n for n in dict.fromkeys(n for c in calls for n in c["names"]) if n in existing]:
                    d = _result_payload(await mcp.call_tool("delete_body",
                                                            {"document": document, "body": name, "dry_run": False}))
                    if isinstance(d, dict) and d.get("body_removed") is False:
                        # gotchas G38: all its features deleted but Solid Edge keeps the geometry (a "Face Set");
                        # the API can't remove it, only the user's delete in Solid Edge can.
                        return {"document": document, "ran": 0, "deleted_before_rebuild": rebuilt,
                                "problems": [f"delete_body left '{name}' in the part (features {d.get('deleted_features')} "
                                             "deleted, geometry kept). Ask the user to delete that body in Solid Edge, "
                                             "then run the rebuild again."], "note": "no step was run"}
                    rebuilt.append(name)
            except Exception as e:  # noqa: BLE001
                return {"document": document, "ran": 0, "deleted_before_rebuild": rebuilt,
                        "problems": [f"deleting the old bodies failed: {str(e)[:600]}"], "note": "no step was run"}

        stopped_at = None
        done: dict[int, Any] = {}
        for i, c in enumerate(calls):
            await progress(i, f"step {i + 1}/{total}: {c['tool']} {c['label']}".rstrip())
            ts = time.perf_counter()
            entry = {"n": c["n"], "tool": c["tool"], "label": c["label"]}
            try:
                r = _result_payload(await mcp.call_tool(c["tool"], _resolve(c["args"], done) if c["refs"] else c["args"]))
                done[c["n"]] = r
                entry.update(ok=True, result=_short(r))
            except Exception as e:  # noqa: BLE001
                entry.update(ok=False, error=str(e)[:800])
                if c["optional"]:
                    entry["optional"] = True
            entry["elapsed_s"] = round(time.perf_counter() - ts, 2)
            results.append(entry)
            if not entry["ok"] and stop_on_error and not c["optional"]:
                stopped_at = c["n"]
                break
        await progress(len(results), f"done, {len(results)}/{total} steps" if stopped_at is None
                       else f"STOPPED at step {stopped_at} (error)")

        out: dict = {"document": document, "ran": len(results), "of": total,
                     "failed": [r["n"] for r in results if not r["ok"]], "steps": results}
        if stopped_at is not None:
            out["stopped_at"] = stopped_at
            out["not_run"] = [f"{c['n']}. {c['tool']} {c['label']}".rstrip() for c in calls[len(results):]]
        if rebuilt:
            out["rebuilt"] = rebuilt
        if check:
            args = {"document": document}
            if units:
                args["units"] = units
            if expected_size:
                args["expected_size"] = expected_size
            try:
                out["check"] = _result_payload(await mcp.call_tool("check_design", args))
            except Exception as e:  # noqa: BLE001
                out["check"] = {"error": str(e)[:400]}
        out["elapsed_s"] = round(time.perf_counter() - t0, 2)
        _log_call("build_steps", "batch", int(out["elapsed_s"] * 1000), not out["failed"])
        log.info("build_steps %s: ran %d/%d steps, %d ok, failed %s%s, %s s", document, len(results), total,
                 sum(r["ok"] for r in results), out["failed"] or "none",
                 f", STOPPED at {stopped_at}" if stopped_at is not None else "", out["elapsed_s"])
        return out

    # change detection (se/watch.py): compare once before, remember once after - not per step
    live = worker.running                 # unit tests run build_steps without the COM thread
    outside = await worker.run(lambda app: watch.compare(app, document)) if live else None
    token = IN_BATCH.set(True)
    try:
        out = await _execute()
    finally:
        IN_BATCH.reset(token)
        snap = await worker.run(lambda app: watch.remember(app, document)) if live else None
    if outside:
        out["changed_outside_server"] = outside
    if snap and not validate_only:
        out["bodies_now"] = watch.shape_bodies_now(snap, units)
    return out

