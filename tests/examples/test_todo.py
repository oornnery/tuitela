import importlib.util
import sys
from pathlib import Path

from tuitela import App, Click
from tuitela.testing import Tester, assert_snapshot

_spec = importlib.util.spec_from_file_location("todo", Path(__file__).parents[2] / "examples" / "todo.py")
assert _spec is not None and _spec.loader is not None
todo = importlib.util.module_from_spec(_spec)
sys.modules["todo"] = todo
_spec.loader.exec_module(todo)

Todos = todo.Todos


def _tester(model=None) -> Tester:
    return Tester(App(model or Todos(), todo.update, todo.view), (60, 16))


def titles(t: Tester) -> list[str]:
    return [item.title for item in t.model.todos.items]


def test_the_list_has_the_focus_and_enter_checks_the_marked_task():
    t = _tester()
    assert t.focus == ("todos",)
    t.press("enter")
    assert t.model.todos.items[0].done
    t.press("down", " ")
    assert not t.model.todos.items[1].done


def test_tab_to_the_field_type_and_enter_adds_a_task_with_a_toast():
    t = _tester()
    t.press("tab").type("milk").press("enter")
    assert titles(t) == ["learn tuitela", "write a todo app", "milk"]
    assert t.model.draft.value == "" and t.toasts == ["task added"]
    t.press("enter")  # an empty draft is ignored
    assert len(t.model.todos) == 3


def test_rename_fills_the_field_moves_the_focus_and_enter_saves():
    t = _tester()
    t.press("e")
    assert t.focus == ("draft",) and t.model.draft.value == "learn tuitela" and "rename" in t.screen()
    t.press(*["backspace"] * 7).type("python").press("enter")
    assert titles(t)[0] == "learn python" and not t.model.editing and t.focus == ("todos",)


def test_esc_cancels_the_rename():
    t = _tester()
    t.press("e", "x", "esc")
    assert titles(t)[0] == "learn tuitela" and t.focus == ("todos",) and t.model.draft.value == ""


def test_q_types_in_the_field_and_quits_from_the_list():
    t = _tester()
    t.press("tab", "q")
    assert t.model.draft.value == "q" and t.running
    t.press("shift+tab", "q")
    assert not t.running


def test_clear_done_asks_first_and_only_when_something_is_done():
    t = _tester()
    t.press("c")
    assert "Remove 1 done task?" in t.screen()
    t.press("left", "enter")
    assert titles(t) == ["learn tuitela"]
    t.press("c")
    assert t.dialog is None  # nothing is done: the shortcut is off (and not in the footer)
    assert "clear done" not in t.screen()


def test_a_click_marks_a_task_and_a_second_click_checks_it():
    t = _tester()
    t.press("tab")  # the focus is on the field: the click moves it back to the list
    second = next(rect for target, rect in t.app._last.regions if isinstance(target, tuple) and target[1:] == (1,))
    t.send(Click(second.x + 2, second.y))
    assert t.focus == ("todos",) and t.model.todos.index == 1 and t.model.todos.items[1].done is True
    t.send(Click(second.x + 2, second.y))
    assert t.model.todos.items[1].done is False


def test_n_goes_to_the_field_and_x_deletes_with_undo_in_place():
    t = _tester()
    t.press("n").type("nx").press("enter")  # in the field the letters type
    assert titles(t) == ["learn tuitela", "write a todo app", "nx"]
    t.press("shift+tab", "home", "x")
    assert titles(t) == ["write a todo app", "nx"] and "learn tuitela" in t.toasts[-1]
    t.press("u")
    assert titles(t)[0] == "learn tuitela" and t.model.todos.index == 0 and t.model.removed is None
    t.press("x", "x", "x")
    assert titles(t) == [] and "n adds a task" in t.screen()
    t.press("x")  # nothing left: the shortcut is off
    assert t.model.removed is not None


def test_undo_waits_for_the_rename_to_end():
    t = _tester()
    t.press("x", "e", "shift+tab", "u", "tab", "enter")  # u would move the cursor, and the name go to another task
    assert titles(t) == ["write a todo app"]
    t.press("u")
    assert titles(t) == ["learn tuitela", "write a todo app"]


def test_the_rename_stays_with_its_task_when_the_mark_moves():
    t = _tester()
    t.press("e", "shift+tab", "down", "tab").type("!").press("enter")
    assert titles(t) == ["learn tuitela!", "write a todo app"]


def test_the_frame_snapshot():
    assert_snapshot(App(Todos(), todo.update, todo.view), 60, 14,
                    Path(__file__).parents[1] / "snapshots" / "todo.txt")
