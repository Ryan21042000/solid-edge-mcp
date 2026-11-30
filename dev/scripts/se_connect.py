"""Phase 1 connection spike. Read-only.

1. Attach to the running Solid Edge, print version and open documents with Teamcenter hints.
2. Prove the COM worker pattern: many concurrent async calls, all executed on ONE STA
   thread, while the asyncio loop keeps running.
3. Show raw COM error reporting (HRESULT + message) using a deliberately bad index.
4. Out-param probe (read-only): Body.GetRange and Model.GetPhysicalProperties (stored values,
   no compute) on the first part document, checking Dirty before/after to prove nothing changed.

Run:  .venv\\Scripts\\python.exe se_connect.py
"""
from __future__ import annotations

import asyncio
import json
import threading
import time

from solid_edge_mcp.core.com_worker import ComWorker, SolidEdgeError
from solid_edge_mcp.se.session import session_info


def print_session(info: dict) -> None:
    print(f"Solid Edge {info['version']}")
    print(f"Caption: {info['caption']}")
    print(f"{info['document_count']} open document(s):")
    for d in info["documents"]:
        tc = d["teamcenter"]
        flag = "TEAMCENTER" if tc["managed"] else "local"
        print(f"  {'*' if d['active'] else ' '} [{d['type']:<10}] {d['name']}")
        print(f"      path:   {d['full_path']}")
        print(f"      {flag}; read_only={d['read_only']} dirty={d['dirty']} status={d['status']}")
        for r in tc["reasons"]:
            print(f"        - {r}")


async def concurrency_proof(worker: ComWorker) -> None:
    ticks = 0
    stop = asyncio.Event()

    async def ticker() -> None:
        nonlocal ticks
        while not stop.is_set():
            ticks += 1
            await asyncio.sleep(0.005)

    def job(n: int):
        def _f(app):
            return {"n": n, "thread": threading.get_ident(), "docs": app.Documents.Count,
                    "version": app.Version}
        return _f

    t = asyncio.create_task(ticker())
    t0 = time.perf_counter()
    results = await asyncio.gather(*(worker.run(job(i)) for i in range(20)))
    elapsed = time.perf_counter() - t0
    stop.set()
    await t

    threads = {r["thread"] for r in results}
    print(f"20 concurrent async jobs finished in {elapsed*1000:.0f} ms")
    print(f"  main thread id  : {threading.get_ident()}")
    print(f"  worker thread id: {worker.thread_id}")
    print(f"  thread ids used by jobs: {threads}  -> single STA thread: {threads == {worker.thread_id}}")
    print(f"  event loop ticks while waiting: {ticks}  -> loop not blocked: {ticks > 0}")


def bad_index(app):
    return app.Documents.Item(999).Name


def _mm(seq) -> list[float]:
    return [round(v * 1000, 3) for v in seq]


def assembly_probe(asm) -> dict:
    """Read-only. [out] scalars (GetTransform) and seeded [in,out] arrays (GetRangeBox)."""
    out: dict = {"document": asm.Name, "dirty_before": bool(asm.Dirty)}
    occs = asm.Occurrences
    out["occurrence_count"] = occs.Count
    samples = []
    part_doc = None
    for i in range(1, min(occs.Count, 5) + 1):
        occ = occs.Item(i)
        s: dict = {"name": occ.Name, "file": occ.OccurrenceFileName,
                   "subassembly": bool(occ.Subassembly), "quantity": occ.Quantity}
        try:
            t = occ.GetTransform()  # 6 pure [out] R8, no args
            s["GetTransform"] = {"raw_len": len(t), "origin_mm": _mm(t[:3]),
                                 "angles_deg": [round(a * 57.29577951308232, 3) for a in t[3:]]}
        except Exception as e:  # noqa: BLE001
            s["GetTransform_error"] = repr(e)
        try:
            mn, mx = occ.GetRangeBox([0.0] * 3, [0.0] * 3)  # [in,out] SAFEARRAY(R8)
            s["GetRangeBox_size_mm"] = [round((b - a) * 1000, 3) for a, b in zip(mn, mx)]
        except Exception as e:  # noqa: BLE001
            s["GetRangeBox_error"] = repr(e)
        samples.append(s)
        if part_doc is None and not occ.Subassembly:
            try:
                d = occ.OccurrenceDocument
                if d is not None and d.Type in (1, 8):
                    part_doc = d
            except Exception:  # noqa: BLE001
                pass
    out["occurrences_sample"] = samples
    if part_doc is not None:
        out["part_via_occurrence"] = part_probe(part_doc)
    out["dirty_after"] = bool(asm.Dirty)
    return out


def outparam_probe(app) -> dict:
    """Read-only. Probes the first part doc, or else the first assembly; nothing computes or saves."""
    docs = app.Documents
    part = asm = None
    for i in range(1, docs.Count + 1):
        d = docs.Item(i)
        if d.Type in (1, 8) and part is None:  # part / sync part
            part = d
        elif d.Type in (3, 10) and asm is None:  # assembly / sync assembly
            asm = d
    if part is not None:
        return part_probe(part)
    if asm is not None:
        return assembly_probe(asm)
    return {"skipped": "no part or assembly document open"}


def part_probe(part) -> dict:
    out: dict = {"document": part.Name, "dirty_before": bool(part.Dirty)}
    out["models_count"] = part.Models.Count
    if part.Models.Count == 0:
        out["skipped"] = "part has no model body"
        return out
    model = part.Models.Item(1)

    # [in,out] SAFEARRAY(R8): seed arrays required
    try:
        r = model.Body.GetRange([0.0] * 3, [0.0] * 3)
        mn, mx = r
        out["GetRange"] = {
            "raw_return_type": type(r).__name__,
            "min_mm": [round(v * 1000, 3) for v in mn],
            "max_mm": [round(v * 1000, 3) for v in mx],
            "size_mm": [round((b - a) * 1000, 3) for a, b in zip(mn, mx)],
        }
    except Exception as e:  # noqa: BLE001
        out["GetRange_error"] = repr(e)

    # Mixed [out] scalars + [in,out] arrays; reads STORED values only
    try:
        r = model.GetPhysicalProperties(
            CenterOfGravity=[0.0] * 3, CenterOfVolume=[0.0] * 3,
            GlobalMomentsOfInteria=[0.0] * 6, PrincipalMomentsOfInteria=[0.0] * 3,
            PrincipalAxes=[0.0] * 9, RadiiOfGyration=[0.0] * 3,
        )
        (status, density, accuracy, volume, area, mass, cog, cov,
         gmoi, pmoi, paxes, rgyr, rel_acc) = r
        out["GetPhysicalProperties"] = {
            "raw_tuple_len": len(r),
            "status": status, "density_kg_m3": density, "accuracy": accuracy,
            "volume_mm3": round(volume * 1e9, 1), "area_mm2": round(area * 1e6, 1),
            "mass_kg": round(mass, 4),
            "center_of_gravity_mm": [round(v * 1000, 3) for v in cog],
            "array_lengths": {"cog": len(cog), "cov": len(cov), "global_moi": len(gmoi),
                              "principal_moi": len(pmoi), "principal_axes": len(paxes),
                              "radii": len(rgyr)},
        }
    except Exception as e:  # noqa: BLE001
        out["GetPhysicalProperties_error"] = repr(e)

    out["dirty_after"] = bool(part.Dirty)
    out["unchanged"] = out["dirty_before"] == out["dirty_after"]
    return out


async def main() -> None:
    worker = ComWorker()
    worker.start()
    try:
        print("=== 1. Session ===")
        try:
            print_session(await worker.run(session_info))
        except SolidEdgeError as e:
            print("Could not attach:", json.dumps(e.to_dict(), indent=2))
            return

        print("\n=== 2. Worker-thread pattern from asyncio ===")
        await concurrency_proof(worker)

        print("\n=== 3. Raw COM error reporting (Documents.Item(999)) ===")
        try:
            await worker.run(bad_index)
        except SolidEdgeError as e:
            print(json.dumps(e.to_dict(), indent=2))

        print("\n=== 4. Out-param probe (read-only) ===")
        print(json.dumps(await worker.run(outparam_probe), indent=2))
    finally:
        worker.stop()


if __name__ == "__main__":
    asyncio.run(main())
