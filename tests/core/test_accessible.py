"""Accessible mode: plain lines of what changed, the focus and the toasts as text, instead of a full-screen frame."""

import re

from tuitela import App, Box, Col, Input, Model, Text, Update, fx
from tuitela.core.accessible import ACCESSIBLE_ENV, Linear, changed, plain, wanted
from tuitela.core.effects import Toast
from tuitela.core.state import Field
from tuitela.render.node import render

_ESCAPE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def test_plain_drops_box_drawing_and_repeated_spaces():
    assert plain("│ name   [ada]  │") == "name [ada]"
    assert plain("────────") == ""


def test_only_the_rows_that_changed_are_spoken():
    assert changed(("a", "b", "c"), ("a", "B", "c", "d")) == ["B", "d"]
    assert changed((), ("x", "", "y")) == ["x", "y"]


def test_a_frame_speaks_changes_then_new_toasts_then_the_focus():
    linear = Linear()
    first = render(Box(Text("hello")), 12, 3)
    assert linear.frame(None, first, None, ()) == "hello\r\n"
    second = render(Box(Text("hello all")), 12, 3)
    toast = Toast("saved", "success", id=1)
    assert linear.frame(first, second, None, (toast,)) == "hello all\r\nsuccess: saved\r\n"
    assert linear.frame(second, second, None, (toast,)) == ""  # a toast is said once


def test_option_and_environment_select_it(monkeypatch):
    monkeypatch.delenv(ACCESSIBLE_ENV, raising=False)
    assert not wanted(None) and wanted(True)
    monkeypatch.setenv(ACCESSIBLE_ENV, "1")
    assert wanted(None) and not wanted(False)


class Form(Model):
    name: Field = Field()
    saved: int = 0


update = Update()


@update.key("ctrl+s")
def save(m: Form):
    return m.set(saved=m.saved + 1), fx.toast("saved", "success")


def view(m: Form):
    return Col(Text(f"saved {m.saved} times"), Input(m.name, placeholder="name"))


def test_an_accessible_app_writes_lines_without_cursor_moves():
    seen: list = []

    async def script(pilot):
        seen.append(pilot.app._term)
        await pilot.type("ada")
        await pilot.press("ctrl+s")

    App(Form(), update, view, accessible=True).run(autopilot=script, headless=True, size=(30, 6))
    out = "".join(seen[0].output)
    assert not _ESCAPE.search(out.replace("\x1b[?2026h", "").replace("\x1b[?2026l", ""))
    lines = out.replace("\x1b[?2026h", "").replace("\x1b[?2026l", "").split("\r\n")
    assert "saved 0 times" in lines and "focus: name" in lines
    assert "ada" in lines and "saved 1 times" in lines and "success: saved" in lines
