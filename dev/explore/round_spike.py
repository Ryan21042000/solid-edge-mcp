"""Spike: how Rounds.Add wants its edge sets. Works ONLY on a document under C:\\SE_MCP_Scratch.
Rounds the 4 edges parallel to Z with r=3 mm on the given scratch part."""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker, SolidEdgeError  # noqa: E402
from solid_edge_mcp.core.safety import DEFAULT_SCRATCH, is_under  # noqa: E402


def edges_parallel_z(body):
    out = []
    edges = body.Edges(1)  # igQueryAll
    for i in range(1, edges.Count + 1):
        e = edges.Item(i)
        try:
            s, t = e.GetEndPoints([0.0] * 3, [0.0] * 3)
        except Exception:  # noqa: BLE001
            continue
        d = [t[k] - s[k] for k in range(3)]
        n = sum(v * v for v in d) ** 0.5
        if n > 1e-9 and abs(d[2]) / n > 0.999:
            out.append((e, [round(v * 1000, 2) for v in s], [round(v * 1000, 2) for v in t]))
    return out


def spike(app):
    doc = app.ActiveDocument
    if not is_under(doc.FullName, str(DEFAULT_SCRATCH)):
        raise RuntimeError(f"Active doc is not a scratch doc: {doc.FullName}")
    model = doc.Models.Item(1)
    body = model.Body
    found = edges_parallel_z(body)
    log = {"doc": doc.FullName, "edges_parallel_z": [(s, t) for _, s, t in found],
           "volume_before": round(body.Volume * 1e9, 1)}
    edges = [e for e, _, _ in found]
    total_len = sum(abs(s[2] - t[2]) for _, s, t in found)
    r = 0.003
    log["expected_removed_mm3"] = round((9 - 3.14159265 * 9 / 4) * total_len, 3)  # (r^2 - pi r^2/4) * L, mm
    # Variant B: one edge per set, one radius per set
    try:
        feat = model.Rounds.Add(len(edges), edges, [r] * len(edges))
        log["variant_B"] = {"ok": True, "type": type(feat).__name__}
    except Exception as e:  # noqa: BLE001
        log["variant_B"] = {"ok": False, "error": repr(e)}
    log["volume_after"] = round(model.Body.Volume * 1e9, 3)
    log["removed_mm3"] = round(log["volume_before"] - log["volume_after"], 3)
    return log


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(spike, retry_busy=False).result(), indent=2))
    except SolidEdgeError as e:
        print("COM error:", json.dumps(e.to_dict(), indent=2))
    finally:
        w.stop()
