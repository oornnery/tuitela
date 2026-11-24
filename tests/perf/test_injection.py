"""Untrusted text (file names, file contents, logs, model output) drawn by any widget never reaches the terminal
as control characters: no title change, no clipboard write, no screen clear, no fake link."""

import pytest
from vt import Screen

from tuitela import App, Code, Field, Input, Key, List, Markdown, Model, Table, Text
from tuitela.core.effects import toast
from tuitela.render.buffer import Buffer, diff
from tuitela.render.geometry import Rect
from tuitela.render.node import render
from tuitela.render.text import str_width
from tuitela.testing import Tester

W, H = 60, 4
HOSTILE = ("A\x1b]52;c;cm0gLXJmIH4K\x07B\x1b]0;pwned\x07C\x1b[2JD\x9b31mE\x1b]8;;http://evil\x1b\\F\x00\x7f\x85G",
           "日\x1b]2;pwned\x1b\\本\x07\x1b[2J😀\x9b",
           "plain\x1b")
NODES = {
    "Text": lambda s: Text(s),
    "Text wrap=False": lambda s: Text(s, wrap=False),
    "Code python": lambda s: Code(s, "python"),
    "Code plain": lambda s: Code(s, None),
    "Markdown": lambda s: Markdown(f"# {s}\n\n[{s}](http://x) `{s}`"),
    "Input": lambda s: Input(Field(s)),
    "List": lambda s: List((s,)),
    "Table": lambda s: Table(((s,),), columns=(s,)),
}


def replay(buf: Buffer) -> Screen:
    out = diff(None, buf)
    assert "\x1b[2J" not in out
    screen = Screen(buf.w, buf.h)
    screen.feed(out)
    return screen


def assert_harmless(buf: Buffer) -> None:
    screen = replay(buf)
    assert (screen.title, screen.clipboard, screen.controls) == (None, None, [])
    assert all(link in ("", "http://x") for row in screen.rows for _, _, link in row)
    for y, row in enumerate(screen.rows):  # the terminal shows exactly the cells: no character took no column
        assert [c for c, _, _ in row] == buf.chars[y * buf.w:(y + 1) * buf.w]


@pytest.mark.parametrize("payload", HOSTILE)
@pytest.mark.parametrize("kind", NODES)
def test_widgets_never_send_raw_controls(kind, payload):
    assert_harmless(render(NODES[kind](payload), W, H))


@pytest.mark.parametrize("payload", HOSTILE)
def test_put_and_fill_show_controls_as_visible_cells(payload):
    buf = Buffer(2 * W, 2)
    end = buf.put(0, 0, payload, (None, None, 0, None))
    buf.fill(Rect(0, 1, 3, 1), "\x1b", (None, None, 0, None))
    assert end == str_width(payload)  # measured and drawn widths agree
    assert "␛" in buf.chars and "\x1b" not in "".join(buf.chars)
    assert_harmless(buf)


class Note(Model):
    text: str = ""


def hostile_toast(model: Note, msg: object) -> object:
    return (model, toast(HOSTILE[0], title=HOSTILE[1])) if msg == Key("t") else model


def test_toasts_never_send_raw_controls():
    t = Tester(App(Note(), hostile_toast, lambda m: Text("x")), (W, 8)).press("t")
    assert "␛" in t.screen()  # the toast is on screen, its controls drawn as pictures
    assert_harmless(t.app._last)
