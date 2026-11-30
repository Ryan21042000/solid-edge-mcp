"""Spike: does the build_steps status text survive Solid Edge's own status updates? Reads StatusBar after each
step-like action and after a short build. New scratch part, closed at the end."""
import asyncio
import json

from solid_edge_mcp import server

T = r"C:\Solid Edge 2026\Template\Company\CompanyPart.par"


async def call(tool, **a):
    r = await server.mcp.call_tool(tool, a)
    return json.loads(next(c.text for c in r.content if c.type == "text"))


async def sb():
    return await server.worker.run(lambda app: app.StatusBar)


async def main():
    doc = (await call("new_part", template=T, name="statusbar_test"))["document"]
    await server.worker.run(lambda app: setattr(app, "StatusBar", "SE MCP build: step 1/2: add_body A"))
    print("set ->", repr(await sb()))
    await call("add_body", document=doc, name="A")
    print("after add_body ->", repr(await sb()))
    await call("build_steps", document=doc, check=False, steps=[
        {"tool": "add_panel", "x_mm": 0, "y_mm": 0, "z_mm": 0, "width_mm": 100, "depth_mm": 50, "height_mm": 20}])
    print("after build_steps ->", repr(await sb()))
    await asyncio.sleep(2)
    print("2 s later ->", repr(await sb()))
    await call("close_scratch", document=doc, save=False)
    print("after close ->", repr(await sb()))


server.worker.start()
try:
    asyncio.run(main())
finally:
    server.worker.stop()
