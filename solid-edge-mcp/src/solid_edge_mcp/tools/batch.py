"""build_steps: run a list of this server's own tool calls in one go (optimization plan step 4).

Each step goes through the normal tool (same safety rules, same actions.log / calls.log lines); this module only
validates the list, fills in `document` / `units`, reports progress and collects a short result per step.
"""
from __future__ import annotations

import json
import time
from typing import Any

from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError

from ..app import WRITE, _log_call, log, mcp, worker

# Not allowed inside a batch: no nesting, no new / closed documents, no images (a batch returns text only).
NOT_IN_BATCH = {"build_steps", "new_part", "close_scratch", "capture_view"}
STEP_KEYS = {"tool", "label"}
SUMMARY_KEYS = ("new_body", "added_to_body", "cut_bodies", "changes", "volume_change_mm3", "volume_mm3", "status",
                "check", "problems", "rounds", "round_errors", "edge_count", "mirror", "renamed", "body_removed",
                "profile_id", "plane_id", "features_created", "built")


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


async def _schemas() -> dict[str, dict]:
    return {t.name: t.input_schema or {} for t in await mcp.list_tools()}


def _prepare(steps: list[dict], document: str, units: str | None, schemas: dict) -> tuple[list[dict], list[str]]:
    """Validate every step BEFORE anything runs; return (calls, problems)."""
    calls, problems = [], []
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
        label = step.get("label") or ", ".join(_names(step)) or args.get("body") or ""
        calls.append({"n": i, "tool": tool, "label": label, "args": args, "names": _names(step)})
    return calls, problems


@mcp.tool(annotations=WRITE)
async def build_steps(document: str, steps: list[dict], units: str | None = None, only: list[str] | None = None,
                      stop_on_error: bool = True, check: bool = True, expected_size: list[float] | None = None,
                      validate_only: bool = False, ctx: Context | None = None) -> dict:
    """Run MANY tool calls of this server on one part in ONE call - the fast way to build a whole model.
    steps = [{"tool": "<tool name>", ...that tool's arguments, optional "label": "text for progress"}, ...]
    e.g. [{"tool": "add_body", "name": "A"}, {"tool": "add_panel", "x_mm": 0, ...},
          {"tool": "add_panels", "panels": [...]}, {"tool": "mirror_body", "body": "A", "new_name": "B", ...}]
    - `document` is filled into every step (create the part with new_part first). `units` is added to every step
      whose tool takes units and doesn't set its own.
    - Every step is VALIDATED before anything runs (tool exists, argument names, required arguments); a bad list
      changes nothing and returns `problems`. validate_only=true = only this check.
    - Each step runs through the normal tool: same safety rules, logged like a single call. Not allowed in a batch:
      build_steps, new_part, close_scratch, capture_view.
    - stop_on_error=true (default): stops at the first failing step and reports it with the steps not run.
    - only=[body names]: rebuild just the steps that create those bodies (name / new_name / mirror_name / panel
      names, or `body` for steps that change one): each such body is deleted first, then its steps run again.
    - check=true: check_design at the end (expected_size optional, in `units`).
    Returns per step: n, tool, label, ok, elapsed_s, result summary or error; plus totals. Progress is shown per
    step on Solid Edge's status bar ("SE MCP build: step 3/12: add_panels ...") and sent as MCP progress."""
    t0 = time.perf_counter()
    schemas = await _schemas()
    calls, problems = _prepare(steps, document, units, schemas)
    if not steps:
        problems.append("steps is empty")
    if problems:
        return {"document": document, "ran": 0, "problems": problems, "note": "nothing was run"}

    if only is not None:
        wanted = set(only)
        calls = [c for c in calls if set(c["names"]) & wanted or c["args"].get("body") in wanted]
        for c in calls:  # a multi-panel step rebuilds only the requested panels (the others stay untouched)
            if isinstance(c["args"].get("panels"), list):
                c["args"]["panels"] = [p for p in c["args"]["panels"] if p.get("name") in wanted]
                c["names"] = [p["name"] for p in c["args"]["panels"]]
                c["label"] = ", ".join(c["names"])
        calls = [c for c in calls if not isinstance(c["args"].get("panels"), list) or c["args"]["panels"]]
        if not calls:
            return {"document": document, "ran": 0, "problems": [f"no step creates or changes {sorted(wanted)}"]}
    if validate_only:
        return {"document": document, "valid": True, "steps": len(calls),
                "plan": [f"{c['n']}. {c['tool']} {c['label']}".rstrip() for c in calls]}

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
                _result_payload(await mcp.call_tool("delete_body",
                                                    {"document": document, "body": name, "dry_run": False}))
                rebuilt.append(name)
        except Exception as e:  # noqa: BLE001
            return {"document": document, "ran": 0, "deleted_before_rebuild": rebuilt,
                    "problems": [f"deleting the old bodies failed: {str(e)[:600]}"], "note": "no step was run"}

    stopped_at = None
    for i, c in enumerate(calls):
        await progress(i, f"step {i + 1}/{total}: {c['tool']} {c['label']}".rstrip())
        ts = time.perf_counter()
        entry = {"n": c["n"], "tool": c["tool"], "label": c["label"]}
        try:
            r = _result_payload(await mcp.call_tool(c["tool"], c["args"]))
            entry.update(ok=True, result=_short(r))
        except Exception as e:  # noqa: BLE001
            entry.update(ok=False, error=str(e)[:800])
        entry["elapsed_s"] = round(time.perf_counter() - ts, 2)
        results.append(entry)
        if not entry["ok"] and stop_on_error:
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
    log.info("build_steps %s: %d/%d steps, %s s", document, len(results), total, out["elapsed_s"])
    return out
