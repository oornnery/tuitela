"""The chat on an 80x24 terminal: no side panel squeezing the conversation, a help that scrolls."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.ui import commands
from chat.ui import view as chat_view
from chat.ui.state import Chat
from chat.ui.update import update
from chat.ui.view import view

from tuitela import App, AppKeys
from tuitela.testing import Tester


@pytest.fixture(autouse=True)
def no_disk_writes(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setattr(chat_view, "ROOT", Path("/work/project"))
    monkeypatch.setattr(chat_view, "BRANCH", "main")


def chat_at(size: tuple[int, int]) -> Tester:
    return Tester(App(Chat(), update, view, keys=AppKeys(quit=("ctrl+c",)), confirm_quit=commands.exit_question), size)


def test_side_panel_shows_only_when_the_terminal_is_wide_enough():
    assert "▾ Context" in chat_at((100, 32)).screen()
    assert "▾ Context" not in chat_at((80, 24)).screen()


def test_help_fits_a_short_terminal_and_its_descriptions_wrap_under_themselves():
    lines = chat_at((80, 24)).press("?").screen().splitlines()
    assert any("press any key to close" in line for line in lines)
    first = next(i for i, line in enumerate(lines) if "/new " in line)
    assert lines[first + 1].index("saved)") == lines[first].index("start a new")  # wraps under the description
