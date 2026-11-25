"""Pick dialogs: file, date, color and settings."""

from datetime import date
from pathlib import Path
from typing import Any

import pytest

from tuitela import (
    App,
    Setting,
    Text,
    Update,
    settings,
)
from tuitela.testing import Tester
from tuitela.widgets.dialogs.color import pick_color
from tuitela.widgets.dialogs.date import pick_date
from tuitela.widgets.dialogs.file import pick_file

GOT: list = []  # what the dialog answered: ("pick", value), ("cancel", None)...


def picked(m, value):
    GOT.append(("pick", value))
    return m


def cancelled(m):
    GOT.append(("cancel", None))
    return m


CALLS: dict[str, Any] = {"on_pick": picked, "on_cancel": cancelled}


def changed(m, change):
    GOT.append(("change", change.key, change.value))
    return m


def closed(m):
    GOT.append(("close", None))
    return m


def run_dialog(cmd, size=(80, 24)):
    GOT.clear()
    update = Update()
    update.key("o")(lambda m: (m, cmd))
    return Tester(App(0, update, lambda m: Text("background")), size=size), GOT


def test_pick_file_navigates_filters_and_picks(tmp_path: Path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "guide.md").write_text("x")
    (tmp_path / "readme.txt").write_text("x")
    (tmp_path / ".hidden").write_text("x")
    t, got = run_dialog(pick_file(tmp_path, **CALLS))
    t.press("o")
    screen = t.screen()
    assert "docs" in screen and "readme.txt" in screen and ".hidden" not in screen
    t.press("enter")  # opens docs (first item)
    assert "guide.md" in t.screen()
    t.press("down", "enter")
    assert got[-1] == ("pick", tmp_path / "docs" / "guide.md")
    t.press("o").type("read").press("enter")
    assert got[-1] == ("pick", tmp_path / "readme.txt")
    t.press("o", "esc")
    assert got[-1] == ("cancel", None)


def test_pick_file_only_dirs_and_unreadable(tmp_path: Path):
    (tmp_path / "a").mkdir()
    (tmp_path / "f.txt").write_text("x")
    t, got = run_dialog(pick_file(tmp_path, **CALLS, only_dirs=True))
    t.press("o")
    assert "f.txt" not in t.screen()
    t.press("enter")
    assert got[-1] == ("pick", tmp_path / "a")
    with pytest.raises(ValueError):
        pick_file(tmp_path / "f.txt", **CALLS)
    t, _ = run_dialog(pick_file(tmp_path / "a", **CALLS))
    t.press("o")
    assert "empty folder" in t.screen()


def test_pick_date_moves_and_picks():
    t, got = run_dialog(pick_date(date(2024, 1, 31), **CALLS))
    t.press("o")
    assert "january 2024" in t.screen()
    t.press("pgdn", "enter")  # february has no 31st: goes to the 29th
    t.press("o", "right", "down", "enter")
    t.press("o", "left", "up", "pgup", "enter")
    assert got == [("pick", date(2024, 2, 29)), ("pick", date(2024, 2, 8)),
                   ("pick", date(2023, 12, 23))]


def test_pick_color_grid_and_preview():
    with pytest.raises(ValueError):
        pick_color("blue", **CALLS)
    t, got = run_dialog(pick_color("#7aa2f7", **CALLS))
    t.press("o")
    assert "#7aa2f7" in t.screen()
    t.press("enter")
    t.press("o", "right", "enter")
    assert got[0][1].startswith("#") and len(got[0][1]) == 7
    assert got[1][1] != got[0][1]


def test_pick_file_save_names_the_file_and_confirms_overwrite(tmp_path: Path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "readme.txt").write_text("x")
    t, got = run_dialog(pick_file(tmp_path, **CALLS, save=True, name="new.txt"))
    t.press("o")
    assert "Save file" in t.screen() and "new.txt" in t.screen()
    t.press("enter")
    assert got[-1] == ("pick", tmp_path / "new.txt") and not (tmp_path / "new.txt").exists()
    t.press("o", "tab", "right", "enter")  # tab focuses the folders, → opens docs: it becomes the destination
    assert got[-1] == ("pick", tmp_path / "docs" / "new.txt")
    t.press("o").click(("file-item", 1)).click(("file-item", 1))  # picking a file in the tree copies its name
    assert t.dialog.field.value == "readme.txt" and t.focus == ("field",)
    t.press("enter")  # it exists: a confirm opens above the file dialog
    assert "already exists" in t.screen() and len(got) == 2
    t.press("esc")
    assert t.dialog is not None and "already exists" not in t.screen()
    t.press("enter", "y")
    assert got[-1] == ("pick", tmp_path / "readme.txt") and t.dialog is None
    t.press("o", *["backspace"] * len("new.txt"), "enter")  # no name: nothing is saved
    assert t.dialog is not None and len(got) == 3
    t.type("a/b").press("enter")
    assert t.dialog is not None
    with pytest.raises(ValueError, match="do not go together"):
        pick_file(tmp_path, save=True, only_dirs=True)


def test_settings_dialog_changes_live_and_closes():
    items = [Setting("md", "Markdown", True, help="formats"), Setting("mode", "Mode", "auto", options=("read", "auto"))]
    t, got = run_dialog(settings(items, on_change=changed, on_close=closed))
    t.press("o", " ")
    assert "formats" in t.screen() and got == [("change", "md", False)]
    t.press("left")  # already off: nothing changes, nothing is sent
    t.press("down", "right", "right")
    assert got[1:] == [("change", "mode", "read"), ("change", "mode", "auto")]
    t.click(("setting", 0)).click(("setting", 0)).press("esc")  # the first click marks the row
    assert got[-2:] == [("change", "md", True), ("close", None)] and t.dialog is None
    with pytest.raises(ValueError, match="is not in"):
        Setting("x", "X", "z", options=("a", "b"))
    with pytest.raises(ValueError, match="True or False"):
        Setting("x", "X", "yes")
