"""save_picture: a blank (not yet painted) sheet picture is retried, and reported if it stays blank."""
from PIL import Image

from solid_edge_mcp.se import draft_sheets


class _Win:
    def __init__(self, blank_shots):
        self.blank_shots, self.shots, self.updates = blank_shots, 0, 0

    def FitEx(self, _):
        pass

    def Update(self):
        self.updates += 1

    def SaveAsImage(self, path, w, h):
        self.shots += 1
        im = Image.new("RGB", (w, h), "white")
        if self.shots > self.blank_shots:
            im.putpixel((1, 1), (0, 0, 0))
        im.save(path)


def test_painted_sheet_is_saved_once(tmp_path):
    win = _Win(0)
    assert draft_sheets.save_picture(win, tmp_path / "a.png", 20, 10, wait_s=0)
    assert (win.shots, win.updates) == (1, 0)


def test_blank_is_refreshed_and_retried(tmp_path):
    win = _Win(1)
    assert draft_sheets.save_picture(win, tmp_path / "a.png", 20, 10, wait_s=0)
    assert (win.shots, win.updates) == (2, 1)


def test_still_blank_is_reported(tmp_path):
    win = _Win(9)
    assert not draft_sheets.save_picture(win, tmp_path / "a.png", 20, 10, wait_s=0)
    assert win.shots == 3
