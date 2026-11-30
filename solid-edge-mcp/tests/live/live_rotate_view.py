"""rotate_view live test through the real tool path, on the newest scratch part.
Camera only: checks direction, center, and that geometry is unchanged. Restores the starting camera at the end.
Usage: .venv\\Scripts\\python.exe tests\\live\\live_rotate_view.py"""
from __future__ import annotations

import asyncio
import json
import math
import sys
from pathlib import Path


from solid_edge_mcp import server  # noqa: E402

results: list[tuple[str, bool, str]] = []


async def call(_tool: str, **args):
    r = await server.mcp.call_tool(_tool, args)
    for c in r.content:
        if getattr(c, "type", "") == "text":
            try:
                return json.loads(c.text)
            except json.JSONDecodeError:
                pass
    return None


def check(label: str, ok: bool, detail: str = "") -> None:
    results.append((label, ok, detail))


def close(a, b, tol=1e-3) -> bool:
    return all(abs(x - y) < tol for x, y in zip(a, b))


async def main() -> None:
    s = await call("get_session_info")
    parts = [d["full_path"] for d in s["documents"] if d["in_scratch_folder"] and d["full_path"].endswith(".par")]
    doc = parts[-1]
    print("doc:", doc)
    bodies0 = await call("list_bodies", document=doc)

    # 1. top view, model +90 about Z: camera up goes from +Y to +X (model turns CCW on screen)
    r = await call("rotate_view", document=doc, angle_deg=90, axis="z", start_view="top", fit=False)
    up = r["camera_after"][6:9]
    check("top + 90 about z: screen-up becomes model +X", close(up, [1, 0, 0]), f"up={up}")
    start = r["camera_before"]

    # 2. iso, 45 about screen_up: eye stays the same distance from the center, up unchanged
    r = await call("rotate_view", document=doc, angle_deg=45, axis="screen_up", start_view="iso", fit=False)
    iso = await call("rotate_view", document=doc, angle_deg=0, axis="z", start_view="iso", fit=False,
                     capture=False)
    c = [v / 1000 for v in r["center_mm"]]
    e0, e1 = iso["camera_after"][0:3], r["camera_after"][0:3]
    d0, d1 = math.dist(e0, c), math.dist(e1, c)
    check("orbit keeps eye distance to body center", abs(d0 - d1) < 1e-3, f"{d0:.4f} vs {d1:.4f}")
    ax = r["axis_vector"]

    def perp(v):  # component perpendicular to the orbit axis (the eye moves on a cone around it)
        k = sum(a * b for a, b in zip(v, ax))
        return [a - k * b for a, b in zip(v, ax)]
    v0 = perp([a - b for a, b in zip(e0, c)])
    v1 = perp([a - b for a, b in zip(e1, c)])
    ang = math.degrees(math.acos(sum(a * b for a, b in zip(v0, v1)) / (math.hypot(*v0) * math.hypot(*v1))))
    check("eye swung 45 deg around the center", abs(ang - 45) < 0.05, f"{ang:.3f} deg")
    check("center is the center of all bodies", r["center_from"] == "center of all bodies", str(r["center_mm"]))

    # 3. screen_right 30 with capture
    r = await call("rotate_view", document=doc, angle_deg=30, axis="screen_right", fit=True)
    check("screen_right 30 + screenshot", r is not None and Path(r["image_path"]).exists(), r and r["image_path"])

    # 4. geometry untouched
    bodies1 = await call("list_bodies", document=doc)
    vol = lambda b: {x["name"]: x["volume_mm3"] for x in b["design_bodies"]}  # noqa: E731
    check("geometry unchanged", vol(bodies0) == vol(bodies1), json.dumps(vol(bodies1)))

    # 5. restore the starting camera (via SetCamera on the worker)
    def restore(app):
        from solid_edge_mcp.se.session import resolve_document
        v = resolve_document(app, doc).Windows.Item(1).View
        cam = list(v.GetCamera())
        v.SetCamera(*start, *cam[9:])
        return True
    await server.worker.run(restore, retry_busy=False)


if __name__ == "__main__":
    server.worker.start()
    try:
        asyncio.run(main())
    except Exception as e:  # noqa: BLE001
        results.append(("test run completed", False, f"{type(e).__name__}: {e}"))
    finally:
        server.worker.stop()
        print("\n=== RESULTS")
        for label, ok, detail in results:
            print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {detail}" if detail else ""))
        print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed")
