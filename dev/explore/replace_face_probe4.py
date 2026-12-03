"""Which zero-move trigger applies a pending ReplaceFace? E's -x face -> right plane at x=-100 (Part4)."""
import asyncio, json
from solid_edge_mcp import server
from solid_edge_mcp.core.safety import quiet_alerts
from solid_edge_mcp.core.util import safe
from solid_edge_mcp.se import part
from solid_edge_mcp.se.design import _faces, _faces_at

def rng(d, n):
    m = part._model_named(d, n); a, b = part.body_range(m.Body)
    return [round(v * 1000, 2) for v in list(a) + list(b)]

def zero(m, fc):
    m.SyncLinearMove(1, [fc], 0, 1, None, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, None, 0.0, False, False)

def run(trigger):
    def j(app):
        d = next(x for x in app.Documents if x.Name == "Part4"); d.SuspendLiveRules(True)
        with quiet_alerts(app):
            m = part._model_named(d, "E")
            f = _faces_at(m, 0, 0.0)
            out = {"faces": len(f), "before": rng(d, "E")}
            pl, _ = part.resolve_plane(d, "right", -100.0)
            out["plane_x"] = safe(lambda: [round(v * 1000, 2) for v in pl.GetRootPoint([0.0] * 3)] if hasattr(pl, "GetRootPoint") else None)
            out["normal"] = safe(lambda: list(pl.GetNormal([0.0] * 3)))
            m.ReplaceFaces.Add(f[0], pl)
            m = part._model_named(d, "E")
            if trigger == "opposite":
                zero(m, _faces_at(m, 0, 400.0)[0])
            elif trigger == "top":
                zero(m, _faces_at(m, 2, 18.0)[0])
            elif trigger == "other_body":
                t = part._model_named(d, "T"); zero(t, _faces_at(t, 2, 318.0)[0])
            out["after"] = rng(d, "E")
            out["pending"] = part._model_named(d, "E").ReplaceFaces.Count
            return out
    return asyncio.run(server.worker.run(j))

server.worker.start()
try:
    for t in ("top", "other_body", "opposite"):
        try: print(t, json.dumps(run(t)), flush=True)
        except Exception as e: print(t, "ERR", repr(e)[:200], flush=True)
finally:
    server.worker.stop()
