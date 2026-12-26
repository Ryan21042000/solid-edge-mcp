"""measure_drawing on small PDFs drawn here: the scale from the dimensions, arcs, dashed lines, crossings, rotated pages, refusals."""
import asyncio
import json
import math

import numpy as np
import pytest
from test_read_pdf import make

from solid_edge_mcp import server
from solid_edge_mcp.trace import TraceError
from solid_edge_mcp.trace import measure as M

K = 0.5522847498                                   # a quarter circle as a Bezier curve


def text(x, y, s):
    return f"BT /F1 8 Tf {x} {y} Td ({s}) Tj ET "


def level_dim(x0, x1, y, value):
    """A dimension across: extension lines, the line in two pieces, the value between them."""
    m = (x0 + x1) / 2
    return (f"0.3 w 0.5 G {x0} {y - 30} m {x0} {y + 4} l S {x1} {y - 30} m {x1} {y + 4} l S "
            f"{x0} {y} m {m - 14} {y} l S {m + 14} {y} m {x1} {y} l S " + text(m - 11, y - 3, value))


def upright_dim(x, y0, y1, value):
    m = (y0 + y1) / 2
    return (f"0.3 w 0.5 G {x - 4} {y0} m {x + 30} {y0} l S {x - 4} {y1} m {x + 30} {y1} l S "
            f"{x} {y0} m {x} {m - 9} l S {x} {m + 9} m {x} {y1} l S " + text(x - 11, m - 3, value))


def view(many_lines=False):
    """A pad 20 x 10 in at 1:8 (9 pt per in): lower left at (200, 400), corners R 2 at the top; a hidden line; a leaning line."""
    x0, y0, x1, y1, r = 200, 400, 380, 490, 18
    if many_lines:                                 # the way some CAD systems write an arc: many short lines
        a = [f"{x1 - r + r * math.cos(t):.4f} {y1 - r + r * math.sin(t):.4f} l" for t in np.linspace(0, math.pi / 2, 30)[1:]]
        b = [f"{x0 + r - r * math.sin(t):.4f} {y1 - r + r * math.cos(t):.4f} l" for t in np.linspace(0, math.pi / 2, 30)[1:]]
        right, left = " ".join(a), " ".join(b)
    else:
        right = f"{x1} {y1 - r + K * r} {x1 - r + K * r} {y1} {x1 - r} {y1} c"
        left = f"{x0 + r - K * r} {y1} {x0} {y1 - r + K * r} {x0} {y1 - r} c"
    return (f"1 w 0 G {x0} {y0} m {x1} {y0} l {x1} {y1 - r} l {right} {x0 + r} {y1} l {left} {x0} {y0} l S "
            f"0.5 w [3 2] 0 d {x0} {y0 + 45} m {x1} {y0 + 45} l S [] 0 d 1 w {x0 + 45} {y0} m {x0 + 54} {y0 + 90} l S "
            + level_dim(x0, x1, 530, "20.000") + level_dim(x0, x0 + 45, 370 + 16, "5") + upright_dim(160, y0, y1, "10")
            + text(420, 395, "R2.000") + text(420, 380, "3 PLACES"))


@pytest.fixture
def pdf(tmp_path):
    def write(content, rotate=0):
        return make(tmp_path / f"d{rotate}.pdf", [{"content": content, "annots": [], "rotate": rotate}])
    return write


REGION = [0.2, 0.3, 0.8, 0.55]


def run(path, tmp_path, **kw):
    return M.run(str(path), **{"region": REGION, "out_dir": tmp_path / "pic", **kw})[1]


@pytest.mark.parametrize("text_, value", [("22.500", 22.5), ('3-1/2"', 3.5), ("3 1/2", 3.5), ("7/8", 0.875), ("2'-6\"", 30), ("1'-0 1/2\"", 12.5),
                                          ("[600]", 600), (".75", 0.75), ("R2.000", None), ("102°", None), ("SH", None), ("", None), ("1:12", None)])
def test_dimension_texts(text_, value):
    assert M.number_in(text_) == (pytest.approx(value) if value else None)


@pytest.mark.parametrize("many", [False, True])
def test_the_view_in_inches(pdf, tmp_path, many):
    r = run(pdf(view(many)), tmp_path, zero="left bottom")
    assert r["scale"] == "found: 1:8" and r["dimensions_that_agree"] == [20.0, 10.0, 5.0]
    assert r["outline"] == [20.0, 10.0] and "warning" not in r
    c = r["curves"][0]
    assert len(r["curves"]) == 1 and c["closed"] and c["box"] == [[0.0, 0.0], [20.0, 10.0]]
    arcs = {tuple(a[:2]): a[2] for a in c["arcs"] if len(a) > 2}
    for at in ((20.0, 8.0), (2.0, 10.0)):          # both corners: a quarter circle, counter-clockwise
        near = min(arcs, key=lambda p: math.dist(p, at))
        assert math.dist(near, at) < 0.12 and arcs[near] == pytest.approx(math.tan(math.pi / 8), abs=0.05)
    kinds = {v.split(" = ")[-1]: k for k, v in r["line_types"].items()}
    dashed = next(k for k, v in r["line_types"].items() if "dashed" in v)
    assert "dimensions, left out" in kinds and "outline" in kinds
    assert r["level_lines"]["5.000"] == f"{dashed}[0.000..20.000]"
    s = r["slanted_lines"][0]
    assert s["from"] == [5.0, 0.0] and s["to"] == [6.0, 10.0] and s["angle"] == pytest.approx(84.29, abs=0.01)


def test_heights_at_a_place(pdf, tmp_path):
    r = run(pdf(view()), tmp_path, at_x=[0, 9.5], at_y=[1])
    line = next(k for k, v in r["line_types"].items() if "outline" in v)
    assert r["at_x"]["0"][line] == [0.0, 10.0]
    assert r["at_x"]["9.5"][line] == pytest.approx([0, 8 + math.sqrt(4 - 1.5 ** 2)], abs=0.005)
    assert r["at_y"]["1"][line] == pytest.approx([-10, -4.9, 10], abs=0.002)
    assert "curves" not in r and "level_lines" not in r


def test_mm_points_and_line_types(pdf, tmp_path):
    p = pdf(view())
    r = run(p, tmp_path, scale="1:8", units="mm", points=9)
    assert r["outline"] == [508.0, 254.0] and len(r["curves"][0]["points"]) == 9
    only = run(p, tmp_path, width=20, lines=["A"])
    assert only["scale"] == "from width / height" and list(only["curves"][0]["box"][1]) == [10.0, 10.0]
    with pytest.raises(TraceError, match="No line type"):
        run(p, tmp_path, lines=["Z"])


def test_a_rotated_page_reads_as_shown(pdf, tmp_path):
    """Shown turned by 90 degrees: the 20 in run up the page now."""
    r = M.run(str(pdf(view(), rotate=90)), region=[0.4, 0.2, 0.8, 0.8], out_dir=tmp_path, width=10, height=20)[1]
    assert r["outline"] == [10.0, 20.0] and "warning" not in r


def test_a_circle_has_its_centre(pdf, tmp_path):
    x, y, r0, k = 300, 450, 27, 27 * K
    ring = (f"1 w 0 G {x + r0} {y} m {x + r0} {y + k} {x + k} {y + r0} {x} {y + r0} c {x - k} {y + r0} {x - r0} {y + k} {x - r0} {y} c "
            f"{x - r0} {y - k} {x - k} {y - r0} {x} {y - r0} c {x + k} {y - r0} {x + r0} {y - k} {x + r0} {y} c S ")
    c = run(pdf(ring), tmp_path, scale="1:8", zero="center center")["curves"][0]
    assert c["closed"] and c["radius"] == pytest.approx(3, abs=0.003) and c["center"] == pytest.approx([0, 0], abs=0.002)


def test_refusals(pdf, tmp_path):
    p = pdf(view())
    with pytest.raises(TraceError, match="ONE view"):
        M.run(str(p))
    with pytest.raises(TraceError, match="No lines in this region"):
        run(p, tmp_path, region=[0.0, 0.8, 0.2, 0.9])
    with pytest.raises(TraceError, match="zero must be"):
        run(p, tmp_path, zero="middle")
    bare = pdf("1 w 0 G 200 400 m 380 400 l 380 490 l 200 490 l h S")
    with pytest.raises(TraceError, match="don't give a scale"):
        run(bare, tmp_path)


def test_one_dimension_needs_the_scale_on_the_sheet(pdf, tmp_path):
    box = "1 w 0 G 200 400 m 380 400 l 380 490 l 200 490 l h S " + level_dim(200, 380, 530, "20")
    with pytest.raises(TraceError, match="don't give a scale"):
        run(pdf(box), tmp_path)
    assert run(pdf(box + text(500, 100, "SCALE: 1:8")), tmp_path)["scale"] == "found: 1:8"


def test_the_tool(pdf, tmp_path, monkeypatch):
    monkeypatch.setattr("solid_edge_mcp.trace.overlay.traces_dir", lambda d=None: tmp_path)
    monkeypatch.setattr(M, "traces_dir", lambda d=None: tmp_path)
    out = asyncio.run(server.mcp.call_tool("measure_drawing", {"source": str(pdf(view())), "region": REGION}))
    content = getattr(out, "content", out)
    assert content[0].type == "image" and json.loads(content[1].text)["outline"] == [20.0, 10.0]
