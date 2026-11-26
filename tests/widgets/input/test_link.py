"""Button(link=...): a focusable link, underlined in $primary with an OSC 8 link the terminal can open."""

import pytest

from tuitela import App, Button, Col, Model, Style, render, render_to_string
from tuitela.render.style import cell_link
from tuitela.testing import Tester

DOCS = "https://tuitela.dev/docs"


class Screen(Model):
    opened: int = 0


def opened(m: Screen) -> Screen:
    return m.set(opened=m.opened + 1)


def view(m: Screen):
    return Col(Button("docs", link=DOCS, on_click=opened, key="docs"), Button("plain", link=DOCS, key="plain"))


def test_a_link_is_its_text_underlined_in_primary_with_the_url():
    buf = render(Button("docs", link=DOCS), 10, 1)
    assert render_to_string(Button("docs", link=DOCS), 10, 1) == "docs"  # no brackets
    assert Button("docs", link=DOCS).measure(20) == (4, 1)
    first = buf.styles[0]
    assert cell_link(first) == DOCS and first[0] == Style(fg="$primary").cell[0]
    assert first[2] & Style(underline=True).flags
    assert cell_link(buf.styles[4]) is None  # only the text is the link


def test_enter_and_a_click_on_a_link_call_on_click():
    t = Tester(App(Screen(), view), (20, 2))
    assert t.focus == ("docs",)
    t.press("enter")
    assert t.model.opened == 1
    t.click("docs")
    assert t.model.opened == 2


def test_a_link_without_on_click_takes_no_focus_but_keeps_its_url():
    t = Tester(App(Screen(), view), (20, 2))
    t.press("tab")
    assert t.focus == ("docs",)  # the plain link is not in the tab order
    assert cell_link(t.app._last.styles[20]) == DOCS


def test_the_focused_link_is_filled():
    focused = render(Button("docs", link=DOCS).pin(True), 10, 1).styles[0]
    assert focused[1] == Style(bg="$primary").cell[1] and cell_link(focused) == DOCS


def test_only_safe_links_are_accepted():
    for bad in ("javascript:alert(1)", "file:///etc/passwd"):
        with pytest.raises(ValueError, match="link"):
            Button("x", link=bad)
    assert cell_link(render(Button("x", link="https://a\x1bb.dev"), 4, 1).styles[0]) == "https://ab.dev"
