"""Grid column sizes, spans and auto columns; Dock (edges sized by their content); Fit (a child per width)."""

import pytest

from tuitela import Box, Col, Dock, Fit, Grid, Span, Text, render, render_to_string


def boxes(*names: str) -> list[Text]:
    return [Text(n, id=n) for n in names]


def rect_of(node, w: int, h: int, target: str):
    buf = render(node, w, h)
    return next(r for t, r in buf.regions if t == target)


# ---------------------------------------------------------------- Grid


def test_a_column_count_makes_equal_columns():
    assert render_to_string(Grid("a", "b", "c", columns=2, gap=0), 4, 2) == "a b\nc"
    assert [rect_of(Grid(*boxes("a", "b"), columns=2, gap=0), 10, 1, t).x for t in ("a", "b")] == [0, 5]


@pytest.mark.parametrize("columns", ["4 1fr 2fr", [4, "1fr", "2fr"], (4, "1fr", "2fr")])
def test_columns_take_fixed_widths_and_shares_of_the_rest(columns):
    grid = Grid(*boxes("a", "b", "c"), columns=columns, gap=0)
    assert [(rect_of(grid, 16, 1, t).x, rect_of(grid, 16, 1, t).w) for t in ("a", "b", "c")] == [(0, 4), (4, 4), (8, 8)]


def test_gaps_come_out_of_the_shares():
    grid = Grid(*boxes("a", "b"), columns="1fr 1fr", gap=(0, 2))
    assert [(rect_of(grid, 12, 1, t).x, rect_of(grid, 12, 1, t).w) for t in ("a", "b")] == [(0, 5), (7, 5)]


def test_bad_columns_are_refused():
    for bad in (0, "", "1fr x", [0], ["-1fr"], "2 0fr"):
        with pytest.raises(ValueError):
            Grid("a", columns=bad)
    with pytest.raises(ValueError):
        Grid("a", columns=2, min_cell=10)


def test_a_span_takes_several_columns_and_the_next_cells_flow_around_it():
    grid = Grid(Span(Text("wide", id="w"), cols=2), *boxes("a", "b", "c"), columns=3, gap=0)
    w, a, b, c = (rect_of(grid, 9, 2, t) for t in ("w", "a", "b", "c"))
    assert (w.x, w.y, w.w) == (0, 0, 6) and (a.x, a.y) == (6, 0) and (b.x, b.y) == (0, 1) and (c.x, c.y) == (3, 1)


def test_a_span_over_rows_is_as_tall_as_those_rows_and_skips_their_cells():
    grid = Grid(Span(Text("tall", id="t"), rows=2), *boxes("a", "b", "c"), columns=2, gap=0)
    t, a, b, c = (rect_of(grid, 10, 3, x) for x in ("t", "a", "b", "c"))
    assert (t.h, (a.x, a.y), (b.x, b.y), (c.x, c.y)) == (2, (5, 0), (5, 1), (0, 2))


def test_a_span_wider_than_the_grid_is_cut_to_it():
    grid = Grid(Span(Text("x", id="x"), cols=5), columns=2, gap=0)
    assert rect_of(grid, 10, 1, "x").w == 10
    with pytest.raises(ValueError):
        Span("x", cols=0)


def test_a_tall_spanned_cell_grows_its_last_row():
    grid = Grid(Span(Text("1\n2\n3", id="t"), rows=2), *boxes("a", "b"), columns=2, gap=0)
    assert grid.measure(10) == (10, 3)


def test_min_cell_picks_as_many_columns_as_fit():
    grid = Grid(*boxes("a", "b", "c", "d"), min_cell=10, gap=(0, 2))
    assert [rect_of(grid, 34, 2, t).y for t in "abcd"] == [0, 0, 0, 1]  # (34 + 2) // 12 = 3 columns
    assert [rect_of(grid, 21, 4, t).y for t in "abcd"] == [0, 1, 2, 3]  # 1 column
    assert [rect_of(grid, 22, 2, t).y for t in "abcd"] == [0, 0, 1, 1]


# ---------------------------------------------------------------- Dock


def test_dock_sizes_the_edges_by_their_content_and_the_body_fills_the_rest():
    dock = Dock(Text("body", id="body"), top=Text("top", id="top"), bottom=Text("b1\nb2", id="bottom"),
                left=Text("<<", id="left"), right=Text("r", id="right"))
    parts = {t: rect_of(dock, 20, 10, t) for t in ("top", "bottom", "left", "right", "body")}
    assert tuple(parts["top"]) == (0, 0, 20, 1) and tuple(parts["bottom"]) == (0, 8, 20, 2)
    assert tuple(parts["left"]) == (0, 1, 2, 7) and tuple(parts["right"]) == (19, 1, 1, 7)
    assert tuple(parts["body"]) == (2, 1, 17, 7)


def test_dock_gaps_and_missing_edges():
    dock = Dock(Text("body", id="body"), top=Text("top"), left=None, right=Box(Text("r"), width=4), gap=(1, 2))
    assert tuple(rect_of(dock, 20, 10, "body")) == (0, 2, 14, 8)
    assert Dock(Text("only", id="body")).measure(10) == (10, 1)


def test_dock_measures_its_height_from_the_edges_and_the_tallest_middle():
    dock = Dock(Text("a\nb\nc"), top=Text("t"), bottom=Col(Text("1"), Text("2")), left=Text("l"), gap=1)
    assert dock.measure(20) == (20, 1 + 1 + 3 + 1 + 2)


# ---------------------------------------------------------------- Fit


def narrow() -> Text:
    return Text("narrow", id="narrow")


def wide() -> Text:
    return Text("wide", id="wide")


def test_fit_draws_the_child_for_the_widest_minimum_that_fits():
    fit = Fit({0: Text("small"), 10: Text("medium"), 20: Text("large")})
    assert [render_to_string(fit, w, 1) for w in (5, 10, 19, 30)] == ["small", "medium", "medium", "large"]
    assert Fit({0: Text("a\nb"), 10: Text("c")}).measure(5) == (1, 2)


def test_fit_builds_only_the_child_it_draws():
    built = []

    def make(name: str):
        def build() -> Text:
            built.append(name)
            return Text(name)

        return build

    fit = Fit({0: make("narrow"), 40: make("wide")})
    assert render_to_string(fit, 50, 1) == "wide" and built == ["wide"]


def test_fit_below_its_smallest_minimum_uses_the_smallest_and_needs_one_child():
    assert render_to_string(Fit({30: narrow, 60: wide}), 10, 1) == "narrow"
    with pytest.raises(ValueError):
        Fit({})
