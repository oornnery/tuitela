"""Table: plain rows kept by the App, TableState, sorting, selecting, dragging and cell editing."""

from tuitela import App, Model, MouseMove, Release, Scroll, Update
from tuitela.testing import Tester
from tuitela.widgets.data.table import Table, TableState

COLUMNS = ("name", "age")
ROWS = (("ana", "31"), ("bia", "7"), ("caio", "12"))


class Sheet(Model):
    rows: TableState = TableState(COLUMNS, ROWS)
    picked: tuple = ()
    sorted: tuple = ()
    edits: tuple = ()


def picked(m: Sheet, row) -> Sheet:
    return m.set(picked=row)


def sorted_by(m: Sheet, sort) -> Sheet:
    return m.set(sorted=sort)


def save_cell(m: Sheet, edit) -> Sheet:
    return m.set(edits=(*m.edits, edit))


def plain_view(m: Sheet):
    return Table(ROWS, columns=COLUMNS, on_select=picked, id="t")


def state_view(m: Sheet):
    return Table(m.rows, on_select=picked, on_sort=sorted_by, id="t")


def editable_view(m: Sheet):
    return Table(m.rows, editable=True, on_edit=save_cell, id="t")


def make(view, size=(30, 6)) -> Tester:
    return Tester(App(Sheet(), Update(), view), size)


def test_plain_rows_the_app_keeps_the_marked_row_keys_and_wheel():
    t = make(plain_view)
    t.press("down", "enter")
    assert t.model.picked == ("bia", "7")
    t.send(Scroll(1, 3, 1)).press("enter")
    assert t.model.picked == ("caio", "12")
    t.press("home", " ")
    assert t.model.picked == ("ana", "31")


def test_a_click_marks_a_row_and_a_click_on_the_marked_row_selects_it():
    t = make(state_view)
    t.click(("t", 2))
    assert t.model.rows.index == 2 and t.model.picked == ()
    t.click(("t", 2))
    assert t.model.picked == ("caio", "12")


def test_a_header_click_sorts_numbers_as_numbers_and_flips_on_the_second_click():
    t = make(state_view)
    t.click(("t", 2))  # mark caio
    t.click(("t", "header", 1))
    assert t.model.sorted == (1, False)
    assert [t.model.rows.shown(i)[0] for i in range(3)] == ["bia", "caio", "ana"]
    assert t.model.rows.current == ("caio", "12")  # the mark stays on its row
    assert "age ▲" in t.screen()
    t.click(("t", "header", 1))
    assert t.model.sorted == (1, True) and "age ▼" in t.screen()
    assert t.model.rows.rows == ROWS  # sorting only changes the order shown


def test_plain_rows_keep_the_sort_when_the_app_draws_them_again():
    t = make(plain_view)
    t.click(("t", "header", 0)).click(("t", "header", 0))  # name, descending
    lines = t.screen().split("\n")
    assert lines[2].startswith("caio") and lines[4].startswith("ana")


def test_with_rows_follows_the_marked_row():
    s = TableState(COLUMNS, ROWS, index=1)
    moved = s.with_rows((ROWS[2], ROWS[1], ROWS[0]))
    assert moved.current == ("bia", "7") and moved.index == 1
    assert s.with_rows(ROWS[:1]).index == 0


def test_editing_a_cell_with_enter_saves_and_esc_cancels():
    t = make(editable_view, (30, 7))
    t.press("down", "right", "enter")  # mark bia's age and edit it
    assert t.model.rows.editing is not None and t.app._last.cursor is not None
    t.press("backspace").type("8").press("enter")
    assert t.model.edits == ((1, 1, "8"),) and t.model.rows.rows[1] == ("bia", "8")
    t.press("enter", "backspace", "esc")
    assert t.model.rows.editing is None and t.model.rows.rows[1] == ("bia", "8")


def test_a_click_on_the_marked_cell_edits_it_and_a_click_elsewhere_cancels():
    t = make(editable_view, (30, 7))
    t.click(("t", 0))  # marks the row and focuses the table
    t.click(("t", 0, 0))
    assert t.model.rows.editing is not None and t.model.rows.editing.value == "ana"
    t.click(("t", 2))
    assert t.model.rows.editing is None and t.model.rows.index == 2


class Board(Model):
    rows: TableState = TableState(COLUMNS, ROWS, draggable=True)


def board_view(m: Board):
    return Table(m.rows, id="t")


def test_a_draggable_table_moves_the_dropped_row():
    t = Tester(App(Board(), Update(), board_view), (30, 6))
    t.click(("t", 0))
    assert t.model.rows.dragging == 0
    t.send(MouseMove(1, 4, "left"))  # over caio
    assert "▶" in t.screen()
    t.send(Release(1, 4))
    assert [r[0] for r in t.model.rows.rows] == ["bia", "caio", "ana"] and t.model.rows.index == 2
