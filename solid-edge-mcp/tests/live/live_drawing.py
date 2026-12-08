"""Live: new_drawing + add_drawing_views on an OPEN SAVED part (online: a Teamcenter part; offline: a scratch part).
Usage: .venv\\Scripts\\python.exe tests\\live\\live_drawing.py <part name> <draft template> [--close-draft NAME]
Creates one draft (online: unsaved; offline: in scratch). --close-draft closes one of OUR unsaved test drafts first
(never saved)."""
from __future__ import annotations

import asyncio
import json
import sys

from mcp.server.mcpserver.exceptions import ToolError

from solid_edge_mcp import server  # noqa: F401  (registers the tools)
from solid_edge_mcp.app import mcp, worker

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: object = "") -> None:
    results.append((name, bool(ok), str(detail)[:300]))
    print(("PASS " if ok else "FAIL ") + name, "" if ok else detail)


async def call(tool: str, **args):
    r = await mcp.call_tool(tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


async def main(part: str, template: str, close_draft: str | None, dim: dict) -> None:
    worker.start()
    if close_draft:
        def close(app):
            for i in range(1, app.Documents.Count + 1):
                d = app.Documents.Item(i)
                if d.Name == close_draft and not d.Path:
                    d.Close(False)
                    return True
            return False
        print("closed test draft:", await worker.run(close, retry_busy=False))

    out = await call("new_drawing", document=part)
    check("no template -> template list", out.get("needs_template") and out.get("templates"), out)
    out = await call("new_drawing", document=part, template=template)
    check("new_drawing created", out.get("created") is True, out)
    draft = out.get("document")
    print(json.dumps(out, indent=1))
    again = await call("new_drawing", document=part, template=template)
    check("second call finds the open draft", again.get("created") is False
          and again["existing_drawing"].get("document") == draft, again)

    views = await call("add_drawing_views", draft=draft)
    print(json.dumps(views, indent=1))
    check("4 views placed", set(views.get("views", {})) == {"top", "front", "right", "dimetric"}, views)
    check("all inside the free area", views.get("outside_area") == [], views.get("outside_area"))
    check("dimetric shaded", views.get("dimetric_shaded") is True, views.get("dimetric_shaded"))
    info = await call("get_draft_info", document=draft)
    sheet = next(s for s in info["sheets"] if s["name"] == views["sheet"])
    check("draft info shows 4 views", len(sheet["views"]) == 4, sheet["views"])
    try:
        await call("add_drawing_views", draft=draft)
        check("second add refused (views in the way)", False, "not refused")
    except ToolError as e:
        check("second add refused (views in the way)", "already has views" in str(e), e)

    dims = await call("add_drawing_dimensions", draft=draft, **dim)
    print(json.dumps(dims, indent=1))
    d = dims.get("dimensions", {})
    W, D, H = views["model_size_mm"]
    check("3 overall dimensions", set(d) == {"width", "height", "depth"}, dims)
    check("values = model size", all(abs(d[n]["value_mm"] - v) < 0.2 for n, v in
                                     (("width", W), ("height", H), ("depth", D)) if n in d), d)
    check("placed outside the views", all(x.get("placed_outside_view") for x in d.values()), d)
    if dim.get("style"):
        check("style applied", all(x.get("style") == dim["style"] for x in d.values()), d)
    if dim.get("text_scale"):
        check("text scale applied", all(abs((x.get("text_scale") or 0) - dim["text_scale"]) < 1e-6
                                        for x in d.values()), d)
    again = await call("add_drawing_dimensions", draft=draft, **dim)
    check("second call adds no duplicates", not again.get("dimensions") and len(again.get("skipped", {})) == 3, again)

    passed = sum(ok for _, ok, _ in results)
    print(f"\n{passed}/{len(results)} passed; draft left open for the user: {draft}")
    worker.stop()


if __name__ == "__main__":
    flags = sys.argv[1:]
    opt = {f: flags[flags.index(f) + 1] for f in ("--close-draft", "--dim-style", "--text-scale", "--round-off")
           if f in flags}
    pos = [a for i, a in enumerate(flags) if not a.startswith("--") and (i == 0 or flags[i - 1] not in opt)]
    dim = {k: v for k, v in (("style", opt.get("--dim-style")), ("round_off", opt.get("--round-off")),
                             ("text_scale", float(opt["--text-scale"]) if "--text-scale" in opt else None)) if v}
    asyncio.run(main(pos[0], pos[1], opt.get("--close-draft"), dim))
