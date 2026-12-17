"""trace_outline on synthetic drawings with known shapes (no Solid Edge; numpy / pillow / pypdfium2)."""
from __future__ import annotations

import asyncio
import json
import math
from collections import deque
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from solid_edge_mcp.trace import TraceError
from solid_edge_mcp.trace import outline as ol
from solid_edge_mcp.trace.api import run
from solid_edge_mcp.trace.load import load_region
from solid_edge_mcp.trace.scale import parse_scale

Image.init()                    # all pillow plugins: saving a PDF needs the JPEG writer

W, H = 1400, 1000
PPI = 10.0                      # px per inch in the synthetic drawings
REG = [0.05, 0.05, 0.95, 0.95]
BLACK, TEAL, ORANGE = (0, 0, 0), (0, 128, 128), (255, 140, 0)


def shape_to_px(P: np.ndarray, cx: float, cy: float, rot: float = 0.0) -> np.ndarray:
    """Shape coords (y up) -> image px, turned counter-clockwise by rot degrees on the page."""
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    return np.column_stack([cx + P[:, 0] * c - P[:, 1] * s, cy - (P[:, 0] * s + P[:, 1] * c)])


def ellipse(a: float, b: float, n: int = 1440) -> np.ndarray:
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return np.column_stack([a * np.cos(t), b * np.sin(t)])


def draw(d: ImageDraw.ImageDraw, P: np.ndarray, width: int = 4, fill=BLACK, closed: bool = True) -> None:
    pts = [tuple(map(float, p)) for p in P]
    d.line(pts + ([pts[0]] if closed else []), fill=fill, width=width, joint="curve")


def dashed(d: ImageDraw.ImageDraw, P: np.ndarray, on: float, off: float, width: int = 2) -> None:
    seg = np.hypot(*np.diff(P, axis=0).T)
    s = np.concatenate([[0], np.cumsum(seg)])
    period = on + off
    keep = (s % period) < on
    run_ = []
    for p, k in zip(P, keep):
        if k:
            run_.append(tuple(map(float, p)))
        elif run_:
            if len(run_) > 1:
                d.line(run_, fill=BLACK, width=width)
            run_ = []
    if len(run_) > 1:
        d.line(run_, fill=BLACK, width=width)


def page() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (W, H), "white")
    return img, ImageDraw.Draw(img)


def save(img: Image.Image, tmp_path: Path, name: str = "d.png") -> str:
    p = tmp_path / name
    img.save(p)
    return str(p)


def fr(x: float, y: float) -> list[float]:
    return [x / W, y / H]


def area(P: np.ndarray) -> float:
    return 0.5 * abs(float(np.dot(P[:, 0], np.roll(P[:, 1], -1)) - np.dot(P[:, 1], np.roll(P[:, 0], -1))))


def trace(tmp_path: Path, src: str, **kw) -> dict:
    kw.setdefault("region", REG)
    _, res = run(src, out_dir=tmp_path / "out", **kw)
    return res


@pytest.fixture
def ellipse_png(tmp_path):
    img, d = page()
    draw(d, shape_to_px(ellipse(500, 300), 700, 500))
    return save(img, tmp_path)


# ---------------- scale + labelling ----------------
def test_parse_scale():
    assert parse_scale("1:16") == 16
    assert parse_scale("3/4\"=1'-0\"") == pytest.approx(16)
    assert parse_scale("1 1/2\"=1'-0\"") == pytest.approx(8)
    assert parse_scale("1-1/2\" = 1'-0\"") == pytest.approx(8)
    assert parse_scale("1\"=10\"") == pytest.approx(10)
    for bad in ("NTS", "abc", "1:0"):
        with pytest.raises(TraceError):
            parse_scale(bad)


def _bfs_labels(m: np.ndarray) -> np.ndarray:
    lab = np.zeros(m.shape, int)
    k = 0
    for y0, x0 in zip(*np.nonzero(m)):
        if lab[y0, x0]:
            continue
        k += 1
        lab[y0, x0] = k
        q = deque([(y0, x0)])
        while q:
            y, x = q.popleft()
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                v, u = y + dy, x + dx
                if 0 <= v < m.shape[0] and 0 <= u < m.shape[1] and m[v, u] and not lab[v, u]:
                    lab[v, u] = k
                    q.append((v, u))
    return lab


def test_label_matches_reference():
    rng = np.random.default_rng(7)
    for p in (0.3, 0.5, 0.62):
        m = rng.random((60, 80)) < p
        ours, ref = ol.label(m), _bfs_labels(m)
        assert ours.max() == ref.max()
        assert ((ours > 0) == m).all()
        pairs = set(zip(ours[m].tolist(), ref[m].tolist()))
        assert len(pairs) == ref.max()            # one-to-one


# ---------------- shapes ----------------
def test_ellipse_size_area(tmp_path, ellipse_png):
    r = trace(tmp_path, ellipse_png, width=100)
    assert r["size"][0] == pytest.approx(100, abs=0.01)
    assert r["size"][1] == pytest.approx(60, rel=0.005)
    assert r["area"] == pytest.approx(math.pi * 50 * 30, rel=0.01)
    P = np.array(r["points"])
    assert len(P) == 60
    assert 0.5 * (np.dot(P[:, 0], np.roll(P[:, 1], -1)) - np.dot(P[:, 1], np.roll(P[:, 0], -1))) > 0   # CCW
    assert P[:, 0].min() == pytest.approx(-P[:, 0].max(), abs=0.05)
    assert r["fit_max"] < 0.2 and not r["warnings"]
    assert Path(r["overlay_path"]).is_file()


def test_concave_blob(tmp_path):
    P = ellipse(480, 220, 2000)
    top = P[:, 1] > 0
    P[top, 1] -= 0.45 * 220 * np.exp(-(P[top, 0] / (0.28 * 480)) ** 2)
    img, d = page()
    draw(d, shape_to_px(P, 700, 500))
    r = trace(tmp_path, save(img, tmp_path), width=float(np.ptp(P[:, 0])) / PPI)
    assert r["size"][1] == pytest.approx(np.ptp(P[:, 1]) / PPI, rel=0.005)
    assert r["area"] == pytest.approx(area(P) / PPI ** 2, rel=0.01)


def test_busy_drawing(tmp_path):
    """Thin extension lines tangent to the outline and running out of the region, coloured dimension lines and
    box, a coloured line crossing the outline (gap), a split line running out of the shape, text."""
    img, d = page()
    draw(d, shape_to_px(ellipse(500, 300), 700, 520))
    for x in (200, 1200):
        d.line([(x, 10), (x, 520)], fill=BLACK, width=1)            # extension lines (to the region border)
    d.line([(200, 120), (1200, 120)], fill=TEAL, width=3)           # dimension line + ticks
    for x in (200, 1200):
        d.line([(x - 15, 135), (x + 15, 105)], fill=TEAL, width=3)
    d.rectangle((200, 220, 1200, 820), outline=ORANGE, width=3)    # box tangent to the outline
    d.line([(1170, 300), (1260, 700)], fill=ORANGE, width=8)        # crosses the outline: a gap in the black
    d.line([(700, 520), (700, 990)], fill=BLACK, width=3)           # split line out of the shape and region
    font = ImageFont.load_default(size=40)
    d.text((560, 420), "41 1/4", fill=BLACK, font=font)
    d.text((950, 880), "R12 TYP", fill=BLACK, font=font)
    r = trace(tmp_path, save(img, tmp_path), width=100)
    assert r["size"][1] == pytest.approx(60, rel=0.006)
    assert r["area"] == pytest.approx(math.pi * 50 * 30, rel=0.015)


def test_bold_ignores_inner_thin_line(tmp_path):
    img, d = page()
    draw(d, shape_to_px(ellipse(500, 300), 700, 500), width=7)
    draw(d, shape_to_px(ellipse(460, 260), 700, 500), width=2)
    src = save(img, tmp_path)
    bold = trace(tmp_path, src, width=100, mode="enclosed", seed=fr(700, 500), lines="bold")
    thin = trace(tmp_path, src, width=100, mode="enclosed", seed=fr(700, 500), lines="all")
    assert bold["size"][1] == pytest.approx(60, rel=0.006)
    assert thin["size"][1] == pytest.approx(520 / 920 * 100, rel=0.008)


def test_rotated_auto_and_given(tmp_path):
    img, d = page()
    draw(d, shape_to_px(ellipse(450, 250), 700, 500, rot=30))
    src = save(img, tmp_path)
    given = trace(tmp_path, src, width=90, drawn_angle=30)
    assert given["size"][1] == pytest.approx(50, rel=0.006)
    auto = trace(tmp_path, src, width=90, drawn_angle="auto")
    assert auto["drawn_angle_deg"] == pytest.approx(30, abs=1.0)        # flat near the optimum: axis is exact
    assert auto["size"][1] == pytest.approx(50, rel=0.006)


def test_tapered_axis(tmp_path):
    t = np.linspace(0, 2 * np.pi, 2000, endpoint=False)
    P = np.column_stack([420 * np.cos(t), 180 * np.sin(t) * (1 + 0.35 * np.cos(t))])
    img, d = page()
    draw(d, shape_to_px(P, 700, 500, rot=40))
    u = np.array([math.cos(math.radians(40)), -math.sin(math.radians(40))])   # page px direction of the x axis
    p1, p2 = np.array([700, 500]) - 300 * u, np.array([700, 500]) + 300 * u
    r = trace(tmp_path, save(img, tmp_path), width=84, axis=[fr(*p1), fr(*p2)])
    assert r["drawn_angle_deg"] == pytest.approx(40, abs=0.2)
    assert r["size"][1] == pytest.approx(np.ptp(P[:, 1]) / PPI, rel=0.006)


def test_two_overlapping_seed(tmp_path):
    O = shape_to_px(ellipse(300, 200), 500, 500)
    S_shape = ellipse(300, 180)
    S = shape_to_px(S_shape, 850, 450)
    in_O = ((S[:, 0] - 500) / 300) ** 2 + ((S[:, 1] - 500) / 200) ** 2 < 1
    img, d = page()
    draw(d, O)
    start = int(np.nonzero(in_O)[0][-1]) + 1                     # draw S's visible arc in one piece
    vis = np.roll(S, -start, axis=0)[~np.roll(in_O, -start)]
    draw(d, vis, closed=False)
    src = save(img, tmp_path)
    r = trace(tmp_path, src, width=60, mode="enclosed", seed=fr(400, 500))
    assert r["size"][1] == pytest.approx(40, rel=0.006)
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).polygon([tuple(p) for p in S], fill=1)
    mo = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mo).polygon([tuple(p) for p in O], fill=1)
    visible_px = float((np.asarray(m).astype(bool) & ~np.asarray(mo).astype(bool)).sum())
    rs = trace(tmp_path, src, height=36, mode="enclosed", seed=fr(1000, 450))   # S's full height is visible
    assert rs["area"] == pytest.approx(visible_px / PPI ** 2, rel=0.02)


@pytest.mark.parametrize("pen", [1, 3])               # a thin dashed pen, and one heavy enough to count as bold
def test_hidden_with_decoy(tmp_path, pen):
    """S's left end runs behind O, drawn there as a dashed line; a denser dashed circle inside O next to it."""
    O = shape_to_px(ellipse(280, 200), 450, 520)
    S = shape_to_px(ellipse(330, 170, 3000), 800, 430)
    in_O = ((S[:, 0] - 450) / 280) ** 2 + ((S[:, 1] - 520) / 200) ** 2 < 1
    img, d = page()
    draw(d, O, width=6)
    start = int(np.nonzero(in_O)[0][-1]) + 1
    Sr, inr = np.roll(S, -start, axis=0), np.roll(in_O, -start)
    draw(d, Sr[~inr], width=6, closed=False)
    hid = Sr[inr]
    dashed(d, hid, on=14, off=8, width=pen)
    t = np.linspace(0, 2 * np.pi, 800)
    dashed(d, np.column_stack([565 + 75 * np.cos(t), 430 + 75 * np.sin(t)]), on=14, off=3, width=pen)   # decoy
    src = save(img, tmp_path)
    hidden = {"behind": fr(300, 560), "through": [fr(472, 430)]}
    r = trace(tmp_path, src, width=66, seed=fr(1000, 430), hidden=hidden)
    assert r["size"][1] == pytest.approx(34, rel=0.01)
    assert r["area"] == pytest.approx(math.pi * 33 * 17, rel=0.02)
    assert r["hidden_coverage"] > 0.3
    with pytest.raises(TraceError, match="through"):
        trace(tmp_path, src, width=66, seed=fr(1000, 430), hidden={"behind": fr(300, 560)})
    with pytest.raises(TraceError, match="seed"):
        trace(tmp_path, src, width=66, hidden=hidden)


def test_xy_mismatch_warns(tmp_path, ellipse_png):
    r = trace(tmp_path, ellipse_png, width=100, height=63)
    assert r["xy_scale_ratio"] == pytest.approx(1.05, abs=0.006)
    assert any("x / y" in w for w in r["warnings"])
    assert r["size"] == pytest.approx([100, 63], abs=0.01)


def test_seed_on_line(tmp_path, ellipse_png):
    r = trace(tmp_path, ellipse_png, width=100, mode="enclosed", seed=fr(1200, 500))
    assert r["size"][1] == pytest.approx(60, rel=0.006)


# ---------------- PDF ----------------
def _pdf(img: Image.Image, tmp_path: Path, resolution: float, name: str = "d.pdf") -> str:
    p = tmp_path / name
    img.save(p, resolution=resolution)
    return str(p)


def test_scale_string_pdf(tmp_path):
    img, d = page()
    draw(d, shape_to_px(ellipse(500, 300), 700, 500))
    src = _pdf(img, tmp_path, 100)                                # 1000 px = 10 paper inches
    r = trace(tmp_path, src, scale="1:10")
    assert r["size"] == pytest.approx([100, 60], rel=0.006)
    mm = trace(tmp_path, src, scale="1:10", units="mm")
    assert mm["size"][0] == pytest.approx(2540, rel=0.006)
    with pytest.raises(TraceError, match="not both"):
        trace(tmp_path, src, scale="1:10", width=100)


def test_load_pdf_rotated(tmp_path):
    import pypdfium2 as pdfium
    img, d = page()
    draw(d, shape_to_px(ellipse(300, 200), 450, 400))
    src = _pdf(img, tmp_path, 100)
    doc = pdfium.PdfDocument(src)
    doc[0].set_rotation(90)
    rot = str(tmp_path / "rot.pdf")
    doc.save(rot)
    doc.close()
    reg = load_region(rot, 1, None, dpi=100)
    assert reg.rgb.shape[:2] == (W, H)                            # displayed: portrait
    ref = np.rot90(np.asarray(img), k=-1)                         # /Rotate 90 = clockwise
    assert np.abs(reg.rgb.astype(int) - ref.astype(int)).mean() < 6
    # region / seed fractions are of the DISPLAYED page: the ellipse (center 450, 400) is now at x = 1000 - 400
    r = trace(tmp_path, rot, region=[0.2, 0.05, 1.0, 0.75], scale="1:10", mode="enclosed",
              seed=[(H - 400) / H, 450 / W])
    assert r["size"] == pytest.approx([40, 60], rel=0.008)


def test_region_pixel_cap_lowers_dpi(tmp_path):
    img = Image.new("RGB", (280, 200), "white")
    src = _pdf(img, tmp_path, 2)                                  # a 140 x 100 in page
    reg = load_region(src, 1, None)
    assert reg.rgb.shape[0] * reg.rgb.shape[1] <= 12e6 * 1.02
    assert reg.dpi < 300


def test_bad_page(tmp_path, ellipse_png):
    with pytest.raises(TraceError, match="Page 2 does not exist"):
        trace(tmp_path, ellipse_png, page=2, width=100)
    img, _ = page()
    with pytest.raises(TraceError, match="has 1 page"):
        trace(tmp_path, _pdf(img, tmp_path, 100), page=3, width=100)
    with pytest.raises(TraceError, match="not found"):
        trace(tmp_path, str(tmp_path / "missing.pdf"), width=100)


# ---------------- preview ----------------
def test_preview_page_grid(tmp_path, ellipse_png):
    path, info = run(ellipse_png, out_dir=tmp_path)
    assert info["preview"] is True and info["grid_step"] == 0.1 and "region=" in info["next"]
    assert "points" not in info
    with Image.open(path) as im:
        assert max(im.size) <= 1600


def test_preview_zoom(tmp_path, ellipse_png):
    path, info = run(ellipse_png, region=[0.2, 0.2, 0.5, 0.4], preview=True, out_dir=tmp_path)
    assert info["grid_step"] == 0.025
    with Image.open(path) as im:
        assert max(im.size) == 1600


# ---------------- errors ----------------
def test_open_outline_error(tmp_path):
    img, d = page()
    P = shape_to_px(ellipse(500, 300), 700, 500)
    draw(d, P[40:], closed=False)                                 # a ~40 px gap
    with pytest.raises(TraceError, match="No closed outline"):
        trace(tmp_path, save(img, tmp_path), width=100)


def test_region_cuts_outline_error(tmp_path, ellipse_png):
    with pytest.raises(TraceError, match="region"):
        trace(tmp_path, ellipse_png, region=[0.05, 0.05, 0.6, 0.95], width=100)
    with pytest.raises(TraceError, match="cuts the outline"):
        trace(tmp_path, ellipse_png, region=[0.05, 0.05, 0.6, 0.95], width=100, mode="enclosed",
              seed=fr(600, 500))


def test_seed_outside_error(tmp_path, ellipse_png):
    with pytest.raises(TraceError, match="not inside a closed area"):
        trace(tmp_path, ellipse_png, width=100, mode="enclosed", seed=fr(120, 100))


def test_argument_errors(tmp_path, ellipse_png):
    for kw, msg in (({"units": "ft"}, "units"), ({"mode": "inner"}, "mode"), ({"points": 5}, "points"),
                    ({"width": None}, "Give the size"), ({"seed": [700, 500]}, "FRACTIONS"),
                    ({"region": [0.5, 0.1, 0.2, 0.9]}, "left < right")):
        args = {"width": 100, **kw}
        with pytest.raises(TraceError, match=msg):
            trace(tmp_path, ellipse_png, **args)


# ---------------- the tool ----------------
def test_tool_returns_image_and_json(tmp_path, ellipse_png, monkeypatch):
    from mcp.server.mcpserver.exceptions import ToolError
    from solid_edge_mcp import app, server
    from solid_edge_mcp.core import reports, safety
    monkeypatch.setattr(safety, "DEFAULT_SCRATCH", tmp_path)
    monkeypatch.setattr(app, "CALLS_LOG", tmp_path / "calls.log")
    monkeypatch.setattr(reports, "LOG_DIR", tmp_path)
    out = asyncio.run(server.mcp.call_tool("trace_outline", {"source": ellipse_png, "region": REG, "width": 100}))
    blocks = getattr(out, "content", out)
    kinds = [b.type for b in blocks]
    assert kinds == ["image", "text"]
    info = json.loads(blocks[1].text)
    assert info["size"][1] == pytest.approx(60, rel=0.006)
    assert Path(info["overlay_path"]).parent == tmp_path / "traces"
    with pytest.raises(ToolError, match="units"):
        asyncio.run(server.mcp.call_tool("trace_outline", {"source": ellipse_png, "region": REG, "width": 100,
                                                           "units": "ft"}))
    assert "trace_outline" in (tmp_path / "problems.log").read_text(encoding="utf-8")
