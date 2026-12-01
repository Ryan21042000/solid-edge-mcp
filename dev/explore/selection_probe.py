"""Probe: what SelectSet items look like (face / edge / body / model) and how to map each to its design body.
Selecting changes only the UI selection, not the model. Usage (server venv): python dev/explore/selection_probe.py"""
from __future__ import annotations

import asyncio
import json

from solid_edge_mcp import server
from solid_edge_mcp.app import worker


async def call(tool: str, **args):
    r = await server.mcp.call_tool(tool, args)
    texts = [c.text for c in r.content if getattr(c, "type", "") == "text"]
    return json.loads(texts[-1]) if texts else None


def probe(doc_name: str):
    def fn(app):
        doc = next(d for d in app.Documents if d.FullName == doc_name or d.Name == doc_name)
        models = {doc.Models.Item(i).BodyName: doc.Models.Item(i) for i in range(1, doc.Models.Count + 1)}
        a, b = models["A"], models["B"]
        ss = doc.SelectSet
        ss.RemoveAll()
        ss.Add(a.Body.Faces(1).Item(1))
        ss.Add(b.Body.Edges(1).Item(1))
        ss.Add(b.Body)
        ss.Add(a)
        out = {"count": ss.Count, "items": []}
        for i in range(1, ss.Count + 1):
            it = ss.Item(i)
            row = {"type": None}
            try:
                row["typeinfo"] = it._oleobj_.GetTypeInfo().GetDocumentation(-1)[0]
            except Exception as e:  # noqa: BLE001
                row["typeinfo"] = f"ERR {str(e)[:40]}"
            try:
                import win32com.client.dynamic as dyn
                d = dyn.Dispatch(it._oleobj_)
                for attr in ("Type", "Faces", "Body", "Parent"):
                    try:
                        v = getattr(d, attr)
                        row[f"dyn_{attr}"] = type(v).__name__ if not isinstance(v, (int, str)) else v
                    except Exception as e:  # noqa: BLE001
                        row[f"dyn_{attr}"] = f"ERR {str(e)[:30]}"
                try:
                    fb = d.Faces(1).Item(1).Body
                    row["edge_face_body_is_B"] = fb == b.Body
                except Exception as e:  # noqa: BLE001
                    row["edge_face_body"] = f"ERR {str(e)[:30]}"
            except Exception as e:  # noqa: BLE001
                row["dyn"] = str(e)[:40]
            for attr in ("Type", "Name", "BodyName"):
                try:
                    row[attr] = getattr(it, attr)
                except Exception as e:  # noqa: BLE001
                    row[attr] = f"ERR {str(e)[:40]}"
            try:
                body = it.Body
                row["has_Body"] = True
                row["body_is_A"] = body == a.Body
                row["body_is_B"] = body == b.Body
            except Exception as e:  # noqa: BLE001
                row["has_Body"] = f"ERR {str(e)[:40]}"
            try:
                row["is_A_body"] = it == a.Body
                row["is_B_body"] = it == b.Body
                row["is_A_model"] = it == a
            except Exception as e:  # noqa: BLE001
                row["cmp"] = str(e)[:40]
            out["items"].append(row)
        # app-level select set
        try:
            out["app_ActiveSelectSet_count"] = app.ActiveSelectSet.Count
        except Exception as e:  # noqa: BLE001
            out["app_ActiveSelectSet"] = str(e)[:60]
        return out
    return worker.run(fn)


async def main():
    doc = (await call("new_part", template=r"Company\CompanyPart.par", name="sel_probe"))["document"]
    await call("add_panels", document=doc, units="mm", panels=[
        {"name": "A", "x": 0, "y": 0, "z": 0, "width": 100, "depth": 50, "height": 20},
        {"name": "B", "x": 200, "y": 0, "z": 0, "width": 30, "depth": 30, "height": 30}])
    print(json.dumps(await probe(doc), indent=1, default=str))


if __name__ == "__main__":
    worker.start()
    try:
        asyncio.run(main())
    finally:
        worker.stop()
