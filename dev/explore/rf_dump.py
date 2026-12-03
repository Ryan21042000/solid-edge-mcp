import asyncio, sys
from solid_edge_mcp import server
from solid_edge_mcp.se import part
from solid_edge_mcp.se.design import _faces
def j(app):
    d = next(x for x in app.Documents if x.Name == "Part4"); m = part._model_named(d, sys.argv[1])
    return [[round(v * 1000, 3) for v in list(a) + list(b)] for a, b in (fc.GetRange([0.0]*3, [0.0]*3) for fc in _faces(m))]
server.worker.start()
try:
    for r in asyncio.run(server.worker.run(j)): print(r)
finally: server.worker.stop()
