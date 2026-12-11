"""open_from_teamcenter helpers and orchestrator (no Solid Edge, no Teamcenter)."""
import pytest

from solid_edge_mcp.se import tc_open


def _exists(revs):
    calls = []

    def f(r):
        calls.append(r)
        return r in revs
    return f, calls


def test_latest_numeric_stops_after_two_misses():
    f, calls = _exists({"1", "2"})
    assert tc_open.latest_revision(f) == ("2", ["1", "2"])
    assert calls[:4] == ["1", "2", "3", "4"] and "5" not in calls


def test_latest_letters_and_numeric_wins():
    assert tc_open.latest_revision(_exists({"A", "B"})[0])[0] == "B"
    assert tc_open.latest_revision(_exists({"1", "A"})[0])[0] == "1"


def test_latest_none_found():
    with pytest.raises(ValueError, match="not found in Teamcenter"):
        tc_open.latest_revision(_exists(set())[0])


NAMES = ["x_dft.pdf", "x.par", "x.jt", "x.dft"]


def test_choose_file_defaults():
    assert tc_open.choose_file(NAMES, None) == "x.par"
    assert tc_open.choose_file(["x.dft", "x_dft.pdf"], None) == "x.dft"
    assert tc_open.choose_file(["x.asm", "x.dft"], None) == "x.asm"


def test_choose_file_ambiguous_lists_candidates():
    with pytest.raises(ValueError, match=r"a\.par.*b\.par"):
        tc_open.choose_file(["a.par", "b.par"], None)


def test_choose_file_given_and_missing():
    assert tc_open.choose_file(NAMES, "x.dft") == "x.dft"
    with pytest.raises(ValueError, match="x.par, x.jt, x.dft|not in this revision"):
        tc_open.choose_file(NAMES, "y.par")


def test_choose_file_case_and_spaces():
    assert tc_open.choose_file(NAMES, " X.PAR ") == "x.par"


def test_no_solid_edge_document():
    with pytest.raises(ValueError, match="no Solid Edge document"):
        tc_open.choose_file(["x.jt", "x_dft.pdf"], None)


def test_download_plan():
    assert tc_open.download_plan("x.par") == (False, 2, [89])
    assert tc_open.download_plan("x.psm") == (False, 2, [89])
    assert tc_open.download_plan("x.dft") == (False, 1, [90, 95])
    assert tc_open.download_plan("x.asm") == (True, 0, [89, 95])


# ---- orchestrator, with a fake Solid Edge + Teamcenter ----
import os  # noqa: E402
import time  # noqa: E402


class FakeTCE:
    def __init__(self, app, revs, files, tc_mode, fresh, download_raises, tuple_outs):
        self.app, self.revs, self.files, self.tc_mode = app, revs, files, tc_mode
        self.fresh, self.download_raises, self.tuple_outs = fresh, download_raises, tuple_outs
        self.calls, self.download_args = [], None

    def _o(self, v):
        return (v,) if self.tuple_outs else v

    def GetTeamCenterMode(self):  # noqa: N802
        self.calls.append(("GetTeamCenterMode",))
        return self._o(self.tc_mode)

    def GetPDMCachePath(self):  # noqa: N802
        self.calls.append(("GetPDMCachePath",))
        return self._o(str(self.app.cache))

    def DoesTeamCenterFileExists(self, item, rev):  # noqa: N802
        self.calls.append(("DoesTeamCenterFileExists", item, rev))
        return rev in self.revs

    def GetListOfFilesFromTeamcenterServer(self, item, rev):  # noqa: N802
        self.calls.append(("GetListOfFilesFromTeamcenterServer", item, rev))
        return list(self.files), len(self.files)

    def DownladDocumentsFromServerWithOptions(self, *args):  # noqa: N802
        self.calls.append(("DownladDocumentsFromServerWithOptions",) + args)
        self.download_args = args
        if self.download_raises:
            raise RuntimeError("download failed")
        if self.fresh:
            p = self.app.cache / args[2]
            p.write_text("x")
            (self.app.cache / (args[2] + ".xml")).write_text("x")
        return None


class FakeDoc:
    def __init__(self, path, read_only):
        self.FullName, self.Name, self.ReadOnly = str(path), os.path.basename(str(path)), read_only


class FakeDocs:
    def __init__(self, app, docs):
        self.app, self.docs = app, docs

    @property
    def Count(self):  # noqa: N802
        return len(self.docs)

    def Item(self, i):  # noqa: N802
        return self.docs[i - 1]

    def Open(self, path):  # noqa: N802
        if self.app.open_raises:
            raise RuntimeError("open failed")
        self.app.opened.append(path)
        d = FakeDoc(path, self.app.opens_read_only)
        self.docs.append(d)
        return d


class FakeApp:
    Caption = "Solid Edge 2026 - Teamcenter"

    def __init__(self, tmp_path, revs, files, fresh=True, preexisting_age_s=None, tc_mode=True, open_docs=(),
                 open_raises=False, download_raises=False, opens_read_only=True, tuple_outs=False):
        self.cache, self.opened, self.open_raises, self.opens_read_only = tmp_path, [], open_raises, opens_read_only
        self.globals = {89: False, 90: False, 95: False, 96: False}
        self.global_history = []
        self.tce = FakeTCE(self, revs, files, tc_mode, fresh, download_raises, tuple_outs)
        self.SolidEdgeTCE = self.tce
        self.Documents = FakeDocs(self, [FakeDoc(tmp_path / n, ro) for n, ro in open_docs])
        if preexisting_age_s is not None:
            old = time.time() - preexisting_age_s
            for n in files:
                for p in (tmp_path / n, tmp_path / (n + ".xml")):
                    p.write_text("old")
                    os.utime(p, (old, old))

    def GetGlobalParameter(self, key, _=None):  # noqa: N802
        return self.globals[key]

    def SetGlobalParameter(self, key, value):  # noqa: N802
        self.globals[key] = value
        self.global_history.append((key, value))


def test_opens_fresh_copy_read_only(tmp_path):
    app = FakeApp(tmp_path, revs={"1", "2"}, files=["x.par", "x.dft"])
    r = tc_open.open_from_teamcenter(app, "X")
    assert app.opened == [str(tmp_path / "x.par")]
    assert r["revision"] == "2" and r["file"] == "x.par" and r["read_only"] is True and r["already_open"] is False
    assert app.tce.download_args[5:8] == (True, False, 2)  # vbReadOnly, all_levels, level
    assert app.global_history == [(89, True), (89, False)] and app.globals[89] is False


def test_given_revision_skips_probing(tmp_path):
    app = FakeApp(tmp_path, revs={"1", "2"}, files=["x.par"])
    r = tc_open.open_from_teamcenter(app, "X", revision="1")
    assert r["revision"] == "1" and r["revisions_found"] is None
    assert [c for c in app.tce.calls if c[0] == "DoesTeamCenterFileExists"] == [("DoesTeamCenterFileExists", "X", "1")]


def test_stale_copy_refused(tmp_path):
    app = FakeApp(tmp_path, revs={"1"}, files=["x.par"], fresh=False, preexisting_age_s=600)
    with pytest.raises(ValueError, match="fresh copy"):
        tc_open.open_from_teamcenter(app, "X")
    assert app.opened == [] and app.global_history == []


def test_teamcenter_off_refused_first(tmp_path):
    app = FakeApp(tmp_path, revs={"1"}, files=["x.par"], tc_mode=False)
    with pytest.raises(ValueError, match="Teamcenter is not on"):
        tc_open.open_from_teamcenter(app, "X")
    assert [c[0] for c in app.tce.calls] == ["GetTeamCenterMode"]


def test_already_open_reports_state(tmp_path):
    app = FakeApp(tmp_path, revs={"1"}, files=["x.par"], open_docs=[("x.par", False)])  # (name, ReadOnly)
    r = tc_open.open_from_teamcenter(app, "X")
    assert r["already_open"] is True and r["read_only"] is False and "warning" in r
    assert not any(c[0].startswith("Downlad") for c in app.tce.calls) and app.opened == []


def test_globals_restored_when_open_fails(tmp_path):
    app = FakeApp(tmp_path, revs={"1"}, files=["x.asm"], open_raises=True)
    with pytest.raises(RuntimeError):
        tc_open.open_from_teamcenter(app, "X")
    assert app.globals[89] is False and app.globals[95] is False


def test_download_error_no_open(tmp_path):
    app = FakeApp(tmp_path, revs={"1"}, files=["x.par"], download_raises=True)
    with pytest.raises(RuntimeError):
        tc_open.open_from_teamcenter(app, "X")
    assert app.opened == [] and app.global_history == []


def test_not_read_only_warns(tmp_path):
    app = FakeApp(tmp_path, revs={"1"}, files=["x.par"], opens_read_only=False)
    r = tc_open.open_from_teamcenter(app, "X")
    assert r["read_only"] is False and "warning" in r


def test_tuple_out_params(tmp_path):
    app = FakeApp(tmp_path, revs={"1"}, files=["x.par"], tuple_outs=True)
    assert tc_open.open_from_teamcenter(app, "X")["full_path"] == str(tmp_path / "x.par")
