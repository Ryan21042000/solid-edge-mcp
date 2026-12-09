"""Spike 2026-12-09: open a Teamcenter file by item ID / revision (approach A, user OK'd: "just open it and nothing
else"). The ONLY SolidEdgeTCE methods touched here (read / download-read-only):
  GetTeamCenterMode, GetPDMCachePath, DoesTeamCenterFileExists, GetListOfFilesFromTeamcenterServer,
  DownladDocumentsFromServerWithOptions(vbReadOnly=True), then Documents.Open(<path the download reports>) [step
  "open"; never an existing cache copy - user 2026-12-09: "don't use cache, it can be deleted anytime"]
Never: check-in / check-out / revise / save / delete / workflow / SetTeamCenterMode.
Usage: solid-edge-mcp\\.venv\\Scripts\\python.exe dev\\explore\\tc_open_probe.py <step> <item> <rev> [file]
  step = query | open"""
from __future__ import annotations

import asyncio
import os
import sys
import time

from solid_edge_mcp.app import worker


def raw(e: Exception) -> str:
    args = getattr(e, "args", ())
    return f"{type(e).__name__} {args!r:.600}"


def try_call(label: str, fn):
    t0 = time.perf_counter()
    try:
        r = fn()
        print(f"{label}: OK ({time.perf_counter() - t0:.2f} s) -> {r!r:.1500}")
        return r
    except Exception as e:  # noqa: BLE001
        print(f"{label}: ERROR ({time.perf_counter() - t0:.2f} s) {raw(e)}")
        return None


def _flatten(v):
    if isinstance(v, (list, tuple)):
        for x in v:
            yield from _flatten(x)
    elif v is not None and not isinstance(v, (bool, int)):
        yield v


def job(step: str, item: str, rev: str, fname: str):
    def _f(app):
        print("caption:", app.Caption)
        tce = app.SolidEdgeTCE
        print("tce type:", type(tce))
        if step == "latest":
            # Only DoesTeamCenterFileExists (safe). NEVER GetAllRevisions: it crashed SE 2026-12-09 (heap 0xc0000374).
            found = []
            for seq in ([str(n) for n in range(1, 30)], [chr(c) for c in range(ord("A"), ord("Z") + 1)]):
                misses = 0
                for r in seq:
                    ok = try_call(f"exists {item}/{r}", lambda r=r: tce.DoesTeamCenterFileExists(item, r))
                    if ok:
                        found.append(r)
                        misses = 0
                    else:
                        misses += 1
                        if misses >= 2:
                            break
            print("revisions found:", found)
            return
        if step == "query":
            try_call("GetTeamCenterMode", lambda: tce.GetTeamCenterMode())
            try_call("GetPDMCachePath", lambda: tce.GetPDMCachePath())
            try_call("DoesTeamCenterFileExists", lambda: tce.DoesTeamCenterFileExists(item, rev))
            try_call("GetListOfFilesFromTeamcenterServer",
                     lambda: tce.GetListOfFilesFromTeamcenterServer(item, rev))
        elif step == "open":
            # User rule: never rely on an existing cache copy. Always fetch fresh from Teamcenter and open the
            # file the DOWNLOAD reports (no path built from the cache folder).
            # vbReadOnly=True, vbAllLevel=False, dwDownloadOption=SEECDownloadTopLevel(2); list seeded (in/out)
            t0 = time.time()
            r = try_call("DownladDocumentsFromServerWithOptions",
                         lambda: tce.DownladDocumentsFromServerWithOptions(
                             item, rev, fname, "Latest Working", "", True, False, 2, []))
            files = [str(x) for x in _flatten(r)] if r is not None else []
            print("download reported:", files)
            paths = [f for f in files if f.lower().endswith(fname.lower())]
            if paths:
                path = paths[0]
            else:
                # The list comes back None (seen 2026-12-09): take the download folder Teamcenter reports and
                # accept the file ONLY if this download just wrote it (fresh copy, never an old one).
                cache = tce.GetPDMCachePath()
                cache = cache[0] if isinstance(cache, tuple) else cache
                path = os.path.join(cache, fname)
                if not os.path.isfile(path):
                    print("not found after download:", path)
                    return
                # An up-to-date file is NOT rewritten (seen 2026-12-09), but Teamcenter always refreshes its
                # metadata sidecar <file>.xml when the download checks the file against the server.
                meta = path + ".xml"
                stamp = os.path.getmtime(meta) if os.path.isfile(meta) else 0.0
                print(f"metadata stamp - download start = {stamp - t0:+.1f} s")
                if stamp < t0 - 2:
                    print("Teamcenter did NOT confirm this copy in this download: not opening")
                    return
            # Read-only open = SE's "open 3D file as read-only" setting (global 89; 90 = draft), set only around
            # the Open call and always restored.
            key = 90 if fname.lower().endswith(".dft") else 89
            old = app.GetGlobalParameter(key, None)
            print(f"global {key} before:", old)
            try:
                app.SetGlobalParameter(key, True)
                doc = try_call("Documents.Open", lambda: app.Documents.Open(path))
            finally:
                app.SetGlobalParameter(key, old)
                print(f"global {key} restored:", app.GetGlobalParameter(key, None))
            if doc is not None:
                print("opened:", doc.Name, "| FullName:", doc.FullName, "| ReadOnly:", doc.ReadOnly)
    return _f


async def main() -> None:
    step, item, rev = sys.argv[1], sys.argv[2], sys.argv[3]
    fname = sys.argv[4] if len(sys.argv) > 4 else f"{item}.par"
    worker.start()
    try:
        await worker.run(job(step, item, rev, fname), retry_busy=False)
    finally:
        worker.stop()


if __name__ == "__main__":
    asyncio.run(main())
