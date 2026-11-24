"""Clickable: any node as a click target that never takes the focus, lit with a tooltip under the pointer."""

from tuitela import App, Col, Field, Input, Model, MouseMove, Text, Update, render
from tuitela.testing import Tester
from tuitela.widgets.input.button import Clickable


class Page(Model):
    draft: Field = Field()
    raw: tuple[int, ...] = ()


def toggle_raw(m: Page, i: int) -> Page:
    return m.set(raw=tuple(sorted(set(m.raw) ^ {i})))


def view(m: Page):
    return Col(Input(m.draft),
               *(Clickable(Text(f"item {i}"), on_click=toggle_raw, value=i, tip=f"raw {i}", key=("raw", i))
                 for i in range(2)))


def make() -> Tester:
    return Tester(App(Page(), Update(), view, hover=True), (30, 4))


def test_a_click_calls_on_click_with_the_value_and_keeps_the_focus():
    t = make()
    assert t.focus == ("draft",)
    t.click(("raw", 1))
    assert t.model.raw == (1,) and t.focus == ("draft",)
    t.click(("raw", 1)).click(("raw", 0))
    assert t.model.raw == (0,)


def test_tab_skips_it():
    t = make().press("tab")
    assert t.focus == ("draft",)


def test_the_pointer_lights_it_and_shows_the_tip():
    t = make()
    t.hover(("raw", 0))
    assert "raw 0" in t.screen()
    t.send(MouseMove(29, 0))
    assert "raw 0" not in t.screen()


def test_without_on_click_it_only_draws_its_child():
    buf = render(Clickable(Text("plain")), 10, 1)
    assert buf.lines() == ["plain"] and buf.regions == []
