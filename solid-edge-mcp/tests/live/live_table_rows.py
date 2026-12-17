"""Live: set_table_cells delete_rows on a NEW unsaved test draft of an open SAVED part (closed unsaved after); the
undo helper (_restore_row) puts a deleted row back in place with its text. Other open drawings only compared.
Usage: .venv\\Scripts\\python.exe tests\\live\\live_table_rows.py <part name>"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from live_drawing_edit import _doc, call, check, make_draft, other_drafts, results
from solid_edge_mcp import server  # noqa: F401
from solid_edge_mcp.app import worker
from solid_edge_mcp.core.util import items, safe
from solid_edge_mcp.se import draft_sheets as DS


def texts(app, draft, ti):
    t = list(items(_doc(app, Path(draft).name).Tables))[ti - 1]
    return [safe(lambda: t.Cell(r, 1).value) for r in range(1, int(t.Rows.Count) + 1)]


async def main(part: str) -> None:
    worker.start()
    before = await worker.run(lambda app: other_drafts(app, None))
    draft = await worker.run(lambda app: make_draft(app, part), retry_busy=False)
    try:
        sizes = await worker.run(lambda app: [(i, int(t.Rows.Count)) for i, t in
                                              enumerate(items(_doc(app, Path(draft).name).Tables), 1)])
        ti, n = max(sizes, key=lambda x: x[1])
        print("table", ti, "rows", n)
        await call("set_table_cells", draft=draft, table=ti,
                   cells=[{"row": r, "col": 1, "value": f"ROW {r}"} for r in range(1, n + 1)])
        r = await call("set_table_cells", draft=draft, table=ti, delete_rows=[n, 2])
        left = await worker.run(lambda app: texts(app, draft, ti))
        want = [f"ROW {k}" for k in range(1, n + 1) if k not in (2, n)]
        check("rows 2 and last deleted", left == want and r["rows"] == n - 2, {"left": left, "result": r})
        check("rows_deleted reports their text", [d["row"] for d in r["rows_deleted"]] == [2, n]
              and r["rows_deleted"][0]["text"][:1] == ["ROW 2"], r["rows_deleted"])
        for bad, msg in (([1, 1], "twice"), ([99], "outside"), (list(range(1, n - 1)), "at least one row")):
            try:
                await call("set_table_cells", draft=draft, table=ti, delete_rows=bad)
                check(f"refused {bad}", False, "not refused")
            except Exception as e:  # noqa: BLE001
                check(f"refused {msg}", msg in str(e), e)
        after_refusals = await worker.run(lambda app: texts(app, draft, ti))
        check("refusals changed nothing", after_refusals == want, after_refusals)

        def undo(app):
            t = list(items(_doc(app, Path(draft).name).Tables))[ti - 1]
            cols = int(t.Columns.Count)
            keep = [safe(lambda: t.Cell(2, k).value) for k in range(1, cols + 1)]
            t.Rows.Item(2).Delete()
            DS._restore_row(t, 2, keep)
            last = int(t.Rows.Count)
            keep2 = [safe(lambda: t.Cell(last, k).value) for k in range(1, cols + 1)]
            t.Rows.Item(last).Delete()
            DS._restore_row(t, last, keep2)
            return [safe(lambda: t.Cell(r, 1).value) for r in range(1, int(t.Rows.Count) + 1)]
        back = await worker.run(undo, retry_busy=False)
        check("restore puts rows back in place (middle + last)", back == want, back)
    finally:
        after = await worker.run(lambda app: other_drafts(app, Path(draft).name))
        check("other open drawings unchanged", after == {k: v for k, v in before.items() if k != Path(draft).name},
              {"before": before, "after": after})
        print("cleanup:", await worker.run(lambda app: _doc(app, Path(draft).name).Close(False) or "closed unsaved",
                                           retry_busy=False))
        print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed")
        for name, ok, d in results:
            if not ok:
                print("  FAIL", name, d)
        worker.stop()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
