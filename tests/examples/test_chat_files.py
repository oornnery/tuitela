"""The files of the project inside the chat example: the tree, the editor, the agent writing too, and focus mode."""

import sys
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("pydantic_ai_harness")
sys.path.insert(0, str(Path(__file__).parents[2] / "examples"))

from chat.agent.bridge import Changed
from chat.ui import commands
from chat.ui.bench import update as bench
from chat.ui.state import Chat, Entry
from chat.ui.update import update
from chat.ui.view import view
from pydantic_ai.models.test import TestModel

from tuitela import App, AppKeys
from tuitela.core.effects import Call
from tuitela.testing import Tester

WIDE, NARROW = (150, 36), (80, 24)


@pytest.fixture(autouse=True)
def no_disk_writes(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))


@pytest.fixture
def root(tmp_path) -> Path:
    base = tmp_path / "api"
    (base / "src").mkdir(parents=True)
    (base / "src" / "main.py").write_text("print('hi')\n")
    (base / "notes.txt").write_text("first note\nsecond note\n")
    return base


def opened(root: Path, size: tuple[int, int] = WIDE, **kw) -> Tester:
    start: dict[str, Any] = {"model": TestModel(), "root": root, "branch": "main", "session": "s1", **kw}
    app = App(Chat(**start), update, view, keys=AppKeys(quit=("ctrl+c",)), confirm_quit=commands.exit_question)
    return Tester(app, size, cmds=True)


def editing(root: Path, name: str = "notes.txt", **kw) -> Tester:
    return opened(root, **kw).type(f"/edit {name}").press("enter")


def ex(t: Tester, line: str) -> Tester:
    return t.type(":" + line).press("enter")


def text(t: Tester) -> str:
    return t.model.bench.editor.current.editor.text


def test_the_tree_shows_beside_the_conversation_and_enter_edits_a_file(root):
    t = opened(root).press("f6")
    assert "src/" in t.screen() and "notes.txt" in t.screen() and "Welcome to" in t.screen()
    assert "▾ Context" not in t.screen()  # the files take the place of the side panel
    t.press("down")
    assert "second note" in t.screen()  # the preview
    t.press("enter")
    assert t.model.bench.on_editor and text(t).startswith("first note")
    t.press("x")
    assert "notes.txt +" in t.screen()
    ex(t, "w")
    assert (root / "notes.txt").read_text() == "irst note\nsecond note\n"
    t.press("f6")
    assert not t.model.bench_shown and "▾ Context" in t.screen()
    t.type("hello")
    assert t.model.draft.value == "hello"


def test_letters_typed_in_the_prompt_do_not_reach_the_tree(root):
    t = opened(root).press("f6", "f6")
    t.app.model = t.model.set(bench_open=True)
    t.type("rnd e")
    assert t.model.draft.value == "rnd e" and (root / "notes.txt").exists()


def test_the_tree_creates_renames_and_deletes_inside_the_project(root):
    t = opened(root).press("f6", "end", "n").type("../out.txt").press("enter")
    assert not (root.parent / "out.txt").exists() and "not a valid name" in " ".join(t.toasts)
    t.press("n").type("todo.md").press("enter")
    assert (root / "todo.md").exists() and "todo.md" in t.screen()
    t.press("d").click("yes")
    assert not (root / "todo.md").exists()


def test_the_editor_opens_and_writes_only_inside_the_project(root):
    out = root.parent / "out.txt"
    out.write_text("private")
    (root / "link.txt").symlink_to(out)
    for name in ("../out.txt", str(out), "link.txt", "../new.txt"):
        t = opened(root).type(f"/edit {name}").press("enter")
        assert "outside api" in " ".join(t.toasts) and not t.model.bench.open
    t = editing(root).press("x")
    for line in ("w ../new.txt", "wq ../new.txt", "w link.txt", "e ../out.txt"):
        ex(t, line)
        assert len(t.model.bench.open) == 1 and t.model.bench.on_editor
    assert out.read_text() == "private" and not (root.parent / "new.txt").exists()


def test_closing_a_file_from_the_tree_leaves_the_keys_in_the_tree(root):
    t = editing(root).press("f6").type("/edit src/main.py").press("enter")
    t.send(Call(bench.pick_tab, 0)).send(Call(bench.close_tab, 2))
    assert len(t.model.bench.open) == 1 and not t.model.bench.on_editor
    assert t.focus == ("benches", 0, "files", "tree")


def test_an_open_file_follows_a_command_that_rewrites_it(root):
    t = editing(root)
    (root / "notes.txt").write_text("formatted\n")
    assert text(t.tick()) == "formatted\n"
    t.press("x")
    (root / "notes.txt").write_text("again\n")
    assert text(t.tick()) == "ormatted\n"  # what you typed is kept


def test_colon_q_closes_the_file_and_never_the_chat(root):
    t = editing(root)
    ex(t, "q")
    assert t.running and not t.model.bench.on_editor and "src/" in t.screen()
    t.press("end", "enter", "x")  # the keys are in the tree again
    ex(t, "q")
    assert "unsaved changes" in t.screen()
    t.press("esc")
    assert t.model.bench.on_editor
    ex(t, "wq")
    assert t.running and not t.model.bench.on_editor and (root / "notes.txt").read_text().startswith("irst")
    t.press("enter", "x")
    ex(t, "q!")
    assert t.running and not t.model.bench.on_editor and (root / "notes.txt").read_text().startswith("irst")
    t.press("enter")
    ex(t, "qa")
    assert t.running and t.model.bench.on_editor and "f6 hides" in " ".join(t.toasts)


@pytest.mark.parametrize("close", ["q", "bd"])
def test_closing_the_last_file_gives_the_keys_to_the_tree(root, close):
    t = editing(root)
    ex(t, close)
    assert not t.model.bench.editing and t.focus == ("benches", 0, "files", "tree")


def test_wq_over_what_the_agent_wrote_asks_and_then_closes_the_file(root):
    t = editing(root).press("x")
    (root / "notes.txt").write_text("written by the agent\n")
    ex(t, "wq")
    t.click("yes")
    assert t.running and not t.model.bench.on_editor and (root / "notes.txt").read_text().startswith("irst")


def test_the_open_file_follows_what_the_agent_writes(root):
    t = editing(root)
    t.app.model = t.model.set(run=7, busy=True)
    (root / "notes.txt").write_text("written by the agent\n")
    t.send(Changed(7, "notes.txt", "+written by the agent"))
    assert text(t) == "written by the agent\n" and "written by the agent" in t.screen()


def test_your_unsaved_changes_and_the_agents_do_not_overwrite_each_other(root):
    t = editing(root).press("x")
    t.app.model = t.model.set(run=7, busy=True)
    (root / "notes.txt").write_text("written by the agent\n")
    t.send(Changed(7, "notes.txt", "+written by the agent"))
    assert text(t).startswith("irst note") and "the assistant changed notes.txt too" in " ".join(t.toasts)
    ex(t, "w")
    assert "changed on disk" in t.screen() and (root / "notes.txt").read_text() == "written by the agent\n"
    t.press("esc")
    ex(t, "e!")
    assert text(t) == "written by the agent\n"


def test_a_new_file_of_the_agent_shows_in_the_tree(root):
    t = opened(root).press("f6")
    t.app.model = t.model.set(run=7, busy=True)
    (root / "fresh.py").write_text("x = 1\n")
    t.send(Changed(7, "fresh.py", "+x = 1"))
    assert "fresh.py" in t.screen()


def test_each_project_has_its_files_and_conversations_of_one_project_share_them(root, tmp_path):
    other = tmp_path / "web"
    other.mkdir()
    (other / "index.html").write_text("<p>hi</p>\n")
    t = editing(root, entries=(Entry("user", "hello"),)).press("x", "f6", "ctrl+n", "f6")
    assert t.model.number == 2 and text(t).startswith("irst note")  # the same project: the same open file
    t.press("f6").type(f"/project {other}").press("enter").press("f6")
    assert "index.html" in t.screen() and "notes.txt" not in t.screen()
    assert len(t.model.benches) == 2


def test_quitting_says_which_files_are_not_saved(root):
    t = editing(root).press("x", "f6", "ctrl+c")
    assert "notes.txt" in t.screen() and "Unsaved" in t.screen()


def test_a_binary_file_is_refused_and_the_tree_stays(root):
    (root / "blob.bin").write_bytes(b"\0\1\2")
    t = editing(root, "blob.bin")
    assert "binary" in " ".join(t.toasts) and "src/" in t.screen()


def test_on_a_narrow_terminal_the_files_take_the_place_of_the_conversation(root):
    t = opened(root, NARROW).press("f6")
    assert "src/" in t.screen() and "Welcome to" not in t.screen()
    t.press("f6")
    assert "Welcome to" in t.screen()


@pytest.mark.parametrize("size", [WIDE, (100, 30), NARROW])
def test_focus_mode_leaves_the_conversation_the_field_and_the_permissions(root, size):
    t = opened(root, size, mode="auto", entries=(Entry("user", "hello"),)).press("ctrl+n", "f7")
    screen = t.screen()
    assert "Welcome to" in screen and "ask something" in screen and f"{t.model.mode} · f7 ends focus" in screen
    for hidden in ("tuitela chat  ", "▾ Context", "+ new", "2 chats", "ctrl+c quit"):
        assert hidden not in screen
    t.type("/focus").press("enter")
    assert not t.model.focused and "ctrl+c quit" in t.screen()
