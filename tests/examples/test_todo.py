import importlib.util
import sys
from pathlib import Path

from tuitela import Click, Scroll
from tuitela.testing import assert_snapshot, press

_spec = importlib.util.spec_from_file_location("todo", Path(__file__).parents[2] / "examples" / "todo.py")
todo = importlib.util.module_from_spec(_spec)
sys.modules["todo"] = todo
_spec.loader.exec_module(todo)

Todo, Todos = todo.Todo, todo.Todos


def test_add_toggle_edit_delete_and_clear():
    m = press(todo.update, Todos(todos=()), "a", *"milk", "enter")
    assert m.todos == (Todo("milk"),) and m.mode == "list"

    m = press(todo.update, m, " ")
    assert m.todos[0].done

    m = press(todo.update, m, "e", *["backspace"] * 4, *"bread", "enter")
    assert m.todos == (Todo("bread", done=True),)

    m = press(todo.update, m, "a", "x", "enter")
    m = todo.update(m, todo.Confirmed("clear"))  # "c" asks for confirmation; here we confirm directly
    assert m.todos == (Todo("x"),) and m.sel.index == 0

    m = press(todo.update, m, "d")
    assert m.todos == () and m.sel.index == 0


def test_esc_cancels_and_empty_draft_is_ignored():
    m = press(todo.update, Todos(todos=()), "a", "enter", "esc")
    assert m.todos == () and m.mode == "list"


def test_q_types_while_editing_and_quits_in_list():
    m = press(todo.update, Todos(todos=()), "a", "q")
    assert m.draft.value == "q"
    assert press(todo.update, Todos(), "q", "d") == Todos()


def test_mouse_selects_then_toggles():
    m = todo.update(Todos(), Click(0, 0, target=("todos", 1)))
    assert m.sel.index == 1 and m.todos[1].done
    m = todo.update(m, Click(0, 0, target=("todos", 1)))
    assert not m.todos[1].done
    assert todo.update(m, Scroll(0, 0, -1)).sel.index == 0


def test_view_snapshot():
    assert_snapshot(todo.view(Todos()), 60, 14, Path(__file__).parents[1] / "snapshots" / "todo.txt")


def test_clear_done_asks_confirmation_through_the_app():
    from tuitela import App
    from tuitela.testing import Tester

    t = Tester(App(Todos(), todo.update, todo.view), (60, 16))
    t.press("c")
    assert "Remove 1 done task(s)?" in t.screen()
    t.press("left", "enter")
    assert t.model.todos == (Todo("learn tuitela"),)
