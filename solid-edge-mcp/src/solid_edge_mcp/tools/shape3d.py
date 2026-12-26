"""3D files and exact shapes: open_3d_file, recreate_shape, spline_surface."""
from __future__ import annotations

import asyncio
import time
from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

from .batch import build_steps
from ..app import WRITE, _require_type, _run, _scratch_doc, _write, mcp
from ..core.safety import quiet_alerts
from ..core.util import safe
from ..se import design, import3d, mesh_copy, mesh_faces, mesh_grid, part, shape_copy, shape_read, spline_surface as se_spline
from ..se.session import PART_TYPES, resolve_document


@mcp.tool(annotations=WRITE)
async def open_3d_file(path: str, template: str, units: str | None = None) -> dict:
    """Open a 3D FILE (STEP, SolidWorks .sldprt; also what else Solid Edge can translate: Parasolid, IGES, ...) as a new part
    with real solid bodies; a mesh (.stl, .obj) as mesh bodies, one per separate piece. The original file is only copied, never changed; the new part is not saved. template: a part
    template (.par) as for new_part.
    units: only for a mesh, whose file has none: what its numbers mean, mm | cm | m | in | ft. Look at `size` in the answer and
    open it again with units when the size is not the real one.
    To get native, editable geometry: new_part, then recreate_shape(document=<new part>, source_document=<this part>).
    Returns document, bodies (names, sizes, positions). The file's own axes stay: SolidWorks files are often Y-up."""
    return await _write(lambda app: import3d.open_3d_file(app, path, template, units), "open_3d_file",
                        {"path": path, "template": template, "units": units})


@mcp.tool(annotations=WRITE)
async def spline_surface(document: str, order_u: int, order_v: int, count_u: int, count_v: int, poles: list[list[float]],
                         knots_u: list[float], knots_v: list[float], weights: list[float] | None = None,
                         extend: float = 0.0, units: str = "mm") -> dict:
    """SURFACING: an EXACT free-form surface from its B-spline numbers (as in a STEP file or read_shape's steps file).
    order = degree + 1; count_u x count_v poles [x, y, z], u running fastest (index j * count_u + i); knots: count + order
    values; weights only for a rational surface (poles are the real points, not multiplied by them).
    extend: the surface runs on past all four sides by this length, so that it crosses a body completely.
    Returns surface_id for cut_with_surface / surfaces_to_solid."""
    f = design._factor(units)
    s = {"ou": order_u, "ov": order_v, "nu": count_u, "nv": count_v, "ku": [float(k) for k in knots_u],
         "kv": [float(k) for k in knots_v], "poles": [[float(c) * f for c in p] for p in poles],
         "w": [float(w) for w in weights] if weights else None}

    def job(app: Any) -> dict:
        doc = _scratch_doc(app, document)
        with quiet_alerts(app):
            return {"document": doc.FullName, **se_spline.spline_surface(doc, s, extend * f)}
    return await _write(job, "spline_surface", {"document": document, "poles": len(poles), "extend": extend, "units": units})


TIME_LIMIT = 180.0      # s: no new body is started after that


async def _build(document: str, plan: dict, name: str) -> str | None:
    """Run a plan; None = built, else what went wrong."""
    steps = list(plan["steps"])
    for r in plan["rounds"]:
        steps.append({"tool": "add_round", "body": name, "radius": r["radius"], "near": r["near"], "dry_run": False})
    try:
        out = await build_steps(document, steps=steps, units="mm", check=False)
    except (ToolError, ValueError, RuntimeError) as e:
        return f"the steps could not run: {e}"[:300]
    if out.get("problems"):
        return "; ".join(out["problems"])[:300]
    if out["failed"]:
        bad = next(s for s in out["steps"] if not s["ok"])
        return f"step {bad['n']} ({bad['tool']}): {bad['error']}"[:300]
    return None


@mcp.tool(annotations=WRITE)
async def recreate_shape(document: str, source_document: str, bodies: list[str] | None = None,
                         names: list[str] | None = None, exact_copy: bool = True, units: str = "mm") -> dict:
    """MODEL THE EXACT SHAPE of bodies from ANOTHER open part (e.g. one opened with open_3d_file) in the part `document`:
    reads every face, rebuilds the body with native features (sketches, extrudes, cuts, holes, revolves, bends, rounds, cuts
    along free-form surfaces), then compares the result with the original, surface by surface.
    `document` must be the ACTIVE part (new_part makes it active; make it after opening the source). bodies: names in the
    source (default all design bodies, or the construction bodies when there are no others; 2-30 s each, a call stops after about 3 minutes and lists the rest in not_done_yet); names: what to call them here.
    A MESH body (triangles: Blender, a scan) becomes real geometry too: native features where the piece is sawn, turned or
    drilled ("as": "native features"), else smooth surfaces through its corners; max_distance = how far a corner of the mesh is from the new
    body; "partly rebuilt" = `missing` tells what still has to be cut or added by hand (often the neighbour's body: subtract).
    A body too sculpted to rebuild, or whose rebuild isn't identical, is copied exactly instead (same shape, one plain body
    without sketches); exact_copy=false leaves it out.
    Returns per body: result "rebuilt" (identical, max_difference) | "copied exactly" + why | "not made" + why, the number of
    steps, leftover_bodies if a helper could not be removed. Bodies land at their original place. The source part is not
    changed."""
    f = design._factor(units)

    def start(app: Any) -> tuple[str, list[str]]:
        doc, src = _scratch_doc(app, document), resolve_document(app, source_document)
        for d in (doc, src):
            _require_type(d, PART_TYPES, "recreate_shape works on parts")
        if doc.FullName == src.FullName:
            raise ValueError("source_document must be another part than document. Inside one part: read_shape + build_steps.")
        have = [m.BodyName for m in part._design_models(src)]
        more = [n for n in (safe(lambda c=c: c.BodyName) for c in design._construction_bodies(src)) if n and n not in have]
        want = bodies or have or more                        # imported meshes often come in as construction bodies
        have += more
        bad = [b for b in want if b.lower() not in {h.lower() for h in have}]
        if bad:
            raise ValueError(f"No body named {bad} in {src.Name}. Bodies: {have}")
        if not want:
            raise ValueError(f"{src.Name} has no bodies.")
        return src.FullName, want
    src_name, want = await _run(start, "recreate_shape")
    if names and len(names) != len(want):
        raise ToolError(f"names needs {len(want)} entries, one per body.")
    out: list[dict] = []
    seen: dict[tuple, dict] = {}
    begin = time.perf_counter()
    for body, name in zip(want, names or want):
        t0 = time.perf_counter()
        if out and t0 - begin > TIME_LIMIT:
            break
        out.append({"source_body": body, **await _one(document, src_name, body, name, exact_copy, f, seen)})
        out[-1]["elapsed_s"] = round(time.perf_counter() - t0, 1)
    done = [r["result"] for r in out]
    rest = {"not_done_yet": want[len(out):], "next": "call again with bodies=not_done_yet"} if len(out) < len(want) else {}
    return {"document": document, "source_document": src_name, "units": units, **rest, "rebuilt": done.count("rebuilt"),
            **({"partly_rebuilt": done.count("partly rebuilt")} if "partly rebuilt" in done else {}),
            "copied_exactly": done.count("copied exactly"), "not_made": done.count("not made"), "bodies": out}


async def _one(document: str, source: str, body: str, name: str, exact: bool, f: float, seen: dict[tuple, dict]) -> dict:
    """One body. seen: how it went with other shapes, so that the fourth foot of a table goes the way the first one did."""
    args = {"document": document, "source": source, "body": body, "name": name}

    def both(app: Any) -> tuple[Any, Any]:
        src, doc = resolve_document(app, source), _scratch_doc(app, document)
        if safe(lambda: app.ActiveDocument.FullName) == src.FullName:
            doc.Activate()                                   # a big file can come to the front after new_part (G85)
        return src, doc

    async def attempt(job: Any) -> dict:
        """One stage of the rebuild. What goes wrong in it is a reason for the exact copy, not the end of the call."""
        try:
            return await job
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "why": [("" if isinstance(e, ToolError) else f"{type(e).__name__}: ") + f"{e}"[:200]],
                    "round_sets": [], "rounds": []}
    nm = await _run(lambda app: shape_copy.free_name(both(app)[1], name), "recreate_shape")
    before = shape_copy.marks()
    mesh = await _run(lambda app: mesh_copy.mesh_of(both(app)[0], body), "recreate_shape")
    if mesh is not None:
        return await _from_mesh(document, mesh, nm, f, args, both)
    plan = await attempt(_run(lambda app: shape_copy.plan(both(app)[0], body, nm), "recreate_shape"))
    why, own = list(plan["why"]), []
    tries: list[tuple] = [(0, None)] if plan["ok"] else []
    tries += enumerate(plan["round_sets"], 1)
    sign = plan.get("sign")                                  # None = not even read: like nothing else
    twin = seen.get(sign) if sign else None
    if twin:
        tries = [t for t in tries if t[0] == twin["stage"]]
        why += [w for w in twin["why"] if w not in why]
    for stage, which in tries:
        if which is not None:
            def sharp(app: Any, which: list = which) -> dict:
                src, doc = both(app)
                return shape_copy.plan_without_rounds(src, body, doc, nm, which)
            plan = await attempt(_write(sharp, "recreate_shape", {**args, "stage": "rounds off"}))
            own = await _run(lambda app: shape_copy.helpers(both(app)[1]), "recreate_shape")
            if not plan["ok"]:
                why += [w for w in plan["why"] if w not in why]
                if plan.get("stuck"):
                    break                                    # more rounds at once can't come off either
                continue
        had = await _run(lambda app: shape_copy.bodies(both(app)[1]), "recreate_shape")
        problem = await _build(document, plan, nm)
        if problem is None:
            r = await attempt(_run(lambda app: shape_read.compare_shapes(*_pair(app, source, body, document, nm), in_place=True),
                                   "recreate_shape"))
            if r.get("same"):
                if sign:
                    seen[sign] = {"stage": stage, "why": []}
                left = await _write(lambda app: _clean(both(app)[1], own, before), "recreate_shape", {**args, "stage": "clean up"})
                return {"body": nm, "result": "rebuilt", "steps": len(plan["steps"]) + len(plan["rounds"]),
                        **({"max_difference": round(r["max_difference"] / f, 6)} if "max_difference" in r else {}),
                        **{k: v for k, v in left.items() if k == "leftover_bodies"}}
            problem = _difference(r) if "same" in r else f"the comparison failed: {r['why'][0]}"
        why.append(problem)
        left = await _write(lambda app: _made(app, document, had), "recreate_shape", {**args, "stage": "after a failed build"})
        own += [n for n in left["made"] if n not in own]
        break                                                # taking rounds off again would not help a failed build

    def finish(app: Any) -> dict:
        src, doc = both(app)
        res: dict[str, Any] = {"document": document}
        keep = shape_copy.free_name(doc, HELPER_COPY)
        if exact:
            try:
                shape_copy.exact_copy(src, body, doc, keep)
            except Exception as e:  # noqa: BLE001 - the other bodies still get their turn
                res["no_copy"] = f"no exact copy either: {e}"[:200]
        res.update(_clean(doc, own, before))
        if exact and "no_copy" not in res:
            nm2 = shape_copy.free_name(doc, nm)
            part._model_named(doc, keep).BodyName = nm2
            res.update(body=nm2)
        return res
    res = await _write(finish, "recreate_shape", {**args, "stage": "exact copy" if exact else "clean up"})
    if sign:
        seen.setdefault(sign, {"stage": None, "why": why})
    why = why[:4] + ([res["no_copy"]] if "no_copy" in res else [])
    return {**{k: v for k, v in res.items() if k in ("body", "leftover_bodies")},
            "result": "copied exactly" if "body" in res else "not made", "why": why}


async def _from_mesh(document: str, mesh: Any, nm: str, f: float, args: dict, both: Any, finer: Any = (), whole: Any = None,
                     cells: Any = ()) -> dict:
    """A body of triangles: exact simple faces where the triangles show them, else smooth surfaces. Proof = the distances.
    finer: meshes of the same piece to try when surfaces of `mesh` fold; whole: the mesh the result is compared with (default: `mesh`);
    cells: the four-sided cells of `mesh` and of each finer one, or None, where a file lists them."""
    before, why = shape_copy.marks(), []
    mesh, chips = mesh_copy.without_chips(mesh)
    ends_closed: list[str] = []
    try:
        mesh, ends_closed = mesh_copy.capped(mesh)
        chips += ends_closed
    except ValueError as e:
        why.append(f"{e}")
    plan: dict = {}
    whole = mesh if whole is None or ends_closed else whole

    async def native() -> dict:
        plan.update(await asyncio.to_thread(mesh_faces.plan_mesh, mesh, nm))
        if plan["missing"] or not plan["steps"]:
            raise ValueError("no plain machined piece: " + "; ".join(plan["missing"][:2] or ["no simple faces"]))
        return await steps()

    async def steps() -> dict:
        problem = await _build(document, {"steps": plan["steps"], "rounds": []}, nm)
        if problem:
            raise ValueError(problem)
        return {"result": "rebuilt", "as": "native features", "steps": len(plan["steps"]), "notes": plan["notes"]}

    async def partly() -> dict:
        if not plan.get("steps"):
            raise ValueError("no simple faces to build from")
        return {**await steps(), "result": "partly rebuilt", "missing": plan["missing"]}

    async def smooth() -> dict:
        sk = await asyncio.to_thread(_best_skin, [mesh, *finer], () if chips else cells)

        def job(app: Any) -> dict:
            doc = both(app)[1]
            with quiet_alerts(app):
                mended = mesh_copy.sew(doc, nm, sk)
            return {"document": doc.FullName, "mended": mended}
        mended = (await _write(job, "recreate_shape", {**args, "stage": "smooth surfaces"}))["mended"]
        return {"result": "rebuilt", "as": f"{len(sk['surfaces']) + len(sk['flats'])} smooth surfaces", "notes": sk["notes"] + mended,
                **({"filled": sk["filled"]} if sk.get("filled") else {})}

    for way, most in ((native, mesh_copy.CLOSE), (smooth, mesh_copy.LOOSE), (partly, None)):
        had = await _run(lambda app: shape_copy.bodies(both(app)[1]), "recreate_shape")
        try:
            res = await way()
            g = await _run(lambda app: mesh_copy.gaps(whole, mesh_copy.triangles(part._model_named(both(app)[1], nm).Body)), "recreate_shape")
            guessed = any(x["off"] > mesh_copy.LOOSE for x in res.get("filled", ()))   # a place the mesh doesn't show
            if most and not guessed and (g["corners_max"] > most or g["back_max"] > max(most, 4 * mesh_copy.depth(whole))
                                                   or abs(g["volume_pct"] - 100) > 3):
                raise ValueError(f"the rebuild is up to {max(g['corners_max'], g['back_max']):.2f} mm away from the mesh (corner near {g['at']}), "
                                 f"volume {g['volume_pct']:.1f} %")
            left = await _write(lambda app: _clean(both(app)[1], [], before), "recreate_shape", {**args, "stage": "clean up"})
            res["notes"] = chips + res["notes"]
            return {"body": nm, **res, "from": "triangles", "max_distance": round(g["corners_max"] / f, 5), "median_distance": round(
                    g["corners_median"] / f, 5), "volume_pct": round(g["volume_pct"], 2), "why": why,
                    **{k: v for k, v in left.items() if k == "leftover_bodies"}}
        except Exception as e:  # noqa: BLE001 - a reason for the next way, not the end of the call
            why.append(("" if isinstance(e, (ToolError, ValueError)) else f"{type(e).__name__}: ") + f"{e}"[:250])
            made = (await _write(lambda app: _made(app, document, had), "recreate_shape", {**args, "stage": "after a failed build"}))["made"]
            await _write(lambda app: _clean(both(app)[1], made, before), "recreate_shape", {**args, "stage": "clean up"})
    return {"result": "not made", "from": "triangles", "why": why, "next": MEASURE_IT}


def _best_skin(meshes: list, cells: Any = ()) -> dict:
    """The skin of the first mesh whose surfaces don't fold, else the one with the fewest folds."""
    best, why = None, None
    for k, m in enumerate(meshes):
        try:
            sk = mesh_grid.skin_of(m, cells=cells[k] if k < len(cells) else None)
        except ValueError as e:
            why = why or e
            continue
        if best is None or len(sk.get("folds", ())) < len(best["folds"]):
            best = sk
        if not sk.get("folds"):
            break
    if best is None:
        raise why
    return best


MEASURE_IT = ("Build it with the mesh as the measure: section_outlines cuts it anywhere and gives the lines, arcs and circles for revolve, add_bar, "
              "sketch_from_points and extrude, or even points for section_body.")


HELPER_COPY = "EXACT COPY"


def _difference(r: dict) -> str:
    """What the comparison found, in one line."""
    if "surfaces" not in r:
        return f"the rebuild has another size ({r['a']['size']} -> {r['b']['size']} mm)"
    bits = [f"{len(r[k])}{'+' if len(r[k]) == 12 else ''} {what}" for k, what in (
        ("only_in_a", "surfaces missing"), ("only_in_b", "surfaces too many"), ("other_area", "surfaces of another area"),
        ("edges_only_in_a", "edges missing"), ("edges_only_in_b", "edges too many")) if r.get(k)]
    first = next((r[k][0] for k in ("only_in_a", "only_in_b", "other_area") if r.get(k)), None)
    return "the rebuild is not identical: " + ", ".join(bits) + (f"; first: {first}" if first else "")


def _pair(app: Any, source: str, body: str, document: str, name: str) -> tuple:
    return resolve_document(app, source), body, resolve_document(app, document), name


def _made(app: Any, document: str, had: set[str]) -> dict:
    """The bodies a failed build left behind: those that were not there before it, whatever they are called."""
    doc = _scratch_doc(app, document)
    shape_copy.close_pending(doc)
    return {"document": document, "made": sorted(shape_copy.bodies(doc) - had)}


def _clean(doc: Any, own: list[str], before: tuple) -> dict:
    """Helper bodies, planes and surfaces go."""
    left = shape_copy.remove(doc, own)
    shape_copy.tidy(doc, before)
    return {"document": doc.FullName, **({"leftover_bodies": left} if left else {})}
