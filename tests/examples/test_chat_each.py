"""The chat builds a message again only when it changed: typing or a streamed token does not rebuild the whole
conversation."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent.stream import Delta
from chat.ui import commands
from chat.ui import view as chat_view
from chat.ui.state import Chat, Entry, Prefs
from chat.ui.update import update
from chat.ui.view import view

from tuitela import App, AppKeys
from tuitela.testing import Tester


@pytest.fixture
def built(tmp_path, monkeypatch):
    """The entries `entry_view` builds, in order."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setattr(chat_view, "ROOT", Path("/work/project"))
    monkeypatch.setattr(chat_view, "BRANCH", "main")
    seen: list[str] = []
    entry_view = chat_view.entry_view

    def counting(e, *args):
        seen.append(e.text)
        return entry_view(e, *args)

    monkeypatch.setattr(chat_view, "entry_view", counting)
    return seen


def conversation(tag: str, n: int = 30) -> tuple[Entry, ...]:
    return tuple(Entry("user" if i % 2 == 0 else "assistant", f"{tag} message {i}") for i in range(n))


def open_chat(**kw) -> Tester:
    chat = Chat(prefs=Prefs(intro=False), **kw)
    app = App(chat, update, view, keys=AppKeys(quit=("ctrl+c",)), confirm_quit=commands.exit_question)
    return Tester(app, (100, 32))


def test_typing_builds_no_message_again(built):
    t = open_chat(entries=conversation("typing"))
    first = len(built)
    t.type("hello there")
    assert first == 30 and len(built) == first
    assert "hello there" in t.screen()


def test_a_streamed_token_builds_only_the_answer_being_written(built):
    entries = (*conversation("stream"), Entry("assistant", ""))
    t = open_chat(entries=entries, busy=True, run=1)
    built.clear()
    for k in range(5):
        t.send(Delta(1, f"tok{k} "))
    assert len(built) == 5 and built[-1].startswith("tok0 tok1")
    assert "tok4" in t.screen()
