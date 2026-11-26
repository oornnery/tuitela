"""Dragging a Viewport's scrollbar, and the sideways wheel (shift+wheel, or a wheel that tilts left and right)."""

from tuitela import App, Click, Col, List, ListState, Model, Release, Table, Text, Viewport
from tuitela.core.keys import WHEEL_COLUMNS, KeyParser, MouseMove, Scroll
from tuitela.testing import Tester

LINES = 50
SIZE = (20, 10)
BAR_X = SIZE[0] - 1  # the scrollbar is the last column


def parsed(data: bytes) -> list:
    return list(KeyParser().feed(data))


def test_shift_and_the_tilted_wheel_scroll_sideways():
    assert parsed(b"\x1b[<68;3;2M") == [Scroll(2, 1, -1, sideways=True)]  # shift + wheel up: left
    assert parsed(b"\x1b[<69;3;2M") == [Scroll(2, 1, 1, sideways=True)]  # shift + wheel down: right
    assert parsed(b"\x1b[<66;3;2M") == [Scroll(2, 1, -1, sideways=True)]  # the wheel tilted left
    assert parsed(b"\x1b[<67;3;2M") == [Scroll(2, 1, 1, sideways=True)]
    assert parsed(b"\x1b[<65;3;2M") == [Scroll(2, 1, 1)]  # the plain wheel stays vertical


class Page(Model):
    pass


def tall(_m: Page):
    return Viewport(Col(*(Text(f"line {i}") for i in range(LINES))))


def first_line(t: Tester) -> str:
    return t.screen().splitlines()[0].rstrip("│┃ ")


def test_a_click_on_the_scrollbar_jumps_there_and_a_drag_follows_the_pointer():
    t = Tester(App(Page(), tall), SIZE)
    assert first_line(t) == "line 0"
    t.send(MouseMove(BAR_X, SIZE[1] - 1))  # nothing pressed: no scrolling
    t.send(Click(BAR_X, SIZE[1] - 1))
    assert first_line(t) == f"line {LINES - SIZE[1]}"  # the bottom of the bar is the end
    t.send(MouseMove(BAR_X, 0, "left"))
    assert first_line(t) == "line 0"
    t.send(MouseMove(2, SIZE[1] // 2, "left"))  # off the bar, still dragging: the row counts
    middle = first_line(t)
    assert middle not in ("line 0", f"line {LINES - SIZE[1]}")
    t.send(Release(2, SIZE[1] // 2, "left"))
    t.send(MouseMove(2, 0, "left"))  # after the release, a move scrolls nothing
    assert first_line(t) == middle


def test_the_wheel_over_the_content_still_scrolls():
    t = Tester(App(Page(), tall), SIZE)
    t.scroll(1)
    assert first_line(t) != "line 0"


class Items(Model):
    items: ListState = ListState(tuple(f"item {i}" for i in range(20)))


def test_the_sideways_wheel_does_not_move_a_list_up_or_down():
    t = Tester(App(Items(), lambda m: List(m.items)), SIZE)
    t.send(Scroll(1, 1, 1, sideways=True))
    assert t.model.items.index == 0
    t.send(Scroll(1, 1, 1))
    assert t.model.items.index == 1


def wide(_m: Page):
    return Viewport(Text("abcdefghij" * 6), sideways=True)


def test_an_auto_viewport_scrolls_sideways_with_the_sideways_wheel():
    t = Tester(App(Page(), wide), SIZE)
    assert t.screen().startswith("abcdefghij")
    t.send(Scroll(1, 0, 1, sideways=True))
    assert t.screen().startswith("abcdefghij"[WHEEL_COLUMNS:])
    t.send(Scroll(1, 0, -1, sideways=True))
    assert t.screen().startswith("abcdefghij")


ROWS = tuple(tuple(f"r{r}c{c}" for c in range(12)) for r in range(3))


def test_a_table_too_wide_scrolls_its_columns_with_the_sideways_wheel():
    t = Tester(App(Page(), lambda m: Table(ROWS, columns=tuple(f"col{c}" for c in range(12)))), (30, 6))
    assert "col0" in t.screen()
    t.send(Scroll(1, 1, 1, sideways=True))
    assert "col0" not in t.screen().splitlines()[0]
