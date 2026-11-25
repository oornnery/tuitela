"""The gallery on an 80x24 terminal: readable menu names, and the page keeps the rows its code box would take; on a
120x40 one, every page shows its whole code box."""

import pytest

from tuitela import App
from tuitela.demo.app import Demo, update, view
from tuitela.demo.pages import PAGES
from tuitela.testing import Tester

ROOMY = (120, 40)  # the terminal every page is laid out for: the page and the whole sample below it


def gallery(size: tuple[int, int], page: str = "Text") -> Tester:
    return Tester(App(Demo(section=[p.name for p in PAGES].index(page)), update, view), size)


def test_menu_names_stay_whole_on_a_narrow_terminal():
    screen = gallery((80, 24), "Pickers").screen()
    assert "Layout extras" in screen or "Autocomplete" in screen
    assert "Pickers" in screen and "Pick…" not in screen


def test_code_box_only_on_a_tall_terminal():
    assert "─ code ─" in gallery((140, 42)).screen()
    assert "─ code ─" not in gallery((80, 24)).screen()


def test_buttons_wrap_instead_of_being_squeezed():
    screen = gallery((80, 24), "Pickers").screen()
    assert "[ Color (c) ]" in screen


@pytest.mark.parametrize("name", [p.name for p in PAGES])
def test_a_page_and_its_whole_code_box_fit_a_120_by_40_terminal(name: str):
    page = next(p for p in PAGES if p.name == name)
    lines = gallery(ROOMY, name).screen().split("\n")
    sample = page.code.strip("\n").splitlines()
    boxes = [i for i, line in enumerate(lines) if "─ code ─" in line]
    assert boxes, "the code box is not on the screen"
    top = boxes[-1]  # the last one: a page may have a panel of its own with this title
    assert sample[-1].strip()[:30] in lines[top + len(sample)]  # the last line of the sample
    assert "└" in lines[top + len(sample) + 1]  # and the bottom of the box
