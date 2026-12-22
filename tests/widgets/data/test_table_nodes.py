"""Table cells that are nodes: drawn in the cell, measured, sorted and edited as their text."""

from tuitela import App, Model, Progress, Sparkline, Text
from tuitela.render.node import render, render_to_string
from tuitela.testing import Tester
from tuitela.widgets.data.table import Table, TableState

COLUMNS = ("name", "state", "load")
ROWS = (
    ("ana", Text("up", badge="success"), Sparkline([1, 4, 2, 8])),
    ("bia", Text("down", badge="error"), Progress(0.5)),
    ("caio", Text("idle"), "n/a"),
)


class Sheet(Model):
    rows: TableState = TableState(COLUMNS, ROWS)


def view(m: Sheet) -> Table:
    return Table(m.rows, editable=True)


def test_a_node_cell_is_drawn_and_widens_its_column() -> None:
    out = render_to_string(Table(ROWS, columns=COLUMNS), 40, 5).splitlines()
    assert " up " in out[2] and "▁" in out[2] and "█" in out[2]
    assert "━" in out[3] and "n/a" in out[4]


def test_a_node_cell_is_cut_to_its_column() -> None:
    out = render_to_string(Table(ROWS, columns=COLUMNS, widths=(5, 3, 2)), 20, 5).splitlines()
    assert out[2].split()[-1] == "▂█"  # the last values that fit


def test_a_text_cell_sorts_as_its_text_and_other_nodes_as_empty() -> None:
    state = TableState(COLUMNS, ROWS).sort_by(1)
    assert [state.shown(i)[0] for i in range(3)] == ["bia", "ana", "caio"]  # " down ", " up ", "idle"
    state = TableState(COLUMNS, ROWS).sort_by(2)
    assert state.shown(2)[0] == "caio"  # "n/a" sorts as text, after the empty nodes


def test_editing_a_text_cell_starts_from_its_text_and_saves_text() -> None:
    t = Tester(App(Sheet(), view), (40, 6))
    t.press("right", "enter")
    assert t.model.rows.editing.value == " up "
    t.type("!")
    t.press("enter")
    assert t.model.rows.rows[0][1] == " up !"


def test_a_marked_row_keeps_its_background_under_a_node() -> None:
    buf = render(Table(ROWS, columns=COLUMNS), 40, 5)
    row = 2 * buf.w  # the first row is marked
    node = buf.chars.index("▁", row) - row
    assert buf.styles[row + node][1] == buf.styles[row][1] is not None
    assert buf.styles[row + node][1] != buf.styles[row + buf.w + node][1]
