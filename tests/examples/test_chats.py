"""Several conversations at once in the chat example: each with its folder, its run and its state."""

import asyncio
import sys
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent import store
from chat.agent.bridge import NO, YES, Ask
from chat.agent.stream import Changed, Compacted, Delta, Done, Failed
from chat.ui import commands
from chat.ui.state import FAILED, IDLE, NEEDS_INPUT, REVIEW, WORKING, Chat, Edit, Entry
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.models.test import TestModel

from tuitela import App, AppKeys, Key
from tuitela.testing import Tester

WIDE, NARROW = (150, 36), (100, 32)


@pytest.fixture(autouse=True)
def no_disk_writes(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))


def opened(*, size: tuple[int, int] = WIDE, **kw) -> Tester:
    start: dict[str, Any] = {"model": TestModel(), "root": Path("/work/api"), "branch": "main", "session": "s1", **kw}
    app = App(Chat(**start), update, view, keys=AppKeys(quit=("ctrl+c",)), confirm_quit=commands.exit_question)
    return Tester(app, size)


def asked(run: int) -> Ask:
    future = asyncio.new_event_loop().create_future()
    return Ask(run, "permission", "Run command?", "ls -la", "", (YES, NO), future=future)


def two_chats(**kw) -> Tester:
    """The first chat is answering; the second, just created, is on the screen."""
    t = opened(**kw)
    t.type("fix the parser").press("enter")
    t.press("ctrl+n")
    return t


def first(t: Tester):
    return next(c for c in t.model.others if c.number == 1)


def test_a_new_chat_opens_while_the_first_one_answers():
    t = two_chats()
    m = t.model
    assert m.number == 2 and not m.entries and not m.busy and m.status == IDLE
    assert first(t).busy and first(t).status == WORKING
    assert m.root == Path("/work/api") and m.session != first(t).session
    assert "fix the parser" in t.screen() and "Working" in t.screen()  # the list of chats


def test_an_answer_reaches_the_chat_that_asked_for_it():
    t = two_chats()
    run = first(t).run
    t.type("half a question")
    t.batch(Delta(run, "the parser "), Delta(run, "is fixed"))
    assert not t.model.entries and first(t).entries[-1].text == "the parser is fixed"
    t.send(Done(run, ("history",), (10, 5), 15))
    assert first(t).history == ("history",) and first(t).status == REVIEW and "Ready for review" in t.screen()
    assert "fix the parser" in t.toasts[-1]
    t.press("alt+up")
    assert t.model.number == 1 and t.model.status == IDLE and "the parser is fixed" in t.screen()
    t.press("alt+down")
    assert t.model.number == 2 and t.model.draft.value == "half a question"  # each chat keeps its own text


def test_two_chats_answer_side_by_side_with_different_runs():
    t = two_chats()
    t.type("write the docs").press("enter")
    one, two = first(t).run, t.model.run
    assert one != two and t.model.busy
    t.batch(Delta(one, "A"), Delta(two, "B"), Delta(one, "A"))
    assert t.model.entries[-1].text == "B" and first(t).entries[-1].text == "AA"


def test_a_chat_that_needs_input_waits_without_a_dialog_until_it_is_opened():
    t = two_chats()
    request = asked(first(t).run)
    t.send(request)
    assert first(t).status == NEEDS_INPUT and "Needs input" in t.screen() and "ls -la" not in t.screen()
    assert "fix the parser" in t.toasts[-1] and not request.future.done()
    t.press("alt+up")
    assert "ls -la" in t.screen()
    t.press("1")
    assert request.future.result() == YES and t.model.asks == () and t.model.status == WORKING


def test_failed_and_changed_files_have_their_own_state():
    t = opened()
    t.type("x").press("enter").send(Failed(t.model.run, "Boom"))
    assert t.model.status == FAILED
    t.type("again").press("enter")
    assert t.model.status == WORKING
    run = t.model.run
    t.batch(Changed(run, "a.py", "+one"), Changed(run, "a.py", "+two"), Done(run, (), (1, 1)))
    assert [e.path for e in t.model.edits] == ["a.py"] and t.model.edits[0].diff == "+one\n+two"
    assert t.model.status == REVIEW
    t.type("thanks").press("enter").send(Done(t.model.run, (), (1, 1)))
    assert t.model.status == IDLE  # going on means the changes were seen


def test_the_chat_list_is_clicked_and_grouped_by_project(tmp_path):
    (tmp_path / "site").mkdir()
    t = two_chats()
    t.type(f"/project {tmp_path / 'site'}").press("enter")
    m = t.model
    assert m.root == (tmp_path / "site").resolve() and m.mode == "read-only"
    screen = t.screen()
    assert "api" in screen and "site" in screen
    t.click(("chat", 1))
    assert t.model.number == 1 and t.model.root == Path("/work/api")


def test_an_empty_chat_moves_to_the_project_and_a_wrong_folder_says_so(tmp_path):
    t = opened()
    t.type(f"/project {tmp_path}").press("enter")
    assert t.model.root == tmp_path.resolve() and t.model.others == ()  # nothing said yet: the same chat moves
    t.type("/project nowhere").press("enter")
    assert t.model.root == tmp_path.resolve() and "not a folder" in t.model.entries[-1].text


def test_a_narrow_screen_says_who_needs_you_and_finds_chats():
    t = two_chats(size=NARROW)
    t.send(asked(first(t).run))
    assert "2 chats" in t.screen() and "1 needs input" in t.screen()
    t.press("ctrl+g")
    assert "fix the parser" in t.screen() and "Needs input" in t.screen()
    t.press("esc").press("ctrl+g").type("parser").press("enter")
    assert t.model.number == 1


def test_closing_a_chat_that_answers_asks_first_and_stops_it():
    t = two_chats().press("alt+up")
    token = t.model.token
    t.type("/close").press("enter")
    assert "Close" in t.screen() and t.model.number == 1
    t.press("left", "enter")
    assert t.model.number == 2 and t.model.others == () and token.cancelled
    t.type("/close").press("enter")
    assert t.model.number == 3 and not t.model.entries  # the last one leaves an empty chat


def test_new_sessions_never_share_a_file():
    t = two_chats()
    t.type("/new").press("enter")
    assert t.model.number == 2  # an empty chat is already new
    t.type("one").press("enter").press("ctrl+n").type("two").press("enter").press("ctrl+n")
    sessions = [t.model.session, *(c.session for c in t.model.others)]
    assert len(set(sessions)) == 4


def test_a_saved_chat_comes_back_in_its_project_or_is_switched_to(tmp_path):
    entry = {"role": "user", "text": "old talk"}
    store.save_session("20261123-100000", "x/y", [entry], (), root=str(tmp_path))()
    t = opened(entries=(Entry("user", "current"),))
    t.send(store.load_session("20261123-100000")())
    assert t.model.number == 2 and t.model.root == tmp_path and t.model.entries[0].text == "old talk"
    t.press("alt+up").send(store.load_session("20261123-100000")())
    assert t.model.number == 2 and len(t.model.others) == 1  # already open: no second copy writing the same file
    assert store.saved_projects() == (tmp_path,)


def test_the_project_picker_lists_the_folders_in_use_and_takes_a_path(tmp_path):
    t = opened(entries=(Entry("user", "hi"),), root=tmp_path)
    t.type("/project").press("enter")
    assert tmp_path.name in t.screen() and "Another folder…" in t.screen()
    t.type("another").press("enter")
    assert "Open a project" in t.screen()
    (tmp_path / "web").mkdir()
    t.press("end").type("/web").press("enter")
    assert t.model.root == tmp_path / "web" and t.model.number == 2


def test_commands_that_change_the_answer_wait_for_it():
    t = opened()
    t.type("hi").press("enter").type("/compact").press("enter")
    assert "waits for the answer" in t.toasts[-1] and t.model.draft.value == "/compact"
    t.press("esc")
    assert t.model.token.cancelled


def test_quitting_counts_the_chats_still_working():
    t = two_chats()
    assert "1 chat is still working" in commands.exit_question(t.model)


def test_the_agent_of_a_chat_works_in_the_folder_of_its_project(tmp_path):
    (tmp_path / "only_here.txt").write_text("x")
    t = opened(root=tmp_path, model=TestModel(call_tools=["list_directory"]))
    m, cmds = update(t.type("list").model, Key("enter"))

    async def go(m):
        async for msg in cmds[0]():
            r = update(m, msg)
            m = r[0] if isinstance(r, tuple) else r
        return m

    done = asyncio.run(go(m))
    assert any("only_here.txt" in e.received for e in done.entries)


def test_a_closed_chat_never_lends_its_run_to_another():
    t = opened(entries=(Entry("user", "one"),), history=("h",)).press("ctrl+n")
    t.type("two").press("enter")
    gone = t.model.run
    t.type("/close").press("enter").press("left", "enter")
    t.type("again").press("enter")
    assert t.model.number == 1 and t.model.run != gone
    t.send(Compacted(gone, "text", ("summary of the closed one",), (0, 0)))
    assert t.model.history == ("h",) and t.model.busy


def test_each_chat_has_its_own_terminal(tmp_path):
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
    t = opened(root=tmp_path / "a", entries=(Entry("user", "x"),)).press("f3")
    first = t.model.term
    t.press("f3").type(f"/project {tmp_path / 'b'}").press("enter")
    assert t.model.term is None and not t.model.term_open
    t.press("f3")
    assert t.model.term.cwd == str(tmp_path / "b") and t.model.others[0].term is first
    m = commands.terminal_closed(t.model, 1)  # the shell of the chat that is not on the screen ends
    assert m.number == 2 and m.term_open and "terminal closed" in m.others[0].entries[-1].text


def test_a_folder_that_cannot_be_resolved_is_an_error_message_and_a_moved_chat_asks_again(tmp_path):
    t = opened(mode="full")
    t.type("/project ~no-such-user-here/x").press("enter")
    assert "not a folder" in t.model.entries[-1].text
    t = opened(mode="full", remembered={"ls"}).type(f"/project {tmp_path}").press("enter")
    assert t.model.number == 1 and t.model.mode == "read-only" and t.model.remembered == set()


def test_a_chat_is_saved_as_soon_as_you_write_in_it():
    _, cmds = update(opened().type("hello").model, Key("enter"))
    cmds[-1]()
    assert store.list_sessions() == [("s1", "hello")]


def test_an_emptied_or_compacted_chat_drops_its_old_state():
    m = opened(failed=True, edits=(Edit("a.py", "+x"),), history=("h",)).model
    assert commands.do_clear(m).status == IDLE
    assert commands.cmd_compact(m)[0].set(busy=False).status == IDLE
