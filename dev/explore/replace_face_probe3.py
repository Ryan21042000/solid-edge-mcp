import asyncio, json, sys
from solid_edge_mcp import server
async def call(tool, **a):
    r = await server.mcp.call_tool(tool, a)
    return json.loads([c.text for c in r.content if getattr(c, "type", "") == "text"][-1])
async def main():
    for args in json.loads(sys.argv[1]):
        try:
            o = await call("replace_face", document=sys.argv[2] if len(sys.argv) > 2 else "Part4", **args)
            print(json.dumps({k: o.get(k) for k in ("check", "face_count", "before", "after", "volume_change_mm3", "note")}), flush=True)
        except Exception as e:
            print("ERR", str(e)[:300], flush=True)
server.worker.start()
try: asyncio.run(main())
finally: server.worker.stop()
