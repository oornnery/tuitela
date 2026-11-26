"""The mouse wheel: bursts are summed into one step and one frame, as are pointer moves; long columns skip what
does not show."""

from typing import ClassVar

from tuitela import App, Box, Col, List, ListState, Model, Spinner, Text, Viewport, render
from tuitela.core.app import _coalesced
from tuitela.core.keys import WHEEL_LINES, Key, MouseMove, Scroll
from tuitela.render.node import RenderContext

WHEEL_DOWN = b"\x1b[<65;3;2M"


class Items(Model):
    items: ListState = ListState(tuple(f"item {i}" for i in range(100)))


def items_view(m: Items):
    return List(m.items)


def test_wheel_events_in_a_row_over_one_cell_are_summed():
    msgs = [Scroll(1, 1, 1), Scroll(1, 1, 1), Key("a"), Scroll(1, 1, 1), Scroll(2, 1, 1), Scroll(2, 1, -1)]
    assert _coalesced(msgs) == [Scroll(1, 1, 2), Key("a"), Scroll(1, 1, 1)]  # up and down cancel out


def test_pointer_moves_in_a_row_with_the_same_button_keep_the_last():
    msgs = [MouseMove(1, 1, "left"), MouseMove(2, 1, "left"), MouseMove(3, 1), MouseMove(4, 1), Key("a"),
            MouseMove(5, 1, "left"), MouseMove(6, 2, "left")]
    assert _coalesced(msgs) == [MouseMove(2, 1, "left"), MouseMove(4, 1), Key("a"), MouseMove(6, 2, "left")]


def test_a_burst_of_the_wheel_is_one_step_and_one_frame():
    built = []
    app = App(Items(), items_view)
    frame = app.frame

    def counted(size):
        built.append(size)
        return frame(size)

    app.frame = counted

    async def script(pilot):
        await pilot.pause()
        built.clear()
        pilot.app._term.feed(WHEEL_DOWN * 5)
        await pilot.pause()

    assert app.run(autopilot=script, headless=True, size=(20, 5)).items.index == 5
    assert len(built) == 1  # not a frame built again before each event of the burst


class Drawn(Text):
    __slots__ = ("label",)
    seen: ClassVar[list] = []

    def __init__(self, label: str) -> None:
        super().__init__(label)
        self.label = label

    def _render(self, buf, rect):
        Drawn.seen.append(self.label)
        super()._render(buf, rect)


def test_a_viewport_draws_only_the_inert_children_that_show_but_every_animated_one():
    Drawn.seen.clear()
    rows = [Drawn(f"row {i}") for i in range(50)]
    # a Box around the column: the Viewport lays out the whole child (as with no offset given)
    clock = RenderContext({}, now=1.0)
    buf = render(Viewport(Box(Col(*rows[:40], Spinner(), *rows[40:])), offset=10), 20, 3, ctx=clock)
    assert buf.lines()[0].startswith("row 10")
    assert Drawn.seen == ["row 10", "row 11", "row 12"]
    assert buf.refresh is not None  # the spinner out of view was still drawn: it keeps asking for frames


class Page(Model):
    pass


def long_view(_m: Page):
    return Viewport(Col(*(Text(f"row {i}") for i in range(50))))


def test_a_wheel_notch_scrolls_a_viewport_by_wheel_lines():
    seen = []

    async def script(pilot):
        await pilot.pause()
        pilot.app._term.feed(WHEEL_DOWN)
        await pilot.pause()
        seen.append(pilot.screen().split("\n")[0])

    App(Page(), long_view).run(autopilot=script, headless=True, size=(20, 3))
    assert seen[0].startswith(f"row {WHEEL_LINES}")
