import asyncio, json
from solid_edge_mcp import server
async def main():
    r = await server.mcp.call_tool("add_panels", {"document": "Part4", "panels": [
        {"name": "G", "x": -150, "y": 1550, "z": -50, "width": 50, "depth": 100, "height": 100},
        {"name": "H", "x": -300, "y": 1550, "z": -50, "width": 50, "depth": 100, "height": 100}]})
    print(r.content[-1].text[:200])
server.worker.start()
try: asyncio.run(main())
finally: server.worker.stop()
