"""The text cursor: the terminal's own blinking cursor in a real terminal, a drawn blinking cell elsewhere."""

import time

from tuitela import App, Field, Input, ModalEditor, Model, Overlay, Text, layers, render
from tuitela.core.app import CURSOR_BLINK
from tuitela.render.node import RenderContext
from tuitela.render.style import REVERSE
from tuitela.testing import Tester
from tuitela.widgets.editor.modal import ModalEditorState


class Form(Model):
    name: Field = Field("abc")


class Doc(Model):
    editor: ModalEditorState = ModalEditorState().load("hello")


def form_view(m: Form):
    return Input(m.name)


def doc_view(m: Doc):
    return ModalEditor(m.editor)


def inverted(buf, x: int, y: int = 0) -> bool:
    return bool(buf.styles[y * buf.w + x][2] & REVERSE)


def context(*, real: bool = False, on: bool = True) -> RenderContext:
    ctx = RenderContext({})
    ctx.real_cursor, ctx.cursor_on = real, on
    return ctx


def test_a_real_terminal_cursor_replaces_the_drawn_one():
    buf = render(Input(Field("abc"), focused=True), 10, 1, ctx=context(real=True))
    assert buf.cursor == (3, 0, "bar") and not inverted(buf, 3)


def test_a_drawn_cursor_is_an_inverted_cell_in_its_on_half_only():
    on = render(Input(Field("abc"), focused=True), 10, 1, ctx=context(on=True))
    off = render(Input(Field("abc"), focused=True), 10, 1, ctx=context(on=False))
    assert inverted(on, 3) and not inverted(off, 3)
    assert on.cursor == off.cursor == (3, 0, "bar")  # the App still knows where input goes
    assert inverted(render(Input(Field("abc")), 10, 1), 3)  # drawn without an App: always shown


def test_the_app_blinks_a_drawn_cursor_from_the_last_key():
    app = App(Form(), form_view)
    app._typed = time.monotonic()
    assert inverted(app.frame((10, 1)), 3)
    app._typed = time.monotonic() - CURSOR_BLINK * 1.5
    assert not inverted(app.frame((10, 1)), 3)
    app._typed = time.monotonic() - CURSOR_BLINK * 2.5
    assert inverted(app.frame((10, 1)), 3)


def test_the_tester_always_shows_the_cursor_and_a_real_terminal_never_draws_it():
    tester = Tester(App(Form(), form_view), (10, 1))
    tester.app._typed = time.monotonic() - CURSOR_BLINK * 1.5
    tester.press("left")
    assert inverted(tester.app._last, 2)
    tester.app._real_cursor = True
    tester.press("left")
    assert not inverted(tester.app._last, 1) and tester.app._last.cursor == (1, 0, "bar")


def test_headless_the_cursor_turns_off_by_itself_and_a_key_shows_it_again():
    seen = []

    async def script(pilot):
        await pilot.pause(CURSOR_BLINK * 1.3)  # the blink timer drew the off half
        seen.append(inverted(pilot.app._last, 3))
        await pilot.press("left")
        seen.append(inverted(pilot.app._last, 2))

    App(Form(), form_view).run(autopilot=script, headless=True, size=(10, 1))
    assert seen == [False, True]


def test_the_modal_editor_shows_a_block_in_normal_mode_and_a_bar_in_insert_mode():
    tester = Tester(App(Doc(), doc_view), (20, 3))
    assert tester.app._last.cursor[2] == "block"
    tester.press("i")
    assert tester.app._last.cursor[2] == "bar"


def test_an_overlay_above_the_field_hides_its_terminal_cursor():
    covered = render(layers(Input(Field("abc")), Overlay(Text("dialog"), align="left", valign="top", margin=0)), 10, 2)
    assert covered.cursor is None
    beside = render(layers(Input(Field("abc")), Overlay(Text("x"), align="right", valign="bottom", margin=0)), 10, 2)
    assert beside.cursor == (3, 0, "bar")

