"""Collapsible, SplitPane, Tooltip, Viewport and Panel(loading=)."""

from typing import ClassVar

from tuitela import App, Click, Col, Field, Input, List, Model, MouseMove, Release, Scroll, Text, Update, render
from tuitela.layout.box import Collapsible, CollapsibleState, Panel
from tuitela.layout.panes import SplitPane, SplitPaneState, Tooltip
from tuitela.layout.viewport import Viewport
from tuitela.render.node import Rect, Widget
from tuitela.testing import Tester


class Page(Model):
    details: CollapsibleState = CollapsibleState()
    open: bool = False
    log: tuple = ()
    split: SplitPaneState = SplitPaneState(0.5)
    name: Field = Field()


def toggled(m: Page, is_open: bool) -> Page:
    return m.set(open=is_open, log=(*m.log, is_open))


def sections_view(m: Page):
    return Col(Collapsible("Kept", Text("kept body"), id="kept"),
               Collapsible("Model", Text("model body"), open=m.details, id="model"),
               Collapsible("Bool", Text("bool body"), open=m.open, on_toggle=toggled, id="bool"))


def test_collapsible_opens_by_itself_from_the_model_or_with_a_callback():
    t = Tester(App(Page(), Update(), sections_view), (30, 8))
    t.press("enter")
    assert "kept body" in t.screen()
    t.click("model")
    assert t.model.details.open and "model body" in t.screen()
    t.press("tab", " ")
    assert t.model.open and t.model.log == (True,) and "bool body" in t.screen()
    t.click("kept")
    assert "kept body" not in t.screen()


def split_view(m: Page):
    return SplitPane(Input(m.name), Text("right"), id="split")


def model_split_view(m: Page):
    return SplitPane(List(("a", "b")), Input(m.name), m.split, id="split")


def test_split_pane_drags_with_no_app_code():
    t = Tester(App(Page(), Update(), split_view), (21, 3))
    assert t.screen().split("\n")[0][10] == "│"
    t.click(("split", "divider"))
    t.send(MouseMove(5, 1, "left")).send(Release(5, 1))
    assert t.screen().split("\n")[0][5] == "│"
    t.send(MouseMove(15, 1, "left"))  # the drag ended: moving does nothing
    assert t.screen().split("\n")[0][5] == "│"


def test_split_pane_in_the_model_resizes_with_ctrl_arrows_while_the_focus_is_inside():
    t = Tester(App(Page(), Update(), model_split_view), (21, 3))
    t.press("ctrl+right")  # the List does not take it: the SplitPane around it does
    assert t.model.split.ratio == 0.55
    t.press("tab").type("ab")
    assert t.model.name.value == "ab"


def tip_view(m: Page):
    return Col(Tooltip(Text("button"), "the hint"), Text(""), Text(""))


def test_a_tooltip_shows_while_the_pointer_is_over_its_child():
    t = Tester(App(Page(), Update(), tip_view), (20, 3))
    assert "the hint" not in t.screen()
    t.send(MouseMove(2, 0))
    assert "the hint" in t.screen().split("\n")[1]
    t.send(MouseMove(2, 2))
    assert "the hint" not in t.screen()
    assert "hint" in render(Tooltip(Text("b"), "hint", show=True), 10, 2).lines()[1]


class Counted(Widget):
    """A widget that counts how many cells it writes, to check what the Viewport draws."""

    __slots__ = ("label",)
    drawn: ClassVar[list] = []

    def __init__(self, label: str) -> None:
        super().__init__(key=label)
        self.label = label

    def wired(self) -> bool:
        return self.pinned is None

    def handles(self, msg) -> bool:
        return False

    def _measure(self, max_w: int) -> tuple[int, int]:
        return max_w, 1

    def _render(self, buf, rect: Rect) -> None:
        if 0 <= rect.y < buf.h:
            Counted.drawn.append(self.label)
        buf.put(rect.x, rect.y, self.label, buf.styles[0], rect)


def long_view(m: Page):
    return Viewport(Col(*(Counted(str(i)) for i in range(50))))


def test_an_auto_viewport_writes_only_the_visible_lines_but_registers_every_widget():
    t = Tester(App(Page(), Update(), long_view), (10, 4))
    Counted.drawn.clear()
    t.resize(10, 4)
    assert Counted.drawn == ["0", "1", "2", "3"]  # one frame: four lines written
    assert len(t.app._last.widgets) == 51  # the Viewport and its 50 widgets: tab reaches them all
    t.send(Scroll(1, 1, 4))
    assert t.screen().split()[0] == "12"  # 3 lines a notch


def fields_view(m: Page):
    return Viewport(Col(*(Input(Field(str(i)), key=f"f{i}") for i in range(10))))


def test_an_auto_viewport_follows_the_focus_and_clicks_land_on_the_right_widget():
    t = Tester(App(Page(), Update(), fields_view), (10, 3))
    t.press(*["tab"] * 6)
    assert t.focus == ("f6",) and "6" in t.screen()
    top = t.screen().split()[0]
    t.send(Click(1, 0))
    assert t.focus == (f"f{top}",)


def offset_view(m: Page):
    return Viewport(Text("\n".join(str(i) for i in range(20))), 5)


def test_a_viewport_with_an_offset_and_its_scrollbar():
    t = Tester(App(Page(), Update(), offset_view), (6, 4))
    lines = t.screen().split("\n")
    assert lines[0].startswith("5") and lines[0][-1] == "┃" and lines[-1][-1] == "│"


def test_a_loading_panel_dims_its_content_and_spins():
    buf = render(Panel(Text("content"), title="Repos", loading="fetching…"), 30, 5)
    assert "fetching…" in "\n".join(buf.lines())
    plain = render(Panel(Text("content"), title="Repos"), 30, 5)
    assert buf.styles[31 + 2] != plain.styles[31 + 2]  # the content is faded
    t = Tester(App(Page(), Update(), loading_view), (30, 5))
    assert t.app._last.refresh is not None  # the spinner asks for its next frame


def loading_view(m: Page):
    return Panel(Text("content"), loading=True)
