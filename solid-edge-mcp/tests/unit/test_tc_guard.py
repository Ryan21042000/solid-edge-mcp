"""Teamcenter guard: SolidEdgeTCE only in se/tc_open.py, only allowlisted members, banned names nowhere."""
import re
from pathlib import Path

import solid_edge_mcp

SRC = Path(solid_edge_mcp.__file__).parent
BANNED = ("GetAllRevisions", "CheckOut", "CheckIn", "ReviseToTeamCenter", "SaveAsToTeamCenter", "DeleteFiles",
          "DeleteProject", "DeleteAllProjects", "SetTeamCenterMode", "ExecuteWorkflow", "ImportDocumentsToServer",
          "OnUndoCheckOut", "OnSynchronizeFile", "SetSEECOptions", "SEECEvents", "BIDM", "RunMacro", "StartCommand")


def test_solidedgetce_only_in_tc_open():
    users = [p.relative_to(SRC).as_posix() for p in SRC.rglob("*.py") if "SolidEdgeTCE" in p.read_text("utf-8")]
    assert users == ["se/tc_open.py"]


def test_banned_names_nowhere():
    hits = {p.name: [b for b in BANNED if b in p.read_text("utf-8")] for p in SRC.rglob("*.py")}
    assert not {k: v for k, v in hits.items() if v}


def test_tc_open_uses_only_allowlisted_members():
    from solid_edge_mcp.se import tc_open
    used = set(re.findall(r"\btce\.(\w+)", (SRC / "se/tc_open.py").read_text("utf-8")))
    assert used and used <= set(tc_open.ALLOWED_TCE)
    assert set(tc_open.ALLOWED_TCE) == {"GetTeamCenterMode", "GetPDMCachePath", "DoesTeamCenterFileExists",
                                        "GetListOfFilesFromTeamcenterServer", "DownladDocumentsFromServerWithOptions"}
