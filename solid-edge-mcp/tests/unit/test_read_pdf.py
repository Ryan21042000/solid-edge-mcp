"""read_pdf on small PDFs written here: comments, positions on rotated pages, page kinds, limits, parallel calls."""
import asyncio
import io
import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from PIL import Image

from solid_edge_mcp import server
from solid_edge_mcp.pdf import PdfError
from solid_edge_mcp.pdf import read as R
from solid_edge_mcp.trace.load import load_region

WORDS = "OVERALL WIDTH SEE NOTE FIVE AND THE DETAIL ON THE NEXT PAGE"


def text_page(text=WORDS, annots=(), rotate=0):
    return {"content": f"BT /F1 12 Tf 72 700 Td ({text}) Tj ET", "annots": list(annots), "rotate": rotate}


def scan_page(annots=()):
    return {"content": "q 612 0 0 792 0 0 cm /Im1 Do Q", "annots": list(annots), "rotate": 0}


def annot(sub, rect, contents=None, **extra):
    d = f"/Type /Annot /Subtype /{sub} /Rect [{' '.join(map(str, rect))}]"
    if contents is not None:
        d += f" /Contents ({contents})"
    return "<< " + d + "".join(f" /{k} {v}" for k, v in extra.items()) + " >>"


def make(path, pages):
    """A minimal PDF. Annotations are objects of their own; {a1}, {a2} in one = a reference to the page's 1st, 2nd."""
    objs = {1: b"<< /Type /Catalog /Pages 2 0 R >>", 3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
            4: b"<< /Type /XObject /Subtype /Image /Width 2 /Height 2 /ColorSpace /DeviceGray /BitsPerComponent 8 "
               b"/Length 4 >>\nstream\n\x00\xff\xff\x00\nendstream"}
    kids, n = [], 5
    for p in pages:
        page, content, first = n, n + 1, n + 2
        n = first + len(p["annots"])
        refs = {f"a{i + 1}": f"{first + i} 0 R" for i in range(len(p["annots"]))}
        c = p["content"].encode("latin-1")
        objs[content] = b"<< /Length %d >>\nstream\n%s\nendstream" % (len(c), c)
        for i, a in enumerate(p["annots"]):
            for k, v in refs.items():
                a = a.replace("{" + k + "}", v)
            objs[first + i] = a.encode("latin-1")
        objs[page] = (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Rotate {p['rotate']} /Contents {content} 0 R "
                      f"/Resources << /Font << /F1 3 0 R >> /XObject << /Im1 4 0 R >> >> /Annots [{' '.join(refs.values())}] >>"
                      ).encode("latin-1")
        kids.append(f"{page} 0 R")
    objs[2] = f"<< /Type /Pages /Count {len(kids)} /Kids [{' '.join(kids)}] >>".encode()
    out, where = io.BytesIO(), {}
    out.write(b"%PDF-1.7\n")
    for k in sorted(objs):
        where[k] = out.tell()
        out.write(b"%d 0 obj\n%s\nendobj\n" % (k, objs[k]))
    x = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (max(objs) + 1))
    out.write(b"".join(b"%010d 00000 n \n" % where[k] for k in range(1, max(objs) + 1)))
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (max(objs) + 1, x))
    path.write_bytes(out.getvalue())
    return str(path)


def test_comments_word_for_word(tmp_path):
    f = make(tmp_path / "a.pdf", [text_page(annots=[
        annot("FreeText", [72, 72, 200, 100], "Make base METAL, not oak", T="(anna)", M="(D:20261214093000Z)"),
        annot("Text", [300, 300, 320, 320], "Done", IRT="{a1}", State="(Accepted)"),
        annot("Line", [100, 100, 300, 300], L="[100 100 300 300]"),
        annot("Ink", [10, 10, 20, 20]), annot("Ink", [30, 10, 40, 20]),
        annot("Link", [0, 0, 50, 50], "not a comment"), annot("Popup", [0, 0, 50, 50], "not a comment"),
        annot("FreeText", [72, 200, 200, 220], RC="(<body><p>Rich &amp; bold</p><p>line two</p></body>)")])])
    info, shots = R.read_pdf(f)
    page = info["pages"][0]
    assert [c["text"] for c in page["comments"]] == ["Make base METAL, not oak", "Done", "Rich & bold\nline two"]
    first, reply, _ = page["comments"]
    assert (first["id"], first["author"], first["date"], first["kind"]) == ("1.1", "anna", "2026-12-14", "text box")
    assert first["box"] == pytest.approx([72 / 612, 1 - 100 / 792, 200 / 612, 1 - 72 / 792], abs=0.002)
    assert reply["reply_to"] == "1.1" and reply["state"] == "Accepted"
    assert {m["kind"]: m["count"] for m in page["marks_without_text"]} == {"line / arrow": 1, "freehand": 2}
    assert info["comment_count"] == 3 and len(shots) == 1


def test_words_under_a_strikeout(tmp_path):
    f = make(tmp_path / "a.pdf", [text_page("OAK", annots=[
        annot("StrikeOut", [70, 695, 110, 715], QuadPoints="[70 715 110 715 70 695 110 695]")])])
    c = R.read_pdf(f, pictures=False)[0]["pages"][0]["comments"]
    assert [(x["kind"], x["text"], x["on_text"]) for x in c] == [("strikeout", "", "OAK")]


def test_rotated_page_positions_text_and_region(tmp_path):
    f = make(tmp_path / "r.pdf", [text_page(annots=[annot("FreeText", [0, 700, 61.2, 792], "corner")], rotate=90)])
    info, shots = R.read_pdf(f)
    page = info["pages"][0]
    assert page["size_in"] == [11.0, 8.5]
    # top-left of the unrotated page is the top-right corner once turned 90 degrees clockwise
    assert page["comments"][0]["box"] == pytest.approx([700 / 792, 0, 1, 0.1], abs=0.002)
    w, h = Image.open(io.BytesIO(shots[0][1])).size
    assert w > h
    near = R.read_pdf(f, region=[0.8, 0, 1, 1])[0]["pages"][0]          # the text line runs down the right side
    assert WORDS in near["text"] and near["comments"]
    away = R.read_pdf(f, region=[0, 0, 0.5, 1])[0]["pages"][0]
    assert away["text"] == "" and away["comments"] == []


def test_region_picture_is_the_asked_area(tmp_path):
    f = make(tmp_path / "s.pdf", [scan_page()])      # 2 x 2 checker: black top-left and bottom-right
    def dark(region):
        im = Image.open(io.BytesIO(R.read_pdf(f, region=region)[1][0][1])).convert("L")
        return im.resize((1, 1), Image.BOX).getpixel((0, 0)) < 128
    assert dark([0, 0, 0.2, 0.2]) and dark([0.8, 0.8, 1, 1])
    assert not dark([0.8, 0, 1, 0.2]) and not dark([0, 0.8, 0.2, 1])


def test_page_kinds(tmp_path):
    f = make(tmp_path / "k.pdf", [text_page(), scan_page([annot("FreeText", [9, 9, 99, 99], "METAL")]),
                                  {"content": "10 10 200 200 re S", "annots": [], "rotate": 0},
                                  {"content": "", "annots": [], "rotate": 0}])
    info, shots = R.read_pdf(f)
    assert [p["kind"] for p in info["pages"]] == ["text", "scan", "lines only", "blank"]
    assert "note" in info["pages"][1] and info["pages"][1]["comments"][0]["text"] == "METAL"
    assert [s[0] for s in shots] == [1, 2, 3, 4]


def test_long_pdf_overview_then_pages(tmp_path):
    f = make(tmp_path / "l.pdf", [text_page(annots=[annot("Text", [1, 1, 9, 9], f"c{i}")]) for i in range(1, 10)])
    info, shots = R.read_pdf(f)
    assert shots == [] and len(info["pages"]) == 9 and "OVERVIEW" in info["next"]
    assert [p["comments"][0]["text"] for p in info["pages"]] == [f"c{i}" for i in range(1, 10)]
    info, shots = R.read_pdf(f, pages="2,4-5")
    assert [p["page"] for p in info["pages"]] == [2, 4, 5] == [s[0] for s in shots]
    assert set(info["comments_on_other_pages"]) == {"1", "3", "6", "7", "8", "9"}
    info, shots = R.read_pdf(f, pages="1-8")
    assert len(shots) == R.MAX_PICTURES and info["no_picture_for_pages"] == [7, 8]


def test_cut_text_and_comments_are_reported(tmp_path, monkeypatch):
    f = make(tmp_path / "c.pdf", [text_page(annots=[annot("Text", [1, 1, 9, 9], "x" * 50)] * 3)])
    monkeypatch.setattr(R, "PAGE_TEXT", 10)
    monkeypatch.setattr(R, "CALL_COMMENTS", 250)
    info, _ = R.read_pdf(f, pictures=False)
    assert info["text_cut_on_pages"]["pages"] == [1] and len(info["pages"][0]["text"]) == 10
    assert len(info["pages"][0]["comments"]) == 2 and info["comments_left_out"]["by_page"] == {"1": 1}
    assert info["comment_count"] == 3


@pytest.mark.parametrize("kw, word", [({"pages": "3"}, "does not exist"), ({"pages": "a"}, "not understood"),
                                      ({"pages": "0"}, "does not exist"), ({"region": [0, 0, 1, 1]}, "ONE page"),
                                      ({"pages": 1, "region": [0.5, 0, 0.2, 1]}, "fractions")])
def test_refusals(tmp_path, kw, word):
    f = make(tmp_path / "a.pdf", [text_page(), text_page()])
    with pytest.raises(PdfError, match=word):
        R.read_pdf(f, **kw)


def test_not_a_pdf(tmp_path):
    (tmp_path / "a.txt").write_text("x")
    (tmp_path / "b.pdf").write_text("no pdf inside")
    for name, word in (("a.txt", "not a PDF"), ("b.pdf", "Can't open"), ("none.pdf", "not found")):
        with pytest.raises(PdfError, match=word):
            R.read_pdf(str(tmp_path / name))


def test_parallel_calls_with_trace(tmp_path):
    f = make(tmp_path / "p.pdf", [text_page(), scan_page()])
    before = (tmp_path / "p.pdf").read_bytes()
    with ThreadPoolExecutor(8) as ex:
        jobs = [ex.submit(R.read_pdf, f) if i % 2 else ex.submit(load_region, f, 1, None, 60) for i in range(24)]
        res = [j.result() for j in jobs]
    assert all(r[0]["page_count"] == 2 for r in res[1::2])
    assert (tmp_path / "p.pdf").read_bytes() == before


def test_tool_returns_json_then_labelled_pictures(tmp_path):
    f = make(tmp_path / "t.pdf", [text_page(), scan_page()])
    r = asyncio.run(server.mcp.call_tool("read_pdf", {"source": f}))
    kinds = [c.type for c in r.content]
    assert kinds == ["text", "text", "image", "text", "image"]
    assert json.loads(r.content[0].text)["page_count"] == 2 and "page 2" in r.content[3].text
