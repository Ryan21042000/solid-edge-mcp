"""READ-ONLY: list the features of an open scratch part with type and status (which step threw?).
Usage: python explore/feature_status_probe.py <full path of an open document>"""
from __future__ import annotations

import json
import sys
from pathlib import Path


from solid_edge_mcp.core.com_worker import ComWorker  # noqa: E402
from solid_edge_mcp.core.util import items, safe  # noqa: E402

DOC = sys.argv[1]
STATUS = {1216476310: "OK", 1216476311: "FAILED", 1216476312: "WARNED", 1216476313: "SUPPRESSED",
          1216476314: "ROLLED_BACK"}


def run(app):
    doc = next(d for d in items(app.Documents) if d.FullName.lower() == DOC.lower())
    out = []
    for f in items(doc.DesignEdgebarFeatures):
        st = safe(lambda: f.Status)
        code = st[0] if isinstance(st, tuple) else st
        out.append({"name": safe(lambda: f.Name), "type": safe(lambda: f.Type), "status": STATUS.get(code, code),
                    "desc": st[1] if isinstance(st, tuple) else None})
    return out


if __name__ == "__main__":
    w = ComWorker()
    w.start()
    try:
        print(json.dumps(w.submit(run).result(), indent=0, default=str))
    finally:
        w.stop()
