"""Markdown(toc=True): the headings as a list beside the document; picking one scrolls the document to it."""

from tuitela import App, Markdown, Model
from tuitela.core.keys import Click, Scroll
from tuitela.render.node import render_to_string
from tuitela.testing import Tester

FILLER = "\n\n".join(f"paragraph {i}" for i in range(8))
DOC = f"# Intro\n\n{FILLER}\n\n## Usage\n\n{FILLER}\n\n### Details\n\nthe end"
DOC_COLUMN = 15  # where the document starts at 40 columns: the list, the separator and a space


class Doc(Model):
    pass


def view(m: Doc):
    return Markdown(DOC, toc=True, grow=1)


def document(screen: str) -> list[str]:
    return [line[DOC_COLUMN:].rstrip(" │┃") for line in screen.splitlines()]  # without the scrollbar


def test_the_headings_show_beside_the_document():
    lines = render_to_string(Markdown(DOC, toc=True), 40, 6).splitlines()
    assert lines[0].startswith(" Intro") and "│ Intro" in lines[0]
    assert lines[1].startswith("   Usage") and lines[2].startswith("     Details")


def test_enter_on_a_heading_scrolls_the_document_to_it():
    t = Tester(App(Doc(), view), (40, 6))
    t.press("down", "enter")
    assert document(t.screen())[0] == "Usage"
    t.press("down", "down", "enter")  # past the last heading it stays on it; the end of the document shows
    assert document(t.screen())[-3:] == ["Details", "", "the end"]
    t.press("up", "up", "enter")
    assert document(t.screen())[0] == "Intro"


def test_a_click_on_a_heading_scrolls_to_it_and_the_wheel_scrolls_the_document():
    t = Tester(App(Doc(), view), (40, 6))
    t.send(Click(2, 1))
    assert document(t.screen())[0] == "Usage"
    t.send(Scroll(20, 2, 1))
    assert document(t.screen())[0] != "Usage"
    t.press("home")
    assert document(t.screen())[0] == "Intro"


def test_without_toc_the_markdown_is_unchanged():
    assert "│" not in render_to_string(Markdown(DOC), 40, 3)
