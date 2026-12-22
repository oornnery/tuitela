"""Table options: cursor modes, fixed columns and rows, sideways scroll, footer, column widths and grid styles."""

from pathlib import Path

import pytest

from tuitela import App, Model, Update
from tuitela.render.node import render_to_string
from tuitela.render.style import BORDERS
from tuitela.testing import Tester, assert_snapshot
from tuitela.widgets.data import cells
from tuitela.widgets.data.table import Table, TableState

SNAPSHOTS = Path(__file__).parent.parent.parent / "snapshots"
COLUMNS = ("name", "age", "city", "job")
ROWS = (
    ("ana", "31", "Recife", "pilot"),
    ("bia", "7", "Natal", "student"),
    ("caio", "12", "Belém", "student"),
    ("duda", "45", "Manaus", "chef"),
    ("enzo", "28", "Maceió", "nurse"),
)


class Sheet(Model):
    rows: TableState = TableState(COLUMNS, ROWS)
    picked: object = None
    sideways: int = 0  # → presses the table did not take


def picked(m: Sheet, value) -> Sheet:
    return m.set(picked=value)


def make(view, size=(40, 9)) -> Tester:
    update = Update()

    @update.key("right")
    def right(m: Sheet) -> Sheet:
        return m.set(sideways=m.sideways + 1)

    return Tester(App(Sheet(), update, view), size)


# ---------------------------------------------------------------- cursor modes


def cell_view(m: Sheet):
    return Table(m.rows, cursor="cell", on_pick=picked, id="t")


def column_view(m: Sheet):
    return Table(m.rows, cursor="column", on_pick=picked, id="t")


def test_the_cell_cursor_moves_with_the_four_arrows_and_picks_the_row_and_column():
    t = make(cell_view)
    t.press("down", "right", "right", "enter")
    assert t.model.rows.index == 1 and t.model.rows.column == 2
    assert t.model.picked == (ROWS[1], 2)
    t.press("left", " ")
    assert t.model.picked == (ROWS[1], 1)


def test_a_click_on_a_cell_marks_it_and_a_click_on_the_marked_cell_picks_it():
    t = make(cell_view)
    t.click(("t", 3, 2))
    assert (t.model.rows.index, t.model.rows.column) == (3, 2) and t.model.picked is None
    t.click(("t", 3, 2))
    assert t.model.picked == (ROWS[3], 2)


def test_the_column_cursor_moves_sideways_and_picks_the_column_index():
    t = make(column_view)
    t.press("right", "right", "enter")
    assert t.model.picked == 2
    t.click(("t", 4, 1))
    assert t.model.rows.column == 1
    t.click(("t", 0, 1))
    assert t.model.picked == 1


def test_the_column_cursor_scrolls_the_rows_with_the_vertical_keys():
    t = make(column_view, (40, 5))  # 3 rows fit under the header
    t.press("down")
    assert [line.split()[0] for line in t.screen().split("\n")[2:]] == ["bia", "caio", "duda"]
    t.press("end", "up")
    assert t.model.rows.index == 1  # the scroll stops where the last row shows: no dead key presses
    assert [line.split()[0] for line in t.screen().split("\n")[2:]] == ["bia", "caio", "duda"]


def test_the_cell_cursor_draws_only_the_marked_cell():
    t = make(cell_view, (36, 4))
    t.press("down", "right")
    assert_snapshot(t.app, 36, 4, SNAPSHOTS / "table_cell_cursor.txt", colors=True)


def test_the_column_cursor_draws_the_marked_column():
    t = make(column_view, (36, 4))
    t.press("right")
    assert_snapshot(t.app, 36, 4, SNAPSHOTS / "table_column_cursor.txt", colors=True)


def test_hints_follow_the_cursor():
    assert dict(Table(ROWS, columns=COLUMNS, cursor="cell").hints)["↑/↓/←/→"] == "move"
    assert dict(Table(ROWS, columns=COLUMNS, cursor="column").hints)["←/→"] == "move"
    assert dict(Table(ROWS, columns=COLUMNS).hints)["↑/↓"] == "move"


def test_bad_options_are_refused():
    with pytest.raises(ValueError, match="cursor"):
        Table(ROWS, columns=COLUMNS, cursor="diagonal")  # ty: ignore[invalid-argument-type]
    with pytest.raises(ValueError, match="editable"):
        Table(ROWS, columns=COLUMNS, cursor="column", editable=True)
    with pytest.raises(ValueError, match="grid"):
        Table(ROWS, columns=COLUMNS, grid="dots")  # ty: ignore[invalid-argument-type]
    with pytest.raises(ValueError, match="widths"):
        Table(ROWS, columns=COLUMNS, widths=(3, None))
    with pytest.raises(ValueError, match="footer"):
        Table(ROWS, columns=COLUMNS, footer=("a", "b", "c", "d", "e"))


def test_cell_cursor_edits_the_marked_cell():
    def view(m: Sheet):
        return Table(m.rows, cursor="cell", editable=True, id="t")

    t = make(view)
    t.press("down", "right", "enter", "ctrl+a").type("8").press("enter")
    assert t.model.rows.rows[1] == ("bia", "8", "Natal", "student")


# ---------------------------------------------------------------- fixed columns and rows, sideways scroll


def test_fixed_columns_stay_while_the_cell_cursor_scrolls_sideways():
    def view(m: Sheet):
        return Table(m.rows, cursor="cell", fixed_columns=1, id="t")

    t = make(view, (20, 8))
    assert "job" not in t.screen()
    t.press("right", "right", "right")
    header = t.screen().split("\n")[0]
    assert header.startswith("name") and "job" in header and "age" not in header


def test_a_row_table_scrolls_sideways_only_when_it_does_not_fit():
    def view(m: Sheet):
        return Table(m.rows, fixed_columns=1, id="t")

    wide = make(view, (60, 8))
    wide.press("right")
    assert wide.model.sideways == 1  # it fits: → goes on to the app
    narrow = make(view, (20, 8))
    narrow.press("right", "right", "right", "right", "right")
    assert narrow.model.sideways == 0
    header = narrow.screen().split("\n")[0]
    assert header.startswith("name") and "job" in header
    narrow.press("left")
    assert "city" in narrow.screen().split("\n")[0]  # one ← comes back one column: no dead key presses


def test_fixed_rows_stay_while_the_rows_scroll():
    def view(m: Sheet):
        return Table(m.rows, fixed_rows=1, id="t")

    t = make(view, (40, 5))
    t.press("end")
    lines = t.screen().split("\n")
    assert lines[2].startswith("ana") and lines[4].startswith("enzo") and "bia" not in t.screen()


# ---------------------------------------------------------------- footer, widths, grid


def test_the_footer_shows_under_the_rows_like_the_header():
    table = Table(ROWS[:2], columns=COLUMNS, footer=("total", "38"))
    assert table.measure(40)[1] == 6  # header, rule, 2 rows, rule, footer
    lines = render_to_string(table, 40, 6).split("\n")
    assert lines[4].startswith("─") and lines[5].startswith("total") and "38" in lines[5]


def test_widths_fix_some_columns_and_measure_the_others():
    lines = render_to_string(Table(ROWS, columns=COLUMNS, widths=(2, None, 3, None)), 40, 3).split("\n")
    assert lines[0].startswith("n…  age  ci…  job")
    assert lines[2].startswith("a…  31   Re…  pilot")


@pytest.mark.parametrize("grid", cells.GRIDS)
def test_each_grid_style(grid):
    table = Table(ROWS[:2], columns=COLUMNS[:3], grid=grid, footer=("2", "38", ""))
    w, h = table.measure(60)
    assert_snapshot(table, w, h, SNAPSHOTS / f"table_grid_{grid}.txt")


def test_the_full_grid_scrolls_sideways_with_its_lines():
    def view(m: Sheet):
        return Table(m.rows, cursor="cell", grid="full", fixed_columns=1, id="t")

    t = make(view, (24, 13))
    t.press("right", "right", "right")
    assert_snapshot(t.app, 24, 13, SNAPSHOTS / "table_grid_scrolled.txt")


def test_every_border_has_its_joints():
    assert set(cells.TEES) == set(BORDERS)


def test_the_window_helpers():
    assert cells.leftmost((4, 4, 4, 4), 1, 9, 1, 3) == 2
    assert cells.leftmost((4, 4, 4, 4), 1, 9, 1, 0) == 1
    assert cells.place_columns((4, 4, 4), 1, 2, 0, 9, 1) == ((0, 0, 4), (2, 5, 4))
    assert cells.row_window(9, 10, 1, 4, follow=True) == (1, 7, 6)
    assert cells.row_window(2, 10, 1, 4, follow=False) == (1, 3, 6)
    assert cells.row_window(0, 10, 0, 4, follow=True) == (0, 0, 6)


def test_a_striped_row_stops_at_the_right_edge_of_a_full_grid():
    from tuitela.render.node import render

    width = 30
    buf = render(Table((("a", 1), ("b", 2), ("c", 3)), columns=("n", "v"), zebra=True, grid="full"), width, 9)
    row = next(i for i, line in enumerate(buf.lines()) if line.startswith("│ b"))
    inside, past = buf.styles[row * width + 2], buf.styles[row * width + width - 2]
    assert inside[1] is not None and past[1] is None  # striped inside the grid, the table's background past it


def test_min_col_keeps_the_columns_from_moving_when_a_value_grows():
    short = Table((("1", "x"), ("2", "y")), columns=("n", "k"), min_col=4)
    longer = Table((("1", "x"), ("1000", "y")), columns=("n", "k"), min_col=4)
    assert short.measure(40) == longer.measure(40)
    assert render_to_string(short, 20, 4).split("\n")[0].index("k") == 6


def test_min_col_leaves_explicit_widths_alone():
    table = Table(ROWS, columns=COLUMNS, widths=(2, None, 3, None), min_col=5)
    assert render_to_string(table, 40, 3).split("\n")[0].startswith("n…  age    ci…  job")


def test_min_col_must_not_be_negative():
    with pytest.raises(ValueError, match="min_col"):
        Table(ROWS, columns=COLUMNS, min_col=-1)
