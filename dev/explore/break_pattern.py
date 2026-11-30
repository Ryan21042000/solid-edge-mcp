"""Scratch-only: BREAK pattern features (PartDocument.Break) so pattern copies become independent bodies
(user 2026-11-29: "need to break Pattern command in order to avoid errors"). NEVER Recompute.
Run: .venv\\Scripts\\python.exe explore\\break_pattern.py <doc> "Pattern 1" ["Pattern 2" ...]"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from solid_edge_mcp.se import design  # noqa: E402
from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.safety import quiet_alerts, require_no_teamcenter_mode, require_scratch  # noqa: E402
from solid_edge_mcp.core.util import safe  # noqa: E402

DOC, NAMES = sys.argv[1], sys.argv[2:]


def run(app):
    require_no_teamcenter_mode(app)
    doc = next(d for d in app.Documents if d.FullName.lower() == DOC.lower())
    require_scratch(app, doc, action="modify", tool="break_pattern")
    feats = {safe(lambda: f.EdgebarName) or safe(lambda: f.Name): f for f in doc.DesignEdgebarFeatures}
    out = {"before": {k: v for k, v in design._all_boxes(doc).items() if k.startswith("DOOR")}}
    targets = []
    for i in range(1, doc.Models.Count + 1):         # the real Pattern objects (edge bar items are generic)
        pats = safe(lambda: doc.Models.Item(i).Patterns)
        for j in range(1, (safe(lambda: pats.Count, 0) or 0) + 1):
            p = pats.Item(j)
            labels = {str(safe(lambda: p.Name) or "").replace("_", " "), str(safe(lambda: p.EdgebarName) or "")}
            out.setdefault("patterns_seen", []).append(sorted(labels))
            if labels & set(NAMES) and all(safe(lambda: p.Name) != safe(lambda: t.Name) for t in targets):
                targets.append(p)
    out["found"] = [safe(lambda: t.Name) for t in targets]
    if not targets:
        targets = [feats[n] for n in NAMES if n in feats]
    try:
        with quiet_alerts(app):
            r = doc.Break(len(targets), targets)
        out["break_result"] = repr(r)[:200]
    except Exception as e:  # noqa: BLE001
        out["break_error"] = repr(e)[:300]
    feats2 = [safe(lambda: f.EdgebarName) or safe(lambda: f.Name) for f in doc.DesignEdgebarFeatures]
    out["patterns_left"] = [n for n in feats2 if n and "Pattern" in n]
    out["after"] = {k: v for k, v in design._all_boxes(doc).items() if k.startswith("DOOR")}
    with quiet_alerts(app):
        doc.Save()
    return out


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run, retry_busy=False).result(), indent=1, default=str))
    finally:
        w.stop()
