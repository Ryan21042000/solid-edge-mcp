"""PartDocument.DeleteEntities([in,out] SAFEARRAY dispatch, [out] SAFEARRAY not deleted) on a merged oval body:
with [Body], [Model], [its features]. Then: Undo(n) after a half-failed feature delete (UndoTransactionCount)."""
from __future__ import annotations

import asyncio
import sys

import pythoncom

sys.path.insert(0, r"c:\RYAN\SE MCP\dev\explore")
from delete_body_spike2 import bodies, call, oval, server, tc_part_template, resolve_document, part  # noqa: E402
from delete_body_spike3 import body_feats  # noqa: E402


def delete_entities(d, objs):
    ole = d._oleobj_
    dispid = ole.GetIDsOfNames("DeleteEntities")
    vt = pythoncom
    argtypes = ((vt.VT_ARRAY | vt.VT_DISPATCH | vt.VT_BYREF, 3), (vt.VT_ARRAY | vt.VT_DISPATCH | vt.VT_BYREF, 2))
    return ole.InvokeTypes(dispid, 0, pythoncom.DISPATCH_METHOD, (vt.VT_EMPTY, 0), argtypes,
                           [o._oleobj_ for o in objs], None)


def try_de(app, doc, name, what):
    d = resolve_document(app, doc)
    m = part._model_named(d, name)
    objs = {"body": [m.Body], "model": [m], "features": body_feats(d, name)}[what]
    try:
        r = delete_entities(d, objs)
        res = f"returned {r!r}"[:200]
    except Exception as e:  # noqa: BLE001
        res = f"raised {e}"
    return res, name in [x.BodyName for x in part._design_models(d)]


def undo_test(app, doc, name):
    d = resolve_document(app, doc)
    n0 = d.UndoTransactionCount()
    feats = body_feats(d, name)
    for f in reversed(feats):
        f.Delete()
    n1 = d.UndoTransactionCount()
    vol_mid = round(part.body_volume(part._model_named(d, name).Body) * 1e9)
    d.Undo(n1 - n0)
    n2 = d.UndoTransactionCount()
    vol_after = round(part.body_volume(part._model_named(d, name).Body) * 1e9)
    return {"undo_count": [n0, n1, n2], "vol_mid": vol_mid, "vol_after_undo": vol_after}


async def main() -> None:
    r = await call("new_part", template=tc_part_template(), name="delete_spike8")
    doc = r["document"]
    for n, z in (("BODY", 0), ("MODEL", 200), ("FEATS", 400), ("UNDO", 600), ("KEEP", 800)):
        await oval(doc, n, z)
    w = server.worker.run
    start = await w(lambda app: bodies(app, doc))
    for n, what in (("BODY", "body"), ("MODEL", "model"), ("FEATS", "features")):
        res, left = await w(lambda app, n=n, what=what: try_de(app, doc, n, what))
        now = await w(lambda app: bodies(app, doc))
        print(f"{what}: {res}; body left={left}; vol {start[n]} -> {now.get(n)}; KEEP same={now['KEEP'] == start['KEEP']}")
    print("undo:", await w(lambda app: undo_test(app, doc, "UNDO")), "start vol", start["UNDO"])
    print("end", await w(lambda app: bodies(app, doc)))
    await w(lambda app: resolve_document(app, doc).Close(False))


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    finally:
        server.worker.stop()
