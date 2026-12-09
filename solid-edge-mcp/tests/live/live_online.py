"""Live test of the ONLINE environment (Solid Edge in Teamcenter mode; user-approved 2026-11-27).

Needs Solid Edge in Teamcenter mode. Through the MCP tool path it checks:
  - get_session_info reports environment "online" with its rules; write results carry environment "online";
  - list_templates shows the Teamcenter-stored templates (SEEC cache), not the local ones;
  - new_part refuses a LOCAL template, accepts the Teamcenter part template, keeps the part UNSAVED;
  - add_body / add_panel / add_panels / list_bodies work on that part (exact volumes);
  - save_scratch / close_scratch / set_file_property / export are refused for it;
  - an unsaved part the server did NOT create (one the user opened, e.g. Part1) is ALLOWED (user 2026-12-01);
  - the part is still unsaved at the end, and the Teamcenter template file is unchanged.
The new part is LEFT OPEN AND UNSAVED: saving / closing it is the user's job.
Usage: .venv\\Scripts\\python.exe tests\\live\\live_online.py"""
from __future__ import annotations

import asyncio
import hashlib
import json
import sys
from pathlib import Path


from solid_edge_mcp import server  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402
from solid_edge_mcp.se import templates  # noqa: E402
from _templates import local_part_template, tc_part_template  # noqa: E402

LOCAL_TEMPLATE = local_part_template()
TC_TEMPLATE = tc_part_template()
results: list[tuple[str, bool, str]] = []


async def call(_tool: str, **args):
    r = await server.mcp.call_tool(_tool, args)
    sc = getattr(r, "structured_content", None)
    if isinstance(sc, dict) and set(sc) == {"result"}:  # tools returning a list (list_templates)
        return sc["result"]
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    parsed = []
    for t in texts:
        try:
            parsed.append(json.loads(t))
        except json.JSONDecodeError:
            parsed.append(t)
    if len(parsed) == 1:
        return parsed[0]
    return parsed or None


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""), flush=True)


async def refused(label: str, tool: str, **args) -> str:
    try:
        r = await call(tool, **args)
        check(label, False, f"not refused: {str(r)[:150]}")
        return ""
    except ToolError as e:
        check(label, True, str(e)[:160])
        return str(e)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


async def main() -> None:
    s = await call("get_session_info")
    if "teamcenter" not in s["caption"].lower():
        print("Solid Edge is NOT in Teamcenter mode; this test needs it ON. Caption:", s["caption"])
        return
    rules = s.get("environment_rules") or {}
    check("session environment = online", s.get("environment") == "online",
          f"not available online: {rules.get('not_available')}")
    check("online rules: save/close/file_properties/export not available",
          set(rules.get("not_available", [])) == {"save", "close", "file_properties", "export"})
    tc_root = templates.teamcenter_template_root()
    check("Teamcenter template folder found", tc_root is not None and tc_root.is_dir(), str(tc_root))
    tc_tpl = tc_root / TC_TEMPLATE
    tpl_hash = sha(tc_tpl)

    # 1. templates
    lst = await call("list_templates", kind="part")
    if not isinstance(lst, list):
        lst = lst.get("result", lst) if isinstance(lst, dict) else []
    paths = [t["path"] for t in lst]
    check("list_templates: all Teamcenter-stored",
          bool(lst) and all(t["source"] == "teamcenter" and t["path"].startswith(str(tc_root)) for t in lst),
          f"{len(lst)} part templates")
    check("list_templates: has the Teamcenter part template", str(tc_tpl) in paths)
    check("list_templates: Obsolete skipped", not any("obsolete" in p.lower() for p in paths))

    # 2. new_part
    msg = await refused("new_part refuses the LOCAL template", "new_part", template=LOCAL_TEMPLATE, name="tc_test")
    check("refusal names the Teamcenter equivalent", str(tc_tpl) in msg)
    docs_before = {d["name"] for d in (await call("get_session_info"))["documents"]}
    np = await call("new_part", template=TC_TEMPLATE, name="tc_test")
    doc = np["document"]
    check("new_part (Teamcenter template) unsaved, environment online",
          np.get("saved") is False and "\\" not in doc and np.get("environment") == "online",
          f"document={doc}, template={np.get('template')}")
    info = {d["name"]: d for d in (await call("get_session_info"))["documents"]}
    d = info.get(doc, {})
    check("new doc listed: no path, server_may_modify", doc not in docs_before and d.get("full_path") == doc
          and d.get("server_created_unsaved") is True and d.get("server_may_modify") is True,
          json.dumps({k: d.get(k) for k in ("full_path", "server_created_unsaved", "server_may_modify")}))
    others = [n for n, x in info.items() if n != doc and x.get("server_may_modify")]
    check("no other open document is modifiable", not others, str(others))

    # 3. modeling on it
    await call("add_body", document=doc, name="TEST PANEL")
    ap = await call("add_panel", document=doc, x_mm=-300, y_mm=0, z_mm=0, width_mm=600, depth_mm=450, height_mm=18)
    check("write result carries environment online", isinstance(ap, dict) and ap.get("environment") == "online")
    lb = await call("list_bodies", document=doc)
    vols = {b["name"]: b["volume_mm3"] for b in lb["design_bodies"]}
    check("add_body + add_panel: TEST PANEL 600x450x18", abs(vols.get("TEST PANEL", 0) - 600 * 450 * 18) < 1,
          f"{vols.get('TEST PANEL')} mm3 (expected {600 * 450 * 18})")
    await call("add_panels", document=doc, units="in", panels=[
        {"name": "LEFT SIDE", "x": -12, "y": 0, "z": 18 / 25.4, "width": 0.75, "depth": 16, "height": 28}])
    lb = await call("list_bodies", document=doc)
    vols = {b["name"]: b["volume_mm3"] for b in lb["design_bodies"]}
    exp = 0.75 * 16 * 28 * 25.4 ** 3
    check("add_panels (inches): LEFT SIDE", abs(vols.get("LEFT SIDE", 0) - exp) < 1,
          f"{vols.get('LEFT SIDE')} mm3 (expected {exp:.1f}); bodies={list(vols)}")

    # 3b. 0.4.0 tools online: build_steps (+ thin_wall), show_sketches, show_bodies, elapsed_s, message filter
    check("message filter registered on the COM worker", server.worker.message_filter.registered)
    check("results carry elapsed_s", isinstance(lb, dict) and "elapsed_s" in lb)
    bs = await call("build_steps", document=doc, units="in", steps=[
        {"tool": "add_panels", "panels": [{"name": "TOP", "x": -12, "y": 0, "z": 29, "width": 24, "depth": 16,
                                           "height": 1.5}]},
        {"tool": "thin_wall", "body": "TOP", "thickness": 0.75, "open_faces": ["bottom"]},
        {"tool": "show_sketches", "visible": False}])
    check("build_steps online: 3/3 steps, none failed",
          isinstance(bs, dict) and bs.get("ran") == 3 and bs.get("failed") == [],
          json.dumps({k: bs.get(k) for k in ("ran", "of", "failed", "stopped_at")}) if isinstance(bs, dict)
          else str(bs)[:200])
    lb = await call("list_bodies", document=doc)
    vols = {b["name"]: b["volume_mm3"] for b in lb["design_bodies"]}
    exp = (24 * 16 * 1.5 - 22.5 * 14.5 * 0.75) * 25.4 ** 3
    check("thin_wall (open bottom) online: TOP hollow volume", abs(vols.get("TOP", 0) - exp) < 1,
          f"{vols.get('TOP')} mm3 (expected {exp:.1f})")
    sb = await call("show_bodies", document=doc, bodies=["TOP"], only=True)
    check("show_bodies online: isolate TOP", sb.get("visible") == ["TOP"] and len(sb.get("hidden", [])) == 2
          and sb.get("environment") == "online", json.dumps({k: sb.get(k) for k in ("visible", "hidden")}))
    sb = await call("show_bodies", document=doc)
    check("show_bodies online: all visible again", sb.get("hidden") == [] and len(sb.get("visible", [])) == 3)

    # 4. refusals on the online part: each names the environment and the way out
    msgs = [await refused("save_scratch refused", "save_scratch", document=doc),
            await refused("close_scratch refused", "close_scratch", document=doc),
            await refused("set_file_property refused", "set_file_property", document=doc, name="X", value="1"),
            await refused("export refused", "export", document=doc, format="step")]
    check("refusals name ONLINE and OFFLINE", all("ONLINE" in m and "OFFLINE" in m for m in msgs))

    # 5. an unsaved part the server did NOT create (one the user opened): ALLOWED since 2026-12-01 (user decision
    #    "any unsaved part"); only a harmless step is run on it
    foreign = next((n for n, x in info.items() if n != doc and not x.get("full_path", "").count("\\")
                    and not x.get("server_created_unsaved") and x.get("type") in ("part", "sync_part")), None)
    if foreign:
        check(f"session info: server_may_modify '{foreign}' (unsaved, user-opened)",
              info[foreign].get("server_may_modify") is True, json.dumps(info[foreign])[:160])
        bs = await call("build_steps", document=foreign, steps=[{"tool": "show_sketches", "visible": False}])
        check(f"build_steps on user-opened unsaved '{foreign}' allowed", isinstance(bs, dict) and not bs.get("failed"),
              json.dumps(bs)[:200])
    else:
        print("SKIP  no user-opened unsaved part open")
    # a Teamcenter-managed (saved) document, if one is open: every write refused
    tc_doc = next((n for n, x in info.items() if (x.get("teamcenter") or {}).get("managed")), None)
    granted = str((await call("get_session_info")).get("saved_part_editing", "")).startswith("allowed")
    if tc_doc and granted:
        # 2026-12-09: with the allow_editing grant the write is NOT refused and really changed the user's saved
        # part (all bodies shown). Never send a write to a user's document just to test a refusal.
        print(f"SKIP  Teamcenter doc '{tc_doc}' refusal: saved-part editing is allowed in this Solid Edge session")
    elif tc_doc:
        await refused(f"show_bodies on Teamcenter doc '{tc_doc}' refused", "show_bodies", document=tc_doc)
    else:
        print("SKIP  no Teamcenter-managed document open")
    # a scratch-folder file: writable OFFLINE only
    scratch_doc = next((n for n, x in info.items() if x.get("in_scratch_folder")), None)
    if scratch_doc:
        await refused(f"show_bodies on scratch file '{scratch_doc}' refused online", "show_bodies",
                      document=scratch_doc)
    else:
        print("SKIP  no scratch-folder document open")

    # 6. still unsaved, template untouched
    ad = await call("get_active_document", document=doc)
    check("part still unsaved (no path)", ad["full_path"] == doc, f"full_path={ad['full_path']} dirty={ad['dirty']}")
    check("Teamcenter template unchanged", sha(tc_tpl) == tpl_hash)

    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed. '{doc}' left open and UNSAVED for the user.")


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
